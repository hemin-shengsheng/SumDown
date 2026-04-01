"""
B 站公开弹幕 XML（无需登录）。

参考社区常用接口：`https://comment.bilibili.com/{cid}.xml`
单页约 1000 条，足够支撑摘要；与 protobuf 全量弹幕相比更轻量、仅依赖标准库 XML。
"""

from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from typing import Any

import httpx

logger = logging.getLogger(__name__)

HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Referer": "https://www.bilibili.com",
}


def fetch_danmaku_xml_raw(cid: int, *, client: httpx.Client | None = None) -> bytes:
    url = f"https://comment.bilibili.com/{cid}.xml"
    close = False
    if client is None:
        client = httpx.Client(timeout=30.0, follow_redirects=True, headers=HTTP_HEADERS)
        close = True
    try:
        r = client.get(url)
        r.raise_for_status()
        return r.content
    finally:
        if close:
            client.close()


def parse_danmaku_xml_to_rows(content: bytes) -> list[tuple[float, str]]:
    """解析 `<d p="秒,...">文本</d>`，返回 (时间秒, 文本) 列表。"""
    rows: list[tuple[float, str]] = []
    try:
        root = ET.fromstring(content)
    except ET.ParseError as e:
        logger.debug("danmaku xml parse error: %s", e)
        return []
    for el in root.iter("d"):
        p = el.get("p")
        if not p:
            continue
        try:
            t_sec = float(str(p).split(",")[0])
        except (ValueError, IndexError):
            continue
        txt = (el.text or "").strip()
        if txt:
            rows.append((t_sec, txt))
    rows.sort(key=lambda x: x[0])
    return rows


def bucket_rows_to_segments(
    rows: list[tuple[float, str]],
    *,
    window_sec: float = 14.0,
) -> list[dict[str, Any]]:
    """
    将弹幕按时间窗合并为「伪字幕」段落，降低噪声、便于 LLM 阅读。
    """
    if not rows:
        return []
    out: list[dict[str, Any]] = []
    bucket_start = rows[0][0]
    bucket_texts: list[str] = []
    last_t = bucket_start

    def flush(end_t: float) -> None:
        nonlocal bucket_start, bucket_texts, last_t
        if not bucket_texts:
            return
        text = " ".join(bucket_texts).strip()
        if text:
            out.append(
                {
                    "start": bucket_start,
                    "end": max(end_t, bucket_start + 0.5),
                    "text": text,
                }
            )
        bucket_texts = []

    for t, txt in rows:
        if t - bucket_start > window_sec and bucket_texts:
            flush(t)
            bucket_start = t
        if not bucket_texts:
            bucket_start = t
        bucket_texts.append(txt)
        last_t = t
    flush(last_t + 1.0)
    return out
