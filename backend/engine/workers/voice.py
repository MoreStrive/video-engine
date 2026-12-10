from __future__ import annotations

from engine.core.budget import Usage
from engine.workers.base import PermanentError, WorkerContext, WorkerResult, input_path, staging_dir
from engine.workers.env import WorkerEnv, dir_result
from engine.workers.narration import dump_words, estimate_words, parse_script, write_silent_wav


class VoiceWorker:
    """Draft voice: silent audio with estimated word timings. Sub-project 2 replaces it with real TTS."""

    name = "voice"

    def __init__(self, env: WorkerEnv) -> None:
        self.env = env

    def estimate(self, ctx: WorkerContext) -> list[Usage]:
        return []

    def run(self, ctx: WorkerContext) -> WorkerResult:
        chapters = parse_script(input_path(ctx, "script", "script.md").read_text(encoding="utf-8"))
        if not chapters:
            raise PermanentError("the script has no narration")
        words, duration = estimate_words(chapters)
        with staging_dir(self.env.tmp_dir, "voice") as out:
            write_silent_wav(out / "narration.wav", duration)
            (out / "words.json").write_text(dump_words(words), encoding="utf-8")
        return dir_result(out)
