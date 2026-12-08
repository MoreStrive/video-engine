from __future__ import annotations

import pytest

from engine.core.approvals import (
    APPROVED,
    EXPIRED,
    PENDING,
    ApprovalError,
    ApprovalService,
)
from engine.core.audit import list_events
from engine.core.episodes import EpisodeRepo
from engine.core.states import Gate
from tests.factories import NOW


@pytest.fixture
def svc_ep(conn):
    episode = EpisodeRepo(conn).create("chan", "explainer-long", "T", "rev", NOW)
    return ApprovalService(conn), episode


def test_request_creates_pending(svc_ep):
    svc, ep = svc_ep
    approval = svc.request(ep.id, Gate.SCRIPT, "h1", NOW)
    assert approval.status == PENDING
    assert approval.gate == Gate.SCRIPT
    assert svc.pending(ep.id, Gate.SCRIPT) == approval
    assert svc.pending(ep.id, Gate.FINAL) is None


def test_request_with_same_hash_is_idempotent(svc_ep):
    svc, ep = svc_ep
    assert svc.request(ep.id, Gate.SCRIPT, "h1", NOW).id == svc.request(ep.id, Gate.SCRIPT, "h1", NOW).id


def test_request_with_new_hash_expires_old(svc_ep):
    svc, ep = svc_ep
    old = svc.request(ep.id, Gate.SCRIPT, "h1", NOW)
    new = svc.request(ep.id, Gate.SCRIPT, "h2", NOW)
    assert svc.get(old.id).status == EXPIRED
    assert svc.pending(ep.id, Gate.SCRIPT) == new


def test_decide_approve_is_audited(svc_ep, conn):
    svc, ep = svc_ep
    approval = svc.request(ep.id, Gate.SCRIPT, "h1", NOW)
    decided = svc.decide(approval.id, approve=True, expected_hash="h1", decided_by="user", note="ok", now=NOW)
    assert decided.status == APPROVED
    assert decided.decided_by == "user"
    assert list_events(conn, approval.id)[-1] == {
        "event_type": "approval.decided",
        "target_type": "approval",
        "target_id": approval.id,
        "payload": {"gate": "script", "status": "APPROVED", "decided_by": "user", "note": "ok"},
        "created_at": "2026-12-08T12:00:00+00:00",
    }


def test_decide_is_idempotent(svc_ep, conn):
    svc, ep = svc_ep
    approval = svc.request(ep.id, Gate.TOPIC, "h1", NOW)
    for _ in range(2):
        svc.decide(approval.id, approve=True, expected_hash="h1", decided_by="user", note="", now=NOW)
    decided_events = [e for e in list_events(conn, approval.id) if e["event_type"] == "approval.decided"]
    assert len(decided_events) == 1


def test_decide_rejects_wrong_hash(svc_ep):
    svc, ep = svc_ep
    approval = svc.request(ep.id, Gate.SCRIPT, "h1", NOW)
    with pytest.raises(ApprovalError, match="hash"):
        svc.decide(approval.id, approve=True, expected_hash="stale", decided_by="user", note="", now=NOW)


def test_decide_rejects_non_pending(svc_ep):
    svc, ep = svc_ep
    approval = svc.request(ep.id, Gate.SCRIPT, "h1", NOW)
    svc.expire_pending(ep.id, NOW)
    with pytest.raises(ApprovalError, match="EXPIRED"):
        svc.decide(approval.id, approve=True, expected_hash="h1", decided_by="user", note="", now=NOW)


def test_expire_pending_clears_all_gates(svc_ep):
    svc, ep = svc_ep
    svc.request(ep.id, Gate.SCRIPT, "h1", NOW)
    svc.request(ep.id, Gate.FINAL, "h2", NOW)
    assert svc.expire_pending(ep.id, NOW) == 2
    assert svc.pending_for_episode(ep.id) == []


def test_get_missing_raises(svc_ep):
    svc, _ = svc_ep
    with pytest.raises(ApprovalError, match="not found"):
        svc.get("nope")
