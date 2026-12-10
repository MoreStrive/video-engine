from __future__ import annotations

import json
import re
from typing import Literal

from engine.adapters.claude import Out
from engine.core.budget import Usage
from engine.prompts import base_vars
from engine.workers.base import PermanentError, WorkerContext, WorkerResult, input_path, staging_dir
from engine.workers.env import WorkerEnv, dir_result
from engine.workers.narration import Chapter, load_words, parse_script, sentence_spans, wav_seconds

MAX_ROUNDS = 3
SCENE_ID_RE = re.compile(r"\bscene c(\d+)s\d+\b")
SCENE_INDEX_RE = re.compile(r"^scenes\.(\d+)\b")


class SceneLayer(Out):
    component: str
    props: str


class ScenePlan(Out):
    start_sentence: int
    transition: Literal["cut", "fade", "slide"]
    layers: list[SceneLayer]
    missing: str


class ChapterScenes(Out):
    scenes: list[ScenePlan]


def chapter_errors(plan: ChapterScenes, sentences: int, components: set[str]) -> list[str]:
    if not plan.scenes:
        return ["at least one scene is required"]
    errors = []
    starts = [s.start_sentence for s in plan.scenes]
    if starts[0] != 0:
        errors.append("the first scene must start at sentence 0")
    if any(b <= a for a, b in zip(starts, starts[1:])):
        errors.append("start_sentence values must strictly increase")
    if any(s < 0 or s >= sentences for s in starts):
        errors.append(f"start_sentence must be between 0 and {sentences - 1}")
    for k, scene in enumerate(plan.scenes):
        if not scene.layers:
            errors.append(f"scene {k}: needs at least one layer")
        for i, layer in enumerate(scene.layers):
            if layer.component not in components:
                errors.append(f"scene {k} layer {i}: unknown component '{layer.component}'")
            try:
                props = json.loads(layer.props)
            except json.JSONDecodeError:
                errors.append(f"scene {k} layer {i}: props is not valid JSON")
                continue
            if not isinstance(props, dict):
                errors.append(f"scene {k} layer {i}: props must be a JSON object")
    return errors


def assemble(style: str, chapters: list[Chapter], spans: list[list[tuple[float, float]]],
             plans: dict[int, ChapterScenes], duration: float, music: bool) -> dict:
    scenes: list[dict] = []
    marks: list[dict] = []
    for ci, chapter in enumerate(chapters):
        for k, plan in enumerate(plans[ci].scenes):
            start = 0.0 if not scenes else round(spans[ci][plan.start_sentence][0], 3)
            if k == 0:
                marks.append({"title": chapter.title[:60], "start": start})
            scenes.append({
                "id": f"c{ci}s{k}",
                "start": start,
                "transition": plan.transition,
                "layers": [{"component": layer.component, "props": json.loads(layer.props)}
                           for layer in plan.layers],
            })
    for i, scene in enumerate(scenes):
        scene["end"] = scenes[i + 1]["start"] if i + 1 < len(scenes) else duration
    audio = {"narration": "voice/narration.wav", "words": "voice/words.json"}
    if music:
        audio["music"] = "music/bed.wav"
    return {"version": 1, "style": style, "fps": 30, "audio": audio, "chapters": marks,
            "captions": True, "duration": duration, "scenes": scenes}


def errors_by_chapter(errors: list[str], scenes: list[dict]) -> tuple[dict[int, list[str]], list[str]]:
    mapped: dict[int, list[str]] = {}
    unmapped: list[str] = []
    for error in errors:
        chapter = None
        match = SCENE_ID_RE.search(error)
        if match:
            chapter = int(match.group(1))
        else:
            index = SCENE_INDEX_RE.match(error)
            if index and int(index.group(1)) < len(scenes):
                chapter = int(scenes[int(index.group(1))]["id"][1:].split("s")[0])
        if chapter is None:
            unmapped.append(error)
        else:
            mapped.setdefault(chapter, []).append(error)
    return mapped, unmapped


class SceneWorker:
    name = "scenes"

    def __init__(self, env: WorkerEnv) -> None:
        self.env = env

    def estimate(self, ctx: WorkerContext) -> list[Usage]:
        return self.env.estimate(ctx, "scenes")

    def run(self, ctx: WorkerContext) -> WorkerResult:
        env, fmt = self.env, ctx.format
        style = ctx.profile.style
        chapters = parse_script(input_path(ctx, "script", "script.md").read_text(encoding="utf-8"))
        voice_dir = input_path(ctx, "voice")
        words = load_words(input_path(ctx, "voice", "words.json"))
        try:
            spans = sentence_spans(chapters, words)
        except ValueError as exc:
            raise PermanentError(f"voice does not match the script: {exc}") from exc
        duration = wav_seconds(input_path(ctx, "voice", "narration.wav"))
        registry_path = env.style_dir(style) / "registry.json"
        registry_text = registry_path.read_text(encoding="utf-8")
        components = {c["name"] for c in json.loads(registry_text)["components"]}
        media = env.media(style, voice_dir)
        cc = env.call_context(ctx)
        variables = base_vars(ctx)
        system = env.prompts.render(fmt, "system", **variables)

        def plan_chapter(ci: int, fix: list[str]) -> ChapterScenes:
            sentences = [{"index": i, "start": start, "end": end, "text": text}
                         for i, (text, (start, end)) in enumerate(zip(chapters[ci].sentences, spans[ci]))]
            prompt = env.prompts.render(fmt, "scenes", **variables, chapter_index=ci,
                                        chapter_count=len(chapters), chapter_title=chapters[ci].title,
                                        sentences=sentences, fix=fix)
            count = len(chapters[ci].sentences)
            return env.claude.structured(cc, "scenes", system, prompt, ChapterScenes, cached=registry_text,
                                         check=lambda p: chapter_errors(p, count, components))

        with staging_dir(env.tmp_dir, "scenes") as out:
            plans = {ci: plan_chapter(ci, []) for ci in range(len(chapters))}
            episode_json = out / "episode.json"
            for round_no in range(MAX_ROUNDS):
                spec = assemble(style, chapters, spans, plans, duration, "music/bed.wav" in media)
                episode_json.write_text(json.dumps(spec, indent=2, ensure_ascii=False), encoding="utf-8")
                errors = env.renderer.validate(episode_json)
                if not errors:
                    break
                mapped, unmapped = errors_by_chapter(errors, spec["scenes"])
                if unmapped or round_no == MAX_ROUNDS - 1:
                    raise PermanentError("episode.json still invalid: " + "; ".join(errors)[:800])
                for ci, chapter_errs in mapped.items():
                    plans[ci] = plan_chapter(ci, chapter_errs)
            missing = [
                {"chapter": chapters[ci].title, "scene": f"c{ci}s{k}", "missing": scene.missing}
                for ci in range(len(chapters)) for k, scene in enumerate(plans[ci].scenes) if scene.missing.strip()
            ]
            (out / "missing.json").write_text(json.dumps(missing, indent=2, ensure_ascii=False), encoding="utf-8")
            env.renderer.render_contact_sheet(episode_json, media, out / "contact-sheet.png")
        return dir_result(out, cc)
