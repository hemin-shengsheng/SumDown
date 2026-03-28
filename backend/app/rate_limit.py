import time
from collections import defaultdict


class SlidingWindowLimiter:
    def __init__(self, max_hits: int, window_seconds: int = 60) -> None:
        self.max_hits = max_hits
        self.window_seconds = window_seconds
        self._hits: dict[str, list[float]] = defaultdict(list)

    def allow(self, key: str) -> bool:
        now = time.time()
        cutoff = now - self.window_seconds
        arr = [t for t in self._hits[key] if t > cutoff]
        self._hits[key] = arr
        if len(arr) >= self.max_hits:
            return False
        arr.append(now)
        return True
