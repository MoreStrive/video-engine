from __future__ import annotations

import pytest

from engine.core.states import (
    ARTIFACT_ORDER,
    GATE_ARTIFACTS,
    GATE_AT,
    HOLD_STATES,
    PASSTHROUGH,
    PIPELINE,
    REJECT_TARGET,
    REVISABLE,
    SIDE_STATES,
    WORK,
    Gate,
    State,
    downstream_kinds,
    next_state,
    state_index,
)


def test_pipeline_order_matches_spec():
    assert [s.value for s in PIPELINE] == [
        "IDEA_PROPOSED", "SCRIPT_DRAFTING", "SCRIPT_REVIEW", "SCRIPT_LOCKED", "VOICING",
        "SCENE_PLANNING", "RENDERING", "SHORTS_CUTTING", "PACKAGING", "FINAL_REVIEW",
        "UPLOADING", "UPLOADED_PRIVATE", "PUBLISHED",
    ]
    assert SIDE_STATES == {State.FAILED, State.BLOCKED, State.CANCELLED}


def test_every_pipeline_state_has_exactly_one_role():
    for state in PIPELINE:
        roles = [state in GATE_AT, state in PASSTHROUGH, state in WORK, state in HOLD_STATES]
        assert roles.count(True) == 1, state


def test_work_stages_produce_artifacts_in_order():
    produced = [WORK[s].produces for s in PIPELINE if s in WORK]
    assert produced == list(ARTIFACT_ORDER[1:])


def test_resources_are_known():
    assert {stage.resource for stage in WORK.values()} <= {"claude", "gpu", "render", "net"}
    assert WORK[State.VOICING].resource == "gpu"


def test_gate_artifacts_exist_before_their_gate():
    producer = {stage.produces: state for state, stage in WORK.items()}
    for gate_state, gate in GATE_AT.items():
        for kind in GATE_ARTIFACTS[gate]:
            if kind == "topic":
                continue  # topic is written when the episode is created
            assert state_index(producer[kind]) < state_index(gate_state), (gate, kind)


def test_next_state():
    assert next_state(State.IDEA_PROPOSED) == State.SCRIPT_DRAFTING
    assert next_state(State.UPLOADED_PRIVATE) == State.PUBLISHED
    with pytest.raises(ValueError):
        next_state(State.PUBLISHED)
    with pytest.raises(ValueError):
        next_state(State.FAILED)


def test_downstream_kinds():
    assert downstream_kinds("script") == ("voice", "scenes", "render", "shorts", "packaging", "upload")
    assert downstream_kinds("upload") == ()


def test_reject_and_revise_targets():
    assert REJECT_TARGET == {
        Gate.TOPIC: State.CANCELLED,
        Gate.SCRIPT: State.SCRIPT_DRAFTING,
        Gate.FINAL: State.SCENE_PLANNING,
    }
    assert REVISABLE == {"topic": State.IDEA_PROPOSED, "script": State.SCRIPT_REVIEW}
    for target in REJECT_TARGET.values():
        assert target == State.CANCELLED or target in WORK
