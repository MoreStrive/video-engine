from __future__ import annotations

import pytest

from engine.core.costs import DEFAULT_PRICING, CostLedger, Price, Pricing
from engine.core.episodes import EpisodeRepo
from engine.core.states import State
from engine.workers.base import CostLine, WorkerResult
from engine.workers.fakes import fake_workers
from tests.factories import NOW, approve, build_orchestrator


def test_repo_pricing_file_has_the_three_models():
    pricing = Pricing.load(DEFAULT_PRICING)
    assert pricing.models["claude-opus-5-5"] == Price(4.0, 20.0, 0.2)
    assert pricing.models["claude-sonnet-5-5"] == Price(2.0, 10.0, 0.1)
    assert pricing.models["claude-haiku-5-5"] == Price(0.1, 0.5, 0.01)
    assert pricing.cache_write_multiplier == 1.25
    assert pricing.web_search_per_1k == 10.0


def test_usd_counts_every_part():
    pricing = Pricing.load(DEFAULT_PRICING)
    line = CostLine("claude-opus-5-5", input_tokens=1_000_000, output_tokens=100_000,
                    cache_read_tokens=2_000_000, cache_write_tokens=400_000, web_searches=3)
    # 4.00 + 2.00 + 0.40 + 0.4 * 4.00 * 1.25 + 3 * 10 / 1000
    assert pricing.usd(line) == pytest.approx(8.43)


def test_unknown_model_costs_only_its_searches():
    pricing = Pricing.load(DEFAULT_PRICING)
    assert pricing.usd(CostLine("fake", input_tokens=10**6, web_searches=2)) == pytest.approx(0.02)


def test_ledger_groups_by_worker_and_model(conn):
    ep = EpisodeRepo(conn).create("ch", "explainer-long", "T", "rev", NOW)
    ledger = CostLedger(conn, Pricing.load(DEFAULT_PRICING))
    ledger.record(ep.id, "script", [CostLine("claude-opus-5-5", 1000, 500),
                                    CostLine("claude-opus-5-5", 1000, 500, web_searches=4),
                                    CostLine("claude-sonnet-5-5", 2000, 100)], NOW)
    ledger.record(ep.id, "scenes", [CostLine("claude-sonnet-5-5", 10, 10)], NOW)
    rows = ledger.by_worker(ep.id)
    assert [(r["worker"], r["model"]) for r in rows] == [
        ("script", "claude-opus-5-5"), ("script", "claude-sonnet-5-5"), ("scenes", "claude-sonnet-5-5"),
    ]
    assert rows[0]["input_tokens"] == 2000 and rows[0]["web_searches"] == 4
    assert rows[0]["usd"] == pytest.approx((2000 * 4 + 1000 * 20) / 1e6 + 0.04)
    assert ledger.by_worker("nope") == []


class CostlyWorker:
    name = "script"

    def estimate(self, ctx):
        return []

    def run(self, ctx):
        return WorkerResult(data=b"# s", ext=".md", costs=[CostLine("claude-opus-5-5", 100, 50)])


def test_orchestrator_records_worker_costs(conn, tmp_path, clock):
    workers = fake_workers()
    workers["script"] = CostlyWorker()
    orch = build_orchestrator(conn, tmp_path, clock, workers=workers)
    ep = orch.create_episode("test-channel", "T", {"title": "T"})
    approve(orch, ep.id)
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.SCRIPT_REVIEW
    rows = orch.costs.by_worker(ep.id)
    assert [(r["worker"], r["input_tokens"], r["output_tokens"]) for r in rows] == [("script", 100, 50)]
