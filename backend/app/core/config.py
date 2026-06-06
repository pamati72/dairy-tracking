"""Application configuration via environment variables."""
from typing import List
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Database
    DATABASE_URL: str = "postgresql+psycopg://dairy:dairy@db:5432/dairy"

    # JWT
    JWT_SECRET_KEY: str = "dev-secret-change-me"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 1440  # 24h

    # CORS — list of allowed origins (JSON array string in env)
    CORS_ORIGINS: List[str] = Field(default_factory=lambda: ["http://localhost:5173"])

    # Seeding
    SEED_DEFAULT_OWNER: bool = True
    DEFAULT_OWNER_EMAIL: str = "owner@example.com"
    DEFAULT_OWNER_PASSWORD: str = "changeme123"

    API_V1_PREFIX: str = "/api/v1"
    PROJECT_NAME: str = "Dairy Farm Tracking API"

    # OCR
    OCR_ENGINE: str = "mock"  # "mock" | "textract"
    OCR_MAX_FILE_BYTES: int = 10 * 1024 * 1024  # 10 MB

    # Document storage (AP workflow). One bucket per the agreed setting.
    DOCUMENT_STORAGE_BACKEND: str = "local"  # "local" | "s3"
    DOCUMENT_S3_BUCKET: str = ""             # required when backend=s3
    DOCUMENT_S3_KEY_PREFIX: str = "documents/"  # all keys land under this prefix
    DOCUMENT_STORAGE_LOCAL_DIR: str = "/tmp/dairy-farm-documents"

    # Notifications
    NOTIFICATION_BACKEND: str = "stdout"     # "stdout" | "ses"
    NOTIFICATION_FROM_EMAIL: str = ""        # required when backend=ses
    NOTIFICATION_DEFAULT_RECIPIENTS: List[str] = Field(default_factory=list)


settings = Settings()
