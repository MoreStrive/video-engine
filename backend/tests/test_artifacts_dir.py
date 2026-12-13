from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from engine.core.artifacts import MANIFEST, ArtifactStore
from engine.core.episodes import EpisodeRepo
from engine.core.states import State
from engine.orchestrator import Orchestrator
from engine.workers.base import CostLine, WorkerResult, staging_dir
from engine.workers.fakes import fake_workers
from tests.factories import NOW, approve, load_test_config


def _episode(conn):
    return EpisodeRepo(conn).create("ch", "explainer-long", "T", "rev", NOW)


def _folder(tmp_path: Path, name: str, files: dict[str, str]) -> Path:
    folder = tmp_path / "tmp" / name
    for rel, text in files.items():
        path = folder / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return folder


def test_put_dir_moves_folder_and_writes_manifest(conn, tmp_path):
    store = ArtifactStore(conn, tmp_path / "episodes")
    ep = _episode(conn)
    src = _folder(tmp_path, "a", {"script.md": "hello", "sub/notes.txt": "n"})
    artifact = store.put_dir(ep, "script", src, NOW)
    assert not src.exists()
    assert artifact.path == tmp_path / "episodes" / "ch" / ep.id / "script.v1"
    assert artifact.path.is_dir()
    manifest = json.loads((artifact.path / MANIFEST).read_text(encoding="utf-8"))
    assert manifest == {"files": {
        "script.md": hashlib.sha256(b"hello").hexdigest(),
        "sub/notes.txt": hashlib.sha256(b"n").hexdigest(),
    }}
    assert artifact.sha256 == hashlib.sha256((artifact.path / MANIFEST).read_bytes()).hexdigest()
    assert store.latest(ep.id, "script") == artifact


def test_put_dir_hash_is_stable_and_versions_increase(conn, tmp_path):
    store = ArtifactStore(conn, tmp_path / "episodes")
    ep = _episode(conn)
    first = store.put_dir(ep, "voice", _folder(tmp_path, "a", {"b.txt": "2", "a.txt": "1"}), NOW)
    second = store.put_dir(ep, "voice", _folder(tmp_path, "b", {"a.txt": "1", "b.txt": "2"}), NOW)
    assert first.sha256 == second.sha256
    assert (first.version, second.version) == (1, 2)
    assert second.path.name == "voice.v2"


def test_put_dir_rejects_reserved_name_and_removes_source(conn, tmp_path):
    store = ArtifactStore(conn, tmp_path / "episodes")
    ep = _episode(conn)
    src = _folder(tmp_path, "bad", {MANIFEST: "{}"})
    with pytest.raises(ValueError, match="reserved"):
        store.put_dir(ep, "script", src, NOW)
    assert not src.exists()
    assert store.latest(ep.id, "script") is None


def test_staging_dir_is_removed_when_the_block_fails(tmp_path):
    seen = []
    with pytest.raises(RuntimeError):
        with staging_dir(tmp_path / "tmp", "voice") as out:
            seen.append(out)
            (out / "x.txt").write_text("x", encoding="utf-8")
            raise RuntimeError("boom")
    assert seen and not seen[0].exists()
    with staging_dir(tmp_path / "tmp", "voice") as out:
        (out / "y.txt").write_text("y", encoding="utf-8")
    assert out.exists() and out.name.startswith("voice-")


def test_worker_result_needs_exactly_one_payload(tmp_path):
    with pytest.raises(ValueError):
        WorkerResult()
    with pytest.raises(ValueError):
        WorkerResult(data=b"x", ext=".json", dir=tmp_path)
    assert WorkerResult(dir=tmp_path).usage == []
    assert WorkerResult(data=b"x", ext=".md", costs=[CostLine("m")]).costs[0].model == "m"


class DirScriptWorker:
    name = "script"

    def __init__(self, tmp: Path) -> None:
        self.tmp = tmp
        self.notes: list[str] = []

    def estimate(self, ctx):
        return []

    def run(self, ctx):
        self.notes.append(ctx.note)
        with staging_dir(self.tmp, "script") as out:
            (out / "script.md").write_text(f"draft {len(self.notes)} {ctx.note}", encoding="utf-8")
        return WorkerResult(dir=out)


def _orch(conn, tmp_path, clock, worker):
    workers = fake_workers()
    workers["script"] = worker
    config = load_test_config(tmp_path / "cfg")
    return Orchestrator(conn, config, tmp_path / "episodes", workers, clock=clock, tmp_dir=tmp_path / "tmp")


def test_orchestrator_stores_directory_results_and_rejects_them(conn, tmp_path, clock):
    worker = DirScriptWorker(tmp_path / "tmp")
    orch = _orch(conn, tmp_path, clock, worker)
    ep = orch.create_episode("test-channel", "T", {"title": "T"})
    approve(orch, ep.id)
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.SCRIPT_REVIEW
    first = orch.artifacts.latest(ep.id, "script")
    assert first.path.is_dir() and (first.path / "script.md").read_text(encoding="utf-8").startswith("draft 1")
    pending = orch.pending_approval(ep.id)
    orch.decide(pending.id, approve=False, expected_hash=pending.payload_hash, note="shorter please")
    orch.run_until_idle()
    second = orch.artifacts.latest(ep.id, "script")
    assert second.version == 2
    assert "shorter please" in (second.path / "script.md").read_text(encoding="utf-8")
    assert worker.notes == ["", "shorter please"]
    assert list((tmp_path / "tmp").iterdir()) == []


def test_startup_empties_tmp(conn, tmp_path, clock):
    leftover = tmp_path / "tmp" / "scenes-abc"
    leftover.mkdir(parents=True)
    (leftover / "half.json").write_text("{", encoding="utf-8")
    (tmp_path / "tmp" / "stray.txt").write_text("x", encoding="utf-8")
    orch = _orch(conn, tmp_path, clock, DirScriptWorker(tmp_path / "tmp"))
    orch.startup()
    assert (tmp_path / "tmp").is_dir()
    assert list((tmp_path / "tmp").iterdir()) == []


def test_settings_tmp_and_studio_dirs(tmp_path):
    from engine.settings import load_settings

    settings = load_settings(tmp_path, tmp_path / "s")
    assert settings.tmp_dir == tmp_path / "s" / "tmp"
    assert settings.studio_dir == tmp_path / "studio"


def test_put_dir_and_put_retry_a_locked_rename(conn, tmp_path, monkeypatch):
    import os

    import engine.core.artifacts as artifacts

    real = os.replace
    failures = {"left": 2}

    def flaky(src, dst):
        if failures["left"] > 0:
            failures["left"] -= 1
            raise PermissionError("locked")
        return real(src, dst)

    monkeypatch.setattr(artifacts.os, "replace", flaky)
    monkeypatch.setattr(artifacts.time, "sleep", lambda s: None)
    store = ArtifactStore(conn, tmp_path / "episodes")
    ep = _episode(conn)
    assert store.put(ep, "topic", b"{}", ".json", NOW).version == 1
    assert failures["left"] == 0

    def always(src, dst):
        raise PermissionError("locked")

    monkeypatch.setattr(artifacts.os, "replace", always)
    with pytest.raises(PermissionError):
        store.put_dir(ep, "script", _folder(tmp_path, "s", {"a.txt": "x"}), NOW)
