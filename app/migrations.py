from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import BASE_DIR, get_settings

logger = logging.getLogger(__name__)


async def _schema_state(database_url: str) -> tuple[bool, bool]:
    engine = create_async_engine(database_url, pool_pre_ping=True)
    try:
        async with engine.connect() as connection:
            def inspect_tables(sync_connection):
                names = set(inspect(sync_connection).get_table_names())
                return "alembic_version" in names, "offender_memories" in names
            return await connection.run_sync(inspect_tables)
    finally:
        await engine.dispose()


def run_migrations() -> bool:
    """Apply Alembic migrations before the web server starts.

    AniGuard historically used Base.metadata.create_all(). On an upgraded instance
    that has V5.5 tables but no alembic_version, stamp the database instead of
    attempting to create those tables twice.
    """
    settings = get_settings()
    if not getattr(settings, "alembic_auto_migrate", True):
        return False
    try:
        from alembic import command
        from alembic.config import Config

        has_version, has_v55 = asyncio.run(_schema_state(settings.database_url))
        cfg = Config(str(BASE_DIR / "alembic.ini"))
        cfg.set_main_option("sqlalchemy.url", settings.database_url)
        if has_v55 and not has_version:
            command.stamp(cfg, "head")
            logger.info("Alembic stamped existing AniGuard V5.5 schema")
        else:
            command.upgrade(cfg, "head")
            logger.info("Alembic migrations applied")
        return True
    except Exception as exc:
        # Backward-compatible create_all in init_db() still prevents a failed
        # migration tool from taking the Telegram bot offline.
        logger.warning("Alembic auto-migration failed; init_db fallback will continue: %s", exc)
        return False
