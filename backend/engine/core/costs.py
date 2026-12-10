from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import yaml

from engine.util import iso
from engine.workers.base import CostLine

DEFAULT_PRICING = Path(__file__).resolve().parents[1] / "config" / "pricing.yaml"


@dataclass(frozen=True)
class Price:
    """USD per 1M tokens."""

    input: float
    output: float
    cache_read: float


@dataclass(frozen=True)
class Pricing:
    models: dict[str, Price] = field(default_factory=dict)
    cache_write_multiplier: float = 1.25
    web_search_per_1k: float = 10.0

    @classmethod
    def load(cls, path: Path = DEFAULT_PRICING) -> "Pricing":
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        models = {
            name: Price(float(p["input"]), float(p["output"]), float(p["cache_read"]))
            for name, p in (data.get("models") or {}).items()
        }
        return cls(
            models=models,
            cache_write_multiplier=float(data.get("cache_write_multiplier", 1.25)),
            web_search_per_1k=float(data.get("web_search_per_1k", 10.0)),
        )

    def usd(self, line: CostLine) -> float:
        total = line.web_searches * self.web_search_per_1k / 1000
        price = self.models.get(line.model)
        if price is None:
            return total
        tokens = (
            line.input_tokens * price.input
            + line.output_tokens * price.output
            + line.cache_read_tokens * price.cache_read
            + line.cache_write_tokens * price.input * self.cache_write_multiplier
        )
        return total + tokens / 1_000_000


class CostLedger:
    """Reporting only: budgets stay in tokens (BudgetGuard)."""

    def __init__(self, conn: sqlite3.Connection, pricing: Pricing) -> None:
        self.conn = conn
        self.pricing = pricing

    def record(self, episode_id: str, worker: str, lines: list[CostLine], now: datetime) -> None:
        if not lines:
            return
        with self.conn:
            self.conn.executemany(
                "INSERT INTO costs (episode_id, worker, model, input_tokens, output_tokens, "
                "cache_read_tokens, cache_write_tokens, web_searches, usd, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (episode_id, worker, ln.model, ln.input_tokens, ln.output_tokens,
                     ln.cache_read_tokens, ln.cache_write_tokens, ln.web_searches,
                     self.pricing.usd(ln), iso(now))
                    for ln in lines
                ],
            )

    def by_worker(self, episode_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT worker, model, SUM(input_tokens) AS input_tokens, SUM(output_tokens) AS output_tokens, "
            "SUM(cache_read_tokens) AS cache_read_tokens, SUM(cache_write_tokens) AS cache_write_tokens, "
            "SUM(web_searches) AS web_searches, SUM(usd) AS usd, MIN(id) AS first_id "
            "FROM costs WHERE episode_id = ? GROUP BY worker, model ORDER BY first_id",
            (episode_id,),
        ).fetchall()
        return [{k: row[k] for k in row.keys() if k != "first_id"} for row in rows]
