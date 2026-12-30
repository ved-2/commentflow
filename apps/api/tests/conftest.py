import pytest
import pytest_asyncio

from sqlalchemy.ext.asyncio import (
    create_async_engine,
    async_sessionmaker,
)

from app.core.config import get_settings
from app.db.base import Base

# Import all models so SQLAlchemy registers their tables.
import app.models  # noqa: F401


@pytest_asyncio.fixture
async def db_session():
    settings = get_settings()

    if not settings.TEST_DATABASE_URL:
        raise RuntimeError(
            "TEST_DATABASE_URL is not configured"
        )

    if not settings.TEST_DATABASE_URL.endswith(
        "/commentflow_test"
    ):
        raise RuntimeError(
            "Refusing to run tests against a non-test database"
        )

    engine = create_async_engine(
        settings.TEST_DATABASE_URL,
        echo=False,
    )

    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

        session_factory = async_sessionmaker(
            engine,
            expire_on_commit=False,
        )

        async with session_factory() as session:
            yield session

    finally:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.drop_all)

        await engine.dispose()
