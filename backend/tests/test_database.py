from app.database.dependencies import get_db
from sqlalchemy import text
from sqlalchemy.orm import Session


def test_database_session() -> None:
    db_generator = get_db()
    db = next(db_generator)

    result = db.execute(text("SELECT 1")).scalar_one()
    assert result == 1

    db_generator.close()

    assert db.is_active is True
    assert db.execute(text("SELECT 1")).scalar_one() == 1

    db.close()
    assert isinstance(db, Session)
