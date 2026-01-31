#!/usr/bin/env python3
# FOCUSLY-EVT v2026.01.09-MAIN-SPLIT-02
#
# Назначение:
# - EVT best-effort телеметрия (Render logs + Postgres events)
# - Никогда не сохранять raw user text (только len/hash/shape)
#
# Совместимость:
# - Экспортируем и новые имена (evt, sanitize_*)
# - И legacy-алиасы (_evt, _sanitize_*) чтобы старые импорты не падали.
#
# P0:
# - <= 1000 LOC
# - best-effort: никаких исключений наружу

from __future__ import annotations

import hashlib
import json
import logging
import re
from typing import Any, Dict, Optional

from telegram.ext import ContextTypes

from db_async import get_db

VERSION = "FOCUSLY-EVT v2026.01.09-MAIN-SPLIT-02"

EVT_LOG_PREFIX = "EVT"
logger = logging.getLogger(__name__)


def _sha1_hex(s: str) -> str:
    return hashlib.sha1((s or "").encode("utf-8", errors="ignore")).hexdigest()


def sanitize_user_text(raw: Optional[str]) -> Dict[str, Any]:
    """
    Never store raw text. Store only type/len/hash/shape.
    """
    s = (raw or "")
    s_stripped = s.strip()
    lines = s.splitlines() if s else []
    return {
        "kind": "text",
        "len": len(s),
        "len_stripped": len(s_stripped),
        "lines": len(lines),
        "sha1": _sha1_hex(s),
        "has_digits": bool(re.search(r"\d", s)),
        "has_letters": bool(re.search(r"[A-Za-zА-Яа-яЁё]", s)),
    }


def sanitize_callback_data(data: Optional[str]) -> Dict[str, Any]:
    d = (data or "").strip()
    return {
        "kind": "callback",
        "len": len(d),
        "sha1": _sha1_hex(d),
        "head": d[:32],
    }


def sanitize_exception(e: BaseException) -> Dict[str, Any]:
    return {
        "kind": "exception",
        "type": type(e).__name__,
        "msg_len": len(str(e)),
        "msg_sha1": _sha1_hex(str(e)),
    }


async def evt(
    context: ContextTypes.DEFAULT_TYPE,
    *,
    telegram_id: int,
    event_type: str,
    source: str,
    meta: Optional[Dict[str, Any]] = None,
    main_version: Optional[str] = None,
) -> None:
    """
    Best-effort:
    - write to Postgres events table
    - duplicate into logs (Render)
    No UX changes, no exceptions propagated.
    """
    meta = dict(meta or {})
    if main_version:
        meta.setdefault("main_version", main_version)

    # 1) Render logs
    try:
        logger.info(
            "%s %s tid=%s src=%s meta=%s",
            EVT_LOG_PREFIX,
            event_type,
            telegram_id,
            source,
            json.dumps(meta, ensure_ascii=False),
        )
    except Exception:
        pass

    # 2) Postgres events
    try:
        db = await get_db(context)
        await db.log_event(
            telegram_id=telegram_id,
            event_type=event_type,
            source=source,
            meta=meta,
        )
    except Exception:
        pass


# ---------------------------------------------------------------------
# Legacy aliases (compat layer for older imports)
# ---------------------------------------------------------------------

_evt = evt
_sanitize_user_text = sanitize_user_text
_sanitize_callback_data = sanitize_callback_data
_sanitize_exception = sanitize_exception

__all__ = [
    "VERSION",
    "evt",
    "sanitize_user_text",
    "sanitize_callback_data",
    "sanitize_exception",
    "_evt",
    "_sanitize_user_text",
    "_sanitize_callback_data",
    "_sanitize_exception",
]
