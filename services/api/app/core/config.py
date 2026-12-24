from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DIGIX_",
        env_file=".env",
        extra="ignore",
    )

    env: str = "development"
    version: str = "0.1.0"
    database_url: str = "sqlite:///./digix_studio.db"
    jwt_secret: str = "change-me-in-production-digix-dev-secret-key"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,tauri://localhost"
    storage_dir: str = "./storage"
    max_upload_mb: int = 1024
    ffmpeg_path: str | None = None
    ffprobe_path: str | None = None

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
