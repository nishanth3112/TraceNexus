from sqlalchemy import text
from sqlalchemy.orm import Session


def test_session_reaches_the_database(db: Session) -> None:
    assert db.scalar(text("SELECT 1")) == 1
