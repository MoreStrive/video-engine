from __future__ import annotations

from pathlib import Path

import pytest

from engine.config.loader import ConfigError, load_config
from engine.config.models import DEFAULT_MODELS, ModelTable, TaskModel
from engine.config.schemas import FormatPack
from engine.core.states import State
from engine.prompts import PromptLibrary, base_vars
from engine.settings import DEFAULT_ROOT
from tests.factories import LONG_FORMAT, approve, build_orchestrator, load_test_config, make_config_tree, write_yaml


def test_model_table_defaults_follow_the_spec():
    table = ModelTable.load(DEFAULT_MODELS)
    assert table.for_task("script.write") == TaskModel("claude-opus-5-5", "high", True, table.tasks["script.write"].estimate_tokens)
    assert table.for_task("script.research").model == "claude-opus-5-5"
    for task in ("idea", "script.factcheck", "scenes", "shorts", "packaging"):
        assert table.for_task(task).model == "claude-sonnet-5-5"
        assert table.for_task(task).effort == "medium"
    smoke = table.for_task("smoke")
    assert smoke.model == "claude-haiku-5-5" and smoke.thinking is False and smoke.effort is None


def test_model_overrides_by_task_then_prefix():
    table = ModelTable.load(DEFAULT_MODELS)
    assert table.for_task("script.write", {"script": "claude-sonnet-5-5"}).model == "claude-sonnet-5-5"
    assert table.for_task("script.write", {"script": "x", "script.write": "y"}).model == "y"
    assert table.for_task("scenes", {"script": "x"}).model == "claude-sonnet-5-5"
    with pytest.raises(ConfigError, match="unknown model task"):
        table.for_task("nope")
    assert table.estimate(["scenes", "shorts"], {}) == (
        table.tasks["scenes"].estimate_tokens + table.tasks["shorts"].estimate_tokens
    )


def test_repo_config_has_explainer_test_and_idea_defaults():
    config = load_config(DEFAULT_ROOT)
    test_fmt = config.formats["explainer-test"]
    assert test_fmt.kind == "long"
    assert test_fmt.target_minutes == (2, 3)
    assert test_fmt.target_words == (300, 450)
    assert test_fmt.chapters == 2
    assert test_fmt.prompts_from == "explainer-long"
    assert config.formats["explainer-long"].chapters == 5
    profile = config.profiles["example-channel"]
    assert profile.ideas.per_run == 5 and profile.ideas.outlier_ratio == 3.0


def test_unknown_prompts_from_is_a_config_error(tmp_path):
    root = make_config_tree(tmp_path)
    write_yaml(root / "packs" / "formats" / "bad-long" / "format.yaml",
               {**LONG_FORMAT, "id": "bad-long", "prompts_from": "missing"})
    with pytest.raises(ConfigError, match="prompts_from"):
        load_config(root)


def _lib(tmp_path: Path) -> PromptLibrary:
    prompts = tmp_path / "packs" / "formats" / "explainer-long" / "prompts"
    prompts.mkdir(parents=True)
    (prompts / "hello.md.j2").write_text("Hi {{ episode.title }} ({{ format.id }})\n", encoding="utf-8")
    (prompts / "strict.md.j2").write_text("{{ missing_var }}", encoding="utf-8")
    ideas = tmp_path / "packs" / "ideas"
    ideas.mkdir(parents=True)
    (ideas / "idea.md.j2").write_text("Ideas for {{ name }}", encoding="utf-8")
    return PromptLibrary(tmp_path)


def test_prompt_library_follows_prompts_from(tmp_path):
    lib = _lib(tmp_path)
    test_fmt = FormatPack.model_validate({**LONG_FORMAT, "id": "explainer-test", "prompts_from": "explainer-long"})
    assert lib.render(test_fmt, "hello", episode={"title": "T"}, format=test_fmt) == "Hi T (explainer-test)"
    assert lib.render_idea(name="X") == "Ideas for X"


def test_prompt_library_errors_are_config_errors(tmp_path):
    lib = _lib(tmp_path)
    fmt = FormatPack.model_validate(LONG_FORMAT)
    with pytest.raises(ConfigError, match="strict.md.j2"):
        lib.render(fmt, "strict")
    with pytest.raises(ConfigError, match="nothere"):
        lib.render(fmt, "nothere")


def test_base_vars_and_repo_system_prompt(conn, tmp_path, clock):
    from engine.workers.base import WorkerContext

    config = load_config(DEFAULT_ROOT)
    orch = build_orchestrator(conn, tmp_path, clock)
    ep = orch.create_episode("test-channel", "Every Bus Explained", {"title": "x"})
    ctx = WorkerContext(episode=ep, profile=config.profiles["example-channel"],
                        format=config.formats["explainer-test"], inputs={}, note="tighter")
    variables = base_vars(ctx)
    assert variables["episode"] == {"id": ep.id, "title": "Every Bus Explained"}
    assert variables["note"] == "tighter"
    text = PromptLibrary(DEFAULT_ROOT).render(ctx.format, "system", **variables)
    assert "Example Channel" in text and "medical advice" in text


def test_create_episode_with_format_override(conn, tmp_path, clock):
    from engine.workers.base import WorkerResult

    root = make_config_tree(tmp_path / "cfg")
    write_yaml(root / "packs" / "formats" / "explainer-test" / "format.yaml",
               {**LONG_FORMAT, "id": "explainer-test", "target_minutes": [2, 3]})
    config = load_config(root)
    seen = []

    class Spy:
        name = "script"

        def estimate(self, ctx):
            return []

        def run(self, ctx):
            seen.append(ctx.format.id)
            return WorkerResult(data=b"# s", ext=".md")

    from engine.orchestrator import Orchestrator
    from engine.workers.fakes import fake_workers

    workers = fake_workers()
    workers["script"] = Spy()
    orch = Orchestrator(conn, config, tmp_path / "episodes", workers, clock=clock)
    ep = orch.create_episode("test-channel", "T", {"title": "T"}, format_id="explainer-test")
    assert ep.format_id == "explainer-test"
    approve(orch, ep.id)
    orch.run_until_idle()
    assert seen == ["explainer-test"]
    with pytest.raises(ValueError, match="not a long format"):
        orch.create_episode("test-channel", "T", {"title": "T"}, format_id="shorts-cutdown")
