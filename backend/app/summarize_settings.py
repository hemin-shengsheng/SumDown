"""Summarize / DeepSeek 专用配置（与 core Settings 分离，避免改动 config）。"""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class SummarizeSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    rate_limit_summarize_per_minute: int = 20

    deepseek_api_key: str = ""
    deepseek_api_base: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"

    summarize_transcript_max_chars: int = 100_000

    #: Netscape cookies.txt 路径（与 yt-dlp 的 cookiefile 相同）；B 站「需登录可见」字幕时必须配置。
    ytdlp_cookiefile: str = ""


summarize_settings = SummarizeSettings()
