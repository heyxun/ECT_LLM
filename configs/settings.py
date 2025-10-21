"""Application settings and configuration management."""

from functools import lru_cache

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Load environment variables from .env file
load_dotenv()


class Settings(BaseSettings):
    """Application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
    )

    # Server Configuration
    host: str = Field(default="0.0.0.0", alias="HOST")
    port: int = Field(default=8000, alias="PORT")
    workers: int = Field(default=1, alias="WORKERS")
    queue_max: int = Field(default=100, alias="QUEUE_MAX")

    # DeepSeek API Configuration
    deepseek_api_key: str = Field(..., alias="DEEPSEEK_API_KEY")
    deepseek_api_base: str = Field(
        default="https://api.deepseek.com/v1", alias="DEEPSEEK_API_BASE"
    )
    model_name: str = Field(default="deepseek-chat", alias="MODEL_NAME")

    # Retry Configuration
    max_retries: int = Field(default=3, alias="MAX_RETRIES")
    retry_backoff_factor: float = Field(default=1.0, alias="RETRY_BACKOFF_FACTOR")

    # Timeout Configuration
    timeout_ms: int = Field(default=30000, alias="TIMEOUT_MS")

    # Logging Configuration
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    @property
    def timeout_seconds(self) -> float:
        """Get timeout in seconds."""
        return self.timeout_ms / 1000.0


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


# Global settings instance
settings = get_settings()
