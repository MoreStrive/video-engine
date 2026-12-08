from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from engine.config.schemas import ChannelProfile, FormatPack
from engine.core.budget import Usage
from engine.core.episodes import Episode


class TransientError(Exception):
    """Worth retrying with backoff: network, 429, 5xx, no GPU available."""


class PermanentError(Exception):
    """Retrying will not help: bad credentials, bad config, invalid input."""


@dataclass(frozen=True)
class WorkerContext:
    episode: Episode
    profile: ChannelProfile
    format: FormatPack
    # Latest non-stale artifacts before this stage, keyed by kind, plus
    # "previous" (this stage's own last output) when the stage is being redone.
    inputs: dict[str, Path]
    # Rejection or edit note from the human; empty on a first run.
    note: str


@dataclass(frozen=True)
class WorkerResult:
    data: bytes
    ext: str
    usage: list[Usage]


class Worker(Protocol):
    """Workers never change episode state; the orchestrator does."""

    name: str

    def estimate(self, ctx: WorkerContext) -> list[Usage]: ...

    def run(self, ctx: WorkerContext) -> WorkerResult: ...
