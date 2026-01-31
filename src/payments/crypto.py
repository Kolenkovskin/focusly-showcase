# payments/crypto.py
# FOCUSLY-PAYMENTS-CRYPTO v2026.01.09-SPLIT-02
#
# NOWPayments invoice creation (user-facing entrypoint).
#
# This module:
# - Creates NOWPayments invoice and returns invoice_url to the user
# - Enforces server-side guards:
#     - If Stripe subscription is active -> block crypto purchase
#     - If Stars premium is active -> block crypto (Stars-active state must migrate only to Stripe)
#
# Receiving / granting Premium on IPN is handled by webhooks_service.py
# (CRYPTO_WEBHOOK_PATH endpoint) — this module doesn't process IPNs.
#
# FIX (SPLIT-02):
# - Prevent duplicate messages on button press (anti-double-fire guard in context.user_data)
# - Send ONLY one user-facing message (card + URL button). No extra "opening invoice" message.

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import httpx
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from .core import (
    SLOGAN_RU,
    SLOGAN_EN,
    _fire_evt,
    _is_premium_active,
    get_user_premium_state,
)

logger = logging.getLogger("payments")

VERSION = "FOCUSLY-PAYMENTS-CRYPTO v2026.01.09-SPLIT-02"

# callback_data for UI/handlers (we will wire it in payments/ui.py + payments/handlers.py)
CB_PREMIUM_CRYPTO = "premium_crypto"

NOWPAYMENTS_API_BASE = "https://api.nowpayments.io"

# ENV (keep same names as legacy crypto_payments.py)
import os

NOWPAYMENTS_API_KEY = (os.getenv("NOWPAYMENTS_API_KEY") or "").strip()

CRYPTO_FIAT = (os.getenv("CRYPTO_FIAT") or "EUR").upper()
CRYPTO_PRICE_EUR = float(os.getenv("CRYPTO_PRICE_EUR", "10.0"))
CRYPTO_PREMIUM_DAYS = int(os.getenv("CRYPTO_PREMIUM_DAYS", "60"))

CRYPTO_WEBHOOK_PUBLIC_URL = (os.getenv("CRYPTO_WEBHOOK_PUBLIC_URL") or "").strip()
CRYPTO_WEBHOOK_PATH = (os.getenv("CRYPTO_WEBHOOK_PATH") or "/crypto/nowpayments/webhook").strip()

# Anti-double-fire window (seconds)
_CRYPTO_GUARD_WINDOW_SEC = 3.0


def _msg_crypto_unavailable(lang: str, reason: str) -> str:
    if lang == "en":
        return (
            f"{SLOGAN_EN}\n\n"
            "⚠️ Crypto payment is unavailable.\n"
            f"Reason: {reason}"
        )
    return (
        f"{SLOGAN_RU}\n\n"
        "⚠️ Оплата криптой недоступна.\n"
        f"Причина: {reason}"
    )


def _msg_blocked_stripe_active(lang: str) -> str:
    if lang == "en":
        return (
            f"{SLOGAN_EN}\n\n"
            "✅ Subscription is already active.\n"
            "Crypto purchase is disabled while Stripe subscription is active."
        )
    return (
        f"{SLOGAN_RU}\n\n"
        "✅ Подписка уже активна.\n"
        "Оплата криптой отключена, пока активна Stripe-подписка."
    )


def _msg_blocked_stars_active(lang: str) -> str:
    if lang == "en":
        return (
            f"{SLOGAN_EN}\n\n"
            "✅ Premium is active via Stars.\n"
            "Migration state: only Stripe is available."
        )
    return (
        f"{SLOGAN_RU}\n\n"
        "✅ Premium активен через Stars.\n"
        "Сейчас режим миграции: доступен только Stripe."
    )


def _msg_invoice_text(lang: str) -> str:
    if lang == "en":
        return (
            "🌍 *Crypto payment (NOWPayments)*\n\n"
            f"Price: *{CRYPTO_PRICE_EUR:.2f} {CRYPTO_FIAT}*\n"
            f"Premium: *{CRYPTO_PREMIUM_DAYS} days*\n\n"
            "Open the payment page:"
        )
    return (
        "🌍 *Оплата криптой (NOWPayments)*\n\n"
        f"Цена: *{CRYPTO_PRICE_EUR:.2f} {CRYPTO_FIAT}*\n"
        f"Premium: *{CRYPTO_PREMIUM_DAYS} дней*\n\n"
        "Открой страницу оплаты:"
    )


def _btn_pay_caption(lang: str) -> str:
    return "🌐 Перейти к оплате" if lang != "en" else "🌐 Go to payment"


async def _create_nowpayments_invoice(*, telegram_id: int) -> str:
    if not NOWPAYMENTS_API_KEY:
        raise RuntimeError("NOWPAYMENTS_API_KEY missing")
    if not CRYPTO_WEBHOOK_PUBLIC_URL:
        raise RuntimeError("CRYPTO_WEBHOOK_PUBLIC_URL missing")
    if CRYPTO_FIAT != "EUR":
        raise RuntimeError("CRYPTO_FIAT must be EUR")
    if CRYPTO_PRICE_EUR <= 0:
        raise RuntimeError("CRYPTO_PRICE_EUR invalid")

    order_id = f"premium_crypto_{telegram_id}_{int(datetime.now(timezone.utc).timestamp())}"
    ipn_url = f"{CRYPTO_WEBHOOK_PUBLIC_URL.rstrip('/')}{CRYPTO_WEBHOOK_PATH}"

    payload: Dict[str, Any] = {
        "price_amount": float(CRYPTO_PRICE_EUR),
        "price_currency": "eur",
        "order_id": order_id,
        "order_description": f"Focusly Premium — {CRYPTO_PREMIUM_DAYS} days",
        "ipn_callback_url": ipn_url,
        # These URLs are informational; IPN is the source of truth.
        "success_url": "https://t.me/focuslyapp_bot?start=crypto_success",
        "cancel_url": "https://t.me/focuslyapp_bot?start=crypto_cancel",
    }

    headers = {"x-api-key": NOWPAYMENTS_API_KEY, "Content-Type": "application/json"}

    async with httpx.AsyncClient(timeout=25.0) as c:
        r = await c.post(f"{NOWPAYMENTS_API_BASE}/v1/invoice", headers=headers, json=payload)
        if r.status_code >= 400:
            raise RuntimeError(f"NOWPayments {r.status_code}: {r.text}")
        data = r.json()
        url = data.get("invoice_url")
        if not url:
            raise RuntimeError(f"Missing invoice_url: {data}")
        return url


async def _guards_and_lang(telegram_id: int) -> tuple[str, bool, bool]:
    """
    Returns: (lang, stripe_active, stars_active)
    """
    now_utc = datetime.now(timezone.utc)

    # Use shared state helper (does DB connection inside)
    lang, premium_until, premium_source, stripe_subscription_id, stripe_cancel_at_period_end, stripe_current_period_end = (
        await get_user_premium_state(telegram_id=telegram_id)
    )

    stripe_active = (
        _is_premium_active(now_utc, premium_until)
        and premium_source == "stripe"
        and bool(stripe_subscription_id)
    )
    stars_active = (
        _is_premium_active(now_utc, premium_until)
        and premium_source == "stars"
    )
    return (lang, stripe_active, stars_active)


def _crypto_guard_key(telegram_id: int) -> str:
    return f"payments.crypto.inflight.ts:{telegram_id}"


async def crypto_cb(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Callback entrypoint for premium_crypto button.
    """
    q = update.callback_query
    if not q or not q.from_user:
        return
    await q.answer()

    telegram_id = q.from_user.id

    # Anti-double-fire (protect against duplicated handler registrations)
    now_ts = datetime.now(timezone.utc).timestamp()
    key = _crypto_guard_key(telegram_id)
    last_ts = float(context.user_data.get(key, 0.0) or 0.0)
    if last_ts and (now_ts - last_ts) < _CRYPTO_GUARD_WINDOW_SEC:
        _fire_evt(
            context,
            telegram_id=telegram_id,
            event_type="premium.pay.crypto.dup_suppressed",
            source="payments.crypto",
            meta={"window_sec": _CRYPTO_GUARD_WINDOW_SEC},
        )
        return
    context.user_data[key] = now_ts

    try:
        lang, stripe_active, stars_active = await _guards_and_lang(telegram_id)
    except Exception as e:
        await q.message.reply_text(_msg_crypto_unavailable("ru", f"db_error: {e}"))
        return

    if stripe_active:
        await q.message.reply_text(_msg_blocked_stripe_active(lang))
        _fire_evt(
            context,
            telegram_id=telegram_id,
            event_type="premium.guard.crypto_blocked",
            source="payments.crypto",
            meta={"reason": "stripe_active"},
        )
        return

    if stars_active:
        await q.message.reply_text(_msg_blocked_stars_active(lang))
        _fire_evt(
            context,
            telegram_id=telegram_id,
            event_type="premium.guard.crypto_blocked",
            source="payments.crypto",
            meta={"reason": "stars_active_migration"},
        )
        return

    _fire_evt(
        context,
        telegram_id=telegram_id,
        event_type="premium.pay.crypto.invoice_create",
        source="payments.crypto",
        meta={"price_eur": CRYPTO_PRICE_EUR, "premium_days": CRYPTO_PREMIUM_DAYS},
    )

    try:
        url = await _create_nowpayments_invoice(telegram_id=telegram_id)
    except Exception as e:
        logger.exception("create nowpayments invoice failed")
        await q.message.reply_text(_msg_crypto_unavailable(lang, str(e)))
        _fire_evt(
            context,
            telegram_id=telegram_id,
            event_type="premium.pay.crypto.invoice_error",
            source="payments.crypto",
            meta={"error": str(e)},
        )
        return

    # SINGLE message: card + URL button
    kb = InlineKeyboardMarkup([[InlineKeyboardButton(_btn_pay_caption(lang), url=url)]])
    await q.message.reply_text(_msg_invoice_text(lang), parse_mode=ParseMode.MARKDOWN, reply_markup=kb)

    _fire_evt(
        context,
        telegram_id=telegram_id,
        event_type="premium.pay.crypto.invoice_created",
        source="payments.crypto",
        meta={"has_url": True},
    )


async def crypto_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Optional command /crypto (useful for admin testing).
    """
    if not update.effective_user or not update.effective_message:
        return
    telegram_id = update.effective_user.id

    # Reuse callback logic (simulate)
    class _FakeQ:
        def __init__(self):
            self.from_user = update.effective_user
            self.message = update.effective_message

        async def answer(self):  # noqa
            return

    update.callback_query = _FakeQ()  # type: ignore
    await crypto_cb(update, context)
