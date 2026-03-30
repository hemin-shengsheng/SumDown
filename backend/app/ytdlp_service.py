from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import yt_dlp

from .config import settings

DESCRIPTION_MAX_LEN = 4000

# B 站等为 DASH 分轨：默认「最佳视频 + 最佳音频」再回退单文件
DEFAULT_MERGE_FORMAT = "bestvideo*+bestaudio/bestvideo+bestaudio/bv*+ba/best/b"

# 未安装 ffmpeg 时无法合并 DASH，回退为「单文件且同时含画面+声音」（画质可能低于分轨合并）
NO_FFMPEG_COMBINED_FALLBACK = "best[vcodec!=none][acodec!=none]/best/b"

_WIN_INVALID = re.compile(r'[\\/:*?"<>|]')


@dataclass(frozen=True)
class DownloadResult:
    path: Path
    """磁盘上的实际文件（通常为 job_id.xxx）。"""
    display_filename: str
    """供浏览器下载显示的文件名（基于视频标题清理）。"""


def _winget_gyan_ffmpeg_bin_dir() -> str | None:
    """
    WinGet 安装的 Gyan FFmpeg Essentials 常见布局：
    .../WinGet/Packages/Gyan.FFmpeg.*/ffmpeg-*-essentials_build/bin/ffmpeg.exe
    不硬编码版本号；取 bin 目录下 ffmpeg.exe 修改时间最新的一份。
    """
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        return None
    base = Path(local) / "Microsoft" / "WinGet" / "Packages"
    if not base.is_dir():
        return None
    bins: list[Path] = []
    for pkg in base.glob("Gyan.FFmpeg*"):
        if not pkg.is_dir():
            continue
        for exe in pkg.rglob("ffmpeg.exe"):
            if exe.is_file() and exe.parent.name.lower() == "bin":
                bins.append(exe.parent)
    if not bins:
        return None
    best = max(bins, key=lambda d: (d / "ffmpeg.exe").stat().st_mtime)
    return str(best)


def _resolved_ffmpeg_dir() -> str | None:
    """供 yt-dlp 调用：环境变量/配置 → PATH → WinGet(Gyan) → imageio-ffmpeg。"""
    loc = (settings.ffmpeg_location or "").strip()
    if loc:
        p = Path(loc)
        if p.is_file() and "ffmpeg" in p.name.lower():
            return str(p.parent)
        if p.is_dir():
            for name in ("ffmpeg.exe", "ffmpeg"):
                if (p / name).is_file():
                    return str(p)
    which = shutil.which("ffmpeg")
    if which:
        return str(Path(which).parent)
    wg = _winget_gyan_ffmpeg_bin_dir()
    if wg:
        return wg
    try:
        import imageio_ffmpeg

        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and Path(exe).is_file():
            return str(Path(exe).parent)
    except ImportError:
        pass
    return None


def ffmpeg_executable_path() -> str | None:
    d = _resolved_ffmpeg_dir()
    if not d:
        return None
    folder = Path(d)
    for name in ("ffmpeg.exe", "ffmpeg"):
        p = folder / name
        if p.is_file():
            return str(p)
    return None


def probe_ffmpeg() -> tuple[bool, str | None]:
    """执行 ffmpeg -version 首行，确认可真正运行。"""
    exe = ffmpeg_executable_path()
    if not exe:
        return False, None
    try:
        r = subprocess.run(
            [exe, "-version"],
            capture_output=True,
            text=True,
            timeout=8,
            encoding="utf-8",
            errors="replace",
        )
        if r.returncode != 0:
            return False, None
        line = (r.stdout or "").splitlines()[0].strip() if r.stdout else None
        return True, line or "ffmpeg"
    except (OSError, subprocess.TimeoutExpired):
        return False, None


def get_capabilities() -> dict[str, Any]:
    ddir = _resolved_ffmpeg_dir()
    ok, ver = probe_ffmpeg()
    return {
        "ffmpeg": {
            "configured_dir": ddir,
            "executable": ffmpeg_executable_path(),
            "probe_ok": ok,
            "version_line": ver,
        }
    }


def _ffmpeg_located() -> bool:
    return _resolved_ffmpeg_dir() is not None


def base_opts() -> dict[str, Any]:
    out: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "socket_timeout": settings.ytdlp_socket_timeout,
        "noplaylist": True,
        "max_filesize": settings.max_download_bytes,
        "retries": settings.ytdlp_retries,
        "fragment_retries": settings.ytdlp_fragment_retries,
        "file_access_retries": settings.ytdlp_file_access_retries,
        "continuedl": True,
    }
    ffdir = _resolved_ffmpeg_dir()
    if ffdir:
        out["ffmpeg_location"] = ffdir
    return out


def _codec_present(codec: object | None) -> bool:
    if codec is None:
        return False
    s = str(codec).lower().strip()
    return s not in ("none", "null", "")


def _format_entry_height(f: dict[str, Any]) -> int | None:
    h = f.get("height")
    if isinstance(h, int) and h > 0:
        return h
    if isinstance(h, float) and h > 0:
        return int(h)
    res = f.get("resolution")
    if isinstance(res, str) and "x" in res.lower():
        part = res.lower().split("x", 1)[-1].strip()
        digits = "".join(ch for ch in part if ch.isdigit())
        if digits:
            try:
                v = int(digits)
                return v if v > 0 else None
            except ValueError:
                return None
    return None


def compute_quality_tiers(info: dict[str, Any]) -> list[dict[str, str]]:
    heights: set[int] = set()
    for f in info.get("formats") or []:
        if not _codec_present(f.get("vcodec")):
            continue
        h = _format_entry_height(f)
        if h is not None and h >= 144:
            heights.add(h)
    ordered = sorted(heights, reverse=True)[:16]
    tiers: list[dict[str, str]] = [{"id": "best", "label": "最佳可用（不限制高度）"}]
    for h in ordered:
        tiers.append({"id": str(h), "label": f"{h}p（不高于该高度）"})
    return tiers


def pick_thumbnail(info: dict[str, Any]) -> str | None:
    direct = info.get("thumbnail")
    if isinstance(direct, str) and direct.strip():
        return direct.strip()
    thumbs = info.get("thumbnails") or []
    candidates: list[dict[str, Any]] = [t for t in thumbs if isinstance(t, dict) and t.get("url")]
    if not candidates:
        return None
    candidates.sort(
        key=lambda t: (int(t.get("height") or 0), int(t.get("width") or 0)),
        reverse=True,
    )
    url = candidates[0].get("url")
    return str(url).strip() if url else None


def pick_description(info: dict[str, Any]) -> str | None:
    raw = info.get("description")
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    if len(text) > DESCRIPTION_MAX_LEN:
        return text[: DESCRIPTION_MAX_LEN - 1] + "…"
    return text


def resolve_merge_format(format_id: str | None, info: dict[str, Any] | None) -> str:
    if not format_id:
        return DEFAULT_MERGE_FORMAT
    info = info or {}
    fid = str(format_id)
    for f in info.get("formats") or []:
        if str(f.get("format_id")) != fid:
            continue
        has_v = _codec_present(f.get("vcodec"))
        has_a = _codec_present(f.get("acodec"))
        if has_v and has_a:
            return fid
        if has_v and not has_a:
            return f"{fid}+bestaudio/best"
        return fid
    return fid


def build_format_selector(media_mode: str, quality: str | None, info: dict[str, Any]) -> tuple[str, bool]:
    """
    返回 (yt-dlp format 选择器, 是否设置 merge_output_format=mp4)。
    合并音视频依赖 ffmpeg；仅视频/仅音频一般不触发合并。
    """
    mode = (media_mode or "merge").strip().lower()
    q = (quality or "best").strip().lower()

    height: int | None = None
    if q not in ("best", "audio", ""):
        try:
            height = int(q)
        except ValueError:
            height = None

    if mode == "audio_only":
        return "bestaudio/ba/best/b", False

    hf = f"[height<={height}]" if height is not None else ""

    if mode == "video_only":
        if height is not None:
            return f"bestvideo{hf}/bestvideo/bv*{hf}/bv/best{hf}/b", False
        return "bestvideo/bestvideo/bv*/bv/best/b", False

    if height is not None:
        return (
            f"bestvideo*{hf}+bestaudio/bestvideo{hf}+bestaudio/"
            f"bv*{hf}+ba/best{hf}/b",
            True,
        )
    return DEFAULT_MERGE_FORMAT, True


def simplify_info(info: dict[str, Any]) -> dict[str, Any]:
    formats: list[dict[str, Any]] = []
    for f in info.get("formats") or []:
        if f.get("vcodec") == "none" and f.get("acodec") == "none":
            continue
        has_v = _codec_present(f.get("vcodec"))
        has_a = _codec_present(f.get("acodec"))
        formats.append(
            {
                "format_id": f.get("format_id"),
                "ext": f.get("ext"),
                "resolution": f.get("resolution") or f.get("height"),
                "filesize": f.get("filesize") or f.get("filesize_approx"),
                "vcodec": f.get("vcodec"),
                "acodec": f.get("acodec"),
                "format_note": f.get("format_note"),
                "video_only": has_v and not has_a,
                "audio_only": has_a and not has_v,
            }
        )
    return {
        "id": info.get("id"),
        "title": info.get("title"),
        "thumbnail": pick_thumbnail(info),
        "description": pick_description(info),
        "duration": info.get("duration"),
        "webpage_url": info.get("webpage_url") or info.get("url"),
        "formats": formats,
        "quality_tiers": compute_quality_tiers(info),
        "extractor": info.get("extractor"),
    }


def extract_metadata(url: str, ydl_factory: Callable[[dict[str, Any]], Any] | None = None) -> dict[str, Any]:
    opts: dict[str, Any] = {
        **base_opts(),
        "skip_download": True,
    }
    factory = ydl_factory or yt_dlp.YoutubeDL
    with factory(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    return simplify_info(info)


def build_display_filename(title: str | None, suffix: str, fallback_stem: str) -> str:
    ext = suffix if suffix.startswith(".") else f".{suffix}"
    raw = (title or "").strip() or fallback_stem
    raw = _WIN_INVALID.sub("_", raw)
    raw = raw.replace("\n", " ").replace("\r", " ")
    raw = re.sub(r"\s+", " ", raw).strip(" .")
    if not raw:
        raw = fallback_stem
    if len(raw) > 180:
        raw = raw[:180].rstrip(" .")
    return f"{raw}{ext}"


def _cleanup_partial_files(out_dir: Path, basename: str) -> None:
    try:
        for p in out_dir.glob(f"{basename}*.part"):
            p.unlink(missing_ok=True)
        for p in out_dir.glob(f"{basename}*.ytdl"):
            p.unlink(missing_ok=True)
        for p in out_dir.glob(f"{basename}*.temp"):
            p.unlink(missing_ok=True)
    except OSError:
        pass


def _pick_downloaded_file(out_dir: Path, basename: str) -> Path:
    skip_ext = {".part", ".ytdl", ".temp"}
    matches = [
        p
        for p in out_dir.glob(f"{basename}.*")
        if p.is_file() and p.suffix.lower() not in skip_ext
    ]
    if not matches:
        raise RuntimeError("下载完成但未找到输出文件")
    for ext in (".mp4", ".mkv", ".webm", ".m4a", ".opus", ".aac", ".mp3", ".flac"):
        group = [p for p in matches if p.suffix.lower() == ext]
        if group:
            return max(group, key=lambda p: p.stat().st_size)
    return max(matches, key=lambda p: p.stat().st_size)


def download_to_path(
    url: str,
    out_dir: Path,
    basename: str,
    *,
    format_id: str | None = None,
    media_mode: str = "merge",
    quality: str | None = "best",
    ydl_factory: Callable[[dict[str, Any]], Any] | None = None,
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
) -> DownloadResult:
    out_dir.mkdir(parents=True, exist_ok=True)
    outtmpl = str(out_dir / f"{basename}.%(ext)s")
    factory = ydl_factory or yt_dlp.YoutubeDL

    opts_pre: dict[str, Any] = {**base_opts(), "skip_download": True}
    with factory(opts_pre) as ydl:
        info = ydl.extract_info(url, download=False)

    if format_id:
        fmt = resolve_merge_format(format_id, info)
        do_merge_mp4 = True
    else:
        fmt, do_merge_mp4 = build_format_selector(media_mode, quality, info)

    if do_merge_mp4 and not _ffmpeg_located():
        if format_id:
            fmt = NO_FFMPEG_COMBINED_FALLBACK
            do_merge_mp4 = False
        elif media_mode == "merge":
            q = (quality or "best").strip().lower()
            cap: int | None = None
            if q not in ("best", "audio", ""):
                try:
                    cap = int(q)
                except ValueError:
                    cap = None
            if cap is not None:
                fmt = (
                    f"best[vcodec!=none][acodec!=none][height<={cap}]/"
                    f"best[height<={cap}]/b[height<={cap}]/best/b"
                )
            else:
                fmt = NO_FFMPEG_COMBINED_FALLBACK
            do_merge_mp4 = False

    opts_dl: dict[str, Any] = {
        **base_opts(),
        "format": fmt,
        "outtmpl": outtmpl,
    }
    if do_merge_mp4:
        opts_dl["merge_output_format"] = "mp4"
    if progress_callback is not None:
        # yt-dlp will call this hook with a dict containing status/progress fields.
        opts_dl["progress_hooks"] = [progress_callback]

    try:
        with factory(opts_dl) as ydl:
            ydl.download([url])
        path = _pick_downloaded_file(out_dir, basename)
    except BaseException:
        _cleanup_partial_files(out_dir, basename)
        raise

    if path.stat().st_size > settings.max_download_bytes:
        path.unlink(missing_ok=True)
        raise RuntimeError("文件超过允许的最大大小")

    display = build_display_filename(info.get("title"), path.suffix, basename)
    return DownloadResult(path=path, display_filename=display)
