from __future__ import annotations

import json
import re
import wave
from dataclasses import asdict, dataclass
from pathlib import Path

INTRO = "Intro"
WORD_SECONDS = 0.4      # 150 words per minute
WORD_FILL = 0.9         # a word sounds for 90% of its slot
STOP_PAUSE = 0.35       # after . ? !
COMMA_PAUSE = 0.15      # after ,
CHAPTER_PAUSE = 0.8     # before every chapter but the first
LEAD_IN = 0.3
TAIL = 0.5

TAG_RE = re.compile(r"\s*\[s(\d+)\]")
LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]*\)")
MARKUP_RE = re.compile(r"[*_`>#]")
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
CLOSERS = "\"')]”’"


@dataclass(frozen=True)
class Chapter:
    title: str
    sentences: list[str]


@dataclass(frozen=True)
class Word:
    word: str
    start: float
    end: float


def clean(text: str, keep_tags: bool = False) -> str:
    tags: list[str] = []
    if keep_tags:
        text = TAG_RE.sub(lambda m: tags.append(m.group(0)) or f"\x00{len(tags) - 1}\x00", text)
    else:
        text = TAG_RE.sub("", text)
    text = LINK_RE.sub(r"\1", text)
    text = MARKUP_RE.sub("", text)
    text = " ".join(text.split())
    for i, tag in enumerate(tags):
        text = text.replace(f"\x00{i}\x00", tag)
    return text


def parse_script(md: str, keep_tags: bool = False) -> list[Chapter]:
    """Chapters of spoken sentences. A '## ' heading starts a chapter and is read aloud first."""
    chapters: list[Chapter] = []
    title: str | None = None
    buffer: list[str] = []

    def flush() -> None:
        body = clean(" ".join(buffer), keep_tags)
        sentences = [s for s in SENTENCE_RE.split(body) if s.strip()]
        if title is None:
            if sentences:
                chapters.append(Chapter(INTRO, sentences))
            return
        heading = clean(title)
        spoken = heading if heading.endswith((".", "!", "?")) else heading + "."
        chapters.append(Chapter(heading, [spoken, *sentences]))

    for line in md.splitlines():
        stripped = line.strip()
        if stripped.startswith("## "):
            flush()
            title = stripped[3:]
            buffer = []
        elif stripped.startswith("#"):
            continue
        else:
            buffer.append(stripped)
    flush()
    return chapters


def word_count(md: str) -> int:
    return sum(len(clean(line).split()) for line in md.splitlines() if not line.strip().startswith("#"))


def source_tags(md: str) -> set[int]:
    return {int(n) for n in TAG_RE.findall(md)}


def estimate_words(chapters: list[Chapter]) -> tuple[list[Word], float]:
    """Draft timestamps at 150 wpm with pauses; returns the words and the audio length."""
    t = LEAD_IN
    words: list[Word] = []
    for index, chapter in enumerate(chapters):
        if index > 0:
            t += CHAPTER_PAUSE
        for sentence in chapter.sentences:
            for token in sentence.split():
                words.append(Word(token, round(t, 3), round(t + WORD_SECONDS * WORD_FILL, 3)))
                t += WORD_SECONDS
                core = token.rstrip(CLOSERS)
                if core.endswith((".", "?", "!")):
                    t += STOP_PAUSE
                elif core.endswith(","):
                    t += COMMA_PAUSE
    duration = round((words[-1].end if words else 0.0) + TAIL, 3)
    return words, duration


def sentence_spans(chapters: list[Chapter], words: list[Word]) -> list[list[tuple[float, float]]]:
    """(start, end) of every sentence, matching sentences to words by word count."""
    index = 0
    spans: list[list[tuple[float, float]]] = []
    for chapter in chapters:
        chapter_spans = []
        for sentence in chapter.sentences:
            count = len(sentence.split())
            if index + count > len(words):
                raise ValueError("words.json has fewer words than the script")
            chapter_spans.append((words[index].start, words[index + count - 1].end))
            index += count
        spans.append(chapter_spans)
    if index != len(words):
        raise ValueError("words.json has more words than the script")
    return spans


def load_words(path: Path) -> list[Word]:
    return [Word(w["word"], float(w["start"]), float(w["end"]))
            for w in json.loads(Path(path).read_text(encoding="utf-8"))]


def dump_words(words: list[Word]) -> str:
    return json.dumps([asdict(w) for w in words], indent=1)


def wav_seconds(path: Path) -> float:
    with wave.open(str(path), "rb") as w:
        return round(w.getnframes() / w.getframerate(), 3)


def write_silent_wav(path: Path, seconds: float, rate: int = 48000) -> None:
    frames = round(seconds * rate)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        full, rest = divmod(frames, rate)
        second = b"\x00\x00" * rate
        for _ in range(full):
            w.writeframes(second)
        w.writeframes(b"\x00\x00" * rest)
