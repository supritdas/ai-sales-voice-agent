from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "AI Sales Voice Agent"
    environment: str = "development"

    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"

    database_url: str = "sqlite:///./sales_agent.db"
    frontend_origin: str = "http://localhost:5173"

    whisper_model_size: str = "base"
    whisper_language: str = "en"
    whisper_compute_type: str = "int8"
    max_audio_bytes: int = 10 * 1024 * 1024
    admin_api_key: str = ""

    session_idle_seconds: int = 600   # idle calls are auto-finalized
    rate_limit_per_minute: int = 30   # per IP, per endpoint
    max_active_sessions: int = 20     # protects CPU-bound Whisper on a single machine
    retention_days: int = 30          # used by app/scripts/purge.py

    # RAG
    embedding_model: str = "all-MiniLM-L6-v2"
    chroma_path: str = "./chroma_db"
    products_dir: str = "data/products"
    rag_top_k: int = 3
    rag_max_distance: float = 0.65  # cosine distance; lower = stricter

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
