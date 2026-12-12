import os

# Set before any trace_nexus import: Settings reads the environment at import time,
# and environment variables take precedence over the developer's .env file.
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://tracenexus:tracenexus@localhost:5432/tracenexus_test",
)
os.environ["LLM_MODE"] = "mock"
os.environ["ETHERSCAN_API_KEY"] = "test-key"

from collections.abc import Iterator  # noqa: E402

import pytest  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402
from trace_nexus.db.session import engine  # noqa: E402


def _create_test_database() -> None:
    url = make_url(os.environ["DATABASE_URL"])
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": url.database}
        )
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()


@pytest.fixture(scope="session", autouse=True)
def _database() -> None:
    _create_test_database()


@pytest.fixture
def db() -> Iterator[Session]:
    """A session whose work is rolled back after each test, even if the code commits."""
    with engine.connect() as conn:
        outer = conn.begin()
        session = Session(bind=conn, join_transaction_mode="create_savepoint")
        try:
            yield session
        finally:
            session.close()
            outer.rollback()
