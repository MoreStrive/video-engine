from __future__ import annotations

import json
import wave

import pytest

from engine.workers.narration import (
    CHAPTER_PAUSE,
    INTRO,
    LEAD_IN,
    TAIL,
    Chapter,
    estimate_words,
    load_words,
    parse_script,
    sentence_spans,
    source_tags,
    wav_seconds,
    word_count,
    write_silent_wav,
)
from engine.workers.voice import VoiceWorker
from tests.worker_helpers import FIXTURES, make_ctx, make_env, stage_script

MD = (FIXTURES / "script.write.md").read_text(encoding="utf-8")


def test_parse_script_splits_chapters_and_sentences():
    chapters = parse_script(MD)
    assert [c.title for c in chapters] == [INTRO, "The Yellow Giant", "The Rules of the Road"]
    assert [len(c.sentences) for c in chapters] == [6, 13, 13]
    assert chapters[0].sentences[0] == "Every school day, nearly half a million yellow buses roll across America."
    assert chapters[1].sentences[0] == "The Yellow Giant."
    assert all("[s" not in s for c in chapters for s in c.sentences)


def test_keep_tags_keeps_source_markers():
    tagged = parse_script(MD, keep_tags=True)
    assert tagged[0].sentences[0].endswith("America [s1].")


def test_markdown_is_stripped_and_h1_ignored():
    md = "# Big title\n\nHello **bold** and [a link](https://x.y) here [s2].\n\n## Next!\n_One_ two."
    chapters = parse_script(md)
    assert chapters == [Chapter(INTRO, ["Hello bold and a link here."]), Chapter("Next!", ["Next!", "One two."])]


def test_word_count_and_tags():
    assert word_count("## Heading words\nOne two [s1] three.\n") == 3
    assert source_tags(MD) == {1, 2, 3, 4, 5}
    assert 300 <= word_count(MD) <= 450


def test_estimated_timing_matches_the_rules():
    chapters = [Chapter(INTRO, ["One two."]), Chapter("B", ["B.", "Three, four."])]
    words, duration = estimate_words(chapters)
    assert [w.word for w in words] == ["One", "two.", "B.", "Three,", "four."]
    assert words[0].start == LEAD_IN
    assert words[1].start == pytest.approx(LEAD_IN + 0.4)
    # "two." ends a sentence (+0.35), then a new chapter (+0.8)
    assert words[2].start == pytest.approx(LEAD_IN + 0.8 + 0.35 + CHAPTER_PAUSE)
    # "B." +0.35, then "Three," +0.15
    assert words[4].start == pytest.approx(words[2].start + 0.4 + 0.35 + 0.4 + 0.15)
    assert all(w.end > w.start for w in words)
    assert all(a.start < b.start for a, b in zip(words, words[1:]))
    assert duration == pytest.approx(words[-1].end + TAIL)


def test_sentence_spans_follow_the_words():
    chapters = parse_script(MD)
    words, _ = estimate_words(chapters)
    spans = sentence_spans(chapters, words)
    assert [len(s) for s in spans] == [6, 13, 13]
    assert spans[0][0][0] == words[0].start
    assert spans[-1][-1][1] == words[-1].end
    with pytest.raises(ValueError, match="fewer words"):
        sentence_spans(chapters, words[:-1])
    with pytest.raises(ValueError, match="more words"):
        sentence_spans(chapters[:-1], words)


def test_silent_wav_has_the_right_format(tmp_path):
    path = tmp_path / "n.wav"
    write_silent_wav(path, 2.5)
    with wave.open(str(path), "rb") as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()) == (1, 2, 48000, 120000)
    assert wav_seconds(path) == 2.5


def test_voice_worker_writes_wav_and_words(tmp_path):
    env = make_env(tmp_path)
    result = VoiceWorker(env).run(make_ctx({"script": stage_script(tmp_path)}))
    assert sorted(p.name for p in result.dir.iterdir()) == ["narration.wav", "words.json"]
    words = load_words(result.dir / "words.json")
    assert json.loads((result.dir / "words.json").read_text(encoding="utf-8"))[0] == {
        "word": "Every", "start": LEAD_IN, "end": words[0].end}
    assert wav_seconds(result.dir / "narration.wav") == pytest.approx(words[-1].end + TAIL, abs=0.001)
    assert 120 <= wav_seconds(result.dir / "narration.wav") <= 200
    assert VoiceWorker(env).estimate(make_ctx({})) == []
    assert result.usage == [] and result.costs == []
