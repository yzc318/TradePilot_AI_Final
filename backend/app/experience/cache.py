"""进程内 TTL 缓存。

知乎检索结果按「国家 + 查询词 + 条数」缓存，默认 7 天，避免重复消耗外部配额。
进程重启后缓存自然失效，不承担持久化职责。
"""

import threading
import time


class TTLCache:
    def __init__(self, ttl_seconds: int, max_entries: int = 256):
        self.ttl_seconds = ttl_seconds
        self._max_entries = max_entries
        self._lock = threading.Lock()
        self._data: dict[str, tuple[float, list[dict]]] = {}

    def get(self, key: str) -> tuple[list[dict] | None, int | None]:
        now = time.monotonic()
        with self._lock:
            row = self._data.get(key)
            if row is None:
                return None, None
            stored_at, value = row
            age = int(now - stored_at)
            if age > self.ttl_seconds:
                self._data.pop(key, None)
                return None, None
            return [dict(item) for item in value], age

    def set(self, key: str, value: list[dict]) -> None:
        with self._lock:
            if key not in self._data and len(self._data) >= self._max_entries:
                oldest = min(self._data, key=lambda item: self._data[item][0])
                self._data.pop(oldest, None)
            self._data[key] = (time.monotonic(), [dict(item) for item in value])

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._data)
