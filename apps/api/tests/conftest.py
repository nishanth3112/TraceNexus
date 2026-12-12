import os
import tempfile

# Set before any trace_nexus import: Settings reads the environment at import time,
# and environment variables take precedence over the developer's .env file.
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://tracenexus:tracenexus@localhost:5432/tracenexus_test",
)
os.environ["LLM_MODE"] = "mock"
os.environ["INGESTION_ENABLED"] = "false"
os.environ["INGESTION_MODE"] = "live"
os.environ["ETHERSCAN_API_KEY"] = "test-key"
os.environ["CORS_ORIGINS"] = "http://localhost:5173"
os.environ["APP_SECRET"] = "test-secret"
os.environ["DEMO_ANALYST_PASSWORD"] = "analyst-pw"
os.environ["DEMO_VIEWER_PASSWORD"] = "viewer-pw"
# CrewAI sends telemetry by default; tests never touch the network.
os.environ["CREWAI_DISABLE_TELEMETRY"] = "true"
os.environ["OTEL_SDK_DISABLED"] = "true"
# CrewAI stores task outputs under app data; an absolute path keeps them in a temp folder.
os.environ["CREWAI_STORAGE_DIR"] = tempfile.mkdtemp(prefix="tracenexus-crewai-")
# Keep anything a test writes out of the repo's data/raw.
os.environ["RAW_DATA_DIR"] = tempfile.mkdtemp(prefix="tracenexus-raw-")

from collections.abc import Iterator  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from trace_nexus.db.session import engine, get_db  # noqa: E402
from trace_nexus.main import app  # noqa: E402
from trace_nexus.schemas.enums import Role  # noqa: E402
from trace_nexus.services import auth  # noqa: E402

ALEMBIC_INI = Path(__file__).parents[1] / "alembic.ini"


def _recreate_test_database() -> None:
    url = make_url(os.environ["DATABASE_URL"])
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)'))
        conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()


@pytest.fixture(scope="session", autouse=True)
def _database() -> None:
    """A fresh test database at the latest migration, once per test run."""
    _recreate_test_database()
    command.upgrade(Config(str(ALEMBIC_INI)), "head")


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


@pytest.fixture
def client(db: Session) -> Iterator[TestClient]:
    """The app, signed in as the analyst, with every request using the test's rolled-back
    session."""
    app.dependency_overrides[get_db] = lambda: db
    try:
        token, _ = auth.issue_token("analyst", Role.ANALYST)
        yield TestClient(app, headers={"Authorization": f"Bearer {token}"})
    finally:
        app.dependency_overrides.clear()
