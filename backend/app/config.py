import tempfile
from pathlib import Path

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "SumDown API"
    debug: bool = False

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    #: 非空时，下载文件直接写入该目录（Docker 可设为 /app/tmp）。为空时使用系统临时目录下的 sumdown-jobs，
    #: 避免 uvicorn --reload 监视 backend/ 时因写入 backend/tmp 触发热重载、中断下载任务。
    download_temp_root: str = Field(default="")

    job_ttl_seconds: int = 1800
    cleanup_interval_seconds: int = 300
    # 下载任务完成后，为避免前端延迟/用户慢点导致文件提前被清理，
    # 在 finished 后保留文件一段时间（仅在 done/error 时生效）。
    done_file_retention_seconds: int = 300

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

    @computed_field  # type: ignore[prop-decorator]
    @property
    def temp_dir(self) -> Path:
        root = self.download_temp_root.strip()
        if root:
            return Path(root)
        return Path(tempfile.gettempdir()) / "sumdown-jobs"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
