"""从 Netscape cookies.txt 提取 B 站请求用的 Cookie 头（供字幕接口与 yt-dlp 共用路径）。"""

from __future__ import annotations

import logging
from http.cookiejar import MozillaCookieJar
from pathlib import Path

logger = logging.getLogger(__name__)


def bilibili_cookie_header_from_file(cookiefile: str) -> str | None:
    """
    读取浏览器导出的 Netscape 格式 cookies.txt，拼出适用于 *.bilibili.com 的 Cookie 头。
    失败时返回 None（不抛异常，由调用方决定是否降级）。
    """
    path = Path(cookiefile).expanduser()
    if not path.is_file():
        return None
    try:
        jar = MozillaCookieJar()
        jar.load(str(path), ignore_discard=True, ignore_expires=True)
    except OSError as e:
        logger.debug("cookie file read failed: %s", e)
        return None
    except Exception as e:
        logger.debug("cookie jar load failed: %s", e)
        return None

    parts: list[str] = []
    for c in jar:
        dom = (c.domain or "").lstrip(".").lower()
        if dom == "bilibili.com" or dom.endswith(".bilibili.com"):
            parts.append(f"{c.name}={c.value}")
    if not parts:
        return None
    return "; ".join(parts)
