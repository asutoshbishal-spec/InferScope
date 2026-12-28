from app.database.session import engine
from app.models import InferenceRequest
from sqlalchemy import inspect


def verify_tables() -> bool:
    """Check whether the inference requests table exists; schemas are managed by Alembic."""
    inspector = inspect(engine)
    return inspector.has_table(InferenceRequest.__tablename__)
