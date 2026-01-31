#!/usr/bin/env python3
# FOCUSLY-TEXT-ROUTER v2026.01.10-LANG-REPLY-APPLY-NONEMPTY-01
#
# Назначение:
# - /start: только welcome-текст + ReplyKeyboard (без автоперехода в Tasks)
# - lang_cb: обновляет inline меню + гарантированно обновляет ReplyKeyboard
#   (нельзя слать " " — Telegram считает пустым; шлём короткий непустой текст)

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from telegram import Update
from telegram.ext import ContextTypes

import i18n
import purchases
import payments

from db_async import get_db
from evt import _evt, _sanitize_exception, _sanitize_user_text
from gate_trial import _write_allowed, _show_trial_softblock_and_open_premium

from ui_menus import language_inline_menu, reply_main_menu
from tasks_flow import open_tasks_menu, tasks_text_router


VERSION = "FOCUSLY-TEXT-ROUTER v2026.01.10-LANG-REPLY-APPLY-NONEMPTY-01"

APP_TZ = ZoneInfo(os.getenv("APP_TZ", os.getenv("TIMEZONE", "Europe/Tallinn")))


def _start_welcome_text(lang: str) -> str:
    is_ru = (lang or "en").lower().startswith("ru")
    if is_ru:
        return (
            "Привет! Я Focusly — чтобы день не разваливался.\n\n"
            "✅ *Задачи* — добавляй дела обычным сообщением.\n"
            "🛒 *Покупки* — быстро веди список и отмечай купленное.\n\n"
            "Нажми кнопку ниже и попробуй 🙂"
        )
    return (
        "Hi! I’m Focusly — to keep your day together.\n\n"
        "✅ *Tasks* — add things as a normal message.\n"
        "🛒 *Purchases* — keep a quick shopping list.\n\n"
        "Tap a button below and try it 🙂"
    )


def _lang_changed_text(lang: str) -> str:
    is_ru = (lang or "en").lower().startswith("ru")
    return "✅ Язык: Русский" if is_ru else "✅ Language: English"


def _reply_menu_applied_text(lang: str) -> str:
    # ВАЖНО: текст должен быть непустым, иначе ReplyKeyboard может не обновиться.
    is_ru = (lang or "en").lower().startswith("ru")
    return "✅ Меню обновлено" if is_ru else "✅ Menu updated"


async def _send_start_welcome_with_reply_kb(
    *,
    update: Update,
    lang: str,
    context: ContextTypes.DEFAULT_TYPE,
    telegram_id: int,
    source: str,
) -> bool:
    """
    Отправляет welcome-текст + ReplyKeyboard.
    Важно: НЕ удаляем сообщение, иначе в некоторых клиентах Telegram клавиатура пропадает.
    """
    if not update.message:
        return False
    try:
        await update.message.reply_text(
            _start_welcome_text(lang),
            reply_markup=reply_main_menu(lang),
            disable_notification=True,
            parse_mode="Markdown",
        )
        return True
    except Exception as e:
        await _evt(
            context,
            telegram_id=telegram_id,
            event_type="start.welcome.error",
            source=source,
            meta={"lang": lang, **_sanitize_exception(e)},
        )
        return False


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    /start: только приветствие + ReplyKeyboard.
    НЕ открываем Tasks автоматически.
    """
    telegram_id = update.effective_user.id if update.effective_user else 0
    db = await get_db(context)
    await db.ensure_user(telegram_id)
    lang = await db.get_lang(telegram_id)

    await _evt(context, telegram_id=telegram_id, event_type="cmd.start", source="start", meta={"lang": lang})

    ok = await _send_start_welcome_with_reply_kb(
        update=update,
        lang=lang,
        context=context,
        telegram_id=telegram_id,
        source="start",
    )
    await _evt(
        context,
        telegram_id=telegram_id,
        event_type="start.reply_kb",
        source="start",
        meta={"lang": lang, "ok": bool(ok)},
    )


async def lang_cb(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Inline language switcher: lang:ru / lang:en
    Также обновляет ReplyKeyboard на новом языке.
    """
    q = update.callback_query
    if not q:
        return
    try:
        await q.answer()
    except Exception:
        pass

    telegram_id = q.from_user.id
    data = (q.data or "").strip()
    lang = "ru" if data == "lang:ru" else "en"

    db = await get_db(context)
    await db.ensure_user(telegram_id)
    await db.set_lang(telegram_id, lang)

    await _evt(context, telegram_id=telegram_id, event_type="lang.set", source="callback", meta={"lang": lang})

    # 1) Inline подтверждение + inline меню выбора языка (галочки)
    try:
        await q.message.reply_text(_lang_changed_text(lang), reply_markup=language_inline_menu(lang))
    except Exception as e:
        await _evt(
            context,
            telegram_id=telegram_id,
            event_type="lang.inline_reply.error",
            source="callback",
            meta={"lang": lang, **_sanitize_exception(e)},
        )

    # 2) Гарантированно обновляем ReplyKeyboard непустым сообщением
    try:
        await q.message.reply_text(
            _reply_menu_applied_text(lang),
            reply_markup=reply_main_menu(lang),
            disable_notification=True,
        )
    except Exception as e:
        await _evt(
            context,
            telegram_id=telegram_id,
            event_type="lang.reply_kb.error",
            source="callback",
            meta={"lang": lang, **_sanitize_exception(e)},
        )


async def text_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_user:
        return

    telegram_id = update.effective_user.id
    raw = update.message.text or ""
    text = raw.strip()

    db = await get_db(context)
    await db.ensure_user(telegram_id)
    lang = await db.get_lang(telegram_id)

    # 1) First, let tasks modes consume the message if user is in await_task_* mode
    handled = await tasks_text_router(update, context)
    if handled:
        return

    # 2) ReplyKeyboard taps routing (распознаём и RU и EN независимо от текущего lang)
    tasks_label_ru = i18n.t("ru", "menu.tasks")
    tasks_label_en = i18n.t("en", "menu.tasks")
    purchases_label_ru = i18n.t("ru", "menu.purchases")
    purchases_label_en = i18n.t("en", "menu.purchases")
    language_label_ru = i18n.t("ru", "menu.language")
    language_label_en = i18n.t("en", "menu.language")

    tasks_labels = {tasks_label_ru, tasks_label_en, "Задачи", "Tasks", "✅ Задачи", "✅ Tasks"}
    purchases_labels = {purchases_label_ru, purchases_label_en, "Покупки", "Purchases", "🛒 Покупки", "🛒 Purchases"}
    language_labels = {language_label_ru, language_label_en, "Язык", "Language", "🌐 Язык", "🌐 Language"}

    if text in tasks_labels:
        await _evt(context, telegram_id=telegram_id, event_type="reply.tap", source="menu.tasks", meta={"lang": lang})
        await open_tasks_menu(update, context)
        return

    if text in purchases_labels:
        await _evt(context, telegram_id=telegram_id, event_type="reply.tap", source="menu.purchases", meta={"lang": lang})
        await purchases.show_intro(update, context)
        return

    if text in language_labels:
        await _evt(context, telegram_id=telegram_id, event_type="reply.tap", source="menu.language", meta={"lang": lang})
        await update.message.reply_text(i18n.t(lang, "menu.language"), reply_markup=language_inline_menu(lang))
        return

    # Premium НЕ в ReplyKeyboard по канону. Но если пользователь ввёл текстом — открываем Premium.
    if text.lower() in {"premium", "премиум"}:
        await _evt(context, telegram_id=telegram_id, event_type="text.premium", source="text_router", meta={"lang": lang})
        await payments.open_premium_menu(update, context)
        return

    # 3) Purchases text input (modes)
    try:
        handled_p = await purchases.handle_text(update, context)
        if handled_p:
            return
    except Exception as e:
        await _evt(
            context,
            telegram_id=telegram_id,
            event_type="purchases.text.error",
            source="text_router",
            meta={"lang": lang, **_sanitize_exception(e)},
        )

    # 4) Default: free-text task add (guarded by trial)
    allowed, lang2, _, _ = await _write_allowed(context, telegram_id)
    if not allowed:
        await _evt(
            context,
            telegram_id=telegram_id,
            event_type="gate.block.intent",
            source="tasks_text.free_add",
            meta={"lang": lang2},
        )
        await _show_trial_softblock_and_open_premium(update, context, lang2, gate_source="tasks_text.free_add")
        return

    await _evt(
        context,
        telegram_id=telegram_id,
        event_type="text.free",
        source="text_router",
        meta={"lang": lang, **_sanitize_user_text(raw)},
    )

    try:
        parsed_text, due_local = _safe_parse_task(text, lang)
    except Exception as e:
        await _evt(
            context,
            telegram_id=telegram_id,
            event_type="tasks.parse.error",
            source="free_text",
            meta={"lang": lang, **_sanitize_exception(e)},
        )
        await update.message.reply_text(i18n.t(lang, "app.error.try_again"))
        return

    parsed_text = (parsed_text or "").strip()
    if not parsed_text:
        await update.message.reply_text(i18n.t(lang, "tasks.add.empty"))
        return

    due_utc: Optional[datetime] = None
    remind_utc: Optional[datetime] = None
    if isinstance(due_local, datetime):
        dl = due_local if due_local.tzinfo else due_local.replace(tzinfo=APP_TZ)
        due_utc = dl.astimezone(timezone.utc)
        if not (dl.hour == 0 and dl.minute == 0 and dl.second == 0):
            remind_utc = due_utc

    await db.add_task(telegram_id, parsed_text, due_utc, remind_utc)
    await update.message.reply_text(i18n.t(lang, "tasks.add.one_ok"))
    await open_tasks_menu(update, context)


def _safe_parse_task(text: str, lang: str):
    """
    Calls ai_assistant.parse_task_input with best-effort signature compatibility.
    """
    import ai_assistant  # runtime import to avoid cycles

    try:
        return ai_assistant.parse_task_input(text, lang=lang)
    except TypeError:
        return ai_assistant.parse_task_input(text)
