from __future__ import annotations

import asyncio
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import anyio
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from .config import settings
from .deepseek_service import (
    SUMMARY_STREAM_SYSTEM,
    chat_about_video,
    generate_full_from_transcript,
    generate_outline_mindmap,
    stream_text_deltas,
)
from .rate_limit import SlidingWindowLimiter
from .security import URLNotAllowedError, validate_public_http_url
from .summarize_schemas import (
    SummarizeChatRequest,
    SummarizeGenerateRequest,
    SummarizeGenerateStreamRequest,
    SummarizeSubtitlesRequest,
    TranscriptSegmentIn,
)
from .summarize_settings import summarize_settings
from .transcript_service import TranscriptResult, get_transcript, segments_to_prompt_text

logger = logging.getLogger(__name__)

_summarize_executor = ThreadPoolExecutor(max_workers=2)
_summarize_limiter = SlidingWindowLimiter(summarize_settings.rate_limit_summarize_per_minute)

router = APIRouter(prefix="/api/summarize", tags=["summarize"])


def _allowed_hosts() -> frozenset[str] | None:
    raw = (settings.allowed_url_hosts or "").strip()
    if not raw:
        return None
    return frozenset(h.strip().lower() for h in raw.split(",") if h.strip())


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client:
        return request.client.host
    return "unknown"


def _guard_url(url: str) -> str:
    try:
        return validate_public_http_url(url, _allowed_hosts())
    except URLNotAllowedError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


def _transcript_result_from_segments(
    segments: list[TranscriptSegmentIn],
    webpage_url: str | None,
) -> TranscriptResult:
    return TranscriptResult(
        segments=[{"start": s.start, "end": s.end, "text": s.text} for s in segments],
        source="client",
        language=None,
        title=None,
        webpage_url=webpage_url,
        duration=None,
    )


async def _resolve_transcript_for_summarize(
    url: str | None,
    segments: list[TranscriptSegmentIn] | None,
) -> TranscriptResult:
    if segments:
        return _transcript_result_from_segments(segments, url)
    if not url:
        raise HTTPException(status_code=400, detail="请提供 url 或 segments。")
    loop = asyncio.get_running_loop()
    try:
        return await loop.run_in_executor(_summarize_executor, lambda u=url: get_transcript(u))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


def _transcript_public_dict(tr: TranscriptResult, *, text_truncated: bool) -> dict[str, Any]:
    return {
        "segments": tr.segments,
        "source": tr.source,
        "language": tr.language,
        "title": tr.title,
        "webpage_url": tr.webpage_url,
        "duration": tr.duration,
        "text_truncated": text_truncated,
    }


def _llm_prompt_text(tr: TranscriptResult, prompt_text: str) -> str:
    """弹幕兜底时在送入 LLM 前加说明，减少模型把口语弹幕当逐字稿。"""
    if tr.source == "bilibili_danmaku":
        return (
            "【以下为 B 站弹幕按时间聚合的文本，口语化、可能重复或跳跃，请据此总结视频主题与要点，勿臆造】\n\n"
            + prompt_text
        )
    return prompt_text


@router.post("/subtitles")
async def api_summarize_subtitles(body: SummarizeSubtitlesRequest, request: Request) -> dict[str, Any]:
    ip = _client_ip(request)
    if not _summarize_limiter.allow(ip):
        raise HTTPException(status_code=429, detail="总结相关请求过于频繁，请稍后再试。")
    url = _guard_url(body.url.strip())
    loop = asyncio.get_running_loop()
    try:
        tr = await loop.run_in_executor(_summarize_executor, lambda: get_transcript(url))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return {"ok": True, "data": _transcript_public_dict(tr, text_truncated=False)}


@router.post("/generate")
async def api_summarize_generate(body: SummarizeGenerateRequest, request: Request) -> dict[str, Any]:
    ip = _client_ip(request)
    if not _summarize_limiter.allow(ip):
        raise HTTPException(status_code=429, detail="总结相关请求过于频繁，请稍后再试。")
    if body.url:
        _guard_url(body.url.strip())
    tr = await _resolve_transcript_for_summarize(
        body.url.strip() if body.url else None,
        list(body.segments) if body.segments else None,
    )
    max_c = max(10_000, summarize_settings.summarize_transcript_max_chars)
    prompt_text, trunc = segments_to_prompt_text(tr.segments, max_chars=max_c)
    llm_in = _llm_prompt_text(tr, prompt_text)
    try:
        gen = await generate_full_from_transcript(llm_in, truncated=trunc)
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except Exception as e:
        logger.exception("summarize generate failed")
        raise HTTPException(status_code=502, detail=f"大模型调用失败：{e}") from e
    return {
        "ok": True,
        "data": {
            "transcript": _transcript_public_dict(tr, text_truncated=trunc),
            "summary": gen["summary"],
            "outline": gen["outline"],
            "mindmap": gen["mindmap"],
        },
    }


@router.post("/generate/stream")
async def api_summarize_generate_stream(
    body: SummarizeGenerateStreamRequest,
    request: Request,
) -> StreamingResponse:
    ip = _client_ip(request)
    if not _summarize_limiter.allow(ip):
        raise HTTPException(status_code=429, detail="总结相关请求过于频繁，请稍后再试。")
    if body.url:
        _guard_url(body.url.strip())
    tr = await _resolve_transcript_for_summarize(
        body.url.strip() if body.url else None,
        list(body.segments) if body.segments else None,
    )
    max_c = max(10_000, summarize_settings.summarize_transcript_max_chars)
    prompt_text, trunc = segments_to_prompt_text(tr.segments, max_chars=max_c)
    llm_in = _llm_prompt_text(tr, prompt_text)
    hint = "\n（字幕可能已截断，请勿臆造缺失部分。）" if trunc else ""
    user_msg = f"字幕如下：\n\n{llm_in}{hint}"

    meta = _transcript_public_dict(tr, text_truncated=trunc)

    async def event_gen() -> Any:
        yield f"data: {json.dumps({'event': 'meta', 'data': meta}, ensure_ascii=False)}\n\n"
        await anyio.sleep(0)
        buf: list[str] = []
        try:
            n = 0
            async for chunk in stream_text_deltas(
                [
                    {"role": "system", "content": SUMMARY_STREAM_SYSTEM},
                    {"role": "user", "content": user_msg},
                ],
                temperature=0.4,
            ):
                buf.append(chunk)
                yield f"data: {json.dumps({'event': 'summary_delta', 'text': chunk}, ensure_ascii=False)}\n\n"
                n += 1
                if n % 12 == 0:
                    await anyio.sleep(0)
            summary_full = "".join(buf)
            try:
                struct = await generate_outline_mindmap(llm_in, summary_full)
            except Exception as e:
                logger.exception("stream structure phase failed")
                yield f"data: {json.dumps({'event': 'error', 'detail': str(e)}, ensure_ascii=False)}\n\n"
                return
            yield f"data: {json.dumps({'event': 'done', 'summary': summary_full, 'outline': struct['outline'], 'mindmap': struct['mindmap']}, ensure_ascii=False)}\n\n"
        except Exception as e:
            logger.exception("summarize stream failed")
            yield f"data: {json.dumps({'event': 'error', 'detail': str(e)}, ensure_ascii=False)}\n\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream")


@router.post("/chat")
async def api_summarize_chat(body: SummarizeChatRequest, request: Request) -> dict[str, Any]:
    ip = _client_ip(request)
    if not _summarize_limiter.allow(ip):
        raise HTTPException(status_code=429, detail="总结相关请求过于频繁，请稍后再试。")
    transcript_txt, _ = segments_to_prompt_text(
        [{"start": s.start, "end": s.end, "text": s.text} for s in body.segments],
        max_chars=max(20_000, summarize_settings.summarize_transcript_max_chars),
    )
    messages = [{"role": m.role, "content": m.content} for m in body.messages]
    try:
        reply = await chat_about_video(body.summary, transcript_txt, messages)
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except Exception as e:
        logger.exception("summarize chat failed")
        raise HTTPException(status_code=502, detail=f"大模型调用失败：{e}") from e
    return {"ok": True, "data": {"message": reply}}


def attach_summarize_routes(app: Any) -> None:
    """对主应用挂载总结路由（开闭原则：主应用仅调用此函数）。"""
    app.include_router(router)
