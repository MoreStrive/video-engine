from __future__ import annotations

import pytest

from engine.core.approvals import EXPIRED
from engine.core.jobs import JobStatus
from engine.core.states import Gate, State
from engine.orchestrator import Orchestrator
from engine.workers.fakes import FakeWorker, fake_workers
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


class _ExplodingEstimate(FakeWorker):
    def estimate(self, ctx):
        raise RuntimeError("estimate boom")


def test_unexpected_error_after_claim_fails_job_and_frees_lane(conn, tmp_path, clock):
    workers = fake_workers()
    workers["script"] = _ExplodingEstimate("script", ext=".md")
    orch = build_orchestrator(conn, tmp_path, clock, profiles=AUTO, workers=workers)
    first = orch.create_episode("test-channel", "A", TOPIC)
    assert orch.run_once() is True
    failed = orch.episode(first.id)
    assert failed.state == State.FAILED
    assert failed.resume_state == State.SCRIPT_DRAFTING
    assert failed.status_note == "RuntimeError: estimate boom"
    assert orch.jobs.latest_for(first.id, State.SCRIPT_DRAFTING).status == JobStatus.FAILED
    assert conn.execute("SELECT COUNT(*) FROM jobs WHERE status = 'RUNNING'").fetchone()[0] == 0
    orch.workers["script"] = fake_workers()["script"]
    second = orch.create_episode("test-channel", "B", TOPIC)
    orch.run_until_idle()
    assert orch.episode(second.id).state == State.FINAL_REVIEW


def test_startup_isolates_a_broken_episode(conn, tmp_path, clock):
    both = [profile_dict("chan-a", gates=("final",)), profile_dict("chan-b", gates=("final",))]
    orch = build_orchestrator(conn, tmp_path, clock, profiles=both)
    a = orch.create_episode("chan-a", "A", TOPIC)
    b = orch.create_episode("chan-b", "B", TOPIC)
    orch.run_until_idle()
    assert orch.episode(a.id).state == State.FINAL_REVIEW
    # Both episodes are re-advanced at startup; chan-a's profile vanished from config.
    reduced = load_test_config(tmp_path / "cfg3", [profile_dict("chan-b", gates=("final",))])
    orch2 = Orchestrator(conn, reduced, tmp_path / "episodes", fake_workers(), clock=clock)
    orch2.startup()
    orphan = orch2.episode(a.id)
    assert orphan.state == State.FAILED
    assert orphan.resume_state == State.FINAL_REVIEW
    assert orphan.status_note.startswith("KeyError")
    assert orch2.episode(b.id).state == State.FINAL_REVIEW


class _RevisingWorker(FakeWorker):
    """Calls back into the orchestrator mid-run, like another process would."""

    orch = None
    action = None

    def run(self, ctx):
        result = super().run(ctx)
        self.action(self.orch, ctx.episode.id)
        return result


def _stale_setup(conn, tmp_path, clock, action):
    workers = fake_workers()
    worker = _RevisingWorker("voice", claude_tokens=0, gpu_minutes=5)
    worker.action = staticmethod(action)
    workers["voice"] = worker
    orch = build_orchestrator(conn, tmp_path, clock, profiles=AUTO, workers=workers)
    worker.orch = orch
    ep = orch.create_episode("test-channel", "T", TOPIC)
    while orch.episode(ep.id).state != State.VOICING:
        assert orch.run_once()
    return orch, ep


def test_revise_during_run_discards_stale_result(conn, tmp_path, clock):
    orch, ep = _stale_setup(
        conn, tmp_path, clock, lambda o, eid: o.revise(eid, "script", b"# new\n", ".md")
    )
    assert orch.run_once() is True
    assert orch.artifacts.latest(ep.id, "voice") is None
    # revise() moved the episode on its own (auto-approved script gate, new voice job queued);
    # the stale job must not have completed anything or touched that state.
    assert orch.episode(ep.id).state == State.VOICING
    assert orch.jobs.open_job(ep.id).status == JobStatus.QUEUED
    assert orch.budget.spent(ep.id, "gpu_minutes") == 5  # usage was spent, so it is recorded


def test_cancel_during_run_discards_stale_result(conn, tmp_path, clock):
    orch, ep = _stale_setup(
        conn, tmp_path, clock, lambda o, eid: o.jobs.cancel_open(eid, o.clock())
    )
    assert orch.run_once() is True
    assert orch.artifacts.latest(ep.id, "voice") is None
    assert orch.episode(ep.id).state == State.VOICING
    assert orch.jobs.latest_for(ep.id, State.VOICING).status == JobStatus.CANCELLED


def test_failure_after_cancel_does_not_change_episode(conn, tmp_path, clock):
    def action(o, eid):
        o.jobs.cancel_open(eid, o.clock())
        raise RuntimeError("late failure")

    orch, ep = _stale_setup(conn, tmp_path, clock, action)
    assert orch.run_once() is True
    assert orch.episode(ep.id).state == State.VOICING


def test_claude_spend_of_a_failed_job_is_recorded(conn, tmp_path, clock):
    from engine.adapters.claude import FakeClaude
    from engine.core.budget import Usage
    from tests.worker_helpers import make_env

    env = make_env(tmp_path, claude=FakeClaude(responses={"x.task": ["bad", "bad", "bad"]}))

    class Spender:
        name = "script"

        def estimate(self, ctx):
            return [Usage("claude_tokens", 10)]

        def run(self, ctx):
            cc = env.call_context(ctx)
            env.claude.text(cc, "x.task", "sys", "prompt", check=lambda v: ["always wrong"])

    workers = fake_workers()
    workers["script"] = Spender()
    orch = build_orchestrator(conn, tmp_path, clock, profiles=AUTO, workers=workers)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.FAILED
    # three attempts of 100 in + 50 out each
    assert orch.budget.spent(ep.id, "claude_tokens") == 450
    rows = conn.execute("SELECT SUM(input_tokens), SUM(output_tokens) FROM costs WHERE episode_id = ?",
                        (ep.id,)).fetchone()
    assert tuple(rows) == (300, 150)


def test_revise_keeps_a_script_folder_usable_by_the_voice_worker(conn, tmp_path, clock):
    import shutil

    from engine.workers.voice import VoiceWorker
    from tests.worker_helpers import FIXTURES, make_env, make_ctx, stage_script

    orch = build_orchestrator(conn, tmp_path, clock)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    approve(orch, ep.id)
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.SCRIPT_REVIEW
    folder = tmp_path / "stage"
    shutil.copytree(stage_script(tmp_path), folder)
    orch.artifacts.put_dir(orch.episode(ep.id), "script", folder, clock())

    text = (FIXTURES / "script.write.md").read_text(encoding="utf-8").replace("Every", "Each", 1)
    orch.revise(ep.id, "script", text.encode("utf-8"), ".md")

    latest = orch.artifacts.latest(ep.id, "script")
    assert (latest.path / "script.md").read_text(encoding="utf-8") == text
    assert (latest.path / "sources.json").exists()
    assert not (latest.path / "factcheck.json").exists()
    result = VoiceWorker(make_env(tmp_path / "w")).run(make_ctx({"script": latest.path}))
    assert (result.dir / "narration.wav").exists()
