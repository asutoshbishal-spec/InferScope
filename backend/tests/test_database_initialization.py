from app.database.init_db import verify_tables
from app.main import app
from fastapi.testclient import TestClient


def test_application_startup_initializes_database() -> None:
    with TestClient(app) as client:
        response = client.get("/")

        assert response.status_code == 200
        assert verify_tables()
