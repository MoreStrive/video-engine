from __future__ import annotations

import json

import pytest

from engine.core.budget import Usage
from engine.core.episodes import Episode
from engine.core.states import WORK, State
from engine.workers.base import PermanentError, TransientError, WorkerContext
from engine.workers.fakes import FakeWorker, fake_workers
from tests.factories import load_test_config


@pytest.fixture
def ctx(tmp_path):
    cfg = load_test_config(tmp_path / "cfg")
    profile = cfg.profiles["test-channel"]
    episode = Episode(
        id="ep1", channel_id="test-channel", format_id="explainer-long",
        state=State.SCRIPT_DRAFTING, resume_state=None, title="T",
        pack_revision="rev", status_note="",
    )
    topic = tmp_path / "topic.v1.json"
    topic.write_text("{}", encoding="utf-8")
    return WorkerContext(
        episode=episode, profile=profile, format=cfg.long_format(profile),
        inputs={"topic": topic}, note="shorter hook",
    )


def test_fake_worker_output_is_deterministic(ctx):
    worker = FakeWorker("script", ext=".md", claude_tokens=50_000)
    first, second = worker.run(ctx), worker.run(ctx)
    assert first.data == second.data
    assert first.ext == ".md"
    assert json.loads(first.data) == {
        "worker": "script",
        "episode_id": "ep1",
        "channel_id": "test-channel",
        "format_id": "explainer-long",
        "inputs": ["topic"],
        "note": "shorter hook",
    }
    assert first.usage == [Usage("claude_tokens", 50_000)]
    assert worker.estimate(ctx) == first.usage


def test_fake_worker_transient_then_success(ctx):
    worker = FakeWorker("voice", fail_times=2)
    for _ in range(2):
        with pytest.raises(TransientError):
            worker.run(ctx)
    worker.run(ctx)
    assert worker.calls == 3


def test_fake_worker_permanent(ctx):
    with pytest.raises(PermanentError):
        FakeWorker("voice", permanent=True).run(ctx)


def test_fake_workers_cover_every_stage():
    workers = fake_workers()
    assert set(workers) == {stage.worker for stage in WORK.values()}
    assert all(name == worker.name for name, worker in workers.items())
    assert workers["voice"].gpu_minutes == 5
    assert workers["voice"].claude_tokens == 0
    assert workers["script"].ext == ".md"
