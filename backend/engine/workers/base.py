from __future__ import annotations

import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from engine.config.schemas import ChannelProfile, FormatPack
from engine.core.budget import Usage
from engine.core.episodes import Episode

if TYPE_CHECKING:
    from engine.adapters.claude import Tally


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
    # Owned by the orchestrator so Claude spend survives a failed run.
    tally: Tally | None = None


@dataclass(frozen=True)
class CostLine:
    """Token counts of one model call; priced later from pricing.yaml."""

    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    web_searches: int = 0


@dataclass(frozen=True)
class WorkerResult:
    """Either one file (`data` + `ext`) or a folder (`dir`, made with staging_dir)."""

    data: bytes | None = None
    ext: str = ""
    usage: list[Usage] = field(default_factory=list)
    dir: Path | None = None
    costs: list[CostLine] = field(default_factory=list)

    def __post_init__(self) -> None:
        if (self.data is None) == (self.dir is None):
            raise ValueError("WorkerResult needs exactly one of 'data' or 'dir'")


class Worker(Protocol):
    """Workers never change episode state; the orchestrator does."""

    name: str

    def estimate(self, ctx: WorkerContext) -> list[Usage]: ...

    def run(self, ctx: WorkerContext) -> WorkerResult: ...


@contextmanager
def staging_dir(tmp_root: Path, name: str) -> Iterator[Path]:
    """A fresh folder under tmp_root for a directory artifact; removed if the block raises."""
    tmp_root = Path(tmp_root)
    tmp_root.mkdir(parents=True, exist_ok=True)
    path = Path(tempfile.mkdtemp(prefix=f"{name}-", dir=tmp_root))
    try:
        yield path
    except BaseException:
        shutil.rmtree(path, ignore_errors=True)
        raise


def input_path(ctx: WorkerContext, kind: str, name: str | None = None) -> Path:
    """Path of an input artifact (or a file inside a directory artifact)."""
    base = ctx.inputs.get(kind)
    if base is None:
        raise PermanentError(f"missing input artifact '{kind}'")
    path = Path(base) / name if name else Path(base)
    if not path.exists():
        raise PermanentError(f"input artifact '{kind}' has no '{name}'")
    return path
