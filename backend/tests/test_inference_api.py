from app.database.session import SessionLocal
from app.main import app
from app.models import InferenceRequest
from fastapi.testclient import TestClient
from sqlalchemy import select


def test_create_inference_request() -> None:
    payload = {
        "provider": "simulated",
        "model_name": "test-model",
        "status": "completed",
        "input_tokens": 100,
        "output_tokens": 200,
        "time_to_first_token_ms": 45.5,
        "total_latency_ms": 250.0,
    }

    with TestClient(app) as client:
        response = client.post("/api/v1/inference", json=payload)

    assert response.status_code == 201

    data = response.json()
    assert data["provider"] == "simulated"
    assert data["model_name"] == "test-model"
    assert data["status"] == "completed"
    assert data["input_tokens"] == 100
    assert data["output_tokens"] == 200
    assert data["time_to_first_token_ms"] == 45.5
    assert data["total_latency_ms"] == 250.0
    assert data["id"] is not None
    assert data["created_at"] is not None

    db = SessionLocal()
    try:
        saved_request = db.scalar(select(InferenceRequest).where(InferenceRequest.id == data["id"]))
        assert saved_request is not None
        assert saved_request.model_name == "test-model"
    finally:
        if saved_request is not None:
            db.delete(saved_request)
            db.commit()
        db.close()


def test_create_inference_request_rejects_invalid_payload() -> None:
    payload = {
        "provider": "",
        "model_name": "test-model",
        "status": "unknown",
        "input_tokens": -10,
    }

    with TestClient(app) as client:
        response = client.post("/api/v1/inference", json=payload)

    assert response.status_code == 422


def test_list_inference_requests() -> None:
    payload = {
        "provider": "simulated",
        "model_name": "list-test-model",
        "status": "completed",
        "input_tokens": 50,
        "output_tokens": 100,
        "time_to_first_token_ms": 30.0,
        "total_latency_ms": 180.0,
    }

    with TestClient(app) as client:
        create_response = client.post("/api/v1/inference", json=payload)
        assert create_response.status_code == 201

        created_id = create_response.json()["id"]

        try:
            response = client.get("/api/v1/inference")

            assert response.status_code == 200

            data = response.json()
            matching_records = [item for item in data if item["id"] == created_id]

            assert len(matching_records) == 1
            assert matching_records[0]["model_name"] == "list-test-model"
        finally:
            db = SessionLocal()
            try:
                saved_request = db.get(InferenceRequest, created_id)
                if saved_request is not None:
                    db.delete(saved_request)
                    db.commit()
            finally:
                db.close()


def test_list_inference_requests_validates_pagination() -> None:
    with TestClient(app) as client:
        invalid_limit = client.get("/api/v1/inference?limit=101")
        invalid_offset = client.get("/api/v1/inference?offset=-1")

    assert invalid_limit.status_code == 422
    assert invalid_offset.status_code == 422


def test_get_inference_request() -> None:
    payload = {
        "provider": "simulated",
        "model_name": "retrieval-test-model",
        "status": "completed",
        "input_tokens": 75,
        "output_tokens": 125,
        "time_to_first_token_ms": 35.0,
        "total_latency_ms": 210.0,
    }

    with TestClient(app) as client:
        create_response = client.post("/api/v1/inference", json=payload)
        assert create_response.status_code == 201

        created_id = create_response.json()["id"]

        try:
            response = client.get(f"/api/v1/inference/{created_id}")

            assert response.status_code == 200
            assert response.json()["id"] == created_id
            assert response.json()["model_name"] == "retrieval-test-model"
        finally:
            db = SessionLocal()
            try:
                saved_request = db.get(InferenceRequest, created_id)
                if saved_request is not None:
                    db.delete(saved_request)
                    db.commit()
            finally:
                db.close()


def test_get_inference_request_not_found() -> None:
    with TestClient(app) as client:
        response = client.get("/api/v1/inference/999999999")

    assert response.status_code == 404
    assert response.json()["detail"] == "Inference request not found"


def test_delete_inference_request() -> None:
    payload = {
        "provider": "simulated",
        "model_name": "delete-test-model",
        "status": "completed",
        "input_tokens": 50,
        "output_tokens": 100,
        "time_to_first_token_ms": 30.0,
        "total_latency_ms": 180.0,
    }

    with TestClient(app) as client:
        create_response = client.post("/api/v1/inference", json=payload)
        assert create_response.status_code == 201

        created_id = create_response.json()["id"]

        delete_response = client.delete(f"/api/v1/inference/{created_id}")
        assert delete_response.status_code == 204
        assert delete_response.content == b""


def test_delete_inference_request_not_found() -> None:
    with TestClient(app) as client:
        response = client.delete("/api/v1/inference/999999999")

    assert response.status_code == 404
    assert response.json()["detail"] == "Inference request not found"


def test_deleted_inference_request_not_retrievable() -> None:
    payload = {
        "provider": "simulated",
        "model_name": "retrieval-after-delete-model",
        "status": "completed",
        "input_tokens": 50,
        "output_tokens": 100,
        "time_to_first_token_ms": 30.0,
        "total_latency_ms": 180.0,
    }

    with TestClient(app) as client:
        create_response = client.post("/api/v1/inference", json=payload)
        assert create_response.status_code == 201

        created_id = create_response.json()["id"]

        delete_response = client.delete(f"/api/v1/inference/{created_id}")
        assert delete_response.status_code == 204

        get_response = client.get(f"/api/v1/inference/{created_id}")
        assert get_response.status_code == 404
