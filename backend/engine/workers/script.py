from __future__ import annotations

import json

from engine.adapters.claude import Out
from engine.config.schemas import FormatPack
from engine.core.budget import Usage
from engine.prompts import base_vars
from engine.workers.base import PermanentError, WorkerContext, WorkerResult, input_path, staging_dir
from engine.workers.env import WorkerEnv, dir_result
from engine.workers.narration import parse_script, source_tags, word_count

DEFAULT_CHAPTERS = 5
MIN_SOURCES = 5
WORD_TOLERANCE = 0.15
TASKS = ("script.research", "script.outline", "script.write", "script.factcheck")


class Source(Out):
    id: int
    url: str
    title: str
    quote: str


class Research(Out):
    notes: list[str]
    sources: list[Source]


class OutlineChapter(Out):
    title: str
    beats: list[str]


class Outline(Out):
    hook: str
    chapters: list[OutlineChapter]
    recap: str
    cta: str


class Flag(Out):
    sentence_index: int
    reason: str


class FactCheck(Out):
    flags: list[Flag]


def research_errors(research: Research) -> list[str]:
    errors = []
    if len(research.sources) < MIN_SOURCES:
        errors.append(f"at least {MIN_SOURCES} sources are required, got {len(research.sources)}")
    ids = [s.id for s in research.sources]
    if len(set(ids)) != len(ids):
        errors.append("source ids must be unique")
    for source in research.sources:
        if not source.url.startswith(("http://", "https://")):
            errors.append(f"source {source.id}: url must start with http:// or https://")
    return errors


def outline_errors(outline: Outline, chapters: int) -> list[str]:
    if len(outline.chapters) != chapters:
        return [f"the outline needs exactly {chapters} chapters, got {len(outline.chapters)}"]
    return []


def script_errors(md: str, fmt: FormatPack, source_ids: set[int]) -> list[str]:
    errors = []
    if fmt.target_words:
        low = round(fmt.target_words[0] * (1 - WORD_TOLERANCE))
        high = round(fmt.target_words[1] * (1 + WORD_TOLERANCE))
        words = word_count(md)
        if not low <= words <= high:
            errors.append(f"the script has {words} words; it must have between {low} and {high}")
    unknown = sorted(source_tags(md) - source_ids)
    if unknown:
        errors.append("unknown source tags: " + ", ".join(f"[s{n}]" for n in unknown))
    if not any(line.strip().startswith("## ") for line in md.splitlines()):
        errors.append("the script needs at least one '## ' chapter heading")
    return errors


class ScriptWorker:
    name = "script"

    def __init__(self, env: WorkerEnv) -> None:
        self.env = env

    def estimate(self, ctx: WorkerContext) -> list[Usage]:
        return self.env.estimate(ctx, *TASKS)

    def run(self, ctx: WorkerContext) -> WorkerResult:
        env, fmt = self.env, ctx.format
        cc = env.call_context(ctx)
        variables = base_vars(ctx)
        system = env.prompts.render(fmt, "system", **variables)
        previous_dir = ctx.inputs.get("previous")
        previous_md = None
        if previous_dir is not None and (previous_dir / "script.md").exists():
            previous_md = (previous_dir / "script.md").read_text(encoding="utf-8")
            sources = [Source.model_validate(s) for s in
                       json.loads((previous_dir / "sources.json").read_text(encoding="utf-8"))]
            outline = None
        else:
            topic = json.loads(input_path(ctx, "topic").read_text(encoding="utf-8"))
            research = env.claude.research(
                cc, "script.research", system,
                env.prompts.render(fmt, "research", **variables, topic=topic),
                Research, check=research_errors, max_uses=fmt.web_search_max_uses,
            )
            sources = research.sources
            chapters = fmt.chapters or DEFAULT_CHAPTERS
            outline = env.claude.structured(
                cc, "script.outline", system,
                env.prompts.render(fmt, "outline", **variables, research=research.model_dump(), chapters=chapters),
                Outline, check=lambda o: outline_errors(o, chapters),
            )
        source_dicts = [s.model_dump() for s in sources]
        ids = {s.id for s in sources}
        script_md = env.claude.text(
            cc, "script.write", system,
            env.prompts.render(fmt, "script", **variables, sources=source_dicts,
                               outline=outline.model_dump() if outline else None, previous=previous_md),
            check=lambda md: script_errors(md, fmt, ids),
        )
        sentences = [s for ch in parse_script(script_md, keep_tags=True) for s in ch.sentences]
        if not sentences:
            raise PermanentError("the script has no sentences")
        factcheck = env.claude.structured(
            cc, "script.factcheck", system,
            env.prompts.render(fmt, "factcheck", **variables, sources=source_dicts, sentences=sentences),
            FactCheck,
        )
        with staging_dir(env.tmp_dir, "script") as out:
            (out / "script.md").write_text(script_md.strip() + "\n", encoding="utf-8")
            (out / "sources.json").write_text(json.dumps(source_dicts, indent=2, ensure_ascii=False), encoding="utf-8")
            (out / "factcheck.json").write_text(factcheck.model_dump_json(indent=2), encoding="utf-8")
        return dir_result(out, cc)
