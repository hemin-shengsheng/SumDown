"""
从视频 URL 提取可用于总结的文本时间轴。

定义 SubtitleExtractor 协议；B 站实现为 BilibiliSubtitleExtractor：
- 优先 player 官方字幕；
- 无字幕或需登录时，使用公开弹幕 XML（无需用户 Cookie）。

可选 Cookie 仅增强官方字幕获取，不配置仍可生成总结（基于弹幕）。
"""

from __future__ import annotations

import logging
from typing import Protocol, runtime_checkable

import httpx

from .bilibili_danmaku import (
    HTTP_HEADERS as DM_HEADERS,
    bucket_rows_to_segments,
    fetch_danmaku_xml_raw,
    parse_danmaku_xml_to_rows,
)
from .transcript_service import (
    BVID_RE,
    TranscriptResult,
    _page_index_from_url,
    _parse_subtitle_bytes,
    _pick_bilibili_subtitle_entry,
)

logger = logging.getLogger(__name__)


@runtime_checkable
class SubtitleExtractor(Protocol):
    def supports(self, url: str) -> bool: ...

    def extract(self, url: str, *, cookie_header: str | None = None) -> TranscriptResult: ...


class BilibiliSubtitleExtractor:
    """B 站：官方字幕优先，失败则弹幕 XML（公开接口）。"""

    def supports(self, url: str) -> bool:
        return bool(BVID_RE.search(url))

    def extract(self, url: str, *, cookie_header: str | None = None) -> TranscriptResult:
        m = BVID_RE.search(url)
        if not m:
            raise ValueError("不是有效的 B 站 BV 链接")
        bvid = m.group(1)
        page_idx = _page_index_from_url(url) - 1

        req_headers = dict(DM_HEADERS)
        if cookie_header:
            req_headers["Cookie"] = cookie_header

        with httpx.Client(timeout=30.0, follow_redirects=True, headers=req_headers) as client:
            meta = self._view_meta(client, bvid, page_idx)
            if meta is None:
                raise ValueError("无法解析 B 站稿件信息（请检查链接或稍后再试）。")

            official = self._fetch_official_if_any(client, bvid, meta)
            if official is not None and official.segments:
                return official

            cid = meta["cid"]
            raw = fetch_danmaku_xml_raw(cid, client=client)
            rows = parse_danmaku_xml_to_rows(raw)
            segments = bucket_rows_to_segments(rows, window_sec=14.0)
            if not segments:
                raise ValueError(
                    "该视频暂无可用官方字幕，且弹幕为空或无法解析；"
                    "可换其他稿件或稍后重试。"
                )

            title = meta.get("title")
            duration = meta.get("duration")
            try:
                dur_f = float(duration) if duration is not None else None
            except (TypeError, ValueError):
                dur_f = None

            return TranscriptResult(
                segments=segments,
                source="bilibili_danmaku",
                language="zh (danmaku)",
                title=str(title) if title else None,
                webpage_url=f"https://www.bilibili.com/video/{bvid}",
                duration=dur_f,
            )

    def _view_meta(self, client: httpx.Client, bvid: str, page_idx: int) -> dict | None:
        try:
            rv = client.get("https://api.bilibili.com/x/web-interface/view", params={"bvid": bvid})
            rv.raise_for_status()
            jv = rv.json()
        except (httpx.HTTPError, ValueError, KeyError) as e:
            logger.debug("bilibili view: %s", e)
            return None
        if jv.get("code") != 0:
            return None
        data = jv.get("data") or {}
        pages = data.get("pages") if isinstance(data.get("pages"), list) else []
        cid: int | None = None
        if pages and 0 <= page_idx < len(pages):
            p0 = pages[page_idx]
            if isinstance(p0, dict) and p0.get("cid") is not None:
                try:
                    cid = int(p0["cid"])
                except (TypeError, ValueError):
                    cid = None
        if cid is None and data.get("cid") is not None:
            try:
                cid = int(data["cid"])
            except (TypeError, ValueError):
                cid = None
        if cid is None:
            return None
        return {
            "cid": cid,
            "title": data.get("title"),
            "duration": data.get("duration"),
        }

    def _fetch_official_if_any(
        self,
        client: httpx.Client,
        bvid: str,
        meta: dict,
    ) -> TranscriptResult | None:
        cid = meta["cid"]
        try:
            rp = client.get(
                "https://api.bilibili.com/x/player/v2",
                params={"bvid": bvid, "cid": cid},
            )
            rp.raise_for_status()
            jp = rp.json()
        except (httpx.HTTPError, ValueError) as e:
            logger.debug("bilibili player v2: %s", e)
            return None
        if jp.get("code") != 0:
            return None
        pdata = jp.get("data") if isinstance(jp.get("data"), dict) else {}
        sub_info = (pdata.get("subtitle") or {}) if isinstance(pdata.get("subtitle"), dict) else {}
        subs_list = sub_info.get("subtitles") if isinstance(sub_info.get("subtitles"), list) else []
        entry = _pick_bilibili_subtitle_entry([x for x in subs_list if isinstance(x, dict)])
        if not entry:
            return None
        sub_url = entry.get("subtitle_url") or entry.get("url")
        if not sub_url or not isinstance(sub_url, str):
            return None
        try:
            rs = client.get(sub_url.strip(), headers=DM_HEADERS)
            rs.raise_for_status()
        except httpx.HTTPError as e:
            logger.debug("subtitle file: %s", e)
            return None
        ext = str(entry.get("type") or "") if isinstance(entry.get("type"), str) else None
        segments = _parse_subtitle_bytes(rs.content, ext)
        if not segments:
            return None
        title = meta.get("title")
        duration = meta.get("duration")
        try:
            dur_f = float(duration) if duration is not None else None
        except (TypeError, ValueError):
            dur_f = None
        return TranscriptResult(
            segments=segments,
            source="bilibili_api",
            language=str(entry.get("lan") or entry.get("lan_doc") or "") or None,
            title=str(title) if title else None,
            webpage_url=f"https://www.bilibili.com/video/{bvid}",
            duration=dur_f,
        )
