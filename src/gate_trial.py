#!/usr/bin/env python3
# FOCUSLY-GATE-TRIAL v2026.01.13-QANSWER-EARLY-04
#
# FIX v2026.01.13-QANSWER-EARLY-04:
# - Restore public export write_allowed (tasks_flow import contract)
# - Restore public export show_trial_softblock_and_open_premium (tasks_flow import contract)
# - Restore public export gate_purchases_text (app_bootstrap import contract)
# - (Compatibility) export gate_tasks_text as alias
# - Always answer CallbackQuery for Premium triggers ASAP to remove Telegram "spinner"

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional, Tuple

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ApplicationHandlerStop, ContextTypes

import i18n
import payments
from db_async import get_db
from evt import evt as _evt
from evt import sanitize_callback_data as _sanitize_callback_data
from evt import sanitize_user_text as _sanitize_user_text

logger = logging.getLogger("gate_trial")

VERSION = "FOCUSLY-GATE-TRIAL v2026.01.13-QANSWER-EARLY-04"


def _dt_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if not dt:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _days_left(now_utc: datetime, until_utc: Optional[datetime]) -> int:
    if not until_utc:
        return 0
    diff = until_utc - now_utc
    seconds = int(diff.total_seconds())
    if seconds <= 0:
        return 0
    days = seconds // 86400
    if seconds % 86400:
        days += 1
    return int(max(0, days))


def _is_premium_active(now_utc: datetime, premium_until: Optional[datetime]) -> bool:
    p = _dt_utc(premium_until)
    return bool(p) and bool(p and p > now_utc)


async def _get_gate_state(context: ContextTypes.DEFAULT_TYPE, telegram_id: int) -> Tuple[str, bool, bool, int]:
    """
    Returns (lang, premium_active, trial_active, trial_days_left).
    """
    db = await get_db(context)
    await db.ensure_user(telegram_id)
    lang, premium_until, trial_expires_at = await db.get_access_state(telegram_id)

    now = _now_utc()
    premium_active = _is_premium_active(now, premium_until)

    t = _dt_utc(trial_expires_at)
    trial_active = bool(t) and bool(t and now < t) and (not premium_active)
    trial_days_left = _days_left(now, t)

    return lang, premium_active, trial_active, trial_days_left


async def _write_allowed(context: ContextTypes.DEFAULT_TYPE, telegram_id: int) -> Tuple[bool, str, bool, int]:
    """
    Returns (allowed, lang, trial_active, trial_days_left).
    Allowed if premium active OR trial active.
    """
    lang, premium_active, trial_active, trial_days_left = await _get_gate_state(context, telegram_id)
    allowed = premium_active or trial_active
    return allowed, lang, trial_active, trial_days_left


async def _show_trial_softblock_and_open_premium(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    lang: str,
    *,
    gate_source: str,
) -> None:
    """
    Soft-block message + Premium screen (must remain accessible).
    """
    telegram_id = update.effective_user.id if update.effective_user else 0

    title = i18n.t(lang, "gate.trial.expired.title")
    text = i18n.t(lang, "gate.trial.expired.text")
    readonly = i18n.t(lang, "gate.trial.expired.allowed_readonly")
    msg = f"{title}\n\n{text}\n\n{readonly}"

    if update.callback_query:
        q = update.callback_query
        try:
            await q.answer()
        except Exception:
            pass
        await q.message.reply_text(msg)
    else:
        await update.effective_message.reply_text(msg)

    await _evt(
        context,
        telegram_id=telegram_id,
        event_type="gate.block",
        source=gate_source,
        meta={"lang": lang},
    )

    await payments.open_premium_menu(update, context)


# --- PUBLIC CONTRACT (used by tasks_flow.py / app_bootstrap.py) ---
async def show_trial_softblock_and_open_premium(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    lang: str,
    *,
    gate_source: str,
) -> None:
    """
    Public alias for historical import contract.
    """
    await _show_trial_softblock_and_open_premium(update, context, lang, gate_source=gate_source)


async def write_allowed(context: ContextTypes.DEFAULT_TYPE, telegram_id: int) -> Tuple[bool, str, bool, int]:
    """
    Public alias for historical import contract.
    Returns (allowed, lang, trial_active, trial_days_left).
    """
    return await _write_allowed(context, telegram_id)


def _premium_trigger_reason(update: Update) -> Tuple[bool, str, str]:
    """
    Returns (is_premium_trigger, reason, value).
    """
    if update.callback_query:
        data = ((update.callback_query.data or "").strip())
        dl = data.lower()
        if not dl:
            return False, "cb.empty", ""
        if dl == "premium":
            return True, "cb.eq", data
        if dl.startswith("premium_"):
            return True, "cb.prefix_premium_", data
        if dl.startswith("premium:"):
            return True, "cb.prefix_premium:", data
        if dl == "premium_cancel":
            return True, "cb.eq", data
        return False, "cb.other", data

    if update.message and update.message.text:
        t = (update.message.text or "").strip()
        tl = t.lower()

        if tl in ("/premium", "/cancel", "/cancel_subscription"):
            return True, "msg.cmd", t

        premium_texts = {
            "premium",
            "💎 premium",
            "премиум",
            "💎 премиум",
        }
        cancel_texts = {
            "отменить подписку",
            "cancel subscription",
        }

        if tl in premium_texts:
            return True, "msg.eq_premium", t
        if tl in cancel_texts:
            return True, "msg.eq_cancel", t

        return False, "msg.other", t

    return False, "no_text_no_cb", ""


async def premium_with_trial_banner(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Premium screen + trial lines (while active).
    MUST stop handler propagation ONLY when it actually handled Premium.
    """
    is_trig, reason, value = _premium_trigger_reason(update)
    if not is_trig:
        return

    # P0 UX fix: answer callback ASAP (prevents long "spinner")
    if update.callback_query:
        q = update.callback_query
        try:
            await q.answer()
        except Exception:
            pass

    telegram_id = update.effective_user.id if update.effective_user else 0
    logger.info("premium_wrapper TRIGGER tid=%s reason=%s value=%r", telegram_id, reason, value)

    allowed, lang, trial_active, trial_days_left = await _write_allowed(context, telegram_id)

    await _evt(
        context,
        telegram_id=telegram_id,
        event_type="premium.open",
        source="premium_wrapper",
        meta={
            "reason": reason,
            "value": _sanitize_callback_data(value) if update.callback_query else _sanitize_user_text(value),
            "write_allowed": bool(allowed),
            "trial_active": bool(trial_active),
            "trial_days_left": int(trial_days_left),
            "lang": lang,
        },
    )

    # Open premium menu (always accessible)
    await payments.open_premium_menu(update, context)

    # Optional trial banner
    if trial_active and trial_days_left > 0:
        try:
            if lang == "en":
                banner = f"Trial: *{trial_days_left}* day(s) left.\nAfter the trial ends, the bot stays available for viewing."
            else:
                banner = f"Осталось *{trial_days_left}* дней trial.\nПосле окончания триала бот остаётся доступен для просмотра."
            if update.callback_query and update.callback_query.message:
                await update.callback_query.message.reply_text(banner, parse_mode=ParseMode.MARKDOWN)
            else:
                await update.effective_message.reply_text(banner, parse_mode=ParseMode.MARKDOWN)
        except Exception:
            pass

    raise ApplicationHandlerStop


async def premium_cmd_wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await premium_with_trial_banner(update, context)


async def premium_cb_wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await premium_with_trial_banner(update, context)


async def gate_tasks_callbacks(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    if not q:
        return
    data = (q.data or "").strip()

    write_intents = {"t:add", "t:done", "t:delete", "t:clear", "t:clear_yes"}
    if data not in write_intents:
        return

    telegram_id = q.from_user.id if q.from_user else 0
    allowed, lang, trial_active, trial_days_left = await _write_allowed(context, telegram_id)
    if allowed:
        return

    try:
        await q.answer()
    except Exception:
        pass

    await _show_trial_softblock_and_open_premium(update, context, lang, gate_source="gate_tasks_callbacks")
    raise ApplicationHandlerStop


async def gate_purchases_callbacks(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    if not q:
        return
    data = (q.data or "").strip()

    write_intents = {"p:add", "p:buy", "p:delete", "p:clear", "p:clear_yes", "p:checkout"}
    if data not in write_intents:
        return

    telegram_id = q.from_user.id if q.from_user else 0
    allowed, lang, trial_active, trial_days_left = await _write_allowed(context, telegram_id)
    if allowed:
        return

    try:
        await q.answer()
    except Exception:
        pass

    await _show_trial_softblock_and_open_premium(update, context, lang, gate_source="gate_purchases_callbacks")
    raise ApplicationHandlerStop


async def gate_text_messages(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Minimal text gate: block only obvious write-intents after trial.
    """
    if not update.message or not update.effective_user:
        return

    telegram_id = update.effective_user.id
    raw = update.message.text or ""
    text = raw.strip()
    if not text:
        return

    # Conservative heuristic: do not block generic text
    tl = text.lower()
    is_write_intent = False
    if tl.startswith("куп") or tl.startswith("buy "):
        is_write_intent = True

    if not is_write_intent:
        return

    allowed, lang, trial_active, trial_days_left = await _write_allowed(context, telegram_id)
    if allowed:
        return

    await _show_trial_softblock_and_open_premium(update, context, lang, gate_source="gate_text_messages")
    raise ApplicationHandlerStop


# --- PUBLIC ALIASES (app_bootstrap import contract) ---
async def gate_purchases_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await gate_text_messages(update, context)


async def gate_tasks_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await gate_text_messages(update, context)


def sanitize_callback_data(s: str) -> str:
    return _sanitize_callback_data(s)


def sanitize_user_text(s: str) -> str:
    return _sanitize_user_text(s)
