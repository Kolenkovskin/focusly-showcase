#!/usr/bin/env python3
# FOCUSLY-DB-ASYNC v2026.01.09-MAIN-SPLIT-01
#
# Назначение:
# - Вынести AsyncDB + get_db(context) из main.py без изменения поведения.
#
# P0:
# - <= 1000 LOC
# - никаких побочных эффектов при импорте

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg.types.json import Json

from telegram.ext import ContextTypes


VERSION = "FOCUSLY-DB-ASYNC v2026.01.09-MAIN-SPLIT-01"


class AsyncDB:
    def __init__(self, dsn: str):
        self.dsn = dsn
        self.conn: Optional[AsyncConnection] = None

    async def _set_utc(self) -> None:
        assert self.conn
        async with self.conn.cursor() as cur:
            await cur.execute("SET TIME ZONE 'UTC';")
        await self.conn.commit()

    async def connect(self) -> None:
        if self.conn and not self.conn.closed:
            return
        self.conn = await AsyncConnection.connect(self.dsn, row_factory=dict_row)
        await self._set_utc()
        await self.ensure_schema()

    async def ensure_schema(self) -> None:
        """
        Safe additive schema management.
        Source of truth for: users/tasks/events.
        """
        assert self.conn
        async with self.conn.cursor() as cur:
            # users
            await cur.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    telegram_id      BIGINT PRIMARY KEY,
                    language         TEXT,
                    user_premium     BOOLEAN DEFAULT FALSE,
                    premium_until    TIMESTAMPTZ,
                    created_at       TIMESTAMPTZ DEFAULT NOW(),
                    trial_expires_at TIMESTAMPTZ
                );
                """
            )
            await cur.execute(
                """
                UPDATE users
                SET trial_expires_at = COALESCE(trial_expires_at, created_at + INTERVAL '21 days');
                """
            )

            # --- Stripe subscription migration (safe additive DDL) ---
            await cur.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS premium_source TEXT;")
            await cur.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS stripe_customer_id TEXT;")
            await cur.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS stripe_subscription_id TEXT;")
            await cur.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS stripe_sub_status TEXT;")
            await cur.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS stripe_cancel_at_period_end BOOLEAN;")
            await cur.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS stripe_current_period_end TIMESTAMPTZ;")

            # required: fill premium_source = 'none' for existing rows (and any future NULLs)
            await cur.execute("UPDATE users SET premium_source = COALESCE(premium_source, 'none');")

            # required: cancel_at_period_end NOT NULL DEFAULT FALSE (safe for existing rows)
            await cur.execute("UPDATE users SET stripe_cancel_at_period_end = COALESCE(stripe_cancel_at_period_end, FALSE);")
            await cur.execute("ALTER TABLE users ALTER COLUMN stripe_cancel_at_period_end SET DEFAULT FALSE;")
            await cur.execute("ALTER TABLE users ALTER COLUMN stripe_cancel_at_period_end SET NOT NULL;")

            # required: index on subscription id
            await cur.execute("CREATE INDEX IF NOT EXISTS idx_users_stripe_subscription_id ON users (stripe_subscription_id);")

            # tasks
            await cur.execute(
                """
                CREATE TABLE IF NOT EXISTS tasks (
                    id            SERIAL PRIMARY KEY,
                    telegram_id   BIGINT REFERENCES users(telegram_id) ON DELETE CASCADE,
                    text          TEXT NOT NULL,
                    done          BOOLEAN DEFAULT FALSE,
                    created_at    TIMESTAMPTZ DEFAULT NOW()
                );
                """
            )
            await cur.execute("ALTER TABLE tasks ADD COLUMN IF NOT EXISTS due_at TIMESTAMPTZ;")
            await cur.execute("ALTER TABLE tasks ADD COLUMN IF NOT EXISTS remind_at TIMESTAMPTZ;")
            await cur.execute("ALTER TABLE tasks ADD COLUMN IF NOT EXISTS reminder_sent BOOLEAN DEFAULT FALSE;")

            await cur.execute("CREATE INDEX IF NOT EXISTS idx_tasks_user ON tasks (telegram_id);")
            await cur.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_tasks_remind_at_pending
                ON tasks (remind_at)
                WHERE remind_at IS NOT NULL
                  AND reminder_sent = FALSE
                  AND done = FALSE;
                """
            )

            # events (EVT telemetry)
            await cur.execute(
                """
                CREATE TABLE IF NOT EXISTS events (
                    id          BIGSERIAL PRIMARY KEY,
                    telegram_id BIGINT,
                    event_type  TEXT NOT NULL,
                    source      TEXT NOT NULL,
                    meta        JSONB,
                    created_at  TIMESTAMPTZ DEFAULT NOW()
                );
                """
            )
            await cur.execute("CREATE INDEX IF NOT EXISTS idx_events_tid_time ON events (telegram_id, created_at DESC);")
            await cur.execute("CREATE INDEX IF NOT EXISTS idx_events_type_time ON events (event_type, created_at DESC);")

        await self.conn.commit()

    async def ensure_user(self, telegram_id: int) -> None:
        assert self.conn
        async with self.conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO users (telegram_id)
                VALUES (%s)
                ON CONFLICT (telegram_id) DO NOTHING;
                """,
                (telegram_id,),
            )
            await cur.execute(
                """
                UPDATE users
                SET trial_expires_at = COALESCE(trial_expires_at, created_at + INTERVAL '21 days')
                WHERE telegram_id = %s;
                """,
                (telegram_id,),
            )
        await self.conn.commit()

    async def get_lang(self, telegram_id: int) -> str:
        assert self.conn
        async with self.conn.cursor() as cur:
            await cur.execute("SELECT language FROM users WHERE telegram_id=%s", (telegram_id,))
            row = await cur.fetchone()
        lang = (row["language"] if row else None) or "ru"
        lang = str(lang).strip().lower()
        return "ru" if lang not in ("ru", "en") else lang

    async def set_lang(self, telegram_id: int, lang: str) -> None:
        assert self.conn
        lang = "ru" if (lang or "").lower() not in ("ru", "en") else (lang or "").lower()
        async with self.conn.cursor() as cur:
            await cur.execute(
                "UPDATE users SET language=%s WHERE telegram_id=%s;",
                (lang, telegram_id),
            )
        await self.conn.commit()

    async def get_access_state(self, telegram_id: int) -> Tuple[str, Optional[datetime], Optional[datetime]]:
        """
        Returns (lang, premium_until, trial_expires_at).
        trial_expires_at is always maintained as created_at + 21d if missing.
        """
        assert self.conn
        async with self.conn.cursor() as cur:
            await cur.execute(
                """
                SELECT COALESCE(language,'ru') AS language,
                       premium_until,
                       trial_expires_at
                FROM users
                WHERE telegram_id=%s
                LIMIT 1;
                """,
                (telegram_id,),
            )
            row = await cur.fetchone()
        if not row:
            return "ru", None, None
        lang = (row.get("language") or "ru").strip().lower()
        if lang not in ("ru", "en"):
            lang = "ru"
        return lang, row.get("premium_until"), row.get("trial_expires_at")

    # ---------------- tasks ----------------

    async def add_task(self, telegram_id: int, text: str, due_at_utc: Optional[datetime], remind_at_utc: Optional[datetime]) -> int:
        assert self.conn
        async with self.conn.cursor() as cur:
            await cur.execute(
                "INSERT INTO tasks (telegram_id, text, due_at, remind_at) VALUES (%s,%s,%s,%s) RETURNING id;",
                (telegram_id, text, due_at_utc, remind_at_utc),
            )
            row = await cur.fetchone()
        await self.conn.commit()
        return int(row["id"]) if row else 0

    async def list_tasks_open(self, telegram_id: int) -> List[dict]:
        assert self.conn
        async with self.conn.cursor() as cur:
            await cur.execute(
                """
                SELECT id, text, due_at, remind_at, created_at, done
                FROM tasks
                WHERE telegram_id=%s AND done=FALSE
                ORDER BY (due_at IS NULL) ASC, due_at ASC, created_at ASC;
                """,
                (telegram_id,),
            )
            rows = await cur.fetchall()
        return list(rows or [])

    async def list_tasks_done_recent(self, telegram_id: int, limit: int = 50) -> List[dict]:
        assert self.conn
        async with self.conn.cursor() as cur:
            await cur.execute(
                """
                SELECT id, text, due_at, created_at
                FROM tasks
                WHERE telegram_id=%s AND done=TRUE
                ORDER BY created_at DESC, id DESC
                LIMIT %s;
                """,
                (telegram_id, int(limit)),
            )
            rows = await cur.fetchall()
        return list(rows or [])

    async def list_tasks_all_open_with_due(self, telegram_id: int) -> List[dict]:
        assert self.conn
        async with self.conn.cursor() as cur:
            await cur.execute(
                """
                SELECT id, text, due_at
                FROM tasks
                WHERE telegram_id=%s AND done=FALSE AND due_at IS NOT NULL
                ORDER BY due_at ASC;
                """,
                (telegram_id,),
            )
            rows = await cur.fetchall()
        return list(rows or [])

    async def list_tasks_open_nodate(self, telegram_id: int) -> List[dict]:
        assert self.conn
        async with self.conn.cursor() as cur:
            await cur.execute(
                """
                SELECT id, text
                FROM tasks
                WHERE telegram_id=%s AND done=FALSE AND due_at IS NULL
                ORDER BY created_at ASC;
                """,
                (telegram_id,),
            )
            rows = await cur.fetchall()
        return list(rows or [])

    async def mark_done_by_ids(self, telegram_id: int, task_ids: List[int]) -> int:
        if not task_ids:
            return 0
        assert self.conn
        async with self.conn.cursor() as cur:
            await cur.execute("UPDATE tasks SET done=TRUE WHERE telegram_id=%s AND id = ANY(%s);", (telegram_id, task_ids))
            changed = cur.rowcount or 0
        await self.conn.commit()
        return int(changed)

    async def delete_by_ids(self, telegram_id: int, task_ids: List[int]) -> int:
        if not task_ids:
            return 0
        assert self.conn
        async with self.conn.cursor() as cur:
            await cur.execute("DELETE FROM tasks WHERE telegram_id=%s AND id = ANY(%s);", (telegram_id, task_ids))
            changed = cur.rowcount or 0
        await self.conn.commit()
        return int(changed)

    async def clear_all(self, telegram_id: int) -> int:
        assert self.conn
        async with self.conn.cursor() as cur:
            await cur.execute("DELETE FROM tasks WHERE telegram_id=%s;", (telegram_id,))
            changed = cur.rowcount or 0
        await self.conn.commit()
        return int(changed)

    # ---------------- events ----------------

    async def log_event(self, *, telegram_id: int, event_type: str, source: str, meta: Dict[str, Any]) -> None:
        assert self.conn
        async with self.conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO events (telegram_id, event_type, source, meta)
                VALUES (%s, %s, %s, %s);
                """,
                (telegram_id, event_type, source, Json(meta)),
            )
        await self.conn.commit()


async def get_db(context: ContextTypes.DEFAULT_TYPE) -> AsyncDB:
    """
    Canonical DB getter used across handlers.
    """
    db: AsyncDB = context.application.bot_data["db"]
    await db.connect()
    return db
