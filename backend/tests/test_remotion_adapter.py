from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from engine.adapters.remotion import FakeRenderer, RemotionRenderer
from engine.workers.base import PermanentError, TransientError


class FakeRun:
    """Stands in for subprocess.run; each reply is (returncode, stdout, stderr) or an exception."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, cmd, **kwargs):
        self.calls.append((cmd, kwargs))
        work_files = sorted(p.relative_to(Path(cmd[3]).parent).as_posix()
                            for p in Path(cmd[3]).parent.rglob("*") if p.is_file()) if len(cmd) > 3 else []
        self.calls[-1] = (cmd, {**kwargs, "work_files": work_files})
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        code, out, err = reply
        return subprocess.CompletedProcess(cmd, code, out, err)


def _setup(tmp_path):
    studio = tmp_path / "studio"
    (studio / "node_modules" / "tsx" / "dist").mkdir(parents=True)
    episode = tmp_path / "scenes" / "episode.json"
    episode.parent.mkdir()
    episode.write_text("{}", encoding="utf-8")
    narration = tmp_path / "voice" / "narration.wav"
    narration.parent.mkdir()
    narration.write_bytes(b"RIFF")
    return studio, episode, {"voice/narration.wav": narration}


def _renderer(tmp_path, run, free=10 * 1024**3):
    studio, episode, media = _setup(tmp_path)
    renderer = RemotionRenderer(studio, tmp_path / "tmp", node="node-bin", run=run, disk_free=lambda p: free)
    return renderer, studio, episode, media


def test_render_episode_copies_media_and_calls_node_without_shell(tmp_path):
    run = FakeRun((0, "bundling...\nOK: x (bundle 1s, render 2s)\n", ""))
    renderer, studio, episode, media = _renderer(tmp_path, run)
    out = tmp_path / "out" / "long.mp4"
    assert renderer.render_episode(episode, media, out) == out
    cmd, kwargs = run.calls[0]
    assert cmd[0] == "node-bin"
    assert cmd[1] == str(studio / "node_modules" / "tsx" / "dist" / "cli.mjs")
    assert cmd[2] == "scripts/render.ts"
    assert Path(cmd[3]).name == "episode.json"
    assert cmd[4:] == ["--out", str(out)]
    assert kwargs["cwd"] == studio and "shell" not in kwargs
    assert kwargs["work_files"] == ["episode.json", "voice/narration.wav"]
    assert list((tmp_path / "tmp").iterdir()) == []


def test_short_thumbnail_and_contact_sheet_arguments(tmp_path):
    ok = (0, "OK: done\n", "")
    run = FakeRun(ok, ok, ok, ok)
    renderer, _, episode, media = _renderer(tmp_path, run)
    renderer.render_short(episode, media, 6.0, 37.25, "Why yellow?", tmp_path / "s.mp4")
    renderer.render_short(episode, media, 1.5, 40.0, None, tmp_path / "s2.mp4")
    renderer.render_thumbnail(episode, media, {"headline": "Bus", "object": "bus"}, tmp_path / "t.png")
    renderer.render_contact_sheet(episode, media, tmp_path / "c.png")
    assert run.calls[0][0][4:] == ["--short", "6.000-37.250", "--hook", "Why yellow?", "--out", str(tmp_path / "s.mp4")]
    assert run.calls[1][0][4:] == ["--short", "1.500-40.000", "--out", str(tmp_path / "s2.mp4")]
    assert run.calls[2][0][4] == "--thumbnail" and Path(run.calls[2][0][5]).name == "thumbnail.json"
    assert "thumbnail.json" in run.calls[2][1]["work_files"]
    assert run.calls[3][0][4:] == ["--contact-sheet", "--out", str(tmp_path / "c.png")]


def test_render_retries_once_then_is_transient(tmp_path):
    run = FakeRun((1, "", "Error: boom 1"), (1, "", "Error: boom 2"))
    renderer, _, episode, media = _renderer(tmp_path, run)
    with pytest.raises(TransientError, match="boom 2"):
        renderer.render_episode(episode, media, tmp_path / "long.mp4")
    assert len(run.calls) == 2


def test_render_succeeds_on_the_retry_and_timeouts_count_as_failures(tmp_path):
    run = FakeRun(subprocess.TimeoutExpired("node", 1), (0, "OK: fine\n", ""))
    renderer, _, episode, media = _renderer(tmp_path, run)
    renderer.render_episode(episode, media, tmp_path / "long.mp4")
    assert len(run.calls) == 2


def test_video_render_needs_five_gigabytes(tmp_path):
    run = FakeRun()
    renderer, _, episode, media = _renderer(tmp_path, run, free=4 * 1024**3)
    with pytest.raises(PermanentError, match="5 GB"):
        renderer.render_episode(episode, media, tmp_path / "long.mp4")
    with pytest.raises(PermanentError, match="5 GB"):
        renderer.render_short(episode, media, 0, 30, None, tmp_path / "s.mp4")
    assert run.calls == []


def test_media_paths_must_stay_inside_the_work_folder(tmp_path):
    renderer, _, episode, media = _renderer(tmp_path, FakeRun())
    for bad in ("../x.wav", "/abs.wav", "C:/abs.wav"):
        with pytest.raises(PermanentError, match="unsafe media path"):
            renderer.render_episode(episode, {bad: media["voice/narration.wav"]}, tmp_path / "l.mp4")


def test_validate_reads_error_lines(tmp_path):
    run = FakeRun((0, "OK\n", ""), (1, "ERROR: scene c0s1 layer 0: bad\nERROR: scenes.2.start: x\n", ""),
                  (2, "", "usage"))
    renderer, studio, episode, _ = _renderer(tmp_path, run)
    assert renderer.validate(episode) == []
    assert renderer.validate(episode) == ["scene c0s1 layer 0: bad", "scenes.2.start: x"]
    with pytest.raises(PermanentError, match="validate-episode"):
        renderer.validate(episode)
    assert run.calls[0][0][2:] == ["scripts/validate-episode.ts", str(episode)]


def test_missing_node_is_permanent(tmp_path, monkeypatch):
    studio, episode, media = _setup(tmp_path)
    monkeypatch.setattr("engine.adapters.remotion.shutil.which", lambda name: None)
    renderer = RemotionRenderer(studio, tmp_path / "tmp", run=FakeRun(), disk_free=lambda p: 10**12)
    with pytest.raises(PermanentError, match="node"):
        renderer.validate(episode)


def test_fake_renderer_writes_files_and_records_calls(tmp_path):
    fake = FakeRenderer(validate_results=[["scene c0s0 layer 0: bad"]])
    episode = tmp_path / "episode.json"
    assert fake.validate(episode) == ["scene c0s0 layer 0: bad"]
    assert fake.validate(episode) == []
    out = fake.render_short(episode, {}, 1.0, 31.0, "Hook", tmp_path / "a" / "s.mp4")
    assert out.read_bytes() == b"fake short"
    assert fake.calls[-1] == ("short", {"start": 1.0, "end": 31.0, "hook": "Hook", "out": out})


def test_api_keys_are_not_passed_to_node(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-secret")
    monkeypatch.setenv("YOUTUBE_API_KEY", "yt-secret")
    monkeypatch.setenv("KEEP_ME", "1")
    run = FakeRun((0, "OK\n", ""))
    renderer, studio, episode, _ = _renderer(tmp_path, run)
    renderer.validate(episode)
    env = run.calls[0][1]["env"]
    assert "ANTHROPIC_API_KEY" not in env and "YOUTUBE_API_KEY" not in env
    assert env["KEEP_ME"] == "1"


def test_validate_timeout_is_transient(tmp_path):
    run = FakeRun(subprocess.TimeoutExpired("node", 600))
    renderer, studio, episode, _ = _renderer(tmp_path, run)
    with pytest.raises(TransientError, match="timed out"):
        renderer.validate(episode)


def test_hook_that_looks_like_a_flag_is_refused(tmp_path):
    run = FakeRun()
    renderer, studio, episode, media = _renderer(tmp_path, run)
    with pytest.raises(PermanentError, match="hook"):
        renderer.render_short(episode, media, 1.0, 20.0, "--out evil", tmp_path / "s.mp4")
    assert run.calls == []
