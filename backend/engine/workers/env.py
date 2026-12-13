from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from engine.adapters.claude import CallContext, ClaudeBase, Tally
from engine.adapters.remotion import Renderer
from engine.config.models import ModelTable
from engine.core.budget import Usage
from engine.prompts import PromptLibrary
from engine.workers.base import WorkerContext, WorkerResult


@dataclass(frozen=True)
class WorkerEnv:
    """What every real worker needs: adapters plus where to put things."""

    claude: ClaudeBase
    prompts: PromptLibrary
    models: ModelTable
    renderer: Renderer
    tmp_dir: Path
    episodes_dir: Path
    studio_dir: Path

    def call_context(self, ctx: WorkerContext) -> CallContext:
        failed = self.episodes_dir / ctx.episode.channel_id / ctx.episode.id / "failed"
        return CallContext(tally=ctx.tally if ctx.tally is not None else Tally(), overrides=dict(ctx.profile.models), failed_dir=failed)

    def estimate(self, ctx: WorkerContext, *tasks: str) -> list[Usage]:
        tokens = self.models.estimate(tasks, ctx.profile.models)
        return [Usage("claude_tokens", tokens)] if tokens else []

    def style_dir(self, style: str) -> Path:
        return self.studio_dir / "packs" / "styles" / style

    def media(self, style: str, voice_dir: Path) -> dict[str, Path]:
        media = {
            "voice/narration.wav": Path(voice_dir) / "narration.wav",
            "voice/words.json": Path(voice_dir) / "words.json",
        }
        bed = self.style_dir(style) / "music" / "bed.wav"
        if bed.exists():
            media["music/bed.wav"] = bed
        return media


def dir_result(out: Path, cc: CallContext | None = None) -> WorkerResult:
    if cc is None:
        return WorkerResult(dir=out)
    return WorkerResult(dir=out, usage=cc.tally.usage(), costs=list(cc.tally.lines))
