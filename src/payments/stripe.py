# payments/stripe.py
# FOCUSLY-PAYMENTS-STRIPE v2026.01.09-SPLIT-03
#
# Stripe subscription flow:
# - Callback "premium_stripe" -> create Checkout Session (mode=subscription)
#   - If user has active Stars premium_until in future -> set trial_end = premium_until
# - Webhook handler (aiohttp) for:
#   - checkout.session.completed (primary)
#   - invoice.paid (best-effort / backward compat)
# - Cancel subscription callback "premium_cancel" -> cancel_at_period_end=True
#
# P0 invariants:
# - server-side guard: if Stripe subscription already active -> block new checkout
# - DB updates must be in transaction() to avoid row locks / "bot freezes"
# - EVT logging must be best-effort (never breaks UX) -> via payments.core _fire_evt
#
# FIX (SPLIT-03):
# - Stripe Checkout URL is NOT printed in chat; only URL-button is shown.

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional, Tuple

import stripe
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from .core import (
    STRIPE_SECRET_KEY,
    STRIPE_WEBHOOK_SECRET,
    STRIPE_PRICE_ID,
    SLOGAN_RU,
    SLOGAN_EN,
    CB_PREMIUM_STRIPE,
    CB_PREMIUM_CANCEL,
    _db_lock,
    _get_db,
    _fire_evt,
    _as_utc,
    _is_premium_active,
)

logger = logging.getLogger("payments")

VERSION = "FOCUSLY-PAYMENTS-STRIPE v2026.01.09-SPLIT-03"

stripe.api_key = STRIPE_SECRET_KEY


# ========= UI helpers =========

def _kb_open_stripe(lang: str, url: str) -> InlineKeyboardMarkup:
    if lang == "en":
        btn = InlineKeyboardButton("Open Stripe Checkout", url=url)
    else:
        btn = InlineKeyboardButton("Открыть Stripe Checkout", url=url)
    return InlineKeyboardMarkup([[btn]])


def _msg_already_active(lang: str) -> str:
    if lang == "en":
        return (
            f"{SLOGAN_EN}\n\n"
            "✅ Subscription is already active.\n"
            "You can cancel it from the Subscription screen."
        )
    return (
        f"{SLOGAN_RU}\n\n"
        "✅ Подписка уже активна.\n"
        "Её можно отменить на экране «Подписка»."
    )


def _msg_checkout_created(lang: str) -> str:
    if lang == "en":
        return "✅ Opening Stripe Checkout…"
    return "✅ Открываю Stripe Checkout…"


def _msg_cancel_ok(lang: str) -> str:
    if lang == "en":
        return "✅ Cancellation is scheduled for period end."
    return "✅ Отмена запланирована на конец текущего периода."


def _msg_cancel_fail(lang: str) -> str:
    if lang == "en":
        return "⚠️ Failed to cancel subscription. Try again later."
    return "⚠️ Не удалось отменить подписку. Попробуй позже."


# ========= DB helpers =========

async def _ensure_user_row(conn, telegram_id: int) -> None:
    try:
        async with conn.cursor() as cur:
            await cur.execute(
                "INSERT INTO users (telegram_id) VALUES (%s) ON CONFLICT (telegram_id) DO NOTHING;",
                (telegram_id,),
            )
    except Exception:
        pass


async def _read_user_state(
    conn,
    telegram_id: int,
) -> Tuple[str, Optional[datetime], str, Optional[str], Optional[str], Optional[str]]:
    """
    Returns: (lang, premium_until, premium_source, stripe_customer_id, stripe_subscription_id, stripe_sub_status)
    Best-effort across schema versions.
    """
    await _ensure_user_row(conn, telegram_id)

    # New schema
    try:
        async with conn.cursor() as cur:
            await cur.execute(
                """
                SELECT
                    COALESCE(language,'ru') AS language,
                    premium_until,
                    COALESCE(premium_source,'none') AS premium_source,
                    stripe_customer_id,
                    stripe_subscription_id,
                    stripe_sub_status
                FROM users
                WHERE telegram_id=%s;
                """,
                (telegram_id,),
            )
            row = await cur.fetchone()
            if row:
                if isinstance(row, dict):
                    return (
                        row.get("language") or "ru",
                        row.get("premium_until"),
                        row.get("premium_source") or "none",
                        row.get("stripe_customer_id"),
                        row.get("stripe_subscription_id"),
                        row.get("stripe_sub_status"),
                    )
                return (row[0] or "ru", row[1], row[2] or "none", row[3], row[4], row[5])
    except Exception:
        pass

    # Old schema
    try:
        async with conn.cursor() as cur:
            await cur.execute(
                """
                SELECT COALESCE(language,'ru') AS language, premium_until
                FROM users
                WHERE telegram_id=%s;
                """,
                (telegram_id,),
            )
            row = await cur.fetchone()
            if row:
                if isinstance(row, dict):
                    return (row.get("language") or "ru", row.get("premium_until"), "none", None, None, None)
                return (row[0] or "ru", row[1], "none", None, None, None)
    except Exception:
        pass

    return ("ru", None, "none", None, None, None)


# ========= Checkout callback =========

async def stripe_checkout_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handles callback_data = "premium_stripe"
    Creates Stripe Checkout Session (mode=subscription) and sends ONLY URL-button.
    """
    q = update.callback_query
    if not q or not q.from_user:
        return
    await q.answer()
    telegram_id = q.from_user.id

    if not STRIPE_SECRET_KEY or not STRIPE_PRICE_ID:
        await q.message.reply_text("Stripe is not configured.")
        return

    now_utc = datetime.now(timezone.utc)

    async with _db_lock:
        conn = await _get_db()
        lang, premium_until, premium_source, stripe_customer_id, stripe_subscription_id, stripe_sub_status = (
            await _read_user_state(conn, telegram_id)
        )

    # Server-side guard: if subscription exists and premium is active -> block
    stripe_active = (
        _is_premium_active(now_utc, premium_until)
        and premium_source == "stripe"
        and bool(stripe_subscription_id)
        and (stripe_sub_status in (None, "", "active", "trialing", "past_due"))
    )
    if stripe_active:
        await q.message.reply_text(_msg_already_active(lang))
        _fire_evt(
            context,
            telegram_id=telegram_id,
            event_type="premium.guard.stripe_checkout_blocked",
            source="payments.stripe",
            meta={"reason": "stripe_active"},
        )
        return

    # Migration: if Stars active, set Stripe trial_end to premium_until (no immediate charge)
    trial_end_ts: Optional[int] = None
    if premium_source == "stars" and _is_premium_active(now_utc, premium_until):
        pu = _as_utc(premium_until)
        if pu:
            trial_end_ts = max(int(pu.timestamp()), int(now_utc.timestamp()) + 60)

    _fire_evt(
        context,
        telegram_id=telegram_id,
        event_type="premium.pay.stripe.checkout_create",
        source="payments.stripe",
        meta={"trial_end_ts": trial_end_ts, "had_customer": bool(stripe_customer_id)},
    )

    success_url = (context.application.bot_data.get("STRIPE_SUCCESS_URL") or "").strip()
    cancel_url = (context.application.bot_data.get("STRIPE_CANCEL_URL") or "").strip()

    if not success_url:
        success_url = "https://example.com/success"
    if not cancel_url:
        cancel_url = "https://example.com/cancel"

    try:
        session = stripe.checkout.Session.create(
            mode="subscription",
            line_items=[{"price": STRIPE_PRICE_ID, "quantity": 1}],
            success_url=success_url,
            cancel_url=cancel_url,
            client_reference_id=str(telegram_id),
            metadata={"telegram_id": str(telegram_id)},
            subscription_data={
                "metadata": {"telegram_id": str(telegram_id)},
                **({"trial_end": trial_end_ts} if trial_end_ts else {}),
            },
            customer=stripe_customer_id or None,
        )
    except Exception:
        logger.exception("Stripe checkout session create failed")
        await q.message.reply_text("⚠️ Stripe error. Try later.")
        _fire_evt(
            context,
            telegram_id=telegram_id,
            event_type="premium.pay.stripe.checkout_error",
            source="payments.stripe",
            meta={},
        )
        return

    # Send without printing URL
    try:
        url = str(getattr(session, "url", "") or "")
        if not url:
            raise RuntimeError("empty session.url")
        await q.message.reply_text(_msg_checkout_created(lang), reply_markup=_kb_open_stripe(lang, url))
    except Exception:
        # absolute fallback
        await q.message.reply_text(_msg_checkout_created(lang))

    _fire_evt(
        context,
        telegram_id=telegram_id,
        event_type="premium.pay.stripe.checkout_created",
        source="payments.stripe",
        meta={"session_id": getattr(session, "id", None)},
    )


# ========= Cancel callback =========

async def premium_cancel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handles callback_data = "premium_cancel"
    Sets Stripe subscription cancel_at_period_end=True and updates DB flags.
    """
    q = update.callback_query
    if not q or not q.from_user:
        return
    await q.answer()
    telegram_id = q.from_user.id

    async with _db_lock:
        conn = await _get_db()
        lang, _premium_until, _premium_source, _stripe_customer_id, stripe_subscription_id, _stripe_sub_status = (
            await _read_user_state(conn, telegram_id)
        )

        if not stripe_subscription_id:
            await q.message.reply_text(_msg_cancel_fail(lang))
            return

        try:
            stripe.Subscription.modify(
                stripe_subscription_id,
                cancel_at_period_end=True,
            )
        except Exception:
            logger.exception("Stripe cancel_at_period_end failed")
            await q.message.reply_text(_msg_cancel_fail(lang))
            _fire_evt(
                context,
                telegram_id=telegram_id,
                event_type="premium.cancel.error",
                source="payments.stripe",
                meta={"subscription_id": stripe_subscription_id},
            )
            return

        try:
            async with conn.transaction():
                try:
                    async with conn.cursor() as cur:
                        await cur.execute(
                            """
                            UPDATE users
                            SET stripe_cancel_at_period_end = TRUE
                            WHERE telegram_id=%s;
                            """,
                            (telegram_id,),
                        )
                except Exception:
                    pass
        except Exception:
            logger.exception("DB update stripe_cancel_at_period_end failed")

    await q.message.reply_text(_msg_cancel_ok(lang))
    _fire_evt(
        context,
        telegram_id=telegram_id,
        event_type="premium.cancel.ok",
        source="payments.stripe",
        meta={"subscription_id": stripe_subscription_id},
    )


# ========= Webhook (aiohttp) =========

async def stripe_webhook_handler(request, *args, **kwargs):
    """
    aiohttp handler used by webhooks_service.py
    """
    from aiohttp import web  # type: ignore

    payload = await request.read()
    sig_header = request.headers.get("Stripe-Signature", "")

    if not STRIPE_WEBHOOK_SECRET:
        return web.Response(status=500, text="STRIPE_WEBHOOK_SECRET not set")

    try:
        event = stripe.Webhook.construct_event(payload=payload, sig_header=sig_header, secret=STRIPE_WEBHOOK_SECRET)
    except Exception:
        logger.exception("Stripe webhook signature verification failed")
        return web.Response(status=400, text="bad signature")

    event_type = event["type"]
    event_id = event.get("id")

    telegram_id: Optional[int] = None
    obj = event["data"]["object"]

    if event_type == "checkout.session.completed":
        meta = (obj.get("metadata") or {})
        telegram_id = int(meta.get("telegram_id") or 0) or int(obj.get("client_reference_id") or 0) or None
        session_id = obj.get("id")
        customer_id = obj.get("customer")
        subscription_id = obj.get("subscription")

        if not telegram_id:
            logger.warning("Stripe webhook: no telegram_id for event %s", event_id)
            return web.Response(status=200, text="ok")

        sub_status = None
        current_period_end = None
        cancel_at_period_end = None
        try:
            if subscription_id:
                sub = stripe.Subscription.retrieve(subscription_id)
                sub_status = sub.get("status")
                current_period_end = sub.get("current_period_end")
                cancel_at_period_end = sub.get("cancel_at_period_end")
        except Exception:
            logger.exception("Stripe retrieve subscription failed")

        cpe_dt = datetime.fromtimestamp(int(current_period_end), tz=timezone.utc) if current_period_end else None

        async with _db_lock:
            conn = await _get_db()
            try:
                async with conn.transaction():
                    await _ensure_user_row(conn, telegram_id)

                    try:
                        async with conn.cursor() as cur:
                            await cur.execute(
                                """
                                UPDATE users
                                SET premium_source='stripe',
                                    user_premium=TRUE,
                                    stripe_customer_id=%s,
                                    stripe_subscription_id=%s,
                                    stripe_sub_status=%s,
                                    stripe_cancel_at_period_end=%s,
                                    stripe_current_period_end=%s,
                                    premium_until = COALESCE(GREATEST(premium_until, %s), %s)
                                WHERE telegram_id=%s;
                                """,
                                (
                                    customer_id,
                                    subscription_id,
                                    sub_status,
                                    bool(cancel_at_period_end) if cancel_at_period_end is not None else False,
                                    cpe_dt,
                                    cpe_dt,
                                    cpe_dt,
                                    telegram_id,
                                ),
                            )
                    except Exception:
                        async with conn.cursor() as cur:
                            await cur.execute(
                                """
                                UPDATE users
                                SET user_premium=TRUE,
                                    premium_until = COALESCE(GREATEST(premium_until, %s), %s)
                                WHERE telegram_id=%s;
                                """,
                                (cpe_dt, cpe_dt, telegram_id),
                            )

                    try:
                        async with conn.cursor() as cur:
                            await cur.execute(
                                """
                                INSERT INTO payments (telegram_id, provider, status, provider_payment_id, created_at)
                                VALUES (%s, 'stripe', 'checkout.session.completed', %s, NOW())
                                ON CONFLICT (provider_payment_id) DO NOTHING;
                                """,
                                (telegram_id, str(event_id or session_id)),
                            )
                    except Exception:
                        pass
            except Exception:
                logger.exception("Stripe webhook DB transaction failed")

        return web.Response(status=200, text="ok")

    if event_type == "invoice.paid":
        meta = (obj.get("metadata") or {})
        telegram_id = int(meta.get("telegram_id") or 0) or None

        if not telegram_id:
            return web.Response(status=200, text="ok")

        async with _db_lock:
            conn = await _get_db()
            try:
                async with conn.transaction():
                    await _ensure_user_row(conn, telegram_id)
                    now_utc = datetime.now(timezone.utc)
                    try:
                        async with conn.cursor() as cur:
                            await cur.execute(
                                """
                                UPDATE users
                                SET premium_source='stripe',
                                    user_premium=TRUE,
                                    premium_until = GREATEST(COALESCE(premium_until, %s), %s) + INTERVAL '30 days'
                                WHERE telegram_id=%s;
                                """,
                                (now_utc, now_utc, telegram_id),
                            )
                    except Exception:
                        async with conn.cursor() as cur:
                            await cur.execute(
                                """
                                UPDATE users
                                SET user_premium=TRUE,
                                    premium_until = GREATEST(COALESCE(premium_until, %s), %s) + INTERVAL '30 days'
                                WHERE telegram_id=%s;
                                """,
                                (now_utc, now_utc, telegram_id),
                            )

                    try:
                        async with conn.cursor() as cur:
                            await cur.execute(
                                """
                                INSERT INTO payments (telegram_id, provider, status, provider_payment_id, created_at)
                                VALUES (%s, 'stripe', 'invoice.paid', %s, NOW())
                                ON CONFLICT (provider_payment_id) DO NOTHING;
                                """,
                                (telegram_id, str(event_id)),
                            )
                    except Exception:
                        pass
            except Exception:
                logger.exception("invoice.paid DB transaction failed")

        return web.Response(status=200, text="ok")

    return web.Response(status=200, text="ok")
