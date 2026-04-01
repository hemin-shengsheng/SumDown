from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from yt_dlp.utils import DownloadError, ExtractorError

from .config import settings
from .jobs import job_store
from .rate_limit import SlidingWindowLimiter
from .schemas import CheckoutPlaceholderBody, DownloadStartRequest, ResolveBatchRequest, ResolveRequest
from .douyin_service import download_douyin_to_path, is_douyin_url, resolve_douyin_metadata
from .security import URLNotAllowedError, validate_public_http_url
from .ytdlp_service import download_to_path, extract_metadata, get_capabilities
from .summarize_routes import attach_summarize_routes

_executor = ThreadPoolExecutor(max_workers=2)
_resolve_limiter = SlidingWindowLimiter(settings.rate_limit_resolve_per_minute)
_download_limiter = SlidingWindowLimiter(settings.rate_limit_download_start_per_minute)

_main_loop: asyncio.AbstractEventLoop | None = None


class DownloadWebSocketManager:
    def __init__(self) -> None:
        self._conns: dict[str, set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, job_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._conns[job_id].add(websocket)

    async def disconnect(self, job_id: str, websocket: WebSocket) -> None:
        async with self._lock:
            if job_id in self._conns:
                self._conns[job_id].discard(websocket)
                if not self._conns[job_id]:
                    self._conns.pop(job_id, None)

    async def send_json(self, job_id: str, payload: dict[str, Any]) -> None:
        async with self._lock:
            targets = list(self._conns.get(job_id, set()))

        for ws in targets:
            try:
                await ws.send_json(payload)
            except Exception:
                await self.disconnect(job_id, ws)


_ws_manager = DownloadWebSocketManager()


def _ws_notify(job_id: str, payload: dict[str, Any]) -> None:
    """Thread-safe push from download worker thread."""
    if _main_loop is None:
        return
    try:
        asyncio.run_coroutine_threadsafe(_ws_manager.send_json(job_id, payload), _main_loop)
    except Exception:
        return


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


def _friendly_ytdlp_error(exc: BaseException) -> str:
    msg = str(exc).lower()
    if "private" in msg or "login" in msg or "sign in" in msg:
        return "该内容需要登录或无权访问，请确认您有权使用此链接。"
    if "geo" in msg or "region" in msg or "blocked" in msg:
        return "地区或版权限制导致无法获取，可稍后重试或更换网络环境。"
    if "timeout" in msg or "timed out" in msg:
        return "连接超时，请稍后重试。"
    if "http error 429" in msg or "429" in msg:
        return "请求过于频繁，请稍后再试。"
    if "ffmpeg" in msg and ("not found" in msg or "winerror 2" in msg or "no such file" in msg or "is not installed" in msg):
        return (
            "未检测到可用的 ffmpeg，无法合并 B 站等分轨视频。"
            "请在后端目录执行 pip install -r requirements.txt（已包含 imageio-ffmpeg 内置二进制），"
            "或自行安装 ffmpeg 并加入 PATH / 设置 FFMPEG_LOCATION。"
        )
    if "premium" in msg or "会员" in str(exc) or ("cookies" in msg and "browser" in msg):
        return (
            "该清晰度或资源可能需要大会员/登录态。请在工具页选择「最佳可用」或更低画质重试；"
            "若仍失败，需在服务端为 yt-dlp 配置浏览器 Cookie（参见 yt-dlp 文档）。"
        )
    return "无法解析或下载该链接，请检查地址是否正确或平台是否受支持。"


async def _cleanup_loop() -> None:
    while True:
        await asyncio.sleep(settings.cleanup_interval_seconds)
        await job_store.purge_expired()


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    global _main_loop
    _main_loop = asyncio.get_running_loop()
    task = asyncio.create_task(_cleanup_loop())
    yield
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
    _executor.shutdown(wait=False)


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
attach_summarize_routes(app)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/system/capabilities")
async def api_capabilities() -> dict[str, Any]:
    """下载核心依赖探测（ffmpeg 是否可执行等），供前端与运维自检。"""
    caps = get_capabilities()
    return {"ok": True, **caps}


@app.post("/api/resolve")
async def api_resolve(body: ResolveRequest, request: Request) -> dict[str, Any]:
    ip = _client_ip(request)
    if not _resolve_limiter.allow(ip):
        raise HTTPException(status_code=429, detail="解析次数过多，请一分钟后再试。")
    url = _guard_url(body.url)
    try:
        loop = asyncio.get_running_loop()
        if is_douyin_url(url):
            data = await loop.run_in_executor(_executor, lambda: resolve_douyin_metadata(url))
        else:
            data = await loop.run_in_executor(_executor, lambda: extract_metadata(url))
    except (DownloadError, ExtractorError) as e:
        raise HTTPException(status_code=422, detail=_friendly_ytdlp_error(e)) from e
    except Exception as e:
        raise HTTPException(status_code=422, detail=_friendly_ytdlp_error(e)) from e
    return {"ok": True, "data": data}


@app.post("/api/resolve-batch")
async def api_resolve_batch(body: ResolveBatchRequest, request: Request) -> dict[str, Any]:
    ip = _client_ip(request)
    results: list[dict[str, Any]] = []
    for url_raw in body.urls:
        if not _resolve_limiter.allow(ip):
            results.append({"url": url_raw, "ok": False, "error": "解析次数过多，请稍后再试。"})
            continue
        try:
            url = validate_public_http_url(url_raw.strip(), _allowed_hosts())
        except URLNotAllowedError as e:
            results.append({"url": url_raw, "ok": False, "error": str(e)})
            continue
        try:
            loop = asyncio.get_running_loop()
            if is_douyin_url(url):
                data = await loop.run_in_executor(_executor, lambda u=url: resolve_douyin_metadata(u))
            else:
                data = await loop.run_in_executor(_executor, lambda u=url: extract_metadata(u))
            results.append({"url": url_raw, "ok": True, "data": data})
        except (DownloadError, ExtractorError) as e:
            results.append({"url": url_raw, "ok": False, "error": _friendly_ytdlp_error(e)})
        except Exception as e:
            results.append({"url": url_raw, "ok": False, "error": _friendly_ytdlp_error(e)})
    return {"ok": True, "results": results}


def _cleanup_job_files(job_id: str) -> None:
    root = settings.temp_dir
    if not root.is_dir():
        return
    for p in root.glob(f"{job_id}*"):
        if p.is_file():
            try:
                p.unlink()
            except OSError:
                pass


def _download_worker(
    job_id: str,
    url: str,
    format_id: str | None,
    media_mode: str,
    quality: str | None,
) -> None:
    try:
        job_store.update(job_id, status="running")

        def yt_progress_hook(d: dict[str, Any]) -> None:
            # Throttle WS/progress updates to reduce UI/log churn.
            status = d.get("status")
            if status not in ("downloading", "finished"):
                return
            now = time.monotonic()
            if status == "downloading" and (now - yt_progress_hook.last_sent) < 0.5:
                return
            yt_progress_hook.last_sent = now

            downloaded = d.get("downloaded_bytes")
            total = d.get("total_bytes")
            percent = None
            if isinstance(downloaded, (int, float)) and isinstance(total, (int, float)) and total and total > 0:
                try:
                    percent = float(downloaded) * 100.0 / float(total)
                except Exception:
                    percent = None

            progress: dict[str, Any] = {
                "status": status,
                "percent": percent,
                "downloaded_bytes": downloaded,
                "total_bytes": total,
            }
            if d.get("speed") is not None:
                progress["speed"] = d.get("speed")
            if d.get("eta") is not None:
                progress["eta"] = d.get("eta")

            # Keep progress in job_store for snapshot/polling fallback.
            job_store.update(job_id, progress=progress)
            _ws_notify(job_id, {"type": "progress", "task_id": job_id, "progress": progress})

        yt_progress_hook.last_sent = 0.0  # type: ignore[attr-defined]

        if is_douyin_url(url):
            result = download_douyin_to_path(
                url,
                settings.temp_dir,
                job_id,
                media_mode=media_mode,
                quality=quality,
            )
        else:
            result = download_to_path(
                url,
                settings.temp_dir,
                job_id,
                format_id=format_id,
                media_mode=media_mode,
                quality=quality or "best",
                progress_callback=yt_progress_hook,
            )
        job_store.update(
            job_id,
            status="done",
            path=result.path,
            filename=result.display_filename,
        )
        _ws_notify(
            job_id,
            {
                "type": "done",
                "task_id": job_id,
                "status": "done",
                "filename": result.display_filename,
                "download_path": f"/api/download/file/{job_id}",
            },
        )
    except (DownloadError, ExtractorError) as e:
        logger.warning("Download job %s failed (%s): %s", job_id, type(e).__name__, e)
        _cleanup_job_files(job_id)
        msg = _friendly_ytdlp_error(e)
        job_store.update(job_id, status="error", error=msg)
        _ws_notify(job_id, {"type": "error", "task_id": job_id, "status": "error", "error": msg})
    except Exception as e:
        logger.exception("Download job %s unexpected error", job_id)
        _cleanup_job_files(job_id)
        msg = _friendly_ytdlp_error(e)
        job_store.update(job_id, status="error", error=msg)
        _ws_notify(job_id, {"type": "error", "task_id": job_id, "status": "error", "error": msg})


async def _download_task(
    job_id: str,
    url: str,
    format_id: str | None,
    media_mode: str,
    quality: str | None,
) -> None:
    loop = asyncio.get_running_loop()
    await loop.run_in_executor(
        _executor,
        _download_worker,
        job_id,
        url,
        format_id,
        media_mode,
        quality,
    )


@app.post("/api/download/start")
async def api_download_start(
    body: DownloadStartRequest,
    request: Request,
    background_tasks: BackgroundTasks,
) -> dict[str, Any]:
    ip = _client_ip(request)
    if not _download_limiter.allow(ip):
        raise HTTPException(status_code=429, detail="下载任务创建过于频繁，请一分钟后再试。")
    url = _guard_url(body.url)
    settings.temp_dir.mkdir(parents=True, exist_ok=True)
    job_id = job_store.create()
    background_tasks.add_task(
        _download_task,
        job_id,
        url,
        body.format_id,
        body.media_mode,
        body.quality,
    )
    ws_scheme = "wss" if request.url.scheme == "https" else "ws"
    ws_url = f"{ws_scheme}://{request.url.netloc}/ws/download/{job_id}"
    return {"ok": True, "job_id": job_id, "ws_url": ws_url}


@app.get("/api/download/status/{job_id}")
async def api_download_status(job_id: str) -> dict[str, Any]:
    row = job_store.get(job_id)
    if not row:
        raise HTTPException(status_code=404, detail="任务不存在或已过期")
    out: dict[str, Any] = {
        "status": row["status"],
        "filename": row.get("filename"),
        "error": row.get("error"),
        "progress": row.get("progress"),
    }
    return {"ok": True, "data": out}


@app.websocket("/ws/download/{job_id}")
async def ws_download(job_id: str, websocket: WebSocket) -> None:
    await _ws_manager.connect(job_id, websocket)

    row = job_store.get(job_id) or {}
    payload: dict[str, Any] = {
        "type": "snapshot",
        "task_id": job_id,
        "status": row.get("status"),
        "filename": row.get("filename"),
        "error": row.get("error"),
        "progress": row.get("progress"),
    }
    if row.get("status") == "done":
        payload["download_path"] = f"/api/download/file/{job_id}"
    await websocket.send_json(payload)

    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await _ws_manager.disconnect(job_id, websocket)
    except Exception:
        await _ws_manager.disconnect(job_id, websocket)


@app.get("/api/download/file/{job_id}")
async def api_download_file(job_id: str) -> FileResponse:
    row = job_store.get(job_id)
    if not row or row["status"] != "done":
        raise HTTPException(status_code=404, detail="文件未就绪或已过期")
    path = row.get("path")
    if not path or not isinstance(path, Path) or not path.is_file():
        raise HTTPException(status_code=404, detail="文件不存在")
    fname = row.get("filename") or path.name
    return FileResponse(
        path,
        filename=fname,
        media_type="application/octet-stream",
    )


@app.post("/api/billing/checkout-placeholder")
async def checkout_placeholder(body: CheckoutPlaceholderBody) -> JSONResponse:
    secret = (settings.stripe_webhook_secret or "").strip()
    if not secret:
        return JSONResponse(
            status_code=501,
            content={
                "ok": False,
                "detail": "Stripe 未配置。在环境变量中设置 STRIPE_WEBHOOK_SECRET 后可替换为真实结账端点。",
                "plan": body.plan,
            },
        )
    return JSONResponse(
        status_code=200,
        content={"ok": True, "message": "Webhook secret 已配置（占位：未实现真实扣款）", "plan": body.plan},
    )
