from __future__ import annotations

import json

import pytest

from engine.adapters.claude import FakeClaude
from engine.adapters.remotion import FakeRenderer
from engine.config.schemas import ShortsRules
from engine.workers.base import PermanentError
from engine.workers.narration import load_words, parse_script, sentence_spans
from engine.workers.render import RenderWorker
from engine.workers.shorts import Line, Picks, ShortsWorker, flat_sentences, pick_errors
from tests.worker_helpers import FIXTURES, make_ctx, make_env, stage_script, stage_voice

PICKS = json.loads((FIXTURES / "shorts.json").read_text(encoding="utf-8"))


def _inputs(tmp_path):
    script = stage_script(tmp_path)
    voice = stage_voice(tmp_path, script)
    scenes = tmp_path / "artifacts" / "scenes.v1"
    scenes.mkdir(parents=True)
    (scenes / "episode.json").write_text("{}", encoding="utf-8")
    return {"script": script, "voice": voice, "scenes": scenes}


def _lines(inputs):
    chapters = parse_script((inputs["script"] / "script.md").read_text(encoding="utf-8"))
    return flat_sentences(chapters, sentence_spans(chapters, load_words(inputs["voice"] / "words.json")))


def test_render_worker_renders_the_long_video(tmp_path):
    renderer = FakeRenderer()
    inputs = _inputs(tmp_path)
    result = RenderWorker(make_env(tmp_path, renderer=renderer)).run(make_ctx(inputs))
    assert [p.name for p in result.dir.iterdir()] == ["long.mp4"]
    assert renderer.calls == [("episode", {"out": result.dir / "long.mp4"})]
    assert RenderWorker(make_env(tmp_path)).estimate(make_ctx({})) == []


def test_shorts_worker_renders_each_pick(tmp_path):
    renderer, claude = FakeRenderer(), FakeClaude(FIXTURES)
    inputs = _inputs(tmp_path)
    ctx = make_ctx(inputs, format_id="shorts-cutdown")
    result = ShortsWorker(make_env(tmp_path, claude=claude, renderer=renderer)).run(ctx)
    names = sorted(p.name for p in result.dir.iterdir())
    assert names == ["picks.json", "short_1.mp4", "short_2.mp4", "short_3.mp4"]
    lines = _lines(inputs)
    picks = json.loads((result.dir / "picks.json").read_text(encoding="utf-8"))
    assert [(p["n"], p["start_sentence"], p["end_sentence"], p["file"]) for p in picks] == [
        (1, 0, 7, "short_1.mp4"), (2, 8, 15, "short_2.mp4"), (3, 20, 27, "short_3.mp4")]
    assert picks[0]["start"] == lines[0].start and picks[0]["end"] == lines[7].end
    shorts = [details for kind, details in renderer.calls if kind == "short"]
    assert [(d["start"], d["end"], d["hook"]) for d in shorts][0] == (lines[0].start, lines[7].end,
                                                                     "Why are school buses yellow?")
    prompt = claude.prompts_for("shorts")[0]
    assert "between 30 and 59 seconds" in prompt and "[31]" in prompt
    assert "Short" in claude.calls[0]["system"]


def test_overlapping_picks_are_sent_back(tmp_path):
    overlapping = json.loads(json.dumps(PICKS))
    overlapping["picks"][1]["start_sentence"] = 5
    claude = FakeClaude(FIXTURES, responses={"shorts": [overlapping, PICKS]})
    ShortsWorker(make_env(tmp_path, claude=claude)).run(make_ctx(_inputs(tmp_path), format_id="shorts-cutdown"))
    assert "overlap" in claude.prompts_for("shorts")[1]


def test_pick_errors(tmp_path):
    lines = [Line(i, f"s{i}", i * 5.0, i * 5.0 + 4.5) for i in range(30)]
    rules = ShortsRules(count=2, min_seconds=30, max_seconds=59)
    good = Picks.model_validate({"picks": [
        {"start_sentence": 0, "end_sentence": 6, "hook": "h", "why": "w"},
        {"start_sentence": 10, "end_sentence": 16, "hook": "h", "why": "w"}]})
    assert pick_errors(good, lines, rules) == []
    assert any("exactly 3" in e for e in pick_errors(good, lines, ShortsRules(count=3)))
    short = Picks.model_validate({"picks": [
        {"start_sentence": 0, "end_sentence": 1, "hook": "h", "why": "w"},
        {"start_sentence": 10, "end_sentence": 16, "hook": "x" * 81, "why": "w"}]})
    errors = pick_errors(short, lines, rules)
    assert any("lasts 9.5s" in e for e in errors) and any("81 characters" in e for e in errors)
    out_of_range = Picks.model_validate({"picks": [
        {"start_sentence": 25, "end_sentence": 40, "hook": "h", "why": "w"},
        {"start_sentence": 0, "end_sentence": 6, "hook": "h", "why": "w"}]})
    assert any("<= 29" in e for e in pick_errors(out_of_range, lines, rules))


def test_short_format_is_required(tmp_path):
    with pytest.raises(PermanentError, match="shorts rules"):
        ShortsWorker(make_env(tmp_path)).run(make_ctx(_inputs(tmp_path)))
