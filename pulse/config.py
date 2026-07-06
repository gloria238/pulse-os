from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    POSTGRES_URL: str = "postgresql+asyncpg://pulse:changeme@localhost:5432/pulse"
    REDIS_URL: str = "redis://localhost:6379/0"
    DEEPSEEK_API_KEY: str = ""
    DEEPSEEK_BASE_URL: str = "https://api.deepseek.com"
    AI_MODEL: str = "deepseek-v4-flash"
    DEFAULT_TENANT_ID: str = "00000000-0000-0000-0000-000000000000"

    # v0.2: Planning Engine
    PLANNING_MODEL: str = "deepseek-v4-pro"       # Node 1, 4
    PLANNING_FAST_MODEL: str = "deepseek-v4-flash"  # Node 2, 3

    # v0.2: Embedding
    EMBEDDING_API_KEY: str = ""
    EMBEDDING_BASE_URL: str = "https://api.siliconflow.cn/v1"
    EMBEDDING_MODEL: str = "Qwen/Qwen3-Embedding-4B"
    EMBEDDING_DIMENSIONS: int = 1024

    # v0.2: Qdrant
    QDRANT_URL: str = "http://localhost:6333"

    # v0.2: Evolution Loop
    DRIFT_ALERT_THRESHOLD: float = 0.30

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
