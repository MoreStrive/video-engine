from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class State(StrEnum):
    IDEA_PROPOSED = "IDEA_PROPOSED"
    SCRIPT_DRAFTING = "SCRIPT_DRAFTING"
    SCRIPT_REVIEW = "SCRIPT_REVIEW"
    SCRIPT_LOCKED = "SCRIPT_LOCKED"
    VOICING = "VOICING"
    SCENE_PLANNING = "SCENE_PLANNING"
    RENDERING = "RENDERING"
    SHORTS_CUTTING = "SHORTS_CUTTING"
    PACKAGING = "PACKAGING"
    FINAL_REVIEW = "FINAL_REVIEW"
    UPLOADING = "UPLOADING"
    UPLOADED_PRIVATE = "UPLOADED_PRIVATE"
    PUBLISHED = "PUBLISHED"
    FAILED = "FAILED"
    BLOCKED = "BLOCKED"
    CANCELLED = "CANCELLED"


class Gate(StrEnum):
    TOPIC = "topic"
    SCRIPT = "script"
    FINAL = "final"


PIPELINE: tuple[State, ...] = (
    State.IDEA_PROPOSED,
    State.SCRIPT_DRAFTING,
    State.SCRIPT_REVIEW,
    State.SCRIPT_LOCKED,
    State.VOICING,
    State.SCENE_PLANNING,
    State.RENDERING,
    State.SHORTS_CUTTING,
    State.PACKAGING,
    State.FINAL_REVIEW,
    State.UPLOADING,
    State.UPLOADED_PRIVATE,
    State.PUBLISHED,
)
SIDE_STATES = frozenset({State.FAILED, State.BLOCKED, State.CANCELLED})
# States where the engine waits for a human outside the engine (YouTube Studio).
HOLD_STATES = frozenset({State.UPLOADED_PRIVATE, State.PUBLISHED})

GATE_AT: dict[State, Gate] = {
    State.IDEA_PROPOSED: Gate.TOPIC,
    State.SCRIPT_REVIEW: Gate.SCRIPT,
    State.FINAL_REVIEW: Gate.FINAL,
}
# States that need no work and no approval: the engine steps straight through.
PASSTHROUGH = frozenset({State.SCRIPT_LOCKED})


@dataclass(frozen=True)
class Stage:
    worker: str
    resource: str
    produces: str


WORK: dict[State, Stage] = {
    State.SCRIPT_DRAFTING: Stage("script", "claude", "script"),
    State.VOICING: Stage("voice", "gpu", "voice"),
    State.SCENE_PLANNING: Stage("scenes", "claude", "scenes"),
    State.RENDERING: Stage("render", "render", "render"),
    State.SHORTS_CUTTING: Stage("shorts", "render", "shorts"),
    State.PACKAGING: Stage("packaging", "claude", "packaging"),
    State.UPLOADING: Stage("upload", "net", "upload"),
}

ARTIFACT_ORDER: tuple[str, ...] = (
    "topic", "script", "voice", "scenes", "render", "shorts", "packaging", "upload",
)

GATE_ARTIFACTS: dict[Gate, tuple[str, ...]] = {
    Gate.TOPIC: ("topic",),
    Gate.SCRIPT: ("script",),
    Gate.FINAL: ("render", "shorts", "packaging"),
}

REJECT_TARGET: dict[Gate, State] = {
    Gate.TOPIC: State.CANCELLED,
    Gate.SCRIPT: State.SCRIPT_DRAFTING,
    Gate.FINAL: State.SCENE_PLANNING,
}

# Artifacts a human may replace by hand, and the gate state the episode rewinds to.
REVISABLE: dict[str, State] = {
    "topic": State.IDEA_PROPOSED,
    "script": State.SCRIPT_REVIEW,
}


def state_index(state: State) -> int:
    """Position in PIPELINE. Raises ValueError for side states."""
    return PIPELINE.index(state)


def next_state(state: State) -> State:
    if state in SIDE_STATES:
        raise ValueError(f"{state} has no next state")
    index = PIPELINE.index(state)
    if index == len(PIPELINE) - 1:
        raise ValueError(f"{state} is the last state")
    return PIPELINE[index + 1]


def downstream_kinds(kind: str) -> tuple[str, ...]:
    """Artifact kinds produced after `kind`; they go stale when `kind` changes."""
    return ARTIFACT_ORDER[ARTIFACT_ORDER.index(kind) + 1:]
