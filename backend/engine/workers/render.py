from __future__ import annotations

from engine.core.budget import Usage
from engine.workers.base import WorkerContext, WorkerResult, input_path, staging_dir
from engine.workers.env import WorkerEnv, dir_result


class RenderWorker:
    """Renders the long video. The studio checks duration and size with ffprobe."""

    name = "render"

    def __init__(self, env: WorkerEnv) -> None:
        self.env = env

    def estimate(self, ctx: WorkerContext) -> list[Usage]:
        return []

    def run(self, ctx: WorkerContext) -> WorkerResult:
        episode_json = input_path(ctx, "scenes", "episode.json")
        media = self.env.media(ctx.profile.style, input_path(ctx, "voice"))
        with staging_dir(self.env.tmp_dir, "render") as out:
            self.env.renderer.render_episode(episode_json, media, out / "long.mp4")
        return dir_result(out)
