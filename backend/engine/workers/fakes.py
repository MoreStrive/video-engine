from __future__ import annotations

import json
from dataclasses import dataclass

from engine.core.budget import Usage
from engine.workers.base import PermanentError, TransientError, WorkerContext, WorkerResult


@dataclass
class FakeWorker:
    """Deterministic stand-in for a real worker, used by tests and `engine dry-run`."""

    name: str
    ext: str = ".json"
    claude_tokens: int = 1000
    gpu_minutes: float = 0.0
    fail_times: int = 0
    permanent: bool = False
    calls: int = 0

    def _usage(self) -> list[Usage]:
        usage = []
        if self.claude_tokens:
            usage.append(Usage("claude_tokens", self.claude_tokens))
        if self.gpu_minutes:
            usage.append(Usage("gpu_minutes", self.gpu_minutes))
        return usage

    def estimate(self, ctx: WorkerContext) -> list[Usage]:
        return self._usage()

    def run(self, ctx: WorkerContext) -> WorkerResult:
        self.calls += 1
        if self.permanent:
            raise PermanentError(f"{self.name}: simulated permanent failure")
        if self.calls <= self.fail_times:
            raise TransientError(f"{self.name}: simulated transient failure #{self.calls}")
        body = {
            "worker": self.name,
            "episode_id": ctx.episode.id,
            "channel_id": ctx.profile.id,
            "format_id": ctx.format.id,
            "inputs": sorted(ctx.inputs),
            "note": ctx.note,
        }
        data = json.dumps(body, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
        return WorkerResult(data=data, ext=self.ext, usage=self._usage())


def fake_workers() -> dict[str, FakeWorker]:
    workers = [
        FakeWorker("script", ext=".md", claude_tokens=50_000),
        FakeWorker("voice", claude_tokens=0, gpu_minutes=5),
        FakeWorker("scenes", claude_tokens=80_000),
        FakeWorker("render", claude_tokens=0),
        FakeWorker("shorts", claude_tokens=0),
        FakeWorker("packaging", claude_tokens=10_000),
        FakeWorker("upload", claude_tokens=0),
    ]
    return {worker.name: worker for worker in workers}
