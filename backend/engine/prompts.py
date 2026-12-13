from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, TemplateNotFound, UndefinedError

from engine.config.loader import ConfigError
from engine.config.schemas import FormatPack
from engine.workers.base import WorkerContext


class PromptLibrary:
    """Jinja2 prompt templates under <root>/packs. Missing variables are errors, never blanks."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.env = Environment(
            loader=FileSystemLoader(str(self.root / "packs")),
            undefined=StrictUndefined,
            autoescape=False,
            keep_trailing_newline=True,
            trim_blocks=True,
            lstrip_blocks=True,
        )

    def _render(self, name: str, variables: dict) -> str:
        try:
            return self.env.get_template(name).render(**variables).strip()
        except TemplateNotFound as exc:
            raise ConfigError(f"prompt template not found: packs/{name}") from exc
        except UndefinedError as exc:
            raise ConfigError(f"packs/{name}: {exc}") from exc

    def render(self, fmt: FormatPack, name: str, **variables) -> str:
        source = fmt.prompts_from or fmt.id
        return self._render(f"formats/{source}/prompts/{name}.md.j2", variables)

    def render_idea(self, **variables) -> str:
        return self._render("ideas/idea.md.j2", variables)


def base_vars(ctx: WorkerContext) -> dict:
    return {
        "profile": ctx.profile,
        "format": ctx.format,
        "note": ctx.note,
        "episode": {"id": ctx.episode.id, "title": ctx.episode.title},
    }
