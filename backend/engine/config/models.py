from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path

import yaml

from engine.config.loader import ConfigError

DEFAULT_MODELS = Path(__file__).resolve().parent / "models.yaml"


@dataclass(frozen=True)
class TaskModel:
    model: str
    effort: str | None
    thinking: bool
    estimate_tokens: int


class ModelTable:
    def __init__(self, tasks: dict[str, TaskModel]) -> None:
        self.tasks = tasks

    @classmethod
    def load(cls, path: Path = DEFAULT_MODELS) -> "ModelTable":
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        tasks = {
            name: TaskModel(
                model=str(spec["model"]),
                effort=spec.get("effort"),
                thinking=bool(spec.get("thinking", True)),
                estimate_tokens=int(spec.get("estimate_tokens", 0)),
            )
            for name, spec in (data.get("tasks") or {}).items()
        }
        return cls(tasks)

    def for_task(self, task: str, overrides: Mapping[str, str] | None = None) -> TaskModel:
        base = self.tasks.get(task)
        if base is None:
            raise ConfigError(f"unknown model task '{task}'; known: {sorted(self.tasks)}")
        overrides = overrides or {}
        model = overrides.get(task) or overrides.get(task.split(".")[0]) or base.model
        return replace(base, model=model)

    def estimate(self, tasks: Iterable[str], overrides: Mapping[str, str] | None = None) -> int:
        return sum(self.for_task(t, overrides).estimate_tokens for t in tasks)
