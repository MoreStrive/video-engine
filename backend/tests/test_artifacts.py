from __future__ import annotations

import hashlib

import pytest

from engine.core.artifacts import ArtifactStore, MissingArtifact
from engine.core.episodes import EpisodeRepo
from tests.factories import NOW


@pytest.fixture
def setup(conn, tmp_path):
    episode = EpisodeRepo(conn).create("chan", "explainer-long", "T", "rev", NOW)
    return episode, ArtifactStore(conn, tmp_path / "episodes")


def test_put_writes_versioned_file(setup, tmp_path):
    ep, store = setup
    first = store.put(ep, "script", b"v1", ".md", NOW)
    second = store.put(ep, "script", "v2 – café".encode("utf-8"), ".md", NOW)
    assert (first.version, second.version) == (1, 2)
    assert second.path == tmp_path / "episodes" / "chan" / ep.id / "script.v2.md"
    assert second.path.read_bytes() == "v2 – café".encode("utf-8")
    assert second.sha256 == hashlib.sha256("v2 – café".encode("utf-8")).hexdigest()
    assert not second.stale
    assert not list(second.path.parent.glob("*.tmp"))
    assert store.latest(ep.id, "script") == second


def test_latest_is_none_when_missing(setup):
    ep, store = setup
    assert store.latest(ep.id, "voice") is None


def test_mark_stale_hides_artifacts(setup):
    ep, store = setup
    store.put(ep, "script", b"s", ".md", NOW)
    store.put(ep, "voice", b"v", ".json", NOW)
    assert store.mark_stale(ep.id, ("voice", "scenes")) == 1
    assert store.latest(ep.id, "voice") is None
    assert store.latest(ep.id, "script") is not None
    fresh = store.put(ep, "voice", b"v2", ".json", NOW)
    assert fresh.version == 2
    assert store.latest(ep.id, "voice") == fresh
    assert store.mark_stale(ep.id, ()) == 0


def test_gate_hash_tracks_content(setup):
    ep, store = setup
    store.put(ep, "script", b"a", ".md", NOW)
    first = store.gate_hash(ep.id, ("script",))
    assert first == store.gate_hash(ep.id, ["script"])
    store.put(ep, "script", b"b", ".md", NOW)
    second = store.gate_hash(ep.id, ("script",))
    assert first != second
    assert len(second) == 64


def test_gate_hash_requires_every_kind(setup):
    ep, store = setup
    store.put(ep, "render", b"r", ".json", NOW)
    with pytest.raises(MissingArtifact, match="shorts"):
        store.gate_hash(ep.id, ("render", "shorts"))
