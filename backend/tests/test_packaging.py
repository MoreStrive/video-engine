from __future__ import annotations

import json

from engine.adapters.claude import FakeClaude
from engine.adapters.remotion import FakeRenderer
from engine.workers.narration import Word
from engine.workers.packaging import (
    ACCENTS,
    PackagingOut,
    PackagingWorker,
    build_srt,
    fluent_objects,
    full_description,
    packaging_errors,
    srt_time,
    timestamp,
)
from tests.worker_helpers import FIXTURES, REPO, make_ctx, make_env, stage_script, stage_voice

PACK = json.loads((FIXTURES / "packaging.json").read_text(encoding="utf-8"))
CHAPTERS = [{"title": "Intro", "start": 0}, {"title": "The Yellow Giant", "start": 31.25},
            {"title": "The Rules of the Road", "start": 3725.0}]


def _inputs(tmp_path):
    script = stage_script(tmp_path)
    voice = stage_voice(tmp_path, script)
    scenes = tmp_path / "artifacts" / "scenes.v1"
    scenes.mkdir(parents=True)
    (scenes / "episode.json").write_text(json.dumps({"chapters": CHAPTERS[:2]}), encoding="utf-8")
    return {"script": script, "voice": voice, "scenes": scenes}


def test_packaging_worker_writes_everything(tmp_path):
    renderer, claude = FakeRenderer(), FakeClaude(FIXTURES)
    result = PackagingWorker(make_env(tmp_path, claude=claude, renderer=renderer)).run(make_ctx(_inputs(tmp_path)))
    names = sorted(p.name for p in result.dir.iterdir())
    assert names == ["captions.srt", "packaging.json"] + [f"thumb_{n}.png" for n in range(1, 6)]
    data = json.loads((result.dir / "packaging.json").read_text(encoding="utf-8"))
    assert data["titles"] == PACK["titles"] and data["tags"] == PACK["tags"]
    assert data["thumbnails"][0] == {"headline": "Every Bus Rule", "object": "bus", "accent": ACCENTS[0]}
    assert "Chapters\n0:00 Intro\n0:31 The Yellow Giant" in data["description"]
    assert "- School Bus Safety | NHTSA: https://www.nhtsa.gov/road-safety/school-bus-safety" in data["description"]
    thumbs = [d["props"] for kind, d in renderer.calls if kind == "thumbnail"]
    assert len(thumbs) == 5 and thumbs[4]["object"] == "police-car"
    prompt = claude.prompts_for("packaging")[0]
    assert "bus, " in prompt or ", bus" in prompt
    assert "- The Yellow Giant" in prompt
    srt = (result.dir / "captions.srt").read_text(encoding="utf-8")
    assert srt.startswith("1\n00:00:00,300 --> ")


def test_packaging_errors():
    objects = set(fluent_objects(REPO / "studio" / "packs" / "styles" / "flat-vector"))
    assert {"bus", "school", "automobile", "police-car"} <= objects
    good = PackagingOut.model_validate(PACK)
    assert packaging_errors(good, objects) == []
    bad = PackagingOut.model_validate({**PACK, "titles": PACK["titles"][:9],
                                       "thumbnails": PACK["thumbnails"][:4] + [{"headline": "x" * 41, "object": "unicorn-x"}],
                                       "tags": []})
    errors = packaging_errors(bad, objects)
    assert any("exactly 10 titles" in e for e in errors)
    assert any("41 characters" in e for e in errors)
    assert any("unicorn-x" in e for e in errors)
    assert any("tag" in e for e in errors)


def test_timestamps_and_description():
    assert timestamp(0) == "0:00" and timestamp(31.9) == "0:31" and timestamp(3725) == "1:02:05"
    text = full_description("Body.", CHAPTERS, [{"title": "T", "url": "https://u"}])
    assert text == "Body.\n\nChapters\n0:00 Intro\n0:31 The Yellow Giant\n1:02:05 The Rules of the Road\n\nSources\n- T: https://u"


def test_srt_groups_six_words_and_breaks_on_gaps():
    words = [Word(f"w{i}", i * 0.4, i * 0.4 + 0.36) for i in range(8)]
    words.append(Word("late", 10.0, 10.4))
    srt = build_srt(words)
    blocks = srt.strip().split("\n\n")
    assert len(blocks) == 3
    assert blocks[0] == "1\n00:00:00,000 --> 00:00:02,360\nw0 w1 w2 w3 w4 w5"
    assert blocks[1] == "2\n00:00:02,400 --> 00:00:03,160\nw6 w7"
    assert blocks[2] == "3\n00:00:10,000 --> 00:00:10,400\nlate"
    assert srt_time(3725.5) == "01:02:05,500"


def test_packaging_errors_counts_chapters_and_sources_in_description():
    objects = set(fluent_objects(REPO / "studio" / "packs" / "styles" / "flat-vector"))
    pack = PackagingOut.model_validate({**PACK, "description": "d" * 4900})
    assert packaging_errors(pack, objects) == []
    sources = [{"title": "S" * 40, "url": "https://example.com/" + "u" * 40}] * 3
    errors = packaging_errors(pack, objects, CHAPTERS, sources)
    assert any("after chapters and sources; max 5000" in e for e in errors)
