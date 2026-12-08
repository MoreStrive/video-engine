from __future__ import annotations

import math
import sqlite3
from dataclasses import dataclass
from datetime import datetime

from engine.config.schemas import Budgets
from engine.util import iso

USAGE_KINDS = ("claude_tokens", "gpu_minutes")
_LIMIT_FIELD = {
    "claude_tokens": "claude_tokens_per_episode",
    "gpu_minutes": "gpu_minutes_per_episode",
}


@dataclass(frozen=True)
class Usage:
    kind: str
    amount: float

    def __post_init__(self) -> None:
        if self.kind not in USAGE_KINDS:
            raise ValueError(f"unknown usage kind '{self.kind}'; allowed: {USAGE_KINDS}")
        if not math.isfinite(self.amount) or self.amount < 0:
            raise ValueError("usage amount must be a finite number >= 0")


class BudgetExceeded(Exception):
    pass


class BudgetGuard:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def spent(self, episode_id: str, kind: str) -> float:
        return self.conn.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM usage WHERE episode_id = ? AND kind = ?",
            (episode_id, kind),
        ).fetchone()[0]

    def check(self, episode_id: str, budgets: Budgets, estimate: list[Usage]) -> None:
        for usage in estimate:
            limit = getattr(budgets, _LIMIT_FIELD[usage.kind])
            spent = self.spent(episode_id, usage.kind)
            if spent + usage.amount > limit:
                raise BudgetExceeded(
                    f"{usage.kind}: spent {spent:g} + estimate {usage.amount:g} exceeds limit {limit:g}"
                )

    def record(self, episode_id: str, worker: str, usages: list[Usage], now: datetime) -> None:
        if not usages:
            return
        with self.conn:
            self.conn.executemany(
                "INSERT INTO usage (episode_id, kind, amount, worker, created_at) VALUES (?, ?, ?, ?, ?)",
                [(episode_id, u.kind, u.amount, worker, iso(now)) for u in usages],
            )

    def month_total(self, kind: str, year: int, month: int) -> float:
        prefix = f"{year:04d}-{month:02d}-"
        return self.conn.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM usage WHERE kind = ? AND substr(created_at, 1, 8) = ?",
            (kind, prefix),
        ).fetchone()[0]
