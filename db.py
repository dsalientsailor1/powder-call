"""Async Postgres helpers for agent call logging."""

import asyncio
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import asyncpg


logger = logging.getLogger(__name__)

DATABASE_URL = os.getenv("DATABASE_URL")
DB_POOL_MAX = int(os.getenv("DB_POOL_MAX", "5"))

_pool: Optional[asyncpg.Pool] = None
_pool_lock = asyncio.Lock()


async def init_db() -> None:
    """Initializes the asyncpg pool and ensures the agent_calls table exists."""
    global _pool

    if not DATABASE_URL:
        logger.info("DATABASE_URL not set; skipping database initialization")
        return

    if _pool:
        return

    async with _pool_lock:
        if _pool:
            return
        try:
            _pool = await asyncpg.create_pool(DATABASE_URL, min_size=1, max_size=DB_POOL_MAX)
            async with _pool.acquire() as conn:
                await conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS agent_calls (
                        call_control_id TEXT PRIMARY KEY,
                        user_id TEXT,
                        phone_number TEXT,
                        client_state TEXT,
                        call_session_id TEXT,
                        stream_id TEXT,
                        call_start_time TIMESTAMPTZ,
                        call_end_time TIMESTAMPTZ,
                        call_duration INTERVAL,
                        transcript TEXT,
                        scenario TEXT,
                        scoring TEXT,
                        status TEXT,
                        remark TEXT
                    )
                    """
                )
                await conn.execute(
                    """
                    ALTER TABLE agent_calls
                        ADD COLUMN IF NOT EXISTS scenario TEXT,
                        ADD COLUMN IF NOT EXISTS scoring TEXT,
                        ADD COLUMN IF NOT EXISTS status TEXT,
                        ADD COLUMN IF NOT EXISTS remark TEXT
                    """
                )
            logger.info("Database pool initialised and agent_calls table ready")
        except Exception as exc:  # pragma: no cover - defensive logging
            logger.error("Failed to initialize database: %s", exc)
            _pool = None


async def close_db() -> None:
    """Closes the asyncpg pool if it exists."""
    global _pool
    if _pool:
        await _pool.close()
        _pool = None


def db_available() -> bool:
    """Returns True if database pooling is configured and ready."""
    return _pool is not None


async def log_call_start(start_payload: Dict[str, Any], stream_id: Optional[str]) -> None:
    """Inserts/updates the call row when Twilio emits the start event."""
    if not db_available():
        return

    call_control_id = start_payload.get("call_control_id")
    if not call_control_id:
        logger.warning("start event missing call_control_id; skipping DB insert")
        return

    call_start_time = datetime.now(timezone.utc)
    async with _pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO agent_calls (
                call_control_id, user_id, phone_number, client_state,
                call_session_id, stream_id, call_start_time, transcript
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, COALESCE($8, ''))
            ON CONFLICT (call_control_id) DO UPDATE SET
                user_id = EXCLUDED.user_id,
                phone_number = EXCLUDED.phone_number,
                client_state = EXCLUDED.client_state,
                call_session_id = EXCLUDED.call_session_id,
                stream_id = EXCLUDED.stream_id,
                call_start_time = EXCLUDED.call_start_time
            """,
            call_control_id,
            start_payload.get("user_id"),
            start_payload.get("from") or start_payload.get("to"),
            start_payload.get("client_state"),
            start_payload.get("call_session_id"),
            stream_id,
            call_start_time,
            start_payload.get("transcript"),
        )


async def mark_call_end(call_control_id: Optional[str]) -> None:
    """Updates call_end_time and duration when the stop event arrives."""
    if not db_available() or not call_control_id:
        return

    call_end_time = datetime.now(timezone.utc)
    async with _pool.acquire() as conn:
        await conn.execute(
            """
            UPDATE agent_calls
            SET call_end_time = $2,
                call_duration = $2 - call_start_time
            WHERE call_control_id = $1
            """,
            call_control_id,
            call_end_time,
        )


async def append_transcript(call_control_id: Optional[str], new_text: str) -> None:
    """Appends recognized transcript text to the call record."""
    if not db_available() or not call_control_id or not new_text:
        return

    async with _pool.acquire() as conn:
        await conn.execute(
            """
            UPDATE agent_calls
            SET transcript = CASE
                WHEN transcript IS NULL OR transcript = '' THEN $2
                ELSE transcript || E'\n' || $2
            END
            WHERE call_control_id = $1
            """,
            call_control_id,
            new_text,
        )


async def update_call_classification(call_control_id: Optional[str], classification: Dict[str, str]) -> None:
    """Persists the structured classification fields for a given call."""
    if not db_available() or not call_control_id:
        return

    async with _pool.acquire() as conn:
        await conn.execute(
            """
            UPDATE agent_calls
            SET scenario = $2,
                scoring = $3,
                status = $4,
                remark = $5
            WHERE call_control_id = $1
            """,
            call_control_id,
            classification.get("scenario"),
            classification.get("scoring"),
            classification.get("status"),
            classification.get("remark"),
        )
