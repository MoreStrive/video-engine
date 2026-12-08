from __future__ import annotations

import pytest

from engine.core.approvals import EXPIRED
from engine.core.jobs import JobStatus
from engine.core.states import Gate, State
from engine.orchestrator import Orchestrator
from engine.workers.fakes import fake_workers
from tests.factories import approve, build_orchestrator, load_test_config, profile_dict

TOPIC = {"title": "Every Bridge Collapse Explained"}
AUTO = [profile_dict(gates=("final",))]


def test_transient_failure_retries_after_backoff(conn, tmp_path, clock):
    workers = fake_workers()
    workers["script"].fail_times = 1
    orch = build_orchestrator(conn, tmp_path, clock, profiles=AUTO, workers=workers)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.SCRIPT_DRAFTING
    assert orch.jobs.open_job(ep.id).status == JobStatus.QUEUED
    clock.advance(31)
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.FINAL_REVIEW
    assert orch.jobs.latest_for(ep.id, State.SCRIPT_DRAFTING).attempts == 2


def test_exhausted_retries_fail_then_resume(conn, tmp_path, clock):
    workers = fake_workers()
    workers["script"].fail_times = 3
    orch = build_orchestrator(conn, tmp_path, clock, profiles=AUTO, workers=workers)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    orch.run_until_idle()
    clock.advance(31)
    orch.run_until_idle()
    clock.advance(61)
    orch.run_until_idle()
    failed = orch.episode(ep.id)
    assert failed.state == State.FAILED
    assert failed.resume_state == State.SCRIPT_DRAFTING
    assert failed.status_note.startswith("TransientError")
    orch.resume(ep.id)
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.FINAL_REVIEW


def test_permanent_failure_marks_failed(conn, tmp_path, clock):
    workers = fake_workers()
    workers["voice"].permanent = True
    orch = build_orchestrator(conn, tmp_path, clock, profiles=AUTO, workers=workers)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    orch.run_until_idle()
    failed = orch.episode(ep.id)
    assert failed.state == State.FAILED
    assert failed.resume_state == State.VOICING
    assert failed.status_note.startswith("PermanentError")


def test_resume_keeps_rejection_note(conn, tmp_path, clock):
    workers = fake_workers()
    orch = build_orchestrator(conn, tmp_path, clock, workers=workers)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    approve(orch, ep.id)
    orch.run_until_idle()
    pending = orch.pending_approval(ep.id)
    workers["script"].permanent = True
    orch.decide(pending.id, approve=False, expected_hash=pending.payload_hash, note="cut chapter 3")
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.FAILED
    workers["script"].permanent = False
    orch.resume(ep.id)
    assert orch.jobs.open_job(ep.id).note == "cut chapter 3"


def test_budget_blocks_then_resumes_with_higher_limit(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock, profiles=[profile_dict(gates=("final",), claude=60_000)])
    ep = orch.create_episode("test-channel", "T", TOPIC)
    orch.run_until_idle()
    blocked = orch.episode(ep.id)
    assert blocked.state == State.BLOCKED
    assert blocked.resume_state == State.SCENE_PLANNING
    assert "claude_tokens" in blocked.status_note

    raised = load_test_config(tmp_path / "cfg2", [profile_dict(gates=("final",), claude=5_000_000)])
    orch2 = Orchestrator(conn, raised, tmp_path / "episodes", fake_workers(), clock=clock)
    orch2.resume(ep.id)
    orch2.run_until_idle()
    assert orch2.episode(ep.id).state == State.FINAL_REVIEW


def test_startup_recovers_running_jobs(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock, profiles=AUTO)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    assert orch.jobs.claim_next(clock()) is not None  # simulate a crash mid-job
    orch2 = Orchestrator(conn, orch.config, tmp_path / "episodes", fake_workers(), clock=clock)
    assert orch2.startup() == 1
    orch2.run_until_idle()
    assert orch2.episode(ep.id).state == State.FINAL_REVIEW


def test_revise_script_after_approval_rewinds_and_invalidates(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    approve(orch, ep.id)
    orch.run_until_idle()
    approve(orch, ep.id)
    orch.run_until_idle()
    final = orch.pending_approval(ep.id)
    assert final.gate == Gate.FINAL

    after = orch.revise(ep.id, "script", "# Edited script\n".encode("utf-8"), ".md")
    assert after.state == State.SCRIPT_REVIEW
    assert orch.approvals.get(final.id).status == EXPIRED
    for kind in ("voice", "scenes", "render", "shorts", "packaging"):
        assert orch.artifacts.latest(ep.id, kind) is None, kind
    script = orch.artifacts.latest(ep.id, "script")
    assert script.version == 2
    pending = orch.pending_approval(ep.id)
    assert pending.gate == Gate.SCRIPT
    assert pending.payload_hash == orch.artifacts.gate_hash(ep.id, ("script",))

    approve(orch, ep.id)
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.FINAL_REVIEW
    assert orch.artifacts.latest(ep.id, "voice").version == 2


def test_revise_is_refused_when_not_possible(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    with pytest.raises(ValueError, match="no script to revise yet"):
        orch.revise(ep.id, "script", b"x", ".md")
    with pytest.raises(ValueError, match="cannot be revised"):
        orch.revise(ep.id, "voice", b"x", ".json")
    pending = orch.pending_approval(ep.id)
    orch.decide(pending.id, approve=False, expected_hash=pending.payload_hash)
    with pytest.raises(ValueError, match="cannot revise"):
        orch.revise(ep.id, "topic", b"{}", ".json")


def test_revise_topic_replaces_pending_approval(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    old = orch.pending_approval(ep.id)
    orch.revise(ep.id, "topic", b'{"title": "Better angle"}', ".json")
    assert orch.approvals.get(old.id).status == EXPIRED
    new = orch.pending_approval(ep.id)
    assert new.gate == Gate.TOPIC and new.payload_hash != old.payload_hash


def test_mark_published(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock, profiles=AUTO)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    orch.run_until_idle()
    with pytest.raises(ValueError, match="UPLOADED_PRIVATE"):
        orch.mark_published(ep.id)
    approve(orch, ep.id)
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.UPLOADED_PRIVATE
    assert orch.mark_published(ep.id).state == State.PUBLISHED


def test_resume_requires_failed_or_blocked(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    with pytest.raises(ValueError, match="FAILED or BLOCKED"):
        orch.resume(ep.id)
