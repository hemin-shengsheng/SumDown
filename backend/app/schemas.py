from typing import Literal

from pydantic import BaseModel, Field


class ResolveRequest(BaseModel):
    url: str = Field(..., min_length=4, max_length=2048)


class ResolveBatchRequest(BaseModel):
    urls: list[str] = Field(..., min_length=1, max_length=10)


class DownloadStartRequest(BaseModel):
    url: str = Field(..., min_length=4, max_length=2048)
    format_id: str | None = None
    media_mode: Literal["merge", "video_only", "audio_only"] = "merge"
    quality: str | None = "best"


class StripePlaceholder(BaseModel):
    message: str = "Stripe 未配置。设置 STRIPE_WEBHOOK_SECRET 后可接入真实支付。"


class CheckoutPlaceholderBody(BaseModel):
    plan: str = "pro"
