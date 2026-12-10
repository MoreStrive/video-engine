from __future__ import annotations

import json

import pytest

from engine.adapters.claude import FakeClaude
from engine.adapters.remotion import FakeRenderer
from engine.workers.base import PermanentError
from engine.workers.narration import load_words, parse_script, sentence_spans, wav_seconds
from engine.workers.scenes import ChapterScenes, SceneWorker, assemble, chapter_errors, errors_by_chapter
from tests.worker_helpers import FIXTURES, make_ctx, make_env, stage_script, stage_voice

PLAN = json.loads((FIXTURES / "scenes.json").read_text(encoding="utf-8"))
NAMES = {"TitleCard", "BackdropSet", "VehicleSet"}


def _inputs(tmp_path):
    script = stage_script(tmp_path)
    return {"script": script, "voice": stage_voice(tmp_path, script)}


def test_scene_worker_builds_a_continuous_episode(tmp_path):
    claude, renderer = FakeClaude(FIXTURES), FakeRenderer()
    inputs = _inputs(tmp_path)
    result = SceneWorker(make_env(tmp_path, claude=claude, renderer=renderer)).run(make_ctx(inputs))
    assert sorted(p.name for p in result.dir.iterdir()) == ["contact-sheet.png", "episode.json", "missing.json"]
    spec = json.loads((result.dir / "episode.json").read_text(encoding="utf-8"))
    assert spec["version"] == 1 and spec["style"] == "flat-vector" and spec["fps"] == 30
    assert spec["captions"] is True
    assert spec["audio"] == {"narration": "voice/narration.wav", "words": "voice/words.json"}
    assert spec["duration"] == wav_seconds(inputs["voice"] / "narration.wav")
    scenes = spec["scenes"]
    assert len(scenes) == 6 and scenes[0]["start"] == 0
    assert all(a["end"] == b["start"] for a, b in zip(scenes, scenes[1:]))
    assert scenes[-1]["end"] == spec["duration"]
    assert [s["id"] for s in scenes[:3]] == ["c0s0", "c0s1", "c1s0"]
    assert scenes[1]["layers"][1] == {"component": "VehicleSet", "props": {"object": "bus", "motion": "drive-in", "size": 34}}
    assert [c["title"] for c in spec["chapters"]] == ["Intro", "The Yellow Giant", "The Rules of the Road"]
    assert spec["chapters"][0]["start"] == 0 and spec["chapters"][1]["start"] == scenes[2]["start"]
    missing = json.loads((result.dir / "missing.json").read_text(encoding="utf-8"))
    assert len(missing) == 3 and missing[0] == {"chapter": "Intro", "scene": "c0s1",
                                               "missing": "a crash-test dummy inside a bus seat"}
    assert len(claude.prompts_for("scenes")) == 3
    call = claude.calls[0]
    assert '"components"' in call["cached"] and "[0] 0.3-" in call["prompt"]
    assert [k for k, _ in renderer.calls] == ["validate", "contact_sheet"]


def test_studio_errors_send_only_the_broken_chapter_back(tmp_path):
    renderer = FakeRenderer(validate_results=[["scene c1s1 layer 1 (VehicleSet): size: too big"]])
    claude = FakeClaude(FIXTURES)
    SceneWorker(make_env(tmp_path, claude=claude, renderer=renderer)).run(make_ctx(_inputs(tmp_path)))
    prompts = claude.prompts_for("scenes")
    assert len(prompts) == 4
    assert "size: too big" in prompts[3] and "chapter 2 of 3" in prompts[3]


def test_studio_errors_that_never_go_away_fail(tmp_path):
    bad = ["scene c0s0 layer 0 (TitleCard): title: required"]
    renderer = FakeRenderer(validate_results=[bad, bad, bad])
    with pytest.raises(PermanentError, match="still invalid"):
        SceneWorker(make_env(tmp_path, renderer=renderer)).run(make_ctx(_inputs(tmp_path)))
    assert not any((tmp_path / "tmp").glob("*"))


def test_chapter_errors():
    plan = ChapterScenes.model_validate(PLAN)
    assert chapter_errors(plan, 6, NAMES) == []
    assert any("sentence 0" in e for e in chapter_errors(
        ChapterScenes.model_validate({"scenes": PLAN["scenes"][1:]}), 6, NAMES))
    assert any("between 0 and 1" in e for e in chapter_errors(plan, 2, NAMES))
    assert any("unknown component" in e for e in chapter_errors(plan, 6, {"TitleCard"}))
    broken = json.loads(json.dumps(PLAN))
    broken["scenes"][0]["layers"][0]["props"] = "{not json"
    assert any("not valid JSON" in e for e in chapter_errors(ChapterScenes.model_validate(broken), 6, NAMES))
    swapped = json.loads(json.dumps(PLAN))
    swapped["scenes"][1]["start_sentence"] = 0
    assert any("increase" in e for e in chapter_errors(ChapterScenes.model_validate(swapped), 6, NAMES))


def test_assemble_and_error_mapping(tmp_path):
    chapters = parse_script((FIXTURES / "script.write.md").read_text(encoding="utf-8"))
    voice = stage_voice(tmp_path, stage_script(tmp_path))
    spans = sentence_spans(chapters, load_words(voice / "words.json"))
    plan = ChapterScenes.model_validate(PLAN)
    spec = assemble("flat-vector", chapters, spans, {0: plan, 1: plan, 2: plan}, 160.0, music=True)
    assert spec["audio"]["music"] == "music/bed.wav"
    assert spec["scenes"][1]["start"] == spans[0][2][0]
    mapped, unmapped = errors_by_chapter(
        ["scene c2s1 layer 0 (X): bad", "scenes.2.start: off", "style mismatch"], spec["scenes"])
    assert mapped == {2: ["scene c2s1 layer 0 (X): bad"], 1: ["scenes.2.start: off"]}
    assert unmapped == ["style mismatch"]
