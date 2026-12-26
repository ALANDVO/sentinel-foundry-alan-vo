from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from contextlib import asynccontextmanager
from typing import AsyncGenerator
import logging

from app.core.config import settings
from app.models import Base

logger = logging.getLogger(__name__)

engine = create_async_engine(
    settings.database_url.replace("sqlite://", "sqlite+aiosqlite://"),
    echo=settings.app_env == "development",
    future=True,
)

async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

        # Seed a demo provider if none exist and we're in demo mode
        from sqlalchemy import select
        from app.models import Provider
        result = await conn.execute(select(Provider).limit(1))
        if not result.scalar_one_or_none() and settings.app_env == "development":
            demo = Provider(
                name="Demo OpenAI",
                type="openai-compatible",
                base_url="https://api.openai.com/v1",
                api_key="sk-dummy",
                model="gpt-4o-mini",
                enabled=True,
                priority=10,
                timeout_seconds=30,
                max_retries=2,
            )
            conn.add(demo)
    logger.info("Database initialized, demo provider seeded" if settings.app_env == "development" else "Database initialized")


async def close_db() -> None:
    await engine.dispose()
    logger.info("Database connections closed")


@asynccontextmanager
async def get_session() -> AsyncGenerator[AsyncSession, None]:
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def get_session_dependency() -> AsyncGenerator[AsyncSession, None]:
    async with get_session() as session:
        yield session