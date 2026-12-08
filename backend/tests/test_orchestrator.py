from __future__ import annotations

import json

import pytest

from engine.core.approvals import ApprovalError
from engine.core.audit import list_events
from engine.core.states import ARTIFACT_ORDER, Gate, State
from tests.factories import approve, build_orchestrator, profile_dict

TOPIC = {"title": "Every Plane Crash That Changed Aviation", "angle": "rules written after"}


def _body(artifact) -> dict:
    return json.loads(artifact.path.read_text(encoding="utf-8"))


def _to_final_review(orch, ep_id):
    approve(orch, ep_id)  # topic
    orch.run_until_idle()
    approve(orch, ep_id)  # script
    orch.run_until_idle()
    assert orch.episode(ep_id).state == State.FINAL_REVIEW


def test_full_pipeline_through_all_gates(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock)
    ep = orch.create_episode("test-channel", "Every Plane Crash Explained", TOPIC, pack_revision="abc123")
    assert ep.state == State.IDEA_PROPOSED
    assert ep.pack_revision == "abc123"
    assert orch.pending_approval(ep.id).gate == Gate.TOPIC

    approve(orch, ep.id)
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.SCRIPT_REVIEW

    approve(orch, ep.id)
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.FINAL_REVIEW
    assert orch.pending_approval(ep.id).gate == Gate.FINAL

    approve(orch, ep.id)
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.UPLOADED_PRIVATE
    for kind in ARTIFACT_ORDER:
        assert orch.artifacts.latest(ep.id, kind) is not None, kind
    shorts = _body(orch.artifacts.latest(ep.id, "shorts"))
    assert shorts["format_id"] == "shorts-cutdown"
    assert shorts["inputs"] == ["render", "scenes", "script", "topic", "voice"]


def test_disabled_gates_are_auto_approved(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock, profiles=[profile_dict(gates=("final",))])
    ep = orch.create_episode("test-channel", "T", TOPIC)
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.FINAL_REVIEW
    auto = [
        e for e in list_events(conn)
        if e["event_type"] == "approval.decided" and e["payload"]["decided_by"] == "auto"
    ]
    assert sorted(e["payload"]["gate"] for e in auto) == ["script", "topic"]


def test_reject_topic_cancels_episode(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    pending = orch.pending_approval(ep.id)
    orch.decide(pending.id, approve=False, expected_hash=pending.payload_hash, note="off-brand")
    after = orch.episode(ep.id)
    assert after.state == State.CANCELLED
    assert after.status_note == "off-brand"
    assert orch.jobs.open_job(ep.id) is None


def test_reject_script_redrafts_with_note(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    approve(orch, ep.id)
    orch.run_until_idle()
    pending = orch.pending_approval(ep.id)
    orch.decide(pending.id, approve=False, expected_hash=pending.payload_hash, note="Make the hook shorter")
    assert orch.episode(ep.id).state == State.SCRIPT_DRAFTING
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.SCRIPT_REVIEW
    script = orch.artifacts.latest(ep.id, "script")
    assert script.version == 2
    body = _body(script)
    assert body["note"] == "Make the hook shorter"
    assert "previous" in body["inputs"]
    assert orch.pending_approval(ep.id).payload_hash != pending.payload_hash


def test_reject_final_replans_scenes_and_keeps_voice(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    _to_final_review(orch, ep.id)
    pending = orch.pending_approval(ep.id)
    orch.decide(pending.id, approve=False, expected_hash=pending.payload_hash,
                note="Scene 4: the plane faces the wrong way")
    assert orch.episode(ep.id).state == State.SCENE_PLANNING
    for kind in ("render", "shorts", "packaging"):
        assert orch.artifacts.latest(ep.id, kind) is None, kind
    assert orch.artifacts.latest(ep.id, "scenes").version == 1
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.FINAL_REVIEW
    scenes = orch.artifacts.latest(ep.id, "scenes")
    assert scenes.version == 2
    assert _body(scenes)["note"] == "Scene 4: the plane faces the wrong way"
    assert "previous" in _body(scenes)["inputs"]
    assert orch.artifacts.latest(ep.id, "voice").version == 1
    assert orch.artifacts.latest(ep.id, "script").version == 1


def test_decide_rejects_stale_hash_and_wrong_gate(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    pending = orch.pending_approval(ep.id)
    with pytest.raises(ApprovalError, match="changed"):
        orch.decide(pending.id, approve=True, expected_hash="0" * 64)
    approve(orch, ep.id)
    with pytest.raises(ApprovalError, match="not at the 'topic' gate"):
        orch.decide(pending.id, approve=False, expected_hash=pending.payload_hash)


def test_decide_is_idempotent(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    pending = orch.pending_approval(ep.id)
    orch.decide(pending.id, approve=True, expected_hash=pending.payload_hash)
    orch.decide(pending.id, approve=True, expected_hash=pending.payload_hash)
    count = conn.execute("SELECT COUNT(*) FROM jobs WHERE episode_id = ?", (ep.id,)).fetchone()[0]
    assert count == 1
    assert orch.episode(ep.id).state == State.SCRIPT_DRAFTING


def test_two_channels_share_one_engine(conn, tmp_path, clock):
    orch = build_orchestrator(
        conn, tmp_path, clock,
        profiles=[profile_dict("chan-a", gates=("final",)), profile_dict("chan-b", gates=("final",))],
    )
    a = orch.create_episode("chan-a", "A", TOPIC)
    b = orch.create_episode("chan-b", "B", TOPIC)
    orch.run_until_idle()
    for ep, channel in ((a, "chan-a"), (b, "chan-b")):
        assert orch.episode(ep.id).state == State.FINAL_REVIEW
        render = orch.artifacts.latest(ep.id, "render")
        assert render.path.parent.parent.name == channel
        assert _body(render)["channel_id"] == channel


def test_unknown_channel_raises(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock)
    with pytest.raises(KeyError, match="nope"):
        orch.create_episode("nope", "T", TOPIC)
