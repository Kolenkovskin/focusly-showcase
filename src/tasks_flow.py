#!/usr/bin/env python3
# FOCUSLY-TASKS-FLOW v2026.01.12-PLAN-FUTURE-COLUMN-03
#
# Fixes:
# - Restore canonical Tasks add flow (db.add_task requires 4 args).
# - Plan on day: overdue / today / this week (to Sunday) / upcoming dates / no date.
# - i18n fallback for plan.future when i18n returns "⚠️ Ошибка." / "Error".

from __future__ import annotations

import os
import re
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Tuple
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

import ai_assistant
import i18n
import payments
from db_async import AsyncDB, get_db
from evt import _evt, _sanitize_callback_data, _sanitize_exception, _sanitize_user_text
from gate_trial import (
    show_trial_softblock_and_open_premium as _show_trial_softblock_and_open_premium,
    write_allowed as _write_allowed,
)
from ui_menus import confirm_clear_kb

VERSION = "FOCUSLY-TASKS-FLOW v2026.01.12-PLAN-FUTURE-COLUMN-03"

APP_TZ = ZoneInfo(os.getenv("APP_TZ", os.getenv("TIMEZONE", "Europe/Tallinn")))

_ID_RE = re.compile(r"(\d+)")


async def _premium_button_cb_for_user(db: AsyncDB, telegram_id: int) -> str:
    """
    Callback data for the Premium button in Tasks menu.
    Prefer payments package helper if available, otherwise "premium".
    """
    try:
        fn = getattr(payments, "premium_button_cb_for_user", None)
        if fn:
            res = await fn(db, telegram_id)
            if isinstance(res, str) and res:
                return res
    except Exception:
        pass
    return "premium"


async def _is_stripe_active(db: AsyncDB, telegram_id: int) -> bool:
    """
    Stripe-active heuristic (same spirit as purchases.py):
    - stripe_subscription_id exists
    - stripe_sub_status in {"active","trialing","past_due","unpaid"}
    Cancellation at period end is still "subscription exists" for UX label.
    Best-effort: any DB mismatch -> False.
    """
    try:
        conn = db.conn
        if not conn:
            return False

        async with conn.cursor() as cur:
            await cur.execute(
                """
                SELECT
                    stripe_subscription_id,
                    stripe_sub_status,
                    stripe_cancel_at_period_end
                FROM users
                WHERE telegram_id=%s
                """,
                (telegram_id,),
            )
            row = await cur.fetchone()

        if not row:
            return False

        # psycopg dict_row returns dict-like; keep compatibility
        sub_id = row.get("stripe_subscription_id") if isinstance(row, dict) else row[0]
        status = row.get("stripe_sub_status") if isinstance(row, dict) else row[1]
        status = str(status or "").strip().lower()

        if not sub_id:
            return False

        return status in {"active", "trialing", "past_due", "unpaid"}
    except Exception:
        return False


async def _premium_button_label_for_user(db: AsyncDB, telegram_id: int, lang: str) -> str:
    """
    Button label for Tasks inline Premium entry.
    - Stripe-active -> "📌 Подписка/📌 Subscription"
    - Else -> i18n tasks.btn.premium
    """
    try:
        if await _is_stripe_active(db, telegram_id):
            return "📌 Подписка" if (lang or "ru") == "ru" else "📌 Subscription"
    except Exception:
        pass
    return i18n.t(lang, "tasks.btn.premium")


def _tasks_inline_menu_local(lang: str, *, premium_cb: str = "premium", premium_label: str | None = None) -> InlineKeyboardMarkup:
    """
    Local Tasks inline keyboard builder (to allow dynamic Premium label without touching ui_menus.py).
    Order and callback_data are kept identical to canonical Tasks UX.
    """
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(i18n.t(lang, "tasks.btn.show"), callback_data="t:show"),
                InlineKeyboardButton(i18n.t(lang, "tasks.btn.add"), callback_data="t:add"),
            ],
            [
                InlineKeyboardButton(i18n.t(lang, "tasks.btn.done"), callback_data="t:done"),
                InlineKeyboardButton(i18n.t(lang, "tasks.btn.delete"), callback_data="t:delete"),
            ],
            [
                InlineKeyboardButton(i18n.t(lang, "tasks.btn.plan"), callback_data="t:plan"),
                InlineKeyboardButton(i18n.t(lang, "tasks.btn.clear"), callback_data="t:clear"),
            ],
            [
                InlineKeyboardButton((premium_label or i18n.t(lang, "tasks.btn.premium")), callback_data=premium_cb),
            ],
        ]
    )


def _parse_numbers(text: str) -> List[int]:
    """
    Parse 1-based item numbers from user input, returns unique in order.
    Example: "1 2 5" -> [1,2,5]
    """
    nums: List[int] = []
    for m in _ID_RE.finditer(text or ""):
        try:
            v = int(m.group(1))
        except Exception:
            continue
        if v > 0:
            nums.append(v)
    seen = set()
    out: List[int] = []
    for v in nums:
        if v in seen:
            continue
        seen.add(v)
        out.append(v)
    return out


def _is_date_marker_local(dt_local: datetime) -> bool:
    """
    main.py convention: date-only marker == 00:00 local time
    """
    return dt_local.hour == 0 and dt_local.minute == 0 and dt_local.second == 0


def _fmt_due_local(lang: str, due_at_utc: Optional[datetime]) -> str:
    if not isinstance(due_at_utc, datetime):
        return ""
    d = due_at_utc
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    local = d.astimezone(APP_TZ)

    if _is_date_marker_local(local):
        return local.strftime("%d.%m.%Y") if lang == "ru" else local.strftime("%Y-%m-%d")

    return local.strftime("%d.%m.%Y %H:%M") if lang == "ru" else local.strftime("%Y-%m-%d %H:%M")


def _t_opt(lang: str, key: str, fallback_ru: str, fallback_en: str) -> str:
    """
    Best-effort i18n:
    - If i18n.t returns key itself -> missing
    - If i18n.t returns error marker (e.g. '⚠️ Ошибка.' / 'Error') -> missing
    """
    try:
        val = i18n.t(lang, key)
        if not isinstance(val, str) or not val:
            raise ValueError("empty")
        low = val.lower()
        if val == key:
            raise KeyError(key)
        if "ошиб" in low or "error" in low or val.startswith("⚠"):
            raise KeyError(key)
        return val
    except Exception:
        return fallback_ru if lang == "ru" else fallback_en


async def _render_tasks_list(db: AsyncDB, telegram_id: int, lang: str) -> Tuple[str, List[int]]:
    """
    Returns:
      - text (Markdown)
      - ids_in_order (list of task ids corresponding to the numbered list)
    """
    try:
        rows = await db.list_tasks_open(telegram_id)
    except Exception:
        rows = []

    if not rows:
        return i18n.t(lang, "tasks.list.empty"), []

    lines: List[str] = [i18n.t(lang, "tasks.list.active")]
    ids_in_order: List[int] = []

    for idx, r in enumerate(rows, start=1):
        task_id = int(r.get("id") or 0)
        txt = (r.get("text") or "").strip()
        due = r.get("due_at")
        due_str = _fmt_due_local(lang, due) if isinstance(due, datetime) else ""
        if due_str:
            lines.append(f"{idx}. {txt} — *{due_str}*")
        else:
            lines.append(f"{idx}. {txt}")
        ids_in_order.append(task_id)

    return "\n".join(lines), ids_in_order


async def open_tasks_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    telegram_id = update.effective_user.id if update.effective_user else 0
    db = await get_db(context)
    await db.ensure_user(telegram_id)
    lang = await db.get_lang(telegram_id)
    lang = i18n.normalize_lang(lang)

    premium_cb = await _premium_button_cb_for_user(db, telegram_id)
    premium_label = await _premium_button_label_for_user(db, telegram_id, lang)

    await _evt(
        context,
        telegram_id=telegram_id,
        event_type="menu.tasks.open",
        source="tasks_flow",
        meta={"lang": lang},
    )

    await update.message.reply_text(
        i18n.t(lang, "tasks.intro"),
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=_tasks_inline_menu_local(lang, premium_cb=premium_cb, premium_label=premium_label),
    )


async def tasks_cb(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    if not q or not q.data:
        return
    if not update.effective_user:
        return

    telegram_id = update.effective_user.id
    data = q.data.strip()
    await q.answer()

    db = await get_db(context)
    await db.ensure_user(telegram_id)
    lang = await db.get_lang(telegram_id)
    lang = i18n.normalize_lang(lang)

    premium_cb = await _premium_button_cb_for_user(db, telegram_id)
    premium_label = await _premium_button_label_for_user(db, telegram_id, lang)

    await _evt(
        context,
        telegram_id=telegram_id,
        event_type="callback",
        source="tasks_cb",
        meta={"lang": lang, **_sanitize_callback_data(data)},
    )

    # leaving add mode when user clicks anything else
    if data != "t:add":
        context.user_data.pop("await_task_add", None)

    if data == "t:add":
        context.user_data["await_task_add"] = True
        context.user_data.pop("await_task_done", None)
        context.user_data.pop("await_task_delete", None)
        await q.message.reply_text(i18n.t(lang, "tasks.add.hint"), parse_mode=ParseMode.MARKDOWN)
        return

    if data == "t:show":
        text, _ids = await _render_tasks_list(db, telegram_id, lang)
        await q.message.reply_text(
            text,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=_tasks_inline_menu_local(lang, premium_cb=premium_cb, premium_label=premium_label),
        )
        return

    if data == "t:done":
        context.user_data["await_task_done"] = True
        context.user_data.pop("await_task_delete", None)
        await q.message.reply_text(i18n.t(lang, "tasks.complete.hint"), parse_mode=ParseMode.MARKDOWN)
        return

    if data == "t:delete":
        context.user_data["await_task_delete"] = True
        context.user_data.pop("await_task_done", None)
        await q.message.reply_text(i18n.t(lang, "tasks.delete.hint"), parse_mode=ParseMode.MARKDOWN)
        return

    if data == "t:plan":
        # P0 Plan: overdue / today / this week (to Sunday) / upcoming / nodate
        now_local = datetime.now(APP_TZ)
        today_start = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
        tomorrow_start = today_start + timedelta(days=1)

        iso_wd = today_start.isoweekday()  # 1..7
        days_to_sun = 7 - iso_wd
        end_of_week = (today_start + timedelta(days=days_to_sun)).replace(hour=23, minute=59, second=59, microsecond=0)

        overdue: List[dict] = []
        today_rows: List[dict] = []
        week_rows: List[dict] = []
        future_rows: List[dict] = []
        nodate_rows: List[dict] = []

        try:
            rows = await db.list_tasks_open(telegram_id)
        except Exception:
            rows = []

        for r in rows:
            due = r.get("due_at")
            if not isinstance(due, datetime):
                nodate_rows.append(r)
                continue
            d = due if due.tzinfo else due.replace(tzinfo=timezone.utc)
            due_local = d.astimezone(APP_TZ)

            if due_local < now_local:
                # special case: date-marker today counts as "today"
                if _is_date_marker_local(due_local) and due_local.date() == today_start.date():
                    today_rows.append(r)
                else:
                    overdue.append(r)
                continue

            if today_start <= due_local < tomorrow_start:
                today_rows.append(r)
            elif due_local <= end_of_week:
                week_rows.append(r)
            else:
                future_rows.append(r)

        def _due_sort_key(row: dict) -> tuple:
            due2 = row.get("due_at")
            if not isinstance(due2, datetime):
                return (99999999, 9999)
            d2 = due2 if due2.tzinfo else due2.replace(tzinfo=timezone.utc)
            dl = d2.astimezone(APP_TZ)
            return (int(dl.strftime("%Y%m%d")), int(dl.strftime("%H%M")))

        overdue.sort(key=_due_sort_key)
        today_rows.sort(key=_due_sort_key)
        week_rows.sort(key=_due_sort_key)
        future_rows.sort(key=_due_sort_key)
        nodate_rows.sort(key=lambda rr: (rr.get("text") or "").strip().lower())

        lines: List[str] = [i18n.t(lang, "menu.plan")]

        if overdue:
            lines.append(f"\n⏰ *{i18n.t(lang, 'plan.overdue')}:*")
            for r in overdue:
                lines.append(f"• {(r.get('text') or '').strip()} — *{_fmt_due_local(lang, r.get('due_at'))}*")

        if today_rows:
            lines.append(f"\n✅ *{i18n.t(lang, 'plan.today')}:*")
            for r in today_rows:
                lines.append(f"• {(r.get('text') or '').strip()} — *{_fmt_due_local(lang, r.get('due_at'))}*")

        if week_rows:
            lines.append(f"\n📆 *{i18n.t(lang, 'plan.week')}:*")
            for r in week_rows:
                lines.append(f"• {(r.get('text') or '').strip()} — *{_fmt_due_local(lang, r.get('due_at'))}*")

        if future_rows:
            title = _t_opt(lang, "plan.future", "Грядущие даты", "Upcoming dates")
            lines.append(f"\n🗓 *{title}:*")
            for r in future_rows:
                lines.append(f"• {(r.get('text') or '').strip()} — *{_fmt_due_local(lang, r.get('due_at'))}*")

        if nodate_rows:
            lines.append(f"\n📌 *{i18n.t(lang, 'plan.nodate')}:*")
            for r in nodate_rows:
                lines.append(f"• {(r.get('text') or '').strip()}")

        if not (overdue or today_rows or week_rows or future_rows or nodate_rows):
            lines.append(f"\n{i18n.t(lang, 'plan.empty')}")

        await q.message.reply_text(
            "\n".join(lines),
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=_tasks_inline_menu_local(lang, premium_cb=premium_cb, premium_label=premium_label),
        )
        return

    if data == "t:clear":
        await q.message.reply_text(i18n.t(lang, "tasks.clear.confirm"), reply_markup=confirm_clear_kb(lang))
        return

    if data == "t:clear_yes":
        try:
            changed = await db.clear_all(telegram_id)
        except Exception as e:
            await _evt(
                context,
                telegram_id=telegram_id,
                event_type="tasks.clear.db_error",
                source="db",
                meta={"lang": lang, **_sanitize_exception(e)},
            )
            await q.message.reply_text(i18n.t(lang, "app.error.try_again"))
            return

        await _evt(
            context,
            telegram_id=telegram_id,
            event_type="tasks.clear",
            source="callback",
            meta={"lang": lang, "changed": int(changed)},
        )
        await q.message.reply_text(
            i18n.t(lang, "tasks.delete.ok_count", count=int(changed)),
            reply_markup=_tasks_inline_menu_local(lang, premium_cb=premium_cb, premium_label=premium_label),
        )
        return

    if data == "t:clear_no":
        await q.message.reply_text(
            i18n.t(lang, "app.cancelled"),
            reply_markup=_tasks_inline_menu_local(lang, premium_cb=premium_cb, premium_label=premium_label),
        )
        return


async def tasks_text_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """
    Handles text input when user is in task modes.
    Returns True if handled.
    """
    if not update.message or not update.effective_user or not update.message.text:
        return False

    telegram_id = update.effective_user.id
    raw_text = update.message.text or ""
    text = raw_text.strip()

    db = await get_db(context)
    await db.ensure_user(telegram_id)
    lang = await db.get_lang(telegram_id)
    lang = i18n.normalize_lang(lang)

    premium_cb = await _premium_button_cb_for_user(db, telegram_id)
    premium_label = await _premium_button_label_for_user(db, telegram_id, lang)

    # ADD mode
    if context.user_data.get("await_task_add"):
        allowed, lang2, _, _ = await _write_allowed(context, telegram_id)
        if not allowed:
            context.user_data.pop("await_task_add", None)
            await _evt(
                context,
                telegram_id=telegram_id,
                event_type="gate.block.intent",
                source="tasks.await_add",
                meta={"lang": lang2},
            )
            await _show_trial_softblock_and_open_premium(update, context, lang2, gate_source="tasks.await_add")
            return True

        await _evt(
            context,
            telegram_id=telegram_id,
            event_type="tasks.add.text",
            source="text",
            meta={"lang": lang, **_sanitize_user_text(raw_text)},
        )

        lines = [ln.strip() for ln in (text.splitlines() if text else [])]
        lines = [ln for ln in lines if ln]
        if not lines:
            await update.message.reply_text(i18n.t(lang, "tasks.add.empty"))
            return True

        added = 0
        bad = 0

        for ln in lines:
            try:
                parsed_text, due_local = ai_assistant.parse_task_input(ln, lang=lang)  # type: ignore[arg-type]
            except TypeError:
                parsed_text, due_local = ai_assistant.parse_task_input(ln)  # type: ignore[misc]
            except Exception as e:
                bad += 1
                await _evt(
                    context,
                    telegram_id=telegram_id,
                    event_type="tasks.add.parse_error",
                    source="ai_assistant",
                    meta={"lang": lang, **_sanitize_exception(e)},
                )
                continue

            task_text = (parsed_text or "").strip()
            if not task_text:
                bad += 1
                continue

            due_at_utc: Optional[datetime] = None
            remind_at_utc: Optional[datetime] = None

            if isinstance(due_local, datetime):
                dl = due_local if due_local.tzinfo else due_local.replace(tzinfo=APP_TZ)
                due_at_utc = dl.astimezone(timezone.utc)
                # Reminder only for tasks with explicit time (not date-marker 00:00)
                if not _is_date_marker_local(dl):
                    remind_at_utc = due_at_utc

            try:
                await db.add_task(telegram_id, task_text, due_at_utc, remind_at_utc)
                added += 1
            except Exception as e:
                bad += 1
                await _evt(
                    context,
                    telegram_id=telegram_id,
                    event_type="tasks.add.db_error",
                    source="db",
                    meta={"lang": lang, **_sanitize_exception(e)},
                )

        # Keep add mode ON (as original UX does)
        if added <= 0:
            await update.message.reply_text(i18n.t(lang, "tasks.add.bad_format"))
            return True

        await update.message.reply_text(
            i18n.t(lang, "tasks.add.one_ok") if added == 1 and bad == 0 else i18n.t(lang, "tasks.add.many_ok", count=int(added)),
            reply_markup=_tasks_inline_menu_local(lang, premium_cb=premium_cb, premium_label=premium_label),
        )
        return True

    # DONE mode
    if context.user_data.get("await_task_done"):
        allowed, lang2, _, _ = await _write_allowed(context, telegram_id)
        if not allowed:
            context.user_data.pop("await_task_done", None)
            await _evt(
                context,
                telegram_id=telegram_id,
                event_type="gate.block.intent",
                source="tasks.await_done",
                meta={"lang": lang2},
            )
            await _show_trial_softblock_and_open_premium(update, context, lang2, gate_source="tasks.await_done")
            return True

        nums = _parse_numbers(text)
        await _evt(
            context,
            telegram_id=telegram_id,
            event_type="tasks.done.text",
            source="text",
            meta={"lang": lang, "nums": len(nums), **_sanitize_user_text(raw_text)},
        )

        if not nums:
            await update.message.reply_text(i18n.t(lang, "tasks.complete.hint"), parse_mode=ParseMode.MARKDOWN)
            return True

        _, ids_in_order = await _render_tasks_list(db, telegram_id, lang)
        selected_ids = [ids_in_order[n - 1] for n in nums if 1 <= n <= len(ids_in_order)]

        try:
            changed = await db.mark_done_by_ids(telegram_id, selected_ids)
        except Exception as e:
            await _evt(
                context,
                telegram_id=telegram_id,
                event_type="tasks.done.db_error",
                source="db",
                meta={"lang": lang, **_sanitize_exception(e)},
            )
            await update.message.reply_text(i18n.t(lang, "app.error.try_again"))
            return True

        context.user_data.pop("await_task_done", None)
        await update.message.reply_text(
            i18n.t(lang, "tasks.complete.ok_count", count=int(changed)),
            reply_markup=_tasks_inline_menu_local(lang, premium_cb=premium_cb, premium_label=premium_label),
        )
        return True

    # DELETE mode
    if context.user_data.get("await_task_delete"):
        allowed, lang2, _, _ = await _write_allowed(context, telegram_id)
        if not allowed:
            context.user_data.pop("await_task_delete", None)
            await _evt(
                context,
                telegram_id=telegram_id,
                event_type="gate.block.intent",
                source="tasks.await_delete",
                meta={"lang": lang2},
            )
            await _show_trial_softblock_and_open_premium(update, context, lang2, gate_source="tasks.await_delete")
            return True

        nums = _parse_numbers(text)
        await _evt(
            context,
            telegram_id=telegram_id,
            event_type="tasks.delete.text",
            source="text",
            meta={"lang": lang, "nums": len(nums), **_sanitize_user_text(raw_text)},
        )

        if not nums:
            await update.message.reply_text(i18n.t(lang, "tasks.delete.hint"), parse_mode=ParseMode.MARKDOWN)
            return True

        _, ids_in_order = await _render_tasks_list(db, telegram_id, lang)
        selected_ids = [ids_in_order[n - 1] for n in nums if 1 <= n <= len(ids_in_order)]

        try:
            changed = await db.delete_by_ids(telegram_id, selected_ids)
        except Exception as e:
            await _evt(
                context,
                telegram_id=telegram_id,
                event_type="tasks.delete.db_error",
                source="db",
                meta={"lang": lang, **_sanitize_exception(e)},
            )
            await update.message.reply_text(i18n.t(lang, "app.error.try_again"))
            return True

        context.user_data.pop("await_task_delete", None)
        await update.message.reply_text(
            i18n.t(lang, "tasks.delete.ok_count", count=int(changed)),
            reply_markup=_tasks_inline_menu_local(lang, premium_cb=premium_cb, premium_label=premium_label),
        )
        return True

    return False


__all__ = [
    "VERSION",
    "open_tasks_menu",
    "tasks_cb",
    "tasks_text_router",
    "_parse_numbers",
    "_render_tasks_list",
]
