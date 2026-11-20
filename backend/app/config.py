from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "postgresql+psycopg://semantic:semantic@localhost:5432/semantic"
    embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    embedding_dimensions: int = 384
    chunk_size: int = 500
    chunk_overlap: int = 100
    max_upload_mb: int = 5
    worker_poll_seconds: float = 2.0
    index_step_timeout_seconds: float = 600.0
    model_cache_dir: str = "/models"


@lru_cache
def get_settings() -> Settings:
    return Settings()
