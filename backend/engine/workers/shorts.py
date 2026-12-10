from __future__ import annotations

import json
from dataclasses import asdict, dataclass

from engine.adapters.claude import Out
from engine.config.schemas import ShortsRules
from engine.core.budget import Usage
from engine.prompts import base_vars
from engine.workers.base import PermanentError, WorkerContext, WorkerResult, input_path, staging_dir
from engine.workers.env import WorkerEnv, dir_result
from engine.workers.narration import Chapter, load_words, parse_script, sentence_spans

HOOK_MAX = 80


@dataclass(frozen=True)
class Line:
    index: int
    text: str
    start: float
    end: float


class Pick(Out):
    start_sentence: int
    end_sentence: int
    hook: str
    why: str


class Picks(Out):
    picks: list[Pick]


def flat_sentences(chapters: list[Chapter], spans: list[list[tuple[float, float]]]) -> list[Line]:
    lines: list[Line] = []
    for chapter, chapter_spans in zip(chapters, spans):
        for text, (start, end) in zip(chapter.sentences, chapter_spans):
            lines.append(Line(len(lines), text, start, end))
    return lines


def pick_errors(picks: Picks, lines: list[Line], rules: ShortsRules) -> list[str]:
    errors = []
    if len(picks.picks) != rules.count:
        errors.append(f"exactly {rules.count} picks are required, got {len(picks.picks)}")
    last = len(lines) - 1
    valid = []
    for n, pick in enumerate(picks.picks, 1):
        if not 0 <= pick.start_sentence <= pick.end_sentence <= last:
            errors.append(f"pick {n}: sentences must satisfy 0 <= start_sentence <= end_sentence <= {last}")
            continue
        valid.append(pick)
        length = lines[pick.end_sentence].end - lines[pick.start_sentence].start
        if not rules.min_seconds <= length <= rules.max_seconds:
            errors.append(f"pick {n}: lasts {length:.1f}s; it must last {rules.min_seconds}-{rules.max_seconds}s")
        if len(pick.hook) > HOOK_MAX:
            errors.append(f"pick {n}: hook is {len(pick.hook)} characters; the limit is {HOOK_MAX}")
        if rules.allow_hook_line and not pick.hook.strip():
            errors.append(f"pick {n}: hook must not be empty")
    ordered = sorted(valid, key=lambda p: p.start_sentence)
    for a, b in zip(ordered, ordered[1:]):
        if b.start_sentence <= a.end_sentence:
            errors.append(f"picks starting at sentences {a.start_sentence} and {b.start_sentence} overlap")
    return errors


class ShortsWorker:
    name = "shorts"

    def __init__(self, env: WorkerEnv) -> None:
        self.env = env

    def estimate(self, ctx: WorkerContext) -> list[Usage]:
        return self.env.estimate(ctx, "shorts")

    def run(self, ctx: WorkerContext) -> WorkerResult:
        env, fmt = self.env, ctx.format
        rules = fmt.shorts
        if rules is None:
            raise PermanentError(f"format '{fmt.id}' has no shorts rules")
        chapters = parse_script(input_path(ctx, "script", "script.md").read_text(encoding="utf-8"))
        words = load_words(input_path(ctx, "voice", "words.json"))
        try:
            lines = flat_sentences(chapters, sentence_spans(chapters, words))
        except ValueError as exc:
            raise PermanentError(f"voice does not match the script: {exc}") from exc
        episode_json = input_path(ctx, "scenes", "episode.json")
        media = env.media(ctx.profile.style, input_path(ctx, "voice"))
        cc = env.call_context(ctx)
        variables = base_vars(ctx)
        picks = env.claude.structured(
            cc, "shorts", env.prompts.render(fmt, "system", **variables),
            env.prompts.render(fmt, "pick", **variables, rules=rules, sentences=[asdict(line) for line in lines]),
            Picks, check=lambda p: pick_errors(p, lines, rules),
        )
        ordered = sorted(picks.picks, key=lambda p: p.start_sentence)
        with staging_dir(env.tmp_dir, "shorts") as out:
            records = []
            for n, pick in enumerate(ordered, 1):
                start, end = lines[pick.start_sentence].start, lines[pick.end_sentence].end
                hook = pick.hook if rules.allow_hook_line else None
                env.renderer.render_short(episode_json, media, start, end, hook, out / f"short_{n}.mp4")
                records.append({"n": n, "start_sentence": pick.start_sentence, "end_sentence": pick.end_sentence,
                                "start": start, "end": end, "hook": pick.hook, "why": pick.why,
                                "file": f"short_{n}.mp4"})
            (out / "picks.json").write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
        return dir_result(out, cc)
