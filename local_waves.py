"""Bounded local staging and rate limiting. No workers or network operations."""

from collections import deque


class LocalWaveQueue:
    MAX_WAITING = 40
    INTERVAL_SEC = 15.0

    def __init__(self, items, width):
        if width < 1:
            raise ValueError("wave width must be positive")
        self._width = width
        self._source = deque(items)
        self._waiting = deque()
        self._count = len(self._source)
        self._stage_at = 0.0
        self._release_at = 0.0

    def __len__(self):
        return self._count

    @property
    def waiting(self):
        return len(self._waiting)

    def append(self, item):
        self._source.append(item)
        self._count += 1

    def stage(self, now):
        """Prepare at most one group per interval, even when the consumer is busy."""
        if now < self._stage_at or not self._source or self.waiting >= self.MAX_WAITING:
            return
        size = min(self._width, len(self._source))
        self._waiting.append([self._source.popleft() for _ in range(size)])
        self._stage_at = now + self.INTERVAL_SEC

    def defer_until(self, deadline):
        """Keep any additional cooldown imposed by the consumer."""
        self._release_at = max(self._release_at, deadline)

    def delay(self, now):
        earliest = self._release_at if self._waiting else max(self._stage_at, self._release_at)
        return max(0.0, earliest - now)

    def take(self, now):
        """A backlog never allows catch-up bursts."""
        if not self._waiting or self.delay(now) > 0:
            return None
        group = self._waiting.popleft()
        self._count -= len(group)
        self._release_at = now + self.INTERVAL_SEC
        return group
