from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "SumDown API"
    debug: bool = False

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    temp_dir: Path = Path(__file__).resolve().parent.parent / "tmp"
    job_ttl_seconds: int = 1800
    cleanup_interval_seconds: int = 300

    max_download_bytes: int = 2 * 1024 * 1024 * 1024
    ytdlp_socket_timeout: int = 90
    ytdlp_retries: int = 10
    ytdlp_fragment_retries: int = 10
    ytdlp_file_access_retries: int = 5

    rate_limit_resolve_per_minute: int = 30
    rate_limit_download_start_per_minute: int = 15

    allowed_url_hosts: str = ""
    stripe_webhook_secret: str = ""

    # Windows 若未把 ffmpeg 加入 PATH，可设为 ffmpeg.exe 所在目录或完整路径
    ffmpeg_location: str = ""

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
