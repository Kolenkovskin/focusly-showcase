# payments/core.py
# =====================================================================================
# FOCUSLY-PAYMENTS-CORE v2026.01.09-PAYMENTS-CORE-AUTOCOMMIT-02
# =====================================================================================
#
# Contract requirements (imported by payments/__init__.py and other modules):
# - register_payment_handlers(app)
# - SLOGAN_RU / SLOGAN_EN
# - CB_PREMIUM_ROOT (+ optional CBs)
# - _get_db(), _db_lock
#
# Fix:
# - autocommit=True to avoid "idle in transaction"
# - best-effort rollback on reused connections if transaction isn't IDLE
# =====================================================================================

from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Optional, Any, Dict, Tuple

import psycopg
from psycopg import AsyncConnection
from psycopg.rows import dict_row
from telegram.ext import Application, ContextTypes

logger = logging.getLogger("payments")

VERSION_CORE = "FOCUSLY-PAYMENTS-CORE v2026.01.09-PAYMENTS-CORE-AUTOCOMMIT-02"

# ========= ENV =========

STRIPE_SECRET_KEY = (os.getenv("STRIPE_SECRET_KEY") or "").strip()
STRIPE_WEBHOOK_SECRET = (os.getenv("STRIPE_WEBHOOK_SECRET") or "").strip()
STRIPE_PRICE_ID = (os.getenv("STRIPE_PRICE_ID") or "").strip()

ADMIN_TELEGRAM_ID = int(os.getenv("ADMIN_TELEGRAM_ID", "0"))

STARS_PREMIUM_STARS = int(os.getenv("STARS_PREMIUM_STARS", "500"))
STARS_PREMIUM_DAYS = int(os.getenv("STARS_PREMIUM_DAYS", "30"))
CRYPTO_PREMIUM_DAYS = int(os.getenv("CRYPTO_PREMIUM_DAYS", "60"))

DATABASE_URL = (os.getenv("DATABASE_URL") or "").strip()

# ========= UX =========

SLOGAN_RU = "Чтобы день не разваливался и дела не терялись."
SLOGAN_EN = "So your day doesn’t fall apart and your tasks don’t get lost."

# ========= callback_data (do not change without syncing docs+handlers) =========

CB_PREMIUM_ROOT = "premium"
CB_PREMIUM_STARS = "premium_stars"
CB_PREMIUM_STRIPE = "premium_stripe"
CB_PREMIUM_CRYPTO = "premium_crypto"
CB_PREMIUM_CANCEL = "premium_cancel"
CB_PREMIUM_DETAILS = "premium_details"

# ========= DB connections + locks =========

_db: Optional[AsyncConnection] = None
_db_lock = asyncio.Lock()

_evt_db: Optional[AsyncConnection] = None
_evt_db_lock = asyncio.Lock()


async def _reset_transaction_best_effort(conn: AsyncConnection, *, tag: str) -> None:
    """
    Best-effort rollback if connection is not IDLE.
    Prevents: psycopg.errors.InFailedSqlTransaction / idle-in-transaction locks.
    """
    try:
        info = getattr(conn, "info", None)
        ts = getattr(info, "transaction_status", None)
        if ts is None:
            return

        try:
            from psycopg.pq import TransactionStatus  # type: ignore
            if ts != TransactionStatus.IDLE:
                await conn.rollback()
                logger.warning("payments.core rollback non-idle tx tag=%s status=%s", tag, ts)
        except Exception:
            # Fallback: try rollback only if something looks off
            s = str(ts).upper()
            if "IDLE" not in s and s != "0":
                await conn.rollback()
                logger.warning("payments.core rollback non-idle tx tag=%s status=%s", tag, ts)
    except Exception as e:
        logger.warning("payments.core rollback best-effort failed tag=%s err=%r", tag, e)


async def _get_db() -> AsyncConnection:
    """Shared DB connection for payment modules (AUTOCOMMIT to avoid hanging tx)."""
    global _db
    if _db and not _db.closed:
        await _reset_transaction_best_effort(_db, tag="reuse:_get_db")
        return _db

    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not set")

    conn = await psycopg.AsyncConnection.connect(DATABASE_URL, row_factory=dict_row)
    await conn.set_autocommit(True)  # critical fix (psycopg async)

    async with conn.cursor() as cur:
        await cur.execute("SET TIME ZONE 'UTC';")
    _db = conn
    await _reset_transaction_best_effort(_db, tag="new:_get_db")
    return _db


async def _get_evt_db() -> AsyncConnection:
    """Dedicated DB connection for EVT writes (isolated, AUTOCOMMIT)."""
    global _evt_db
    if _evt_db and not _evt_db.closed:
        await _reset_transaction_best_effort(_evt_db, tag="reuse:_get_evt_db")
        return _evt_db

    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not set")

    conn = await psycopg.AsyncConnection.connect(DATABASE_URL, row_factory=dict_row)
    await conn.set_autocommit(True)  # critical fix (psycopg async)

    async with conn.cursor() as cur:
        await cur.execute("SET TIME ZONE 'UTC';")
    _evt_db = conn
    await _reset_transaction_best_effort(_evt_db, tag="new:_get_evt_db")
    return _evt_db


# ========= Helpers =========

def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _compute_premium_after(now_utc: datetime, premium_until: Optional[datetime], add_days: int) -> datetime:
    base = _as_utc(premium_until)
    if base is None or base < now_utc:
        base = now_utc
    return base + timedelta(days=add_days)


def _is_premium_active(now_utc: datetime, premium_until: Optional[datetime]) -> bool:
    pu = _as_utc(premium_until)
    return bool(pu) and pu > now_utc


def _format_dt_human(dt: datetime, lang: str) -> str:
    dt_utc = _as_utc(dt) or dt.replace(tzinfo=timezone.utc)
    if lang == "en":
        return dt_utc.strftime("%Y-%m-%d")
    return dt_utc.strftime("%d.%m.%Y")


# ========= EVT best-effort =========

async def _evt_log_best_effort(
    *,
    telegram_id: int,
    event_type: str,
    source: str,
    meta: Dict[str, Any],
) -> None:
    try:
        src = (source or "payments").strip() or "payments"
        payload = json.dumps(meta, ensure_ascii=False)

        async with _evt_db_lock:
            conn = await _get_evt_db()
            try:
                async with conn.cursor() as cur:
                    await cur.execute(
                        """
                        INSERT INTO events (telegram_id, event_type, source, meta)
                        VALUES (%s, %s, %s, %s::jsonb);
                        """,
                        (telegram_id, event_type, src, payload),
                    )
            except Exception:
                # fallback for older schema
                try:
                    async with conn.cursor() as cur:
                        await cur.execute(
                            """
                            INSERT INTO events (telegram_id, event_type, meta)
                            VALUES (%s, %s, %s::jsonb);
                            """,
                            (telegram_id, event_type, payload),
                        )
                except Exception:
                    logger.exception("EVT insert failed type=%s", event_type)
    except Exception:
        logger.exception("EVT log failed: %s", event_type)


def _fire_evt(
    context: ContextTypes.DEFAULT_TYPE,
    *,
    telegram_id: int,
    event_type: str,
    source: str,
    meta: Dict[str, Any],
) -> None:
    """Fire-and-forget EVT (never raises)."""
    try:
        if context and getattr(context, "application", None):
            context.application.create_task(
                _evt_log_best_effort(telegram_id=telegram_id, event_type=event_type, source=source, meta=meta)
            )
        else:
            asyncio.create_task(
                _evt_log_best_effort(telegram_id=telegram_id, event_type=event_type, source=source, meta=meta)
            )
    except Exception:
        pass


# ========= User premium state =========

async def _ensure_user_row(conn: AsyncConnection, *, telegram_id: int) -> None:
    async with conn.cursor() as cur:
        await cur.execute(
            """
            INSERT INTO users (telegram_id)
            VALUES (%s)
            ON CONFLICT (telegram_id) DO NOTHING;
            """,
            (telegram_id,),
        )


async def _get_user_premium_state(
    conn: AsyncConnection,
    *,
    telegram_id: int,
) -> Tuple[str, Optional[datetime], str, Optional[str], Optional[bool], Optional[datetime]]:
    """
    Returns:
      (lang, premium_until, premium_source, stripe_subscription_id, stripe_cancel_at_period_end, stripe_current_period_end)
    """
    await _ensure_user_row(conn, telegram_id=telegram_id)

    async with conn.cursor(row_factory=dict_row) as cur:
        # New schema
        try:
            await cur.execute(
                """
                SELECT
                    COALESCE(language, 'ru') AS language,
                    premium_until,
                    COALESCE(premium_source, 'none') AS premium_source,
                    stripe_subscription_id,
                    stripe_cancel_at_period_end,
                    stripe_current_period_end
                FROM users
                WHERE telegram_id = %s;
                """,
                (telegram_id,),
            )
            row = await cur.fetchone()
            if row:
                return (
                    (row.get("language") or "ru"),
                    row.get("premium_until"),
                    (row.get("premium_source") or "none"),
                    row.get("stripe_subscription_id"),
                    row.get("stripe_cancel_at_period_end"),
                    row.get("stripe_current_period_end"),
                )
        except Exception:
            pass

        # Old schema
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
            return (row.get("language") or "ru", row.get("premium_until"), "none", None, None, None)

    return ("ru", None, "none", None, None, None)


# ========= Public aliases expected by payments/ui.py =========

def is_premium_active(now_utc: datetime, premium_until: Optional[datetime]) -> bool:
    return _is_premium_active(now_utc, premium_until)


def format_dt_human(dt: datetime, lang: str) -> str:
    return _format_dt_human(dt, lang)


async def get_user_premium_state(
    *,
    telegram_id: int,
) -> Tuple[str, Optional[datetime], str, Optional[str], Optional[bool], Optional[datetime]]:
    async with _db_lock:
        conn = await _get_db()
        return await _get_user_premium_state(conn, telegram_id=telegram_id)


def fire_evt_best_effort(
    context: ContextTypes.DEFAULT_TYPE,
    *,
    telegram_id: int,
    event_type: str,
    source: str,
    meta: Dict[str, Any],
) -> None:
    _fire_evt(context, telegram_id=telegram_id, event_type=event_type, source=source, meta=meta)


# ========= Handler registration (required by payments/__init__.py) =========

_HANDLERS_REGISTERED = False


def register_payment_handlers(app: Application) -> None:
    """
    Deferred registration to avoid import cycles.
    payments/__init__.py expects this symbol from payments.core.
    """
    global _HANDLERS_REGISTERED
    if _HANDLERS_REGISTERED:
        return
    from .handlers import register_payment_handlers as _reg  # local import to avoid cycles
    _reg(app)
    _HANDLERS_REGISTERED = True


__all__ = [
    "VERSION_CORE",
    # env
    "STRIPE_SECRET_KEY",
    "STRIPE_WEBHOOK_SECRET",
    "STRIPE_PRICE_ID",
    "ADMIN_TELEGRAM_ID",
    "STARS_PREMIUM_STARS",
    "STARS_PREMIUM_DAYS",
    "CRYPTO_PREMIUM_DAYS",
    "DATABASE_URL",
    # ux
    "SLOGAN_RU",
    "SLOGAN_EN",
    # cb
    "CB_PREMIUM_ROOT",
    "CB_PREMIUM_STARS",
    "CB_PREMIUM_STRIPE",
    "CB_PREMIUM_CRYPTO",
    "CB_PREMIUM_CANCEL",
    "CB_PREMIUM_DETAILS",
    # db/locks
    "_db_lock",
    "_get_db",
    # helpers
    "_as_utc",
    "_compute_premium_after",
    "_is_premium_active",
    "_format_dt_human",
    # public aliases
    "is_premium_active",
    "format_dt_human",
    "get_user_premium_state",
    "fire_evt_best_effort",
    # wiring
    "register_payment_handlers",
]
