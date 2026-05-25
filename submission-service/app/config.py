from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str
    auth_service_url: str = "http://auth-service:8000"
    minio_endpoint: str = "minio:9000"
    minio_access_key: str
    minio_secret_key: str
    minio_bucket: str = "submissions"
    minio_secure: bool = False
    # Public base URL used to construct photo URLs returned to clients.
    # In docker-compose this is proxied through the frontend nginx so browsers
    # never need a direct route to MinIO.
    minio_public_endpoint: str = "http://localhost:9000"
    max_upload_size_mb: int = 10
    cors_origins: list[str] = ["http://localhost:3000", "http://localhost:8080"]
    sentry_dsn: str | None = None

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
