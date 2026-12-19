from app.database.base import Base
from app.models import InferenceRequest


def test_inference_request_table_registration() -> None:
    assert InferenceRequest.__tablename__ == "inference_requests"
    assert "inference_requests" in Base.metadata.tables


def test_inference_request_columns() -> None:
    columns = InferenceRequest.__table__.columns

    expected_columns = {
        "id",
        "provider",
        "model_name",
        "status",
        "input_tokens",
        "output_tokens",
        "time_to_first_token_ms",
        "total_latency_ms",
        "created_at",
    }

    assert set(columns.keys()) == expected_columns


def test_inference_request_model_creation() -> None:
    request = InferenceRequest(
        provider="simulated",
        model_name="test-model",
        status="completed",
        input_tokens=100,
        output_tokens=200,
        time_to_first_token_ms=45.5,
        total_latency_ms=250.0,
    )

    assert request.provider == "simulated"
    assert request.model_name == "test-model"
    assert request.status == "completed"
    assert request.input_tokens == 100
    assert request.output_tokens == 200
    assert request.time_to_first_token_ms == 45.5
    assert request.total_latency_ms == 250.0
