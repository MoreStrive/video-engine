from __future__ import annotations

import pytest

from engine.core.audit import list_events
from engine.core.episodes import EpisodeNotFound, EpisodeRepo
from engine.core.states import State
from tests.factories import NOW


def test_create_starts_at_idea_proposed(conn):
    repo = EpisodeRepo(conn)
    ep = repo.create("chan", "explainer-long", "Every Bridge Collapse Explained", "abc123", NOW)
    assert ep.state == State.IDEA_PROPOSED
    assert ep.resume_state is None
    assert ep.pack_revision == "abc123"
    assert ep.status_note == ""
    assert repo.get(ep.id) == ep
    assert [e["event_type"] for e in list_events(conn, ep.id)] == ["episode.created"]


def test_set_state_records_transition_and_resume_state(conn):
    repo = EpisodeRepo(conn)
    ep = repo.create("chan", "explainer-long", "T", "rev", NOW)
    failed = repo.set_state(ep.id, State.FAILED, NOW, note="boom", resume_state=State.VOICING)
    assert failed.state == State.FAILED
    assert failed.resume_state == State.VOICING
    assert failed.status_note == "boom"
    assert list_events(conn, ep.id)[-1]["payload"] == {
        "from": "IDEA_PROPOSED",
        "to": "FAILED",
        "note": "boom",
    }
    back = repo.set_state(ep.id, State.VOICING, NOW)
    assert back.resume_state is None
    assert back.status_note == ""


def test_get_missing_raises(conn):
    with pytest.raises(EpisodeNotFound):
        EpisodeRepo(conn).get("nope")


def test_list_active_excludes_finished(conn):
    repo = EpisodeRepo(conn)
    a = repo.create("chan", "explainer-long", "A", "rev", NOW)
    b = repo.create("chan", "explainer-long", "B", "rev", NOW)
    c = repo.create("chan", "explainer-long", "C", "rev", NOW)
    repo.set_state(b.id, State.CANCELLED, NOW)
    repo.set_state(c.id, State.PUBLISHED, NOW)
    assert [e.id for e in repo.list_active()] == [a.id]
