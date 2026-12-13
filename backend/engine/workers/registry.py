from __future__ import annotations

import os

from engine.adapters.claude import ClaudeBase, ClaudeClient, FakeClaude
from engine.adapters.remotion import FakeRenderer, RemotionRenderer, Renderer
from engine.config.models import ModelTable
from engine.prompts import PromptLibrary
from engine.settings import Settings
from engine.workers.base import PermanentError, Worker
from engine.workers.env import WorkerEnv
from engine.workers.fakes import FakeWorker
from engine.workers.packaging import PackagingWorker
from engine.workers.render import RenderWorker
from engine.workers.scenes import SceneWorker
from engine.workers.script import ScriptWorker
from engine.workers.shorts import ShortsWorker
from engine.workers.voice import VoiceWorker

MODES = ("real", "dry", "dry-render")


def real_claude(models: ModelTable) -> ClaudeClient:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise PermanentError("ANTHROPIC_API_KEY is not set (add it to .env at the repo root)")
    import anthropic

    return ClaudeClient(anthropic.Anthropic(), models)


def build_env(settings: Settings, mode: str, *, claude: ClaudeBase | None = None,
              renderer: Renderer | None = None) -> WorkerEnv:
    if mode not in MODES:
        raise ValueError(f"unknown worker mode '{mode}'; use one of {MODES}")
    models = ModelTable.load()
    if claude is None:
        claude = real_claude(models) if mode == "real" else FakeClaude(
            settings.root / "backend" / "tests" / "fixtures" / "claude")
    if renderer is None:
        renderer = FakeRenderer() if mode == "dry" else RemotionRenderer(settings.studio_dir, settings.tmp_dir)
    return WorkerEnv(claude=claude, prompts=PromptLibrary(settings.root), models=models, renderer=renderer,
                     tmp_dir=settings.tmp_dir, episodes_dir=settings.episodes_dir, studio_dir=settings.studio_dir)


def build_workers(settings: Settings, mode: str, *, claude: ClaudeBase | None = None,
                  renderer: Renderer | None = None) -> dict[str, Worker]:
    env = build_env(settings, mode, claude=claude, renderer=renderer)
    return {
        "script": ScriptWorker(env),
        "voice": VoiceWorker(env),
        "scenes": SceneWorker(env),
        "render": RenderWorker(env),
        "shorts": ShortsWorker(env),
        "packaging": PackagingWorker(env),
        "upload": FakeWorker("upload", ".json"),  # sub-project 5
    }
