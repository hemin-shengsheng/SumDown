from __future__ import annotations

import base64
import hashlib
import json
import logging
import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import requests

from .config import settings
from .ytdlp_service import DownloadResult, build_display_filename, ffmpeg_executable_path


logger = logging.getLogger(__name__)

# NOTE: Adapted from the MIT project `rathodpratham-dev/douyin_video_downloader`
# (https://github.com/rathodpratham-dev/douyin_video_downloader). Adjusted to fit this
# backend's resolve/download API and job-file naming/cleanup behavior.

DEFAULT_HEADERS: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/json,*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "Connection": "keep-alive",
    "Referer": "https://www.douyin.com/",
}

MOBILE_SHARE_HEADERS: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 "
        "Mobile/15E148 Safari/604.1"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Referer": "https://www.douyin.com/",
}


class DouyinDownloaderError(Exception):
    """Base class for expected downloader errors."""


class InvalidDouyinURLError(DouyinDownloaderError):
    pass


class LinkResolutionError(DouyinDownloaderError):
    pass


class VideoIdExtractionError(DouyinDownloaderError):
    pass


class DouyinAPIError(DouyinDownloaderError):
    pass


class DownloadFailedError(DouyinDownloaderError):
    pass


class ContentTypeValidationError(DouyinDownloaderError):
    pass


URL_PATTERN = re.compile(r"https?://[^\s]+", re.IGNORECASE)


def is_douyin_url(url: str) -> bool:
    host = urlparse(url).hostname or ""
    host = host.lower().strip(".")
    # Examples: v.douyin.com, www.douyin.com, douyin.com, www.iesdouyin.com, iesdouyin.com
    return host.endswith("douyin.com") or host.endswith("iesdouyin.com")


def extract_first_url(text: str) -> str:
    match = URL_PATTERN.search(text or "")
    if not match:
        raise InvalidDouyinURLError("URL 里未找到有效链接")
    candidate = match.group(0).strip().strip('"').strip("'")
    return candidate.rstrip(").,;!?")


def extract_video_id(url: str) -> str:
    """Extract Douyin video ID from URL path or query parameters."""
    parsed = urlparse(url)
    query = parse_qs(parsed.query)

    for key in ("modal_id", "item_ids", "group_id", "aweme_id"):
        values = query.get(key)
        if not values:
            continue
        match = re.search(r"(\d{8,24})", values[0])
        if match:
            return match.group(1)

    for pattern in (r"/video/(\d{8,24})", r"/note/(\d{8,24})", r"/(\d{8,24})(?:/|$)"):
        match = re.search(pattern, parsed.path)
        if match:
            return match.group(1)

    fallback = re.search(r"(?<!\d)(\d{8,24})(?!\d)", url)
    if fallback:
        return fallback.group(1)

    raise VideoIdExtractionError("无法从 URL 提取 Douyin 视频 ID")


RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


@dataclass(frozen=True, slots=True)
class MediaTarget:
    url: str
    expected_content_prefixes: tuple[str, ...]
    extension: str


class _DouyinAPIClient:
    API_URL = "https://www.iesdouyin.com/web/api/v2/aweme/iteminfo/"

    def __init__(
        self,
        *,
        timeout: tuple[int, int],
        max_retries: int,
        backoff_factor: float,
    ) -> None:
        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff_factor = backoff_factor

        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)

    def close(self) -> None:
        self.session.close()

    def resolve_redirect_url(self, share_url: str) -> str:
        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                response = self.session.get(
                    share_url,
                    timeout=self.timeout,
                    allow_redirects=True,
                    headers=DEFAULT_HEADERS,
                )
                response.raise_for_status()
                if not response.url:
                    raise LinkResolutionError("跳转后的 URL 为空")
                return response.url
            except requests.RequestException as exc:
                last_error = exc
                if attempt == self.max_retries:
                    break
                sleep_seconds = self.backoff_factor * (2 ** (attempt - 1))
                time.sleep(sleep_seconds)
        raise LinkResolutionError("无法解析 Douyin 分享链接") from last_error

    def _get_json_with_retry(self, url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                response = self.session.get(url, params=params, timeout=self.timeout)
                if response.status_code in RETRYABLE_STATUS_CODES:
                    raise requests.HTTPError(f"Retryable HTTP {response.status_code}", response=response)
                response.raise_for_status()
                if not response.content:
                    raise ValueError("API 响应为空")
                return response.json()
            except (requests.RequestException, ValueError) as exc:
                last_error = exc
                if attempt == self.max_retries:
                    break
                sleep_seconds = self.backoff_factor * (2 ** (attempt - 1))
                time.sleep(sleep_seconds)
        raise DouyinAPIError("获取 Douyin 元数据失败") from last_error

    def fetch_item_info(self, video_id: str, resolved_url: str) -> dict[str, Any]:
        """Fetch item info from public API; if unavailable, fallback to share page parsing."""
        params = {"item_ids": video_id}
        try:
            data = self._get_json_with_retry(self.API_URL, params=params)
            if data.get("status_code") not in (0, None):
                raise DouyinAPIError(f"API 返回非 0 status_code: {data.get('status_code')}")
            item_list = data.get("item_list") or []
            if item_list and isinstance(item_list[0], dict):
                return item_list[0]
            raise DouyinAPIError("API 响应里未找到 item_list")
        except DouyinAPIError:
            # Public API sometimes returns empty / invalid json; fall back to share page parsing.
            return self.fetch_item_info_from_share_page(video_id=video_id, resolved_url=resolved_url)

    def fetch_item_info_from_share_page(self, video_id: str, resolved_url: str) -> dict[str, Any]:
        parsed = urlparse(resolved_url)
        if parsed.netloc and "iesdouyin.com" in parsed.netloc:
            share_url = resolved_url
        else:
            share_url = f"https://www.iesdouyin.com/share/video/{video_id}/"

        html = self._get_share_page_html(share_url)
        router_data = self._extract_router_data_json(html)
        if not router_data:
            raise DouyinAPIError("无法从分享页提取 window._ROUTER_DATA")
        item_info = self._extract_item_info_from_router_data(router_data)
        if not item_info:
            raise DouyinAPIError("无法从 router data 提取 item metadata")
        return item_info

    def _get_share_page_html(self, share_url: str) -> str:
        response = self.session.get(share_url, headers=MOBILE_SHARE_HEADERS, timeout=self.timeout)
        response.raise_for_status()
        html = response.text or ""

        # Douyin may return a JS WAF challenge first.
        if self._is_waf_challenge_page(html):
            solved = self._solve_and_set_waf_cookie(html=html, page_url=share_url)
            if solved:
                response = self.session.get(share_url, headers=MOBILE_SHARE_HEADERS, timeout=self.timeout)
                response.raise_for_status()
                html = response.text or ""
        return html

    @staticmethod
    def _is_waf_challenge_page(html: str) -> bool:
        return "Please wait..." in html and "wci=" in html and "cs=" in html

    def _solve_and_set_waf_cookie(self, html: str, page_url: str) -> bool:
        match = re.search(r'wci="([^"]+)"\s*,\s*cs="([^"]+)"', html)
        if not match:
            return False
        cookie_name, challenge_blob = match.groups()

        try:
            challenge_data = json.loads(self._decode_urlsafe_b64(challenge_blob).decode("utf-8"))
            prefix = self._decode_urlsafe_b64(challenge_data["v"]["a"])
            expected_digest = self._decode_urlsafe_b64(challenge_data["v"]["c"]).hex()
        except (KeyError, ValueError, TypeError):
            return False

        # Candidate range is small enough for a best-effort solve.
        solved_value: int | None = None
        for candidate in range(1_000_001):
            digest = hashlib.sha256(prefix + str(candidate).encode("utf-8")).hexdigest()
            if digest == expected_digest:
                solved_value = candidate
                break
        if solved_value is None:
            return False

        challenge_data["d"] = base64.b64encode(str(solved_value).encode("utf-8")).decode("utf-8")
        cookie_value = base64.b64encode(
            json.dumps(challenge_data, separators=(",", ":")).encode("utf-8")
        ).decode("utf-8")

        domain = urlparse(page_url).hostname or "www.iesdouyin.com"
        self.session.cookies.set(cookie_name, cookie_value, domain=domain, path="/")
        return True

    @staticmethod
    def _decode_urlsafe_b64(value: str) -> bytes:
        normalized = value.replace("-", "+").replace("_", "/")
        normalized += "=" * (-len(normalized) % 4)
        return base64.b64decode(normalized)

    @staticmethod
    def _extract_router_data_json(html: str) -> dict[str, Any]:
        marker = "window._ROUTER_DATA = "
        start = html.find(marker)
        if start < 0:
            return {}

        index = start + len(marker)
        while index < len(html) and html[index].isspace():
            index += 1
        if index >= len(html) or html[index] != "{":
            return {}

        depth = 0
        in_string = False
        escaped = False

        for cursor in range(index, len(html)):
            char = html[cursor]
            if in_string:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    in_string = False
                continue

            if char == '"':
                in_string = True
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    payload = html[index : cursor + 1]
                    try:
                        return json.loads(payload)
                    except ValueError:
                        return {}
        return {}

    @staticmethod
    def _extract_item_info_from_router_data(router_data: dict[str, Any]) -> dict[str, Any]:
        loader_data = router_data.get("loaderData", {})
        if not isinstance(loader_data, dict):
            return {}
        for node in loader_data.values():
            if not isinstance(node, dict):
                continue
            video_info_res = node.get("videoInfoRes", {})
            if not isinstance(video_info_res, dict):
                continue
            item_list = video_info_res.get("item_list", [])
            if item_list and isinstance(item_list[0], dict):
                return item_list[0]
        return {}

    @staticmethod
    def _pick_duration(item_info: dict[str, Any]) -> int | None:
        # The structure varies slightly. Best-effort extraction.
        v = item_info.get("video", {}) or {}
        for k in ("duration", "video_duration", "duration_sec"):
            if isinstance(v, dict) and v.get(k) is not None:
                try:
                    return int(v.get(k))
                except (TypeError, ValueError):
                    return None
            if item_info.get(k) is not None:
                try:
                    return int(item_info.get(k))
                except (TypeError, ValueError):
                    return None
        return None

    @staticmethod
    def _pick_thumbnail(item_info: dict[str, Any]) -> str | None:
        video_meta = item_info.get("video", {}) or {}
        for key in ("cover", "origin_cover", "dynamic_cover"):
            if not isinstance(video_meta, dict):
                continue
            cover_urls = video_meta.get(key, {}).get("url_list", [])
            if cover_urls:
                return str(cover_urls[0]).strip()
        return None

    @staticmethod
    def _pick_title(item_info: dict[str, Any], fallback: str) -> str:
        title = item_info.get("desc")
        if isinstance(title, str) and title.strip():
            return title.strip()
        return fallback

    @staticmethod
    def _select_media_target(item_info: dict[str, Any], mode: str) -> MediaTarget:
        if mode == "video":
            play_urls = (
                item_info.get("video", {})
                .get("play_addr", {})
                .get("url_list", [])
            )
            if not play_urls:
                raise DouyinAPIError("未找到视频播放地址")
            clean_url = str(play_urls[0]).replace("playwm", "play")
            return MediaTarget(clean_url, ("video/",), ".mp4")

        if mode == "audio":
            music = item_info.get("music", {}) or {}
            audio_urls = music.get("play_url", {}).get("url_list", [])
            if not audio_urls:
                raise DouyinAPIError("未找到音频播放地址")
            return MediaTarget(str(audio_urls[0]), ("audio/",), ".mp3")

        raise ValueError(f"Unsupported mode: {mode}")

    def _validate_content_type(self, content_type: str, expected_prefixes: tuple[str, ...]) -> None:
        normalized = (content_type or "").split(";", maxsplit=1)[0].strip().lower()
        if not normalized:
            raise ContentTypeValidationError("响应头 Content-Type 为空")
        if any(normalized.startswith(prefix) for prefix in expected_prefixes):
            return
        raise ContentTypeValidationError(f"Content-Type 不符合预期: {content_type!r}")

    def download_media_file(
        self,
        *,
        file_url: str,
        target_path: Path,
        expected_content_prefixes: tuple[str, ...],
        show_progress: bool = False,
        chunk_size: int = 64 * 1024,
    ) -> None:
        target_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = target_path.with_suffix(f"{target_path.suffix}.part")

        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                with self.session.get(
                    file_url,
                    stream=True,
                    timeout=self.timeout,
                    allow_redirects=True,
                ) as response:
                    if response.status_code in RETRYABLE_STATUS_CODES:
                        raise requests.HTTPError(
                            f"Retryable HTTP {response.status_code}", response=response
                        )
                    response.raise_for_status()
                    self._validate_content_type(
                        content_type=response.headers.get("Content-Type", ""),
                        expected_prefixes=expected_content_prefixes,
                    )

                    total_size = int(response.headers.get("Content-Length") or 0)
                    downloaded_size = 0
                    last_percent = -1

                    with temp_path.open("wb") as file_obj:
                        for chunk in response.iter_content(chunk_size=chunk_size):
                            if not chunk:
                                continue
                            file_obj.write(chunk)
                            downloaded_size += len(chunk)

                            if show_progress and total_size > 0:
                                percent = int(downloaded_size * 100 / total_size)
                                if percent != last_percent:
                                    last_percent = percent

                temp_path.replace(target_path)
                return
            except ContentTypeValidationError:
                if temp_path.exists():
                    temp_path.unlink(missing_ok=True)
                raise
            except (requests.RequestException, OSError) as exc:
                last_error = exc
                if temp_path.exists():
                    temp_path.unlink(missing_ok=True)
                if attempt == self.max_retries:
                    break
                sleep_seconds = self.backoff_factor * (2 ** (attempt - 1))
                time.sleep(sleep_seconds)
        raise DownloadFailedError(f"下载失败: {file_url}") from last_error


def _extract_audio_with_ffmpeg(video_path: Path, audio_out_path: Path) -> None:
    exe = ffmpeg_executable_path()
    if not exe:
        raise DouyinAPIError("未检测到 ffmpeg，无法把视频抽取为音频")
    audio_out_path.parent.mkdir(parents=True, exist_ok=True)
    # -vn: drop video, keep audio only.
    subprocess.run(
        [
            exe,
            "-y",
            "-i",
            str(video_path),
            "-vn",
            "-acodec",
            "aac",
            "-b:a",
            "192k",
            str(audio_out_path),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def resolve_douyin_metadata(url: str) -> dict[str, Any]:
    if not is_douyin_url(url):
        raise InvalidDouyinURLError("不是 Douyin 链接")

    share_input = extract_first_url(url)
    timeout = (10, settings.ytdlp_socket_timeout)
    client = _DouyinAPIClient(timeout=timeout, max_retries=3, backoff_factor=1.0)
    try:
        resolved_url = client.resolve_redirect_url(share_input)
        video_id = extract_video_id(resolved_url)
        item_info = client.fetch_item_info(video_id=video_id, resolved_url=resolved_url)

        title = client._pick_title(item_info, fallback=f"douyin_{video_id}")
        thumbnail = client._pick_thumbnail(item_info)
        duration = client._pick_duration(item_info)

        return {
            "id": video_id,
            "title": title,
            "thumbnail": thumbnail,
            "description": None,
            "duration": duration,
            "webpage_url": resolved_url,
            "quality_tiers": [{"id": "best", "label": "最佳可用（不限制高度）"}],
            "formats": [],
            "extractor": "douyin",
        }
    finally:
        client.close()


def download_douyin_to_path(
    url: str,
    out_dir: Path,
    basename: str,
    *,
    media_mode: str,
    quality: str | None = None,  # kept for API compatibility; Douyin currently downloads the best/no-watermark target
) -> DownloadResult:
    if not is_douyin_url(url):
        raise InvalidDouyinURLError("不是 Douyin 链接")

    mode = (media_mode or "merge").strip().lower()
    if mode in ("merge", "video_only"):
        target_mode = "video"
    elif mode == "audio_only":
        target_mode = "audio"
    else:
        # Unknown/unsupported modes fall back to video.
        target_mode = "video"

    share_input = extract_first_url(url)
    timeout = (10, settings.ytdlp_socket_timeout)
    client = _DouyinAPIClient(timeout=timeout, max_retries=3, backoff_factor=1.0)
    try:
        resolved_url = client.resolve_redirect_url(share_input)
        video_id = extract_video_id(resolved_url)
        item_info = client.fetch_item_info(video_id=video_id, resolved_url=resolved_url)

        title = client._pick_title(item_info, fallback=f"douyin_{video_id}")

        out_dir.mkdir(parents=True, exist_ok=True)

        if target_mode == "audio":
            try:
                media_target = client._select_media_target(item_info, target_mode)
                target_path = out_dir / f"{basename}{media_target.extension}"
                client.download_media_file(
                    file_url=media_target.url,
                    target_path=target_path,
                    expected_content_prefixes=media_target.expected_content_prefixes,
                    show_progress=False,
                )
            except DouyinAPIError:
                # Some Douyin items don't expose a direct audio URL.
                # Fallback: download the no-watermark video and extract audio via ffmpeg.
                video_target = client._select_media_target(item_info, "video")
                temp_video_path = out_dir / f"{basename}{video_target.extension}"
                client.download_media_file(
                    file_url=video_target.url,
                    target_path=temp_video_path,
                    expected_content_prefixes=video_target.expected_content_prefixes,
                    show_progress=False,
                )
                target_path = out_dir / f"{basename}.m4a"
                try:
                    _extract_audio_with_ffmpeg(temp_video_path, target_path)
                finally:
                    temp_video_path.unlink(missing_ok=True)
        else:
            media_target = client._select_media_target(item_info, target_mode)
            target_path = out_dir / f"{basename}{media_target.extension}"
            client.download_media_file(
                file_url=media_target.url,
                target_path=target_path,
                expected_content_prefixes=media_target.expected_content_prefixes,
                show_progress=False,
            )

        # Size guard, consistent with yt-dlp implementation.
        if target_path.stat().st_size > settings.max_download_bytes:
            target_path.unlink(missing_ok=True)
            raise RuntimeError("文件超过允许的最大大小")

        display = build_display_filename(title, target_path.suffix, basename)
        return DownloadResult(path=target_path, display_filename=display)
    finally:
        client.close()

