from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal
from urllib.parse import parse_qs, urlparse

import httpx
import yt_dlp

from .summarize_settings import summarize_settings
from .transcript_cookies import bilibili_cookie_header_from_file
from .ytdlp_service import base_opts

logger = logging.getLogger(__name__)

TranscriptSource = Literal["bilibili_api", "bilibili_danmaku", "ytdlp", "client"]


@dataclass
class TranscriptResult:
    segments: list[dict[str, Any]]
    """{\"start\": float, \"end\": float, \"text\": str}"""

    source: TranscriptSource
    language: str | None
    title: str | None
    webpage_url: str | None
    duration: float | None
    truncated: bool = False


BVID_RE = re.compile(r"\b(BV[A-Za-z0-9]{10})\b", re.IGNORECASE)

HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Referer": "https://www.bilibili.com",
}


def _page_index_from_url(url: str) -> int:
    try:
        q = parse_qs(urlparse(url).query)
        raw = (q.get("p") or ["1"])[0]
        p = int(raw)
        return max(1, p)
    except (ValueError, TypeError):
        return 1


def _parse_subtitle_json(raw: dict[str, Any] | list[Any]) -> list[dict[str, float | str]]:
    body = None
    if isinstance(raw, dict):
        body = raw.get("body")
    if not isinstance(body, list):
        return []
    out: list[dict[str, float | str]] = []
    for item in body:
        if not isinstance(item, dict):
            continue
        try:
            start = float(item.get("from", 0))
        except (TypeError, ValueError):
            start = 0.0
        try:
            end = float(item.get("to", 0))
        except (TypeError, ValueError):
            end = start
        content = item.get("content")
        if content is None:
            seg = item.get("segment")
            if isinstance(seg, list) and seg:
                content = "".join(
                    str(s.get("utf8", s) if isinstance(s, dict) else s) for s in seg if s is not None
                )
        text = str(content or "").strip()
        if not text:
            continue
        if end <= start:
            end = start + 0.5
        out.append({"start": start, "end": end, "text": text})
    return out


_VTT_TS = re.compile(
    r"(\d{2}):(\d{2}):(\d{2})[.,](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[.,](\d{3})",
)


def _vtt_ts_to_seconds(h: str, m: str, s: str, ms: str) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0


def _parse_vtt(text: str) -> list[dict[str, float | str]]:
    lines = text.replace("\r\n", "\n").split("\n")
    out: list[dict[str, float | str]] = []
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        mcue = _VTT_TS.match(line)
        if mcue:
            start = _vtt_ts_to_seconds(mcue.group(1), mcue.group(2), mcue.group(3), mcue.group(4))
            end = _vtt_ts_to_seconds(mcue.group(5), mcue.group(6), mcue.group(7), mcue.group(8))
            buf: list[str] = []
            i += 1
            while i < len(lines) and lines[i].strip() and not _VTT_TS.match(lines[i].strip()):
                t = lines[i].strip()
                if not t.startswith(("NOTE", "STYLE", "REGION")):
                    buf.append(t)
                i += 1
            body = " ".join(buf).strip()
            if body:
                out.append({"start": start, "end": end, "text": body})
            continue
        i += 1
    return out


def _parse_subtitle_bytes(content: bytes, ext_hint: str | None) -> list[dict[str, float | str]]:
    text = content.decode("utf-8", errors="replace")
    low = (ext_hint or "").lower()
    if low in ("json", "json3") or text.strip().startswith("{"):
        try:
            data = json.loads(text)
            if isinstance(data, dict) and isinstance(data.get("body"), list):
                return _parse_subtitle_json(data)
        except json.JSONDecodeError:
            pass
    if "WEBVTT" in text[:200].upper() or low in ("vtt", "srv1", "srv2", "srv3"):
        return _parse_vtt(text)
    try:
        data = json.loads(text)
        return _parse_subtitle_json(data)
    except json.JSONDecodeError:
        return _parse_vtt(text)


def _pick_bilibili_subtitle_entry(entries: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not entries:
        return None
    lang_rank = (
        "zh-CN",
        "zh-Hans",
        "zh_hans",
        "ai-zh",
        "zh",
        "zh-TW",
        "zh-Hant",
        "en",
        "en-US",
    )
    by_lan: dict[str, dict[str, Any]] = {}
    for e in entries:
        if not isinstance(e, dict):
            continue
        lan = str(e.get("lan") or e.get("lang") or "").strip()
        if lan:
            by_lan[lan] = e
    for want in lang_rank:
        if want in by_lan:
            return by_lan[want]
    return entries[0] if isinstance(entries[0], dict) else None


_SUB_LANG_ORDER = (
    "zh-Hans",
    "zh-CN",
    "zh-hans",
    "zh-TW",
    "zh-Hant",
    "zh-HK",
    "zh",
    "en-US",
    "en",
    "en-GB",
    "ja",
    "ko",
)


def _pick_lang_keys(subs: dict[str, Any], auto: dict[str, Any]) -> tuple[str, list[dict[str, Any]]] | None:
    """Prefer manual subtitles over automatic."""
    for pool_name, pool in (("manual", subs), ("auto", auto)):
        if not isinstance(pool, dict):
            continue
        for lang in _SUB_LANG_ORDER:
            lst = pool.get(lang)
            if isinstance(lst, list) and lst:
                if isinstance(lst[0], dict):
                    return lang, lst
        for lang, lst in pool.items():
            if isinstance(lst, list) and lst and isinstance(lst[0], dict):
                return str(lang), lst
    return None


def _subtitle_entry_url(entry: dict[str, Any]) -> tuple[str, str] | None:
    ext = str(entry.get("ext") or "")
    url = entry.get("url")
    if isinstance(url, str) and url.startswith("http"):
        return url, ext
    return None


def fetch_subtitles_ytdlp(url: str) -> TranscriptResult:
    opts: dict[str, Any] = {**base_opts(), "skip_download": True}
    cf = (summarize_settings.ytdlp_cookiefile or "").strip()
    if cf:
        p = Path(cf).expanduser()
        if p.is_file():
            opts["cookiefile"] = str(p)
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)

    if not isinstance(info, dict):
        raise ValueError("无法解析视频信息")

    subtitles = info.get("subtitles") if isinstance(info.get("subtitles"), dict) else {}
    automatic = info.get("automatic_captions") if isinstance(info.get("automatic_captions"), dict) else {}

    picked = _pick_lang_keys(subtitles, automatic)
    if not picked:
        raise ValueError("未发现任何可用字幕或自动字幕（本期不支持语音识别）。")

    lang, entries = picked
    ext_pref = ("json3", "srv3", "srv2", "srv1", "vtt", "ttml", "srt")
    chosen: tuple[str, str, str] | None = None
    for pref in ext_pref:
        for ent in entries:
            if not isinstance(ent, dict):
                continue
            if str(ent.get("ext") or "").lower() == pref:
                u = ent.get("url")
                if isinstance(u, str) and u.startswith("http"):
                    chosen = (u, str(ent.get("ext") or pref), lang)
                    break
        if chosen:
            break
    if not chosen:
        for ent in entries:
            if not isinstance(ent, dict):
                continue
            pair = _subtitle_entry_url(ent)
            if pair:
                chosen = (pair[0], pair[1], lang)
                break

    if not chosen:
        raise ValueError("字幕条目缺少可下载地址")

    sub_url, ext, lang_code = chosen
    with httpx.Client(timeout=60.0, follow_redirects=True, headers=HTTP_HEADERS) as client:
        try:
            r = client.get(sub_url)
            r.raise_for_status()
        except httpx.HTTPError as e:
            raise ValueError(f"下载字幕失败: {e}") from e
        segments = _parse_subtitle_bytes(r.content, ext)

    if not segments:
        raise ValueError("字幕格式无法解析或内容为空")

    title = info.get("title")
    wurl = info.get("webpage_url") or info.get("url") or url
    dur = info.get("duration")
    try:
        dur_f = float(dur) if dur is not None else None
    except (TypeError, ValueError):
        dur_f = None

    return TranscriptResult(
        segments=segments,
        source="ytdlp",
        language=lang_code,
        title=str(title) if title else None,
        webpage_url=str(wurl) if wurl else None,
        duration=dur_f,
    )


def _cookie_header_for_bilibili() -> str | None:
    cf = (summarize_settings.ytdlp_cookiefile or "").strip()
    if not cf:
        return None
    return bilibili_cookie_header_from_file(cf)


def get_transcript(url: str) -> TranscriptResult:
    cookie_header = _cookie_header_for_bilibili()
    if BVID_RE.search(url):
        from .subtitle_extractor import BilibiliSubtitleExtractor

        return BilibiliSubtitleExtractor().extract(url, cookie_header=cookie_header)
    return fetch_subtitles_ytdlp(url)


def segments_to_prompt_text(segments: list[dict[str, Any]], max_chars: int = 120_000) -> tuple[str, bool]:
    lines: list[str] = []
    total = 0
    truncated = False
    for s in segments:
        start = float(s.get("start", 0))
        end = float(s.get("end", 0))
        text = str(s.get("text", "")).strip()
        if not text:
            continue
        m, ss = divmod(int(start), 60)
        h, mm = divmod(m, 60)
        stamp = f"{h:d}:{mm:02d}:{ss:02d}" if h else f"{mm:d}:{ss:02d}"
        line = f"[{stamp}] {text}"
        if total + len(line) + 1 > max_chars:
            truncated = True
            break
        lines.append(line)
        total += len(line) + 1
    return "\n".join(lines), truncated
