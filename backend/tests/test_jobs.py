from __future__ import annotations

from datetime import timedelta

import pytest

from engine.core.episodes import EpisodeRepo
from engine.core.jobs import JobQueue, JobStatus
from engine.core.states import State
from tests.factories import NOW


@pytest.fixture
def q_ep(conn):
    return JobQueue(conn), EpisodeRepo(conn).create("chan", "explainer-long", "T", "rev", NOW)


def test_enqueue_dedupes_open_job(q_ep):
    q, ep = q_ep
    first = q.enqueue(ep.id, State.SCRIPT_DRAFTING, "script", "claude", NOW, note="n")
    second = q.enqueue(ep.id, State.SCRIPT_DRAFTING, "script", "claude", NOW)
    assert first.id == second.id
    assert first.note == "n"
    assert first.status == JobStatus.QUEUED
    assert q.open_job(ep.id).id == first.id


def test_claim_marks_running(q_ep):
    q, ep = q_ep
    q.enqueue(ep.id, State.SCRIPT_DRAFTING, "script", "claude", NOW)
    job = q.claim_next(NOW)
    assert job.status == JobStatus.RUNNING
    assert job.attempts == 1
    assert q.claim_next(NOW) is None


def test_resource_limits(conn):
    repo, q = EpisodeRepo(conn), JobQueue(conn)
    episodes = [repo.create("chan", "explainer-long", f"T{i}", "rev", NOW) for i in range(3)]
    for ep in episodes:
        q.enqueue(ep.id, State.SCRIPT_DRAFTING, "script", "claude", NOW)
    for ep in episodes[:2]:
        q.enqueue(ep.id, State.VOICING, "voice", "gpu", NOW)
    claimed = []
    while (job := q.claim_next(NOW)) is not None:
        claimed.append(job.resource)
    assert sorted(claimed) == ["claude", "claude", "gpu"]


def test_retry_backoff_then_fail(q_ep):
    q, ep = q_ep
    job = q.enqueue(ep.id, State.VOICING, "voice", "gpu", NOW, max_attempts=3)
    q.claim_next(NOW)
    assert q.retry_later(job.id, "429", NOW, base_seconds=30) is True
    assert q.get(job.id).next_run_at == NOW + timedelta(seconds=30)
    assert q.claim_next(NOW + timedelta(seconds=29)) is None
    q.claim_next(NOW + timedelta(seconds=30))
    assert q.retry_later(job.id, "429", NOW, base_seconds=30) is True
    assert q.get(job.id).next_run_at == NOW + timedelta(seconds=60)
    q.claim_next(NOW + timedelta(seconds=60))
    assert q.retry_later(job.id, "429 again", NOW, base_seconds=30) is False
    final = q.get(job.id)
    assert final.status == JobStatus.FAILED
    assert final.attempts == 3
    assert final.last_error == "429 again"


def test_recover_running(q_ep):
    q, ep = q_ep
    job = q.enqueue(ep.id, State.RENDERING, "render", "render", NOW)
    q.claim_next(NOW)
    assert q.recover_running(NOW) == 1
    assert q.get(job.id).status == JobStatus.QUEUED
    assert q.claim_next(NOW).attempts == 2


def test_cancel_open_and_complete(q_ep):
    q, ep = q_ep
    job = q.enqueue(ep.id, State.RENDERING, "render", "render", NOW)
    assert q.cancel_open(ep.id, NOW) == 1
    assert q.open_job(ep.id) is None
    assert q.get(job.id).status == JobStatus.CANCELLED
    again = q.enqueue(ep.id, State.RENDERING, "render", "render", NOW)
    assert again.id != job.id
    q.claim_next(NOW)
    q.complete(again.id, NOW)
    assert q.get(again.id).status == JobStatus.DONE
    assert q.latest_for(ep.id, State.RENDERING).id == again.id
    assert q.latest_for(ep.id, State.VOICING) is None


def test_cancelled_job_is_not_resurrected(q_ep):
    q, ep = q_ep
    job = q.enqueue(ep.id, State.RENDERING, "render", "render", NOW)
    q.claim_next(NOW)
    assert q.cancel_open(ep.id, NOW) == 1
    q.complete(job.id, NOW)
    assert q.get(job.id).status == JobStatus.CANCELLED
    q.fail(job.id, "boom", NOW)
    assert q.get(job.id).status == JobStatus.CANCELLED
    assert q.retry_later(job.id, "429", NOW) is True
    assert q.get(job.id).status == JobStatus.CANCELLED
    assert q.claim_next(NOW + timedelta(hours=1)) is None
