from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    POSTGRES_URL: str = "postgresql+asyncpg://pulse:changeme@localhost:5432/pulse"
    REDIS_URL: str = "redis://localhost:6379/0"
    DEEPSEEK_API_KEY: str = ""
    DEEPSEEK_BASE_URL: str = "https://api.deepseek.com"
    AI_MODEL: str = "deepseek-v4-flash"
    DEFAULT_TENANT_ID: str = "00000000-0000-0000-0000-000000000000"

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
