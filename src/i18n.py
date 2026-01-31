#!/usr/bin/env python
# I18N v2025.12.26-I18N-CORE-05
# Generated: 26.12.2025 (Europe/Tallinn)

"""
i18n.py — RU/EN localization core for ProductiveTodoBot / Focusly.

Contract:
- Languages: ru, en (normalize_lang -> 'ru' or 'en')
- Keys: flat dotted keys (section.subsection.name)
- Placeholders: {name} (formatting happens here; values should be pre-formatted by caller)
- No business logic here, only text resolution.

Canonical keys:
- v1  : base app/menu/tasks/purchases/premium/gate/reminders
- v1.1: Tasks inline buttons + confirm clear buttons
- v1.2: Purchases inline buttons + confirm clear buttons
- v1.3: Purchases texts refined to match UX_ETALON (intro/hints/ok/messages/checkout labels)
- v1.4: Purchases clear confirm text (parity with tasks)
"""

from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import Any, Dict, Mapping, Optional

I18N_VERSION = "I18N v2025.12.26-I18N-CORE-05"

log = logging.getLogger(__name__)

# ----------------------------
# Canonical keys (v1 + v1.1 + v1.2 + v1.3 + v1.4)
# ----------------------------
CANONICAL_KEYS_V1 = [
    # app
    "app.start.welcome",
    "app.error.generic",
    "app.error.try_again",
    "app.cancelled",
    # menu
    "menu.tasks",
    "menu.purchases",
    "menu.plan",
    "menu.premium",
    "menu.language",
    "menu.language.ru",
    "menu.language.en",
    # tasks
    "tasks.intro",
    "tasks.add.hint",
    "tasks.complete.hint",
    "tasks.delete.hint",
    "tasks.add.empty",
    "tasks.add.need_text",
    "tasks.add.bad_format",
    "tasks.add.one_ok",
    "tasks.add.many_ok",
    "tasks.complete.ok_count",
    "tasks.delete.ok_count",
    "tasks.clear.confirm",
    "tasks.list.empty",
    "tasks.list.active",
    "tasks.list.done",
    # plan
    "plan.overdue",
    "plan.today",
    "plan.week",
    "plan.nodate",
    "plan.empty",
    # purchases (core texts)
    "purchases.intro",
    "purchases.add.hint",
    "purchases.mark.hint",
    "purchases.delete.hint",
    "purchases.ids.invalid",
    "purchases.add.one_ok",
    "purchases.add.many_ok",
    "purchases.mark.ok",
    "purchases.delete.ok",
    "purchases.clear.confirm",  # v1.4
    "purchases.clear.ok",
    "purchases.list.empty",
    "purchases.list.title",
    # purchases (checkout)
    "purchases.checkout.title",
    "purchases.checkout.marked",
    "purchases.checkout.unmarked",
    "purchases.checkout.total",
    # premium
    "premium.title",
    "premium.status.active_until",
    "premium.status.inactive",
    "premium.choose_method",
    "premium.pay.stars",
    "premium.pay.stripe",
    "premium.pay.crypto",
    "premium.pay.open_link",
    "premium.stripe.unavailable",
    "premium.unavailable",
    "premium.crypto.error_prefix",
    "premium.activated.until",
    # gate
    "gate.trial.expired.title",
    "gate.trial.expired.text",
    "gate.trial.expired.cta",
    "gate.trial.expired.allowed_readonly",
    # reminders
    "reminder.title",
    "reminder.due",
    # ---- v1.1: tasks inline buttons ----
    "tasks.btn.show",
    "tasks.btn.add",
    "tasks.btn.done",
    "tasks.btn.delete",
    "tasks.btn.plan",
    "tasks.btn.clear",
    "tasks.btn.premium",
    "tasks.clear.yes",
    "tasks.clear.no",
    # ---- v1.2: purchases inline buttons ----
    "purchases.btn.show",
    "purchases.btn.add",
    "purchases.btn.mark",
    "purchases.btn.delete",
    "purchases.btn.checkout",
    "purchases.btn.clear",
    "purchases.btn.premium",
    "purchases.clear.yes",
    "purchases.clear.no",
]

# ----------------------------
# Messages store (RU/EN)
# ----------------------------
MESSAGES: Dict[str, Dict[str, str]] = {
    "ru": {
        # app
        "app.start.welcome": "Привет! Я помогу тебе держать дела под контролем.",
        "app.error.generic": "⚠️ Ошибка.",
        "app.error.try_again": "⚠️ Ошибка. Попробуй ещё раз.",
        "app.cancelled": "Ок, отменено.",
        # menu
        "menu.tasks": "✅ Задачи",
        "menu.purchases": "🛒 Покупки",
        "menu.plan": "📅 План на день",
        "menu.premium": "💎 Premium",
        "menu.language": "🌐 Язык",
        "menu.language.ru": "Русский",
        "menu.language.en": "English",
        # tasks
        "tasks.intro": "✅ *Задачи*\n\n• Добавляй задачу обычным сообщением\n• Завершай/удаляй по номерам (например: `1, 3, 5`)\n• План на день: просроченные / сегодня / на этой неделе / без даты",
        "tasks.add.hint": "➕ *Добавить задачу*\n\nНапиши *одну* задачу или *несколько* — каждая с *новой строки*.\n\nПримеры:\n`позвонить маме завтра в 19:30`\n`в 22:00 проверить почту`\n`в понедельник сходить в спортзал`",
        "tasks.complete.hint": "✅ *Завершение*\n\nОтправь номера задач через запятую (например: `1,3,5`).",
        "tasks.delete.hint": "🗑 *Удаление*\n\nОтправь номера задач через запятую (например: `2,4`).",
        "tasks.add.empty": "⚠️ Пустая задача.",
        "tasks.add.need_text": "⚠️ Напиши задачу текстом (можно несколько строк).",
        "tasks.add.bad_format": "⚠️ Не удалось добавить задачи. Проверь формат.",
        "tasks.add.one_ok": "✅ Задача добавлена.",
        "tasks.add.many_ok": "✅ Добавлено задач: {count}",
        "tasks.complete.ok_count": "✅ Завершено: {count}",
        "tasks.delete.ok_count": "🗑 Удалено: {count}",
        "tasks.clear.confirm": "🔥 Удалить все задачи? Это действие нельзя отменить.",
        "tasks.list.empty": "Пока нет задач.",
        "tasks.list.active": "📌 *Активные:*",
        "tasks.list.done": "✅ *Завершённые:*",
        # plan
        "plan.overdue": "Просроченные",
        "plan.today": "Сегодня",
        "plan.week": "На этой неделе",
        "plan.nodate": "Без даты",
        "plan.empty": "На ближайшее время задач нет.",
        # purchases (v1.3 refined)
        "purchases.intro": "🛒 **Покупки** — чек-лист, чтобы ничего не забыть.",
        "purchases.add.hint": "➕ Добавляй одну или несколько покупок (каждая с новой строки). Можно указывать цену: `хлеб — 2.50€`",
        "purchases.mark.hint": "✅ Отправь номера купленного (например: `1, 3, 5`).",
        "purchases.delete.hint": "🗑 Отправь номера для удаления (например: `2, 4`).",
        "purchases.ids.invalid": "⚠️ Неверные номера. Сначала нажми «Показать покупки».",
        "purchases.add.one_ok": "✅ Добавлено.",
        "purchases.add.many_ok": "✅ Добавлено покупок: {count}",
        "purchases.mark.ok": "✅ Отмечено как купленное.",
        "purchases.delete.ok": "🗑 Удалено.",
        "purchases.clear.confirm": "🔥 Удалить все покупки? Это действие нельзя отменить.",
        "purchases.clear.ok": "🔥 Список покупок очищен.",
        "purchases.list.empty": "Список покупок пуст.",
        "purchases.list.title": "🛒 Твои покупки:",
        # purchases checkout (v1.3 refined)
        "purchases.checkout.title": "🧾 Касса",
        "purchases.checkout.marked": "✅ Куплено: {count}",
        "purchases.checkout.unmarked": "▫️ Не куплено: {count}",
        "purchases.checkout.total": "Итого: {total}",
        # premium
        "premium.title": "💎 Premium",
        "premium.status.active_until": "Сейчас Premium до {until}",
        "premium.status.inactive": "Сейчас Premium не активен. После оплаты будет до {until}",
        "premium.choose_method": "Выбери способ оплаты — чтобы день не разваливался и дела не терялись:",
        "premium.pay.stars": "⭐ Telegram Stars",
        "premium.pay.stripe": "💳 Stripe",
        "premium.pay.crypto": "🪙 Crypto",
        "premium.pay.open_link": "Перейти к оплате",
        "premium.stripe.unavailable": "⚠️ Stripe временно недоступен. Попробуй позже.",
        "premium.unavailable": "⚠️ Premium временно недоступен. Попробуй позже.",
        "premium.crypto.error_prefix": "⚠️ Ошибка Crypto: {error}",
        "premium.activated.until": "✅ Premium активирован до {until}",
        # gate
        "gate.trial.expired.title": "🔒 Пробный период завершён",
        "gate.trial.expired.text": "🔒 Пробный период завершён.\nДобавление и изменение доступны в Premium.",
        "gate.trial.expired.cta": "⭐ Premium",
        "gate.trial.expired.allowed_readonly": "Просмотр задач и покупок остаётся доступен.",
        # reminders
        "reminder.title": "⏰ Напоминание",
        "reminder.due": "Пора: {text}",
        # ---- v1.1: tasks inline buttons ----
        "tasks.btn.show": "📄 Показать",
        "tasks.btn.add": "➕ Добавить",
        "tasks.btn.done": "✅ Завершить",
        "tasks.btn.delete": "🗑 Удалить",
        "tasks.btn.plan": "📅 План на день",
        "tasks.btn.clear": "🔥 Удалить все",
        "tasks.btn.premium": "💎 Premium",
        "tasks.clear.yes": "✅ Да, удалить всё",
        "tasks.clear.no": "✖️ Отмена",
        # ---- v1.2: purchases inline buttons ----
        "purchases.btn.show": "📄 Показать покупки",
        "purchases.btn.add": "➕ Добавить",
        "purchases.btn.mark": "✅ Приобретено",
        "purchases.btn.delete": "🗑 Удалить",
        "purchases.btn.checkout": "🧾 Касса",
        "purchases.btn.clear": "🔥 Удалить всё",
        "purchases.btn.premium": "💎 Premium",
        "purchases.clear.yes": "✅ Да, удалить всё",
        "purchases.clear.no": "✖️ Отмена",
    },
    "en": {
        # app
        "app.start.welcome": "Hi! I’ll help you keep your tasks under control.",
        "app.error.generic": "⚠️ Error.",
        "app.error.try_again": "⚠️ Error. Please try again.",
        "app.cancelled": "OK, cancelled.",
        # menu
        "menu.tasks": "✅ Tasks",
        "menu.purchases": "🛒 Purchases",
        "menu.plan": "📅 Day plan",
        "menu.premium": "💎 Premium",
        "menu.language": "🌐 Language",
        "menu.language.ru": "Русский",
        "menu.language.en": "English",
        # tasks
        "tasks.intro": "✅ *Tasks*\n\n• Add tasks as a normal message\n• Complete/delete by numbers (e.g. `1, 3, 5`)\n• Day plan: overdue / today / this week / no date",
        "tasks.add.hint": "➕ *Add task*\n\nSend *one* task or *multiple* — each on a *new line*.\n\nExamples:\n`call mom tomorrow at 19:30`\n`at 22:00 check email`\n`on Monday go to the gym`",
        "tasks.complete.hint": "✅ *Complete*\n\nSend task numbers separated by commas (e.g. `1,3,5`).",
        "tasks.delete.hint": "🗑 *Delete*\n\nSend task numbers separated by commas (e.g. `2,4`).",
        "tasks.add.empty": "⚠️ Empty task.",
        "tasks.add.need_text": "⚠️ Send a task as text (multiple lines allowed).",
        "tasks.add.bad_format": "⚠️ Could not add tasks. Check the format.",
        "tasks.add.one_ok": "✅ Task added.",
        "tasks.add.many_ok": "✅ Tasks added: {count}",
        "tasks.complete.ok_count": "✅ Completed: {count}",
        "tasks.delete.ok_count": "🗑 Deleted: {count}",
        "tasks.clear.confirm": "🔥 Delete all tasks? This cannot be undone.",
        "tasks.list.empty": "No tasks yet.",
        "tasks.list.active": "📌 *Active:*",
        "tasks.list.done": "✅ *Done:*",
        # plan
        "plan.overdue": "Overdue",
        "plan.today": "Today",
        "plan.week": "This week",
        "plan.nodate": "No date",
        "plan.empty": "No tasks for the near future.",
        # purchases (v1.3 refined)
        "purchases.intro": "🛒 **Purchases** — a checklist so you don’t forget anything.",
        "purchases.add.hint": "➕ Add one or multiple purchases (each on a new line). You can include price: `bread — 2.50€`",
        "purchases.mark.hint": "✅ Send bought item numbers (e.g. `1, 3, 5`).",
        "purchases.delete.hint": "🗑 Send numbers to delete (e.g. `2, 4`).",
        "purchases.ids.invalid": "⚠️ Invalid numbers. Tap “Show purchases” first.",
        "purchases.add.one_ok": "✅ Added.",
        "purchases.add.many_ok": "✅ Purchases added: {count}",
        "purchases.mark.ok": "✅ Marked as bought.",
        "purchases.delete.ok": "🗑 Deleted.",
        "purchases.clear.confirm": "🔥 Delete all purchases? This cannot be undone.",
        "purchases.clear.ok": "🔥 Purchases list cleared.",
        "purchases.list.empty": "Purchases list is empty.",
        "purchases.list.title": "🛒 Your purchases:",
        # purchases checkout (v1.3 refined)
        "purchases.checkout.title": "🧾 Checkout",
        "purchases.checkout.marked": "✅ Bought: {count}",
        "purchases.checkout.unmarked": "▫️ Not bought: {count}",
        "purchases.checkout.total": "Total: {total}",
        # premium
        "premium.title": "💎 Premium",
        "premium.status.active_until": "Premium is active until {until}",
        "premium.status.inactive": "Premium is not active now. After payment it will be active until {until}",
        "premium.choose_method": "Choose a payment method — so your day doesn’t fall apart and your tasks don’t get lost:",
        "premium.pay.stars": "⭐ Telegram Stars",
        "premium.pay.stripe": "💳 Stripe",
        "premium.pay.crypto": "🪙 Crypto",
        "premium.pay.open_link": "Open payment link",
        "premium.stripe.unavailable": "⚠️ Stripe is temporarily unavailable. Try later.",
        "premium.unavailable": "⚠️ Premium is temporarily unavailable. Try later.",
        "premium.crypto.error_prefix": "⚠️ Crypto error: {error}",
        "premium.activated.until": "✅ Premium is active until {until}",
        # gate
        "gate.trial.expired.title": "🔒 Trial period has ended",
        "gate.trial.expired.text": "🔒 Trial period has ended.\nAdding and editing are available in Premium.",
        "gate.trial.expired.cta": "⭐ Premium",
        "gate.trial.expired.allowed_readonly": "You can still view tasks and purchases.",
        # reminders
        "reminder.title": "⏰ Reminder",
        "reminder.due": "Time for: {text}",
        # ---- v1.1: tasks inline buttons ----
        "tasks.btn.show": "📄 Show",
        "tasks.btn.add": "➕ Add",
        "tasks.btn.done": "✅ Complete",
        "tasks.btn.delete": "🗑 Delete",
        "tasks.btn.plan": "📅 Day plan",
        "tasks.btn.clear": "🔥 Clear all",
        "tasks.btn.premium": "💎 Premium",
        "tasks.clear.yes": "✅ Yes, delete all",
        "tasks.clear.no": "✖️ Cancel",
        # ---- v1.2: purchases inline buttons ----
        "purchases.btn.show": "📄 Show purchases",
        "purchases.btn.add": "➕ Add",
        "purchases.btn.mark": "✅ Bought",
        "purchases.btn.delete": "🗑 Delete",
        "purchases.btn.checkout": "🧾 Checkout",
        "purchases.btn.clear": "🔥 Clear all",
        "purchases.btn.premium": "💎 Premium",
        "purchases.clear.yes": "✅ Yes, delete all",
        "purchases.clear.no": "✖️ Cancel",
    },
}

# ----------------------------
# Public API
# ----------------------------
def normalize_lang(value: Optional[str]) -> str:
    """Normalize language value to 'ru' or 'en'. Default: 'ru'."""
    v = (value or "").strip().lower()
    return "en" if v == "en" else "ru"


@dataclass(frozen=True)
class I18nResult:
    lang: str
    key: str
    text: str
    used_fallback: bool = False


def t(lang: Optional[str], key: str, **vars: Any) -> str:
    """
    Resolve message by key for given language and format with vars.
    Fallback chain: requested lang -> ru -> app.error.generic
    """
    res = resolve(lang, key, **vars)
    return res.text


def resolve(lang: Optional[str], key: str, **vars: Any) -> I18nResult:
    """
    Like t(), but returns metadata about fallback.
    """
    req_lang = normalize_lang(lang)
    msg = _get_raw(req_lang, key)
    used_fallback = False

    if msg is None and req_lang != "ru":
        msg = _get_raw("ru", key)
        used_fallback = True

    if msg is None:
        msg = _get_raw("ru", "app.error.generic") or "⚠️ Error."
        used_fallback = True

    text = _format_message(msg, vars)
    return I18nResult(lang=req_lang, key=key, text=text, used_fallback=used_fallback)


def validate_messages(strict: bool = False) -> Dict[str, Any]:
    """
    Validate that both languages contain all canonical keys.
    Returns a report dict.
    If strict=True, raises ValueError on missing keys.
    """
    report: Dict[str, Any] = {"missing": {}, "extra": {}}
    canonical = set(CANONICAL_KEYS_V1)

    for lng in ("ru", "en"):
        keys = set(MESSAGES.get(lng, {}).keys())
        missing = sorted(canonical - keys)
        extra = sorted(keys - canonical)
        if missing:
            report["missing"][lng] = missing
        if extra:
            report["extra"][lng] = extra

    if strict and (report["missing"] or report["extra"]):
        raise ValueError(f"I18N validation failed: {report}")

    return report


# ----------------------------
# Internals
# ----------------------------
def _get_raw(lang: str, key: str) -> Optional[str]:
    return MESSAGES.get(lang, {}).get(key)


def _format_message(template: str, vars: Mapping[str, Any]) -> str:
    """
    Strict formatting: if placeholder variables are missing, return generic error.
    Prevents leaking raw '{var}' placeholders to users.
    """
    try:
        return template.format(**vars)
    except Exception as e:
        log.warning("i18n formatting failed for template=%r vars=%r err=%r", template, vars, e)
        return _get_raw("ru", "app.error.generic") or "⚠️ Error."
