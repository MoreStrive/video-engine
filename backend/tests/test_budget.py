from __future__ import annotations

from datetime import datetime, timezone

import pytest

from engine.config.schemas import Budgets
from engine.core.budget import BudgetExceeded, BudgetGuard, Usage
from engine.core.episodes import EpisodeRepo
from tests.factories import NOW


@pytest.fixture
def guard_ep(conn):
    return BudgetGuard(conn), EpisodeRepo(conn).create("chan", "explainer-long", "T", "rev", NOW)


def test_usage_validates_kind_and_amount():
    with pytest.raises(ValueError):
        Usage("dollars", 1)
    with pytest.raises(ValueError):
        Usage("claude_tokens", -1)
    for bad in (float("nan"), float("inf")):
        with pytest.raises(ValueError):
            Usage("claude_tokens", bad)


def test_record_and_spent(guard_ep):
    guard, ep = guard_ep
    guard.record(ep.id, "script", [Usage("claude_tokens", 1000), Usage("gpu_minutes", 2.5)], NOW)
    guard.record(ep.id, "scenes", [Usage("claude_tokens", 500)], NOW)
    assert guard.spent(ep.id, "claude_tokens") == 1500
    assert guard.spent(ep.id, "gpu_minutes") == 2.5


def test_check_allows_up_to_limit_and_raises_above(guard_ep):
    guard, ep = guard_ep
    budgets = Budgets(claude_tokens_per_episode=2000, gpu_minutes_per_episode=10)
    guard.record(ep.id, "script", [Usage("claude_tokens", 1500)], NOW)
    guard.check(ep.id, budgets, [Usage("claude_tokens", 500)])
    with pytest.raises(BudgetExceeded, match="claude_tokens"):
        guard.check(ep.id, budgets, [Usage("claude_tokens", 501)])
    with pytest.raises(BudgetExceeded, match="gpu_minutes"):
        guard.check(ep.id, budgets, [Usage("gpu_minutes", 10.5)])


def test_month_total(guard_ep):
    guard, ep = guard_ep
    guard.record(ep.id, "script", [Usage("claude_tokens", 700)], NOW)
    guard.record(ep.id, "script", [Usage("claude_tokens", 300)],
                 datetime(2026, 11, 30, 23, 0, tzinfo=timezone.utc))
    assert guard.month_total("claude_tokens", 2026, 12) == 700
    assert guard.month_total("claude_tokens", 2026, 11) == 300
