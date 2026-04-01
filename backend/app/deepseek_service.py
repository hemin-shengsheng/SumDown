from __future__ import annotations

import json
import logging
import re
from collections.abc import AsyncIterator
from typing import Any

import httpx

from .summarize_settings import summarize_settings

logger = logging.getLogger(__name__)

_JSON_FENCE = re.compile(r"```(?:json)?\s*([\s\S]*?)\s*```", re.IGNORECASE)


def _strip_json_fence(text: str) -> str:
    m = _JSON_FENCE.search(text)
    if m:
        return m.group(1).strip()
    return text.strip()


def _normalize_mindmap_node(raw: Any, depth: int = 0) -> dict[str, Any]:
    if depth > 12:
        return {"label": "…", "children": []}
    if isinstance(raw, str):
        return {"label": raw[:500] or "节点", "children": []}
    if not isinstance(raw, dict):
        return {"label": "节点", "children": []}
    label = raw.get("label") or raw.get("title") or raw.get("name") or "节点"
    label_s = str(label).strip()[:500] or "节点"
    children_raw = raw.get("children") or raw.get("nodes") or []
    child_list: list[dict[str, Any]] = []
    if isinstance(children_raw, list):
        for c in children_raw[:200]:
            child_list.append(_normalize_mindmap_node(c, depth + 1))
    return {"label": label_s, "children": child_list}


def _parse_generation_json(text: str) -> dict[str, Any]:
    raw_txt = _strip_json_fence(text)
    data = json.loads(raw_txt)
    if not isinstance(data, dict):
        raise ValueError("模型返回非对象 JSON")
    summary = data.get("summary")
    if not isinstance(summary, str):
        summary = str(summary or "")
    outline_raw = data.get("outline") or data.get("points") or []
    outline: list[str] = []
    if isinstance(outline_raw, list):
        for x in outline_raw[:80]:
            outline.append(str(x).strip()[:1000])
    elif isinstance(outline_raw, str):
        for line in outline_raw.split("\n"):
            t = line.strip().lstrip("•-*0123456789.").strip()
            if t:
                outline.append(t[:1000])
    mm_raw = data.get("mindmap") or data.get("mind_map") or {}
    mindmap = _normalize_mindmap_node(mm_raw)
    return {"summary": summary.strip(), "outline": outline, "mindmap": mindmap}


def _deepseek_auth_headers() -> dict[str, str]:
    key = (summarize_settings.deepseek_api_key or "").strip()
    if not key:
        raise RuntimeError("未配置 DEEPSEEK_API_KEY，无法调用大模型。")
    return {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }


async def chat_completions(
    messages: list[dict[str, str]],
    *,
    temperature: float = 0.3,
    response_format: dict[str, str] | None = None,
) -> str:
    base = (summarize_settings.deepseek_api_base or "https://api.deepseek.com").rstrip("/")
    model = (summarize_settings.deepseek_model or "deepseek-chat").strip()
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "stream": False,
    }
    if response_format:
        payload["response_format"] = response_format

    client_timeout = httpx.Timeout(180.0, read=180.0)
    async with httpx.AsyncClient(timeout=client_timeout) as client:
        r = await client.post(
            f"{base}/v1/chat/completions",
            headers=_deepseek_auth_headers(),
            json=payload,
        )
        r.raise_for_status()
        body = r.json()
    choices = body.get("choices") if isinstance(body, dict) else None
    if not isinstance(choices, list) or not choices:
        raise RuntimeError("DeepSeek 返回空 choices")
    msg = choices[0].get("message") if isinstance(choices[0], dict) else None
    content = (msg or {}).get("content") if isinstance(msg, dict) else None
    if not isinstance(content, str):
        raise RuntimeError("DeepSeek 返回缺少 content")
    return content


async def stream_text_deltas(messages: list[dict[str, str]], *, temperature: float = 0.4) -> AsyncIterator[str]:
    base = (summarize_settings.deepseek_api_base or "https://api.deepseek.com").rstrip("/")
    model = (summarize_settings.deepseek_model or "deepseek-chat").strip()
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "stream": True,
    }
    client_timeout = httpx.Timeout(180.0, read=180.0)
    async with httpx.AsyncClient(timeout=client_timeout) as client:
        async with client.stream(
            "POST",
            f"{base}/v1/chat/completions",
            headers=_deepseek_auth_headers(),
            json=payload,
        ) as r:
            r.raise_for_status()
            async for line in r.aiter_lines():
                if not line:
                    continue
                if line.startswith("data: "):
                    payload_s = line[6:].strip()
                elif line.strip().startswith("{"):
                    payload_s = line.strip()
                else:
                    continue
                if payload_s == "[DONE]":
                    break
                try:
                    chunk = json.loads(payload_s)
                except json.JSONDecodeError:
                    continue
                choices = chunk.get("choices") if isinstance(chunk, dict) else None
                if not isinstance(choices, list) or not choices:
                    continue
                delta = choices[0].get("delta") if isinstance(choices[0], dict) else None
                if not isinstance(delta, dict):
                    continue
                piece = delta.get("content")
                if isinstance(piece, str) and piece:
                    yield piece


GENERATION_SYSTEM = (
    "你是资深学习教练，根据用户提供的**视频字幕**（带时间戳）生成学习材料。"
    "必须严格基于字幕内容，不得编造视频中未出现的事实。"
    "输出必须是合法 JSON 对象，包含三个键："
    '`summary`（字符串，Markdown，含整体概述、核心要点分段）、'
    '`outline`（字符串数组，5～12 条简短要点）、'
    '`mindmap`（对象：根节点形如 {\\"label\\":\\"主题\\",\\"children\\":[...]}，建议不超过 4 层）。'
    "不要输出 JSON 之外的任何文字。"
)


SUMMARY_STREAM_SYSTEM = (
    "你是学习教练。根据用户提供的带时间戳视频字幕，用**中文 Markdown**输出："
    "1）视频在讲什么（2～4 句）；2）核心知识点（分级列表）；3）适合谁看、如何高效利用。"
    "只依据字幕，不臆造。不要输出 JSON。"
)


STRUCTURE_SYSTEM = (
    "你是学习教练。用户已有一份视频摘要（可能不完整），并附带原始字幕节选。"
    "请输出**唯一**合法 JSON 对象，键为 `outline`（字符串数组 5～12 条）与 "
    '`mindmap`（根对象 {\\"label\\",\\"children\\"}）。内容须与摘要和字幕一致，勿臆造。'
    "不要 Markdown，不要代码围栏，仅 JSON。"
)


async def generate_full_from_transcript(transcript: str, *, truncated: bool) -> dict[str, Any]:
    hint = ""
    if truncated:
        hint = "\n（注意：字幕在长度上已截断，仅依据现有文本总结，可在 summary 末尾简短提示可能不完整。）"
    user = f"下面是视频字幕：\n\n{transcript}{hint}"
    text = await chat_completions(
        [
            {"role": "system", "content": GENERATION_SYSTEM},
            {"role": "user", "content": user},
        ],
        temperature=0.35,
        response_format={"type": "json_object"},
    )
    try:
        return _parse_generation_json(text)
    except (json.JSONDecodeError, ValueError) as e:
        logger.warning("json parse retry: %s", e)
        repair = await chat_completions(
            [
                {"role": "system", "content": "将下列文本整理为合法 JSON，键为 summary, outline, mindmap。"},
                {"role": "user", "content": text[:120_000]},
            ],
            temperature=0.1,
            response_format={"type": "json_object"},
        )
        return _parse_generation_json(repair)


async def generate_outline_mindmap(transcript: str, summary_text: str) -> dict[str, Any]:
    excerpt = transcript[:60_000] if len(transcript) > 60_000 else transcript
    user = (
        f"【已生成的摘要】\n{summary_text[:20_000]}\n\n"
        f"【字幕节选】\n{excerpt}"
    )
    text = await chat_completions(
        [
            {"role": "system", "content": STRUCTURE_SYSTEM},
            {"role": "user", "content": user},
        ],
        temperature=0.25,
        response_format={"type": "json_object"},
    )
    raw_txt = _strip_json_fence(text)
    data = json.loads(raw_txt)
    if not isinstance(data, dict):
        raise ValueError("结构 JSON 非对象")
    outline_raw = data.get("outline") or []
    outline: list[str] = []
    if isinstance(outline_raw, list):
        for x in outline_raw[:80]:
            outline.append(str(x).strip()[:1000])
    mm_raw = data.get("mindmap") or {}
    mindmap = _normalize_mindmap_node(mm_raw)
    return {"outline": outline, "mindmap": mindmap}


CHAT_SYSTEM_PREFIX = (
    "你是学习助手。用户正在观看一段视频，以下为根据**官方字幕**整理的材料。"
    "请仅依据「摘要」与「字幕节选」回答问题；若材料中未提及，请明确说无法从视频中确认，不要编造。"
)


async def chat_about_video(
    summary: str | None,
    transcript: str,
    messages: list[dict[str, str]],
) -> str:
    ctx_parts: list[str] = []
    if summary and summary.strip():
        ctx_parts.append(f"【摘要】\n{summary.strip()[:24_000]}")
    if transcript.strip():
        ctx_parts.append(f"【字幕节选】\n{transcript.strip()[:48_000]}")
    context = "\n\n".join(ctx_parts) if ctx_parts else "（无字幕上下文）"
    sys_msg = f"{CHAT_SYSTEM_PREFIX}\n\n{context}"
    to_send = [{"role": "system", "content": sys_msg}]
    for m in messages[-24:]:
        role = m.get("role")
        content = m.get("content")
        if role in ("user", "assistant") and isinstance(content, str) and content.strip():
            to_send.append({"role": role, "content": content.strip()[:12000]})
    text = await chat_completions(to_send, temperature=0.4)
    return text.strip()
