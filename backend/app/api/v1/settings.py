from typing import get_args

from fastapi import APIRouter

from app.core.config import settings
from app.metrics import PROMETHEUS_AVAILABLE
from app.schemas.benchmark import BenchmarkProviderName
from app.schemas.settings import SettingsResponse

router = APIRouter()


@router.get(
    "/settings",
    tags=["Settings"],
    response_model=SettingsResponse,
)
def get_settings() -> SettingsResponse:
    """Return explicitly approved, non-sensitive application settings."""
    return SettingsResponse(
        app_name=settings.app_name,
        app_version=settings.app_version,
        app_description=settings.app_description,
        environment=settings.app_environment,
        supported_providers=list(get_args(BenchmarkProviderName)),
        vllm_request_timeout_seconds=settings.vllm_request_timeout_seconds,
        vllm_api_key_configured=(
            settings.vllm_api_key is not None
            and bool(settings.vllm_api_key.get_secret_value())
        ),
        prometheus_client_available=PROMETHEUS_AVAILABLE,
        metrics_endpoint="/metrics",
    )
