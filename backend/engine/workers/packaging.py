from __future__ import annotations

import json
from pathlib import Path

from engine.adapters.claude import Out
from engine.core.budget import Usage
from engine.prompts import base_vars
from engine.workers.base import WorkerContext, WorkerResult, input_path, staging_dir
from engine.workers.env import WorkerEnv, dir_result
from engine.workers.narration import Word, load_words

TITLE_COUNT = 10
THUMB_COUNT = 5
HEADLINE_MAX = 40
TITLE_MAX = 100  # YouTube hard cap; the prompt targets 70
DESCRIPTION_MAX = 5000  # YouTube hard cap for the final description
TAGS_MAX = 450  # YouTube hard cap is 500; keep a margin
ACCENTS = ["#F4B400", "#E4572E", "#2E86AB", "#1FA463", "#8E44AD"]


class Thumb(Out):
    headline: str
    object: str


class PackagingOut(Out):
    titles: list[str]
    thumbnails: list[Thumb]
    description: str
    tags: list[str]


def packaging_errors(pack: PackagingOut, objects: set[str], chapters: list[dict] | None = None,
                     sources: list[dict] | None = None) -> list[str]:
    errors = []
    if len(pack.titles) != TITLE_COUNT:
        errors.append(f"exactly {TITLE_COUNT} titles are required, got {len(pack.titles)}")
    for n, title in enumerate(pack.titles, 1):
        if not title.strip() or len(title) > TITLE_MAX:
            errors.append(f"title {n} must be 1-{TITLE_MAX} characters")
    if len(pack.thumbnails) != THUMB_COUNT:
        errors.append(f"exactly {THUMB_COUNT} thumbnails are required, got {len(pack.thumbnails)}")
    for n, thumb in enumerate(pack.thumbnails, 1):
        if not thumb.headline.strip() or len(thumb.headline) > HEADLINE_MAX:
            errors.append(f"thumbnail {n}: headline is {len(thumb.headline)} characters; it must be 1-{HEADLINE_MAX}")
        if thumb.object not in objects:
            errors.append(f"thumbnail {n}: object '{thumb.object}' is not in the list")
    if not pack.tags:
        errors.append("at least one tag is required")
    if sum(len(t) for t in pack.tags) > TAGS_MAX:
        errors.append(f"tags are too long in total; keep them under {TAGS_MAX} characters")
    if not pack.description.strip():
        errors.append("the description must not be empty")
    else:
        final = full_description(pack.description, chapters or [], sources or [])
        if len(final) > DESCRIPTION_MAX:
            errors.append(f"description is {len(final)} chars after chapters and sources; "
                          f"max {DESCRIPTION_MAX} — shorten the description")
    return errors


def timestamp(seconds: float) -> str:
    total = int(seconds)
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def full_description(text: str, chapters: list[dict], sources: list[dict]) -> str:
    parts = [text.strip()]
    if chapters:
        parts.append("Chapters\n" + "\n".join(f"{timestamp(c['start'])} {c['title']}" for c in chapters))
    if sources:
        parts.append("Sources\n" + "\n".join(f"- {s['title']}: {s['url']}" for s in sources))
    return "\n\n".join(parts)


def srt_time(seconds: float) -> str:
    ms = round(seconds * 1000)
    hours, ms = divmod(ms, 3_600_000)
    minutes, ms = divmod(ms, 60_000)
    secs, ms = divmod(ms, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def build_srt(words: list[Word], max_words: int = 6, gap: float = 0.6) -> str:
    cues: list[list[Word]] = []
    current: list[Word] = []
    for word in words:
        if current and (len(current) >= max_words or word.start - current[-1].end > gap):
            cues.append(current)
            current = []
        current.append(word)
    if current:
        cues.append(current)
    return "\n".join(
        f"{n}\n{srt_time(cue[0].start)} --> {srt_time(cue[-1].end)}\n{' '.join(w.word for w in cue)}\n"
        for n, cue in enumerate(cues, 1)
    )


def fluent_objects(style_dir: Path) -> list[str]:
    manifest = json.loads((Path(style_dir) / "assets" / "fluent" / "manifest.json").read_text(encoding="utf-8"))
    return [item["slug"] for item in manifest["objects"]]


class PackagingWorker:
    name = "packaging"

    def __init__(self, env: WorkerEnv) -> None:
        self.env = env

    def estimate(self, ctx: WorkerContext) -> list[Usage]:
        return self.env.estimate(ctx, "packaging")

    def run(self, ctx: WorkerContext) -> WorkerResult:
        env, fmt, style = self.env, ctx.format, ctx.profile.style
        script_md = input_path(ctx, "script", "script.md").read_text(encoding="utf-8")
        sources = json.loads(input_path(ctx, "script", "sources.json").read_text(encoding="utf-8"))
        episode_json = input_path(ctx, "scenes", "episode.json")
        chapters = json.loads(episode_json.read_text(encoding="utf-8")).get("chapters", [])
        voice_dir = input_path(ctx, "voice")
        words = load_words(input_path(ctx, "voice", "words.json"))
        objects = fluent_objects(env.style_dir(style))
        cc = env.call_context(ctx)
        variables = base_vars(ctx)
        pack = env.claude.structured(
            cc, "packaging", env.prompts.render(fmt, "system", **variables),
            env.prompts.render(fmt, "packaging", **variables, script=script_md, chapters=chapters, objects=objects),
            PackagingOut, check=lambda p: packaging_errors(p, set(objects), chapters, sources),
        )
        media = env.media(style, voice_dir)
        thumbnails = [{"headline": t.headline, "object": t.object, "accent": ACCENTS[n % len(ACCENTS)]}
                      for n, t in enumerate(pack.thumbnails)]
        with staging_dir(env.tmp_dir, "packaging") as out:
            for n, props in enumerate(thumbnails, 1):
                env.renderer.render_thumbnail(episode_json, media, props, out / f"thumb_{n}.png")
            data = {
                "titles": pack.titles,
                "thumbnails": thumbnails,
                "description": full_description(pack.description, chapters, sources),
                "tags": pack.tags,
            }
            (out / "packaging.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
            (out / "captions.srt").write_text(build_srt(words), encoding="utf-8")
        return dir_result(out, cc)
