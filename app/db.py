from __future__ import annotations

import shutil
from collections.abc import AsyncIterator
from pathlib import Path
from urllib.parse import unquote

from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import BASE_DIR, get_settings
from app.models import Base
# Import V5.5 feature models before Base.metadata.create_all().
import app.moderation_v2.models  # noqa: F401
import app.naruto_game.v55_models  # noqa: F401
import app.naruto_game.v6.models  # noqa: F401
import app.moderation_v4.models  # noqa: F401


settings = get_settings()


def _sqlite_path(database_url: str) -> Path | None:
    prefixes = ("sqlite+aiosqlite:///", "sqlite:///")
    for prefix in prefixes:
        if database_url.startswith(prefix):
            raw = unquote(database_url.removeprefix(prefix))
            if raw == ":memory:":
                return None
            path = Path(raw)
            return path if path.is_absolute() else (BASE_DIR / path).resolve()
    return None


def _prepare_sqlite_storage() -> None:
    """Create the persistent directory and migrate the legacy root database.

    Bothost preserves /app/data between deploys. Older AniGuard builds kept
    aniguard.db in /app, which is rebuilt from Git and therefore disappeared.
    The first fixed start copies that legacy database when it is still present.
    """
    target = _sqlite_path(settings.database_url)
    if target is None:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    legacy_candidates = [
        BASE_DIR / "aniguard.db",
        Path("/app/aniguard.db"),
    ]
    if target.exists():
        return
    for legacy in legacy_candidates:
        try:
            if legacy.resolve() == target.resolve():
                continue
            if legacy.is_file():
                shutil.copy2(legacy, target)
                break
        except OSError:
            continue


_prepare_sqlite_storage()
engine = create_async_engine(settings.database_url, pool_pre_ping=True)
SessionFactory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


_CAPTCHA_COLUMNS: dict[str, str] = {
    "answer": "VARCHAR(32)",
    "options": "JSON",
    "image_key": "VARCHAR(32)",
    "attempts_left": "INTEGER",
    "failure_action": "VARCHAR(32)",
    "resolved_at": "TIMESTAMP",
}

_CHAT_COLUMNS: dict[str, str] = {
    "photo_small_file_id": "VARCHAR(255)",
    "photo_big_file_id": "VARCHAR(255)",
    "photo_unique_id": "VARCHAR(255)",
}


_REPORT_COLUMNS: dict[str, str] = {
    "category": "VARCHAR(64) DEFAULT 'другое'",
    "duplicate_count": "INTEGER DEFAULT 1",
    "reporter_ids": "JSON",
    "case_id": "INTEGER",
}

_MEMBERSHIP_COLUMNS: dict[str, str] = {
    "penalty_status": "VARCHAR(32) DEFAULT 'none'",
    "penalty_until": "TIMESTAMP",
    "role_expires_at": "TIMESTAMP",
    "previous_role": "VARCHAR(32)",
    "role_assigned_by": "BIGINT",
    "role_assigned_at": "TIMESTAMP",
}


def _missing_columns(sync_connection, table_name: str, expected: dict[str, str]) -> list[tuple[str, str]]:
    inspector = inspect(sync_connection)
    if table_name not in inspector.get_table_names():
        return []
    existing = {column["name"] for column in inspector.get_columns(table_name)}
    return [(name, sql_type) for name, sql_type in expected.items() if name not in existing]


async def init_db() -> None:
    """Create tables and apply small additive runtime migrations."""
    async with engine.begin() as connection:
        # On the first 6.2 boot, remember that entities already present in an
        # older AniGuard database are not "first-time" registrations.  This
        # prevents an old group from receiving a fresh trial simply by
        # removing/re-adding the bot after the upgrade.
        trial_table_existed = await connection.run_sync(
            lambda sync_connection: "premium_trial_grants" in inspect(sync_connection).get_table_names()
        )
        await connection.run_sync(Base.metadata.create_all)
        if not trial_table_existed:
            await connection.execute(text(
                """
                INSERT INTO premium_trial_grants
                    (entity_type, entity_id, trial_kind, duration_days, premium_until, created_at)
                SELECT 'chat', id, 'chat_first_install', 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
                FROM chats
                """
            ))
            await connection.execute(text(
                """
                INSERT INTO premium_trial_grants
                    (entity_type, entity_id, trial_kind, duration_days, premium_until, created_at)
                SELECT 'user', id, 'user_first_start', 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
                FROM users
                """
            ))
        captcha_missing = await connection.run_sync(
            lambda sync_connection: _missing_columns(sync_connection, "captcha_challenges", _CAPTCHA_COLUMNS)
        )
        chat_missing = await connection.run_sync(
            lambda sync_connection: _missing_columns(sync_connection, "chats", _CHAT_COLUMNS)
        )
        membership_missing = await connection.run_sync(
            lambda sync_connection: _missing_columns(sync_connection, "memberships", _MEMBERSHIP_COLUMNS)
        )
        report_missing = await connection.run_sync(
            lambda sync_connection: _missing_columns(sync_connection, "reports", _REPORT_COLUMNS)
        )
        for name, sql_type in [*captcha_missing, *chat_missing, *membership_missing, *report_missing]:
            if name in _CAPTCHA_COLUMNS:
                table = "captcha_challenges"
            elif name in _CHAT_COLUMNS:
                table = "chats"
            elif name in _MEMBERSHIP_COLUMNS:
                table = "memberships"
            else:
                table = "reports"
            await connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {sql_type}"))  # nosec B608 - идентификаторы только из жёстко заданного словаря миграции


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionFactory() as session:
        yield session
