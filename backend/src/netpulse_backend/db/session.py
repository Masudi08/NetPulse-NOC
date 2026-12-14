from collections.abc import AsyncGenerator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from netpulse_backend.db.models import Base


def create_engine_and_sessionmaker(
    database_url: str,
) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    return engine, session_factory


async def init_database(engine: AsyncEngine) -> None:
    """Create tables and convert probe_metrics to a TimescaleDB hypertable if on postgres"""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        if engine.dialect.name == "postgresql":
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE;"))
            await conn.execute(
                text(
                    """
                    DO $$
                    DECLARE
                        constraint_record RECORD;
                    BEGIN
                        FOR constraint_record IN
                            SELECT c.conname
                            FROM pg_constraint AS c
                            WHERE c.conrelid = 'probe_metrics'::regclass
                              AND c.contype IN ('p', 'u')
                              AND NOT EXISTS (
                                  SELECT 1
                                  FROM unnest(c.conkey) AS key_column(attnum)
                                  JOIN pg_attribute AS a
                                    ON a.attrelid = c.conrelid
                                   AND a.attnum = key_column.attnum
                                  WHERE a.attname = 'timestamp_utc'
                              )
                        LOOP
                            EXECUTE format(
                                'ALTER TABLE probe_metrics DROP CONSTRAINT %I',
                                constraint_record.conname
                            );
                        END LOOP;

                        IF NOT EXISTS (
                            SELECT 1
                            FROM pg_constraint AS c
                            WHERE c.conrelid = 'probe_metrics'::regclass
                              AND c.contype = 'p'
                              AND (
                                  SELECT array_agg(a.attname ORDER BY key_column.ordinality)
                                  FROM unnest(c.conkey) WITH ORDINALITY
                                      AS key_column(attnum, ordinality)
                                  JOIN pg_attribute AS a
                                    ON a.attrelid = c.conrelid
                                   AND a.attnum = key_column.attnum
                              ) = ARRAY['sample_id', 'timestamp_utc']::name[]
                        ) THEN
                            ALTER TABLE probe_metrics
                                ADD CONSTRAINT probe_metrics_pkey
                                PRIMARY KEY (sample_id, timestamp_utc);
                        END IF;
                    END
                    $$;
                    """
                )
            )
            await conn.execute(
                text(
                    "SELECT create_hypertable('probe_metrics','timestamp_utc',"
                    "if_not_exists => TRUE, migrate_data=>TRUE);"
                )
            )


async def yield_session(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncGenerator[AsyncSession, None]:
    async with session_factory() as session:
        yield session
