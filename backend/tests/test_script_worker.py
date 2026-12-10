from __future__ import annotations

import json
import shutil

import pytest

from engine.adapters.claude import FakeClaude
from engine.workers.base import PermanentError
from engine.workers.script import (
    Outline,
    Research,
    ScriptWorker,
    outline_errors,
    research_errors,
    script_errors,
)
from tests.worker_helpers import FIXTURES, make_ctx, make_env, stage_script

MD = (FIXTURES / "script.write.md").read_text(encoding="utf-8")
RESEARCH = json.loads((FIXTURES / "script.research.json").read_text(encoding="utf-8"))


def _topic(tmp_path):
    path = tmp_path / "topic.v1.json"
    path.write_text(json.dumps({"title": "Every School Bus Rule, Explained", "angles": ["a", "b", "c"]}),
                    encoding="utf-8")
    return path


def test_first_run_researches_outlines_writes_and_checks(tmp_path):
    claude = FakeClaude(FIXTURES)
    env = make_env(tmp_path, claude=claude)
    result = ScriptWorker(env).run(make_ctx({"topic": _topic(tmp_path)}))
    assert sorted(p.name for p in result.dir.iterdir()) == ["factcheck.json", "script.md", "sources.json"]
    assert (result.dir / "script.md").read_text(encoding="utf-8").strip() == MD.strip()
    assert json.loads((result.dir / "sources.json").read_text(encoding="utf-8")) == RESEARCH["sources"]
    assert json.loads((result.dir / "factcheck.json").read_text(encoding="utf-8"))["flags"][0]["sentence_index"] == 4
    assert [c["task"] for c in claude.calls] == ["script.research", "script.outline", "script.write", "script.factcheck"]
    assert claude.calls[0]["mode"] == "research"
    assert "Every School Bus Rule, Explained" in claude.calls[0]["prompt"]
    assert "Example Channel" in claude.calls[0]["system"]
    assert "exactly 2 chapters" in claude.calls[1]["prompt"]
    assert "[s5]" in claude.calls[2]["prompt"]
    assert "[0] Every school day" in claude.calls[3]["prompt"]
    assert result.costs and result.usage[0].amount == 4 * 150


def test_bad_word_count_is_sent_back_once_then_fixed(tmp_path):
    claude = FakeClaude(FIXTURES, responses={"script.write": ["## Too short\nOnly a few words [s1].", MD]})
    result = ScriptWorker(make_env(tmp_path, claude=claude)).run(make_ctx({"topic": _topic(tmp_path)}))
    assert (result.dir / "script.md").exists()
    retry = claude.prompts_for("script.write")[1]
    assert "words" in retry and "Problems:" in retry


def test_revision_reuses_sources_and_sends_note_and_previous(tmp_path):
    previous = stage_script(tmp_path)
    claude = FakeClaude(FIXTURES)
    ctx = make_ctx({"topic": _topic(tmp_path), "previous": previous}, note="Make the hook punchier")
    result = ScriptWorker(make_env(tmp_path, claude=claude)).run(ctx)
    assert [c["task"] for c in claude.calls] == ["script.write", "script.factcheck"]
    prompt = claude.prompts_for("script.write")[0]
    assert "Make the hook punchier" in prompt
    assert "This is a revision" in prompt and "nearly half a million" in prompt
    assert json.loads((result.dir / "sources.json").read_text(encoding="utf-8")) == RESEARCH["sources"]


def test_too_few_sources_fails_after_repairs(tmp_path):
    thin = {"notes": ["n"], "sources": RESEARCH["sources"][:2]}
    claude = FakeClaude(FIXTURES, responses={"script.research": [thin, thin, thin]})
    with pytest.raises(PermanentError, match="at least 5 sources"):
        ScriptWorker(make_env(tmp_path, claude=claude)).run(make_ctx({"topic": _topic(tmp_path)}))
    assert not any((tmp_path / "tmp").glob("*"))


def test_checks():
    from engine.config.loader import load_config
    from engine.settings import DEFAULT_ROOT

    fmt = load_config(DEFAULT_ROOT).formats["explainer-test"]
    assert script_errors(MD, fmt, {1, 2, 3, 4, 5}) == []
    errors = script_errors(MD, fmt, {1, 2})
    assert any("[s3]" in e for e in errors)
    assert any("between" in e for e in script_errors("## A\nShort [s1].", fmt, {1}))
    assert any("chapter" in e for e in script_errors(" ".join(["word"] * 380) + ".", fmt, set()))
    research = Research.model_validate(RESEARCH)
    assert research_errors(research) == []
    dup = Research.model_validate({"notes": [], "sources": RESEARCH["sources"] + [RESEARCH["sources"][0]]})
    assert any("unique" in e for e in research_errors(dup))
    outline = Outline.model_validate(json.loads((FIXTURES / "script.outline.json").read_text(encoding="utf-8")))
    assert outline_errors(outline, 2) == []
    assert outline_errors(outline, 5) == ["the outline needs exactly 5 chapters, got 2"]


def test_estimate_covers_all_four_calls(tmp_path):
    env = make_env(tmp_path)
    tokens = env.models.estimate(["script.research", "script.outline", "script.write", "script.factcheck"])
    assert ScriptWorker(env).estimate(make_ctx({}))[0].amount == tokens
