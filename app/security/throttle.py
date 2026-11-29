"""In-memory login throttling: per client and global, sliding window."""

import time
from collections import defaultdict, deque
from threading import Lock


class LoginThrottle:
    def __init__(
        self, per_client: int = 5, global_limit: int = 30, window_s: float = 15 * 60
    ) -> None:
        self.per_client = per_client
        self.global_limit = global_limit
        self.window_s = window_s
        self._by_client: dict[str, deque[float]] = defaultdict(deque)
        self._global: deque[float] = deque()
        self._lock = Lock()

    def _prune(self, q: deque[float], now: float) -> None:
        while q and now - q[0] > self.window_s:
            q.popleft()

    def retry_after(self, client: str) -> int:
        """Seconds until another attempt is allowed (0 = allowed now)."""
        now = time.monotonic()
        with self._lock:
            q = self._by_client[client]
            self._prune(q, now)
            self._prune(self._global, now)
            waits = []
            if len(q) >= self.per_client:
                waits.append(self.window_s - (now - q[0]))
            if len(self._global) >= self.global_limit:
                waits.append(self.window_s - (now - self._global[0]))
            return int(max(waits, default=0)) + (1 if waits else 0)

    def failure(self, client: str) -> None:
        now = time.monotonic()
        with self._lock:
            self._by_client[client].append(now)
            self._global.append(now)

    def success(self, client: str) -> None:
        with self._lock:
            self._by_client.pop(client, None)
