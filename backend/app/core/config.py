from pydantic import AnyHttpUrl, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "InferScope"
    app_version: str = "0.1.1"
    app_description: str = "Monitor, benchmark, diagnose, and optimize LLM inference workloads."
    app_environment: str = "development"

    postgres_db: str = "inferscope"
    postgres_user: str = "inferscope"
    postgres_password: str
    postgres_host: str = "localhost"
    postgres_port: int = 5433
    vllm_api_key: SecretStr | None = None
    vllm_request_timeout_seconds: float = Field(default=60.0, gt=0)
    prometheus_url: AnyHttpUrl | None = "http://127.0.0.1:9090"
    prometheus_request_timeout_seconds: float = Field(default=3.0, gt=0, le=30)
    benchmark_worker_poll_seconds: float = Field(default=1.0, gt=0)
    benchmark_worker_heartbeat_seconds: float = Field(default=15.0, gt=0)
    benchmark_worker_lease_seconds: float = Field(default=60.0, gt=0)
    benchmark_retry_base_seconds: float = Field(default=2.0, gt=0)
    benchmark_retry_max_seconds: float = Field(default=300.0, gt=0)

    @field_validator("prometheus_url", mode="before")
    @classmethod
    def empty_prometheus_url_is_not_configured(cls, value: object) -> object:
        return None if value == "" else value

    @field_validator("prometheus_url")
    @classmethod
    def reject_prometheus_url_credentials(cls, value: AnyHttpUrl | None) -> AnyHttpUrl | None:
        if value is not None and (value.username or value.password):
            raise ValueError("Prometheus URL must not contain credentials")
        return value

    @property
    def database_url(self) -> str:
        from sqlalchemy import URL

        return URL.create(
            drivername="postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password,
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        ).render_as_string(hide_password=False)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


settings = Settings()
