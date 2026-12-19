from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "InferScope"
    app_version: str = "0.1.0"
    app_description: str = "Monitor, benchmark, diagnose, and optimize LLM inference workloads."

    postgres_db: str = "inferscope"
    postgres_user: str = "inferscope"
    postgres_password: str
    postgres_host: str = "localhost"
    postgres_port: int = 5433
    vllm_api_key: SecretStr | None = None
    vllm_request_timeout_seconds: float = Field(default=60.0, gt=0)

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
