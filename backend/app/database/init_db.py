from app.database.base import Base
from app.database.session import engine
from app.models import InferenceRequest
from sqlalchemy import inspect, text


def create_tables() -> None:
    """Create all registered database tables if they do not exist."""
    Base.metadata.create_all(bind=engine)
    columns = {column["name"] for column in inspect(engine).get_columns("benchmark_runs")}
    if "server_url" not in columns:
        with engine.begin() as connection:
            connection.execute(
                text("ALTER TABLE benchmark_runs ADD COLUMN server_url VARCHAR(2048)")
            )


def verify_tables() -> bool:
    """Check whether the inference requests table exists."""
    inspector = inspect(engine)
    return inspector.has_table(InferenceRequest.__tablename__)
