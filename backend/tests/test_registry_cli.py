from __future__ import annotations

import json
import os

import pytest

from engine.adapters.claude import ClaudeClient, FakeClaude
from engine.adapters.reddit import FakeReddit, Post
from engine.adapters.remotion import FakeRenderer, RemotionRenderer
from engine.adapters.youtube import FakeYouTube, Video
from engine.cli import main
from engine.core.costs import CostLedger, Pricing
from engine.core.db import open_db
from engine.settings import DEFAULT_ROOT, load_env, load_settings
from engine.workers.base import CostLine, PermanentError
from engine.workers.registry import build_env, build_workers
from tests.factories import NOW


def test_build_workers_dry_uses_fakes(tmp_path):
    settings = load_settings(DEFAULT_ROOT, tmp_path)
    workers = build_workers(settings, "dry")
    assert sorted(workers) == ["packaging", "render", "scenes", "script", "shorts", "upload", "voice"]
    env = build_env(settings, "dry")
    assert isinstance(env.claude, FakeClaude) and isinstance(env.renderer, FakeRenderer)
    assert isinstance(build_env(settings, "dry-render").renderer, RemotionRenderer)
    with pytest.raises(ValueError, match="mode"):
        build_env(settings, "wet")


def test_real_mode_needs_the_api_key(tmp_path, monkeypatch):
    settings = load_settings(DEFAULT_ROOT, tmp_path)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(PermanentError, match="ANTHROPIC_API_KEY"):
        build_env(settings, "real")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-real")
    assert isinstance(build_env(settings, "real").claude, ClaudeClient)


def test_load_env_reads_without_overriding(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text('# c\nexport A_TEST_KEY="one"\nB_TEST_KEY=two\n\nbad line\n', encoding="utf-8")
    monkeypatch.delenv("A_TEST_KEY", raising=False)
    monkeypatch.setenv("B_TEST_KEY", "kept")
    load_env(tmp_path)
    assert os.environ["A_TEST_KEY"] == "one" and os.environ["B_TEST_KEY"] == "kept"
    monkeypatch.delenv("A_TEST_KEY")
    load_env(tmp_path / "nowhere")


def test_dry_run_runs_every_new_worker(tmp_path, capsys):
    assert main(["dry-run", "--channel", "example-channel", "--storage", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "Final state: UPLOADED_PRIVATE" in out
    episode_dir = next((tmp_path / "episodes" / "example-channel").iterdir())
    expected = {
        "script.v1": ["factcheck.json", "manifest.json", "script.md", "sources.json"],
        "voice.v1": ["manifest.json", "narration.wav", "words.json"],
        "scenes.v1": ["contact-sheet.png", "episode.json", "manifest.json", "missing.json"],
        "render.v1": ["long.mp4", "manifest.json"],
        "shorts.v1": ["manifest.json", "picks.json", "short_1.mp4", "short_2.mp4", "short_3.mp4"],
        "packaging.v1": ["captions.srt", "manifest.json", "packaging.json"] + [f"thumb_{n}.png" for n in range(1, 6)],
    }
    for name, files in expected.items():
        assert sorted(p.name for p in (episode_dir / name).iterdir()) == files, name
    assert "script" in out and "fake" in out and "Total:" in out
    assert list((tmp_path / "tmp").iterdir()) == []


def test_costs_command(tmp_path, capsys):
    settings = load_settings(DEFAULT_ROOT, tmp_path)
    conn = open_db(settings.db_path)
    from engine.core.episodes import EpisodeRepo

    ep = EpisodeRepo(conn).create("example-channel", "explainer-test", "T", "rev", NOW)
    CostLedger(conn, Pricing.load()).record(ep.id, "script", [CostLine("claude-opus-5-5", 1_000_000, 0)], NOW)
    conn.close()
    assert main(["costs", ep.id, "--storage", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "claude-opus-5-5" in out and "Total: $4.0000" in out
    assert main(["costs", "missing", "--storage", str(tmp_path)]) == 0
    assert "No costs recorded" in capsys.readouterr().out


def test_ideas_command_dry(tmp_path, capsys, monkeypatch):
    seed = [Video("a", "A", 10, "", "@AverdictYt", "https://www.youtube.com/watch?v=a"),
            Video("b", "B", 11, "", "@AverdictYt", "https://www.youtube.com/watch?v=b"),
            Video("c", "Every Dam Explained", 500, "", "@AverdictYt", "https://www.youtube.com/watch?v=c")]
    monkeypatch.setattr("engine.cli._idea_sources", lambda: (
        FakeYouTube(uploads={"@AverdictYt": seed}, fail={"@InkFrameYT", "written in blood", "every state"}),
        FakeReddit(posts={"todayilearned": [Post("TIL", "https://www.reddit.com/r/til/9", 1, 1, "todayilearned")]},
                   fail={"CatastrophicFailure"}),
    ))
    idea = {"title": "Every Dam Failure Explained", "angles": ["a", "b", "c"], "score": 88, "why": "w",
            "evidence": ["https://www.youtube.com/watch?v=c"]}
    monkeypatch.setattr("engine.cli._claude", lambda settings: FakeClaude(responses={"idea": [{"ideas": [idea]}]}))
    assert main(["ideas", "example-channel", "--dry", "--storage", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "88  Every Dam Failure Explained" in out and "watch?v=c" in out and "USD" in out
    conn = open_db(tmp_path / "app.sqlite3")
    assert conn.execute("SELECT COUNT(*) FROM episodes").fetchone()[0] == 0


def test_ideas_command_fails_when_every_source_fails(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr("engine.cli._idea_sources", lambda: (
        FakeYouTube(fail={"@AverdictYt", "@InkFrameYT", "written in blood", "every state"}),
        FakeReddit(fail={"todayilearned", "CatastrophicFailure"})))
    monkeypatch.setattr("engine.cli._claude", lambda settings: FakeClaude())
    assert main(["ideas", "example-channel", "--dry", "--storage", str(tmp_path)]) == 1
    assert "every idea source failed" in capsys.readouterr().err


def test_smoke_and_run_episode_without_key_exit_2(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr("engine.cli.load_env", lambda root: None)
    assert main(["smoke", "claude"]) == 2
    assert main(["run-episode", "--channel", "example-channel", "--title", "T", "--storage", str(tmp_path)]) == 2
    assert "ANTHROPIC_API_KEY" in capsys.readouterr().err


def test_load_env_fills_a_variable_that_is_set_but_empty(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("C_TEST_KEY=filled\n", encoding="utf-8")
    monkeypatch.setenv("C_TEST_KEY", "")
    load_env(tmp_path)
    assert os.environ["C_TEST_KEY"] == "filled"
