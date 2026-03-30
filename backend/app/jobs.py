import asyncio
import time
from pathlib import Path
from typing import Any, Literal

from .config import settings

JobStatus = Literal["pending", "running", "done", "error"]


class JobStore:
    def __init__(self) -> None:
        self._jobs: dict[str, dict[str, Any]] = {}
        self._lock = asyncio.Lock()

    def create(self) -> str:
        import uuid

        jid = str(uuid.uuid4())
        self._jobs[jid] = {
            "status": "pending",
            "path": None,
            "error": None,
            "filename": None,
            "created": time.time(),
            "finished_at": None,
            "progress": None,
        }
        return jid

    def update(self, jid: str, **kwargs: Any) -> None:
        if jid in self._jobs:
            if "status" in kwargs and kwargs["status"] in ("done", "error"):
                # Mark finished_at when the task transitions to terminal states.
                # (Keep existing finished_at if caller explicitly set it.)
                kwargs.setdefault("finished_at", time.time())
            self._jobs[jid].update(kwargs)

    def get(self, jid: str) -> dict[str, Any] | None:
        return self._jobs.get(jid)

    async def purge_expired(self) -> None:
        async with self._lock:
            now = time.time()
            ttl = settings.job_ttl_seconds
            done_retention = settings.done_file_retention_seconds
            to_delete: list[str] = []
            for jid, data in self._jobs.items():
                status = data.get("status")
                if status in ("done", "error"):
                    finished_at = data.get("finished_at") or data.get("created")
                    if finished_at is not None and now - float(finished_at) > done_retention:
                        to_delete.append(jid)
                else:
                    if now - float(data["created"]) > ttl:
                        to_delete.append(jid)
            for jid in to_delete:
                data = self._jobs.pop(jid, None)
                if data and data.get("path"):
                    p = data["path"]
                    if isinstance(p, Path) and p.is_file():
                        try:
                            p.unlink()
                        except OSError:
                            pass


job_store = JobStore()
