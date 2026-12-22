from pydantic import BaseModel


class SettingsResponse(BaseModel):
    """Read-only application settings and configuration information."""

    app_name: str
    app_version: str
    app_description: str
    environment: str
    supported_providers: list[str]
    vllm_request_timeout_seconds: float
    vllm_api_key_configured: bool
    prometheus_client_available: bool
    metrics_endpoint: str
