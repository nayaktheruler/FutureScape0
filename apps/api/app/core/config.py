from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BASE_DIR.parents[1]
DEFAULT_DATA_DIR = REPO_ROOT / "data"
DEFAULT_DB_PATH = DEFAULT_DATA_DIR / "futurescape.db"
DEFAULT_STORAGE_DIR = DEFAULT_DATA_DIR / "storage"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_ENV: str = "development"
    APP_NAME: str = "Futurescape"
    API_VERSION: str = "1.0.0"
    ENGINE_VERSION: str = "1.0.0"
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000,http://localhost:3001,http://127.0.0.1:3001"
    CORS_ORIGIN_REGEX: str = ""

    JWT_SECRET_KEY: str = secrets.token_urlsafe(48)
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 120

    FIREBASE_PROJECT_ID: str = ""
    FIREBASE_CREDENTIALS_PATH: str = ""

    DATABASE_URL: str = f"sqlite:///{DEFAULT_DB_PATH.as_posix()}"
    REDIS_URL: str = ""
    RUN_SYNC_DEV_FALLBACK: bool = True

    STORAGE_BACKEND: str = "local"
    LOCAL_STORAGE_PATH: str = str(DEFAULT_STORAGE_DIR)
    S3_ENDPOINT_URL: str = ""
    S3_BUCKET: str = "futurescape-private"
    S3_ACCESS_KEY: str = ""
    S3_SECRET_KEY: str = ""
    AWS_REGION: str = "us-east-1"
    AWS_S3_BUCKET: str = ""
    AWS_ACCESS_KEY_ID: str = ""
    AWS_SECRET_ACCESS_KEY: str = ""
    AWS_S3_PRESIGN_EXPIRE_SECONDS: int = 900

    MAX_UPLOAD_MB: int = 15
    MAX_UPLOAD_ROWS: int = 50000
    MAX_UPLOAD_COLS: int = 100
    MAX_MONTE_CARLO_ITERATIONS: int = 25000
    SIMULATION_TIMEOUT_SECONDS: int = 120
    PROVIDER_TEST_TIMEOUT_SECONDS: int = 10

    COPILOT_PROVIDER: str = "local"
    OPENAI_API_KEY: str = ""
    GEMINI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""

    STRIPE_SECRET_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""

    # Stock Market Intelligence Providers (Backend ONLY — never exposed to frontend)
    MARKET_DATA_PROVIDER: str = "auto"  # auto, twelvedata, alphavantage, truedata
    TWELVEDATA_API_KEY: str = ""
    ALPHAVANTAGE_API_KEY: str = ""
    TRUEDATA_API_KEY: str = ""
    MARKET_CACHE_TTL_SECONDS: int = 120

    @property
    def effective_s3_bucket(self) -> str:
        return (self.AWS_S3_BUCKET or "").strip() or (self.S3_BUCKET or "").strip()

    @property
    def effective_s3_access_key(self) -> str:
        return (self.AWS_ACCESS_KEY_ID or "").strip() or (self.S3_ACCESS_KEY or "").strip()

    @property
    def effective_s3_secret_key(self) -> str:
        return (self.AWS_SECRET_ACCESS_KEY or "").strip() or (self.S3_SECRET_KEY or "").strip()

    @property
    def s3_configured(self) -> bool:
        return bool(self.effective_s3_bucket and self.effective_s3_access_key and self.effective_s3_secret_key)

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_MB * 1024 * 1024

    @property
    def is_production(self) -> bool:
        return self.APP_ENV.lower() == "production"


@lru_cache()
def get_settings() -> Settings:
    settings = Settings()
    # Normalize relative storage path against repository root so CWD never splits data
    storage_p = Path(settings.LOCAL_STORAGE_PATH)
    if not storage_p.is_absolute():
        settings.LOCAL_STORAGE_PATH = str((REPO_ROOT / storage_p).resolve())
    DEFAULT_DATA_DIR.mkdir(parents=True, exist_ok=True)
    Path(settings.LOCAL_STORAGE_PATH).mkdir(parents=True, exist_ok=True)
    return settings
