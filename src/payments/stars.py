# payments/stars.py
# FOCUSLY-PAYMENTS-STARS v2026.01.09-SAFE-TXN-03
#
# Fix: avoid InFailedSqlTransaction by selecting valid SQL based on detected schema
# BEFORE entering transaction. Never run fallback SQL after a failed execute inside
# the same transaction block.

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional, Tuple, Dict

from telegram import LabeledPrice, Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from .core import (
    ADMIN_TELEGRAM_ID,
    STARS_PREMIUM_STARS,
    STARS_PREMIUM_DAYS,
    CB_PREMIUM_STARS,
    SLOGAN_RU,
    SLOGAN_EN,
    _db_lock,
    _get_db,
    _fire_evt,
    _as_utc,
    _compute_premium_after,
    _is_premium_active,
)

logger = logging.getLogger("payments")

VERSION = "FOCUSLY-PAYMENTS-STARS v2026.01.09-SAFE-TXN-03"

# ========= Schema detection (cached) =========
# We detect which columns exist once per process. This prevents
# "try SQL -> error -> fallback SQL in same transaction (aborted)".
_SCHEMA: Dict[str, Optional[bool]] = {
    "payments_has_amount": None,
    "payments_has_currency": None,
    "payments_has_created_at": None,
    "users_has_premium_source": None,
    "users_has_stripe_subscription_id": None,
}


async def _has_column(conn, table: str, column: str) -> bool:
    async with conn.cursor() as cur:
        await cur.execute(
            """
            SELECT 1
            FROM information_schema.columns
            WHERE table_schema='public'
              AND table_name=%s
              AND column_name=%s
            LIMIT 1;
            """,
            (table, column),
        )
        return bool(await cur.fetchone())


async def _detect_schema(conn) -> None:
    if all(v is not None for v in _SCHEMA.values()):
        return

    try:
        _SCHEMA["payments_has_amount"] = await _has_column(conn, "payments", "amount")
        _SCHEMA["payments_has_currency"] = await _has_column(conn, "payments", "currency")
        _SCHEMA["payments_has_created_at"] = await _has_column(conn, "payments", "created_at")

        _SCHEMA["users_has_premium_source"] = await _has_column(conn, "users", "premium_source")
        _SCHEMA["users_has_stripe_subscription_id"] = await _has_column(conn, "users", "stripe_subscription_id")
    except Exception:
        # If detection fails, be conservative: assume old schema
        _SCHEMA["payments_has_amount"] = False
        _SCHEMA["payments_has_currency"] = False
        _SCHEMA["payments_has_created_at"] = False
        _SCHEMA["users_has_premium_source"] = False
        _SCHEMA["users_has_stripe_subscription_id"] = False


# ========= Helpers =========

async def _read_user_state(conn, telegram_id: int) -> Tuple[str, Optional[datetime], str, Optional[str]]:
    """
    Returns: (lang, premium_until, premium_source, stripe_subscription_id)
    Best-effort across schema versions.
    """
    # Ensure row exists
    try:
        async with conn.cursor() as cur:
            await cur.execute(
                "INSERT INTO users (telegram_id) VALUES (%s) ON CONFLICT (telegram_id) DO NOTHING;",
                (telegram_id,),
            )
    except Exception:
        pass

    # New schema
    try:
        async with conn.cursor() as cur:
            await cur.execute(
                """
                SELECT
                    COALESCE(language,'ru') AS language,
                    premium_until,
                    COALESCE(premium_source,'none') AS premium_source,
                    stripe_subscription_id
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
                        row.get("stripe_subscription_id"),
                    )
                return (row[0] or "ru", row[1], row[2] or "none", row[3])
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
                    return (row.get("language") or "ru", row.get("premium_until"), "none", None)
                return (row[0] or "ru", row[1], "none", None)
    except Exception:
        pass

    return ("ru", None, "none", None)


def _msg_blocked(lang: str) -> str:
    if lang == "en":
        return (
            f"{SLOGAN_EN}\n\n"
            "✅ Subscription is already active.\n"
            "Stars purchase is disabled while Stripe subscription is active."
        )
    return (
        f"{SLOGAN_RU}\n\n"
        "✅ Подписка уже активна.\n"
        "Оплата Stars отключена, пока активна Stripe-подписка."
    )


def _msg_stars_activated(lang: str, premium_until: datetime) -> str:
    until_dt = _as_utc(premium_until) or premium_until
    until_str = until_dt.strftime("%Y-%m-%d") if lang == "en" else until_dt.strftime("%d.%m.%Y")
    if lang == "en":
        return f"✅ Premium Focusly activated for {STARS_PREMIUM_DAYS} days.\nPremium until: {until_str}"
    return f"✅ Premium Focusly активирован на {STARS_PREMIUM_DAYS} дней.\nPremium до: {until_str}"


def _msg_support_activation_failed(lang: str) -> str:
    if lang == "en":
        return "⚠️ Payment received, but activation failed. Please contact support."
    return "⚠️ Платёж получен, но активация не удалась. Напиши в поддержку."


# ========= Public API =========

async def send_stars_invoice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Called from payments.ui premium_cb when user taps "⭐ Stars".
    Also safe to call directly from legacy callers.
    """
    telegram_id = update.effective_user.id if update.effective_user else 0
    if telegram_id == 0:
        return

    async with _db_lock:
        conn = await _get_db()
        await _detect_schema(conn)
        lang, premium_until, premium_source, stripe_subscription_id = await _read_user_state(conn, telegram_id)

    now_utc = datetime.now(timezone.utc)
    stripe_active = (
        _is_premium_active(now_utc, premium_until)
        and premium_source == "stripe"
        and bool(stripe_subscription_id)
    )
    if stripe_active:
        await update.effective_message.reply_text(_msg_blocked(lang))
        _fire_evt(
            context,
            telegram_id=telegram_id,
            event_type="premium.guard.stars_blocked",
            source="payments.stars",
            meta={"reason": "stripe_active", "at": "invoice"},
        )
        return

    title = "Premium Focusly"
    description = "Premium 30 days" if lang == "en" else "Premium 30 дней"
    prices = [LabeledPrice(label=title, amount=STARS_PREMIUM_STARS)]

    _fire_evt(
        context,
        telegram_id=telegram_id,
        event_type="premium.pay.stars.invoice",
        source="payments.stars",
        meta={"amount_stars": STARS_PREMIUM_STARS},
    )

    await context.bot.send_invoice(
        chat_id=telegram_id,
        title=title,
        description=description,
        payload="focusly_premium_stars",
        provider_token="",  # Stars invoices do not use provider_token
        currency="XTR",
        prices=prices,
    )


async def precheckout_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Telegram requires answering pre-checkout."""
    q = update.pre_checkout_query
    if not q:
        return
    await q.answer(ok=True)


async def successful_payment_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Idempotent grant for Stars.
    - Insert into payments(provider='stars', provider_payment_id=telegram_payment_charge_id)
    - Update users premium_until, user_premium, premium_source='stars' (if column exists)
    """
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user or not getattr(msg, "successful_payment", None):
        return

    telegram_id = user.id
    sp = msg.successful_payment

    provider_payment_id = getattr(sp, "telegram_payment_charge_id", "") or ""
    total_amount = getattr(sp, "total_amount", None)
    currency = getattr(sp, "currency", None)

    now_utc = datetime.now(timezone.utc)

    async with _db_lock:
        conn = await _get_db()
        await _detect_schema(conn)

        # Read state for guard and language
        lang, premium_until, premium_source, stripe_subscription_id = await _read_user_state(conn, telegram_id)

        # Guard: block if Stripe subscription active (even if someone taps old invoice message)
        stripe_active = (
            _is_premium_active(now_utc, premium_until)
            and premium_source == "stripe"
            and bool(stripe_subscription_id)
        )
        if stripe_active:
            await msg.reply_text(_msg_blocked(lang))
            _fire_evt(
                context,
                telegram_id=telegram_id,
                event_type="premium.guard.stars_blocked",
                source="payments.stars",
                meta={"reason": "stripe_active", "at": "successful_payment"},
            )
            return

        # Compute new premium_until (extend from existing if still active)
        new_premium_until = _compute_premium_after(now_utc, premium_until, STARS_PREMIUM_DAYS)

        inserted: Optional[bool] = None

        # Choose SQL variants BEFORE starting transaction
        payments_full = bool(_SCHEMA["payments_has_amount"] and _SCHEMA["payments_has_currency"] and _SCHEMA["payments_has_created_at"])
        users_has_premium_source = bool(_SCHEMA["users_has_premium_source"])

        try:
            async with conn.transaction():
                # 1) payments row (idempotent)
                async with conn.cursor() as cur:
                    if payments_full:
                        await cur.execute(
                            """
                            INSERT INTO payments (telegram_id, provider, status, provider_payment_id, amount, currency, created_at)
                            VALUES (%s, 'stars', 'paid', %s, %s, %s, NOW())
                            ON CONFLICT (provider_payment_id)
                            DO UPDATE SET status=EXCLUDED.status
                            RETURNING (xmax = 0) AS inserted;
                            """,
                            (telegram_id, provider_payment_id, total_amount, currency),
                        )
                        row = await cur.fetchone()
                        if row:
                            if isinstance(row, dict):
                                inserted = bool(row.get("inserted"))
                            else:
                                inserted = bool(row[0])
                    else:
                        await cur.execute(
                            """
                            INSERT INTO payments (telegram_id, provider, status, provider_payment_id)
                            VALUES (%s, 'stars', 'paid', %s)
                            ON CONFLICT (provider_payment_id)
                            DO UPDATE SET status=EXCLUDED.status;
                            """,
                            (telegram_id, provider_payment_id),
                        )
                        inserted = None

                # 2) users update
                async with conn.cursor() as cur:
                    if users_has_premium_source:
                        await cur.execute(
                            """
                            UPDATE users
                            SET user_premium = TRUE,
                                premium_until = %s,
                                premium_source = 'stars'
                            WHERE telegram_id = %s;
                            """,
                            (new_premium_until, telegram_id),
                        )
                    else:
                        await cur.execute(
                            """
                            UPDATE users
                            SET user_premium = TRUE,
                                premium_until = %s
                            WHERE telegram_id = %s;
                            """,
                            (new_premium_until, telegram_id),
                        )

        except Exception:
            logger.exception("Stars successful_payment transaction failed")
            await msg.reply_text(_msg_support_activation_failed(lang))
            _fire_evt(
                context,
                telegram_id=telegram_id,
                event_type="premium.pay.stars.error",
                source="payments.stars",
                meta={"provider_payment_id": provider_payment_id},
            )
            return

    # Outside lock: user message
    await msg.reply_text(
        _msg_stars_activated(lang, new_premium_until),
        parse_mode=ParseMode.HTML,
    )

    _fire_evt(
        context,
        telegram_id=telegram_id,
        event_type="premium.pay.stars.ok",
        source="payments.stars",
        meta={
            "provider_payment_id": provider_payment_id,
            "inserted": inserted,
            "days": STARS_PREMIUM_DAYS,
        },
    )

    # Optional notify admin
    if ADMIN_TELEGRAM_ID:
        try:
            await context.bot.send_message(
                chat_id=ADMIN_TELEGRAM_ID,
                text=f"[Stars] ok telegram_id={telegram_id} inserted={inserted} until={new_premium_until.isoformat()}",
            )
        except Exception:
            pass
