from __future__ import annotations

import json
import shutil
from pathlib import Path

from engine.adapters.claude import FakeClaude
from engine.adapters.remotion import FakeRenderer
from engine.config.loader import load_config
from engine.config.models import ModelTable
from engine.core.episodes import Episode
from engine.core.states import State
from engine.prompts import PromptLibrary
from engine.settings import DEFAULT_ROOT
from engine.workers.base import WorkerContext
from engine.workers.env import WorkerEnv

REPO = DEFAULT_ROOT
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "claude"
_CONFIG = load_config(REPO)


def make_env(tmp_path: Path, claude=None, renderer=None) -> WorkerEnv:
    return WorkerEnv(
        claude=claude if claude is not None else FakeClaude(FIXTURES),
        prompts=PromptLibrary(REPO),
        models=ModelTable.load(),
        renderer=renderer if renderer is not None else FakeRenderer(),
        tmp_dir=Path(tmp_path) / "tmp",
        episodes_dir=Path(tmp_path) / "episodes",
        studio_dir=REPO / "studio",
    )


def make_ctx(inputs: dict[str, Path], note: str = "", format_id: str = "explainer-test",
             title: str = "Every School Bus Rule, Explained") -> WorkerContext:
    episode = Episode(id="ep1", channel_id="example-channel", format_id=format_id,
                      state=State.SCRIPT_DRAFTING, resume_state=None, title=title,
                      pack_revision="test", status_note=note)
    return WorkerContext(episode=episode, profile=_CONFIG.profiles["example-channel"],
                         format=_CONFIG.formats[format_id], inputs=dict(inputs), note=note)


def stage_script(tmp_path: Path) -> Path:
    """A finished script artifact folder built from the fixtures."""
    out = Path(tmp_path) / "artifacts" / "script.v1"
    out.mkdir(parents=True, exist_ok=True)
    shutil.copy(FIXTURES / "script.write.md", out / "script.md")
    research = json.loads((FIXTURES / "script.research.json").read_text(encoding="utf-8"))
    (out / "sources.json").write_text(json.dumps(research["sources"], indent=2), encoding="utf-8")
    (out / "factcheck.json").write_text('{"flags": []}', encoding="utf-8")
    return out


def stage_voice(tmp_path: Path, script_dir: Path) -> Path:
    from engine.workers.voice import VoiceWorker

    env = make_env(tmp_path)
    result = VoiceWorker(env).run(make_ctx({"script": script_dir}))
    target = Path(tmp_path) / "artifacts" / "voice.v1"
    shutil.move(str(result.dir), target)
    return target
