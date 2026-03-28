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
        }
        return jid

    def update(self, jid: str, **kwargs: Any) -> None:
        if jid in self._jobs:
            self._jobs[jid].update(kwargs)

    def get(self, jid: str) -> dict[str, Any] | None:
        return self._jobs.get(jid)

    async def purge_expired(self) -> None:
        async with self._lock:
            now = time.time()
            ttl = settings.job_ttl_seconds
            to_delete: list[str] = []
            for jid, data in self._jobs.items():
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
