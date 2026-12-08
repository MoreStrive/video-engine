from __future__ import annotations

from datetime import datetime, timedelta, timezone

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)


class MutableClock:
    """Deterministic clock for tests: call it to read the time, advance() to move it."""

    def __init__(self, now: datetime = NOW) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now = self.now + timedelta(seconds=seconds)
