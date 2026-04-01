from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class TranscriptSegmentIn(BaseModel):
    start: float = Field(..., ge=0)
    end: float = Field(..., ge=0)
    text: str = Field(..., min_length=0, max_length=4000)


class SummarizeSubtitlesRequest(BaseModel):
    url: str = Field(..., min_length=4, max_length=2048)


class SummarizeGenerateRequest(BaseModel):
    url: str | None = Field(default=None, min_length=4, max_length=2048)
    segments: list[TranscriptSegmentIn] | None = Field(default=None, max_length=8000)
    stream_summary: bool = Field(default=False, description="若通过 /generate 则忽略；用 /generate/stream 代替。")


class ChatMessageIn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=12000)


class SummarizeChatRequest(BaseModel):
    messages: list[ChatMessageIn] = Field(..., min_length=1, max_length=50)
    summary: str | None = Field(default=None, max_length=200_000)
    segments: list[TranscriptSegmentIn] = Field(default_factory=list, max_length=8000)


class SummarizeGenerateStreamRequest(BaseModel):
    url: str | None = Field(default=None, min_length=4, max_length=2048)
    segments: list[TranscriptSegmentIn] | None = Field(default=None, max_length=8000)
