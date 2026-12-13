from __future__ import annotations

import sqlite3
import statistics
from collections.abc import Callable
from dataclasses import dataclass

from engine.adapters.claude import CallContext, ClaudeBase, Out
from engine.adapters.youtube import Video
from engine.config.schemas import ChannelProfile
from engine.prompts import PromptLibrary
from engine.workers.base import PermanentError, TransientError

MAX_CANDIDATES = 150
SYSTEM = (
    "You are the content strategist of a faceless YouTube explainer channel for a US/UK audience. "
    "You pick topics with proven demand and a clear, honest angle. "
    "When asked for JSON, answer with JSON that matches the schema exactly and nothing else."
)


class IdeaSourcesFailed(PermanentError):
    """Every configured idea source failed."""


@dataclass(frozen=True)
class Candidate:
    source: str
    signal: str
    title: str
    url: str


class Idea(Out):
    title: str
    angles: list[str]
    score: int
    why: str
    evidence: list[str]


class IdeaList(Out):
    ideas: list[Idea]


def clean(text: str, limit: int = 200) -> str:
    """Collapse all whitespace (newlines included) and truncate, for untrusted scraped text."""
    return " ".join(text.split())[:limit]


def outliers(videos: list[Video], ratio: float) -> list[tuple[Video, float]]:
    """Videos with at least `ratio` times the channel's median views, with their multiple."""
    if not videos:
        return []
    median = statistics.median(v.views for v in videos)
    if median <= 0:
        return []
    return [(v, v.views / median) for v in videos if v.views >= ratio * median]


def collect(profile: ChannelProfile, youtube, reddit, warn: Callable[[str], None]) -> list[Candidate]:
    sources = profile.idea_sources
    jobs = ([("youtube channel", h) for h in sources.youtube_seed_channels]
            + [("reddit", s) for s in sources.subreddits]
            + [("youtube search", k) for k in sources.keywords])
    if not jobs:
        raise PermanentError(f"channel '{profile.id}' has no idea_sources")
    candidates: list[Candidate] = []
    succeeded = 0
    for kind, name in jobs:
        try:
            if kind == "youtube channel":
                for video, multiple in outliers(youtube.channel_uploads(name, 50), profile.ideas.outlier_ratio):
                    candidates.append(Candidate(f"youtube:{name}",
                                                f"{video.views:,} views, {multiple:.1f}x channel median",
                                                clean(video.title), video.url))
            elif kind == "reddit":
                for post in reddit.top(name, "week", 25):
                    candidates.append(Candidate(f"reddit:r/{name}",
                                                f"{post.score:,} upvotes, {post.comments:,} comments",
                                                clean(post.title), post.url))
            else:
                for video in youtube.search(name, 25):
                    candidates.append(Candidate(f"search:{name}", f"{video.views:,} views", clean(video.title), video.url))
            succeeded += 1
        except (TransientError, PermanentError) as exc:
            warn(f"WARNING: {kind} '{name}' failed: {exc}")
    if succeeded == 0:
        raise IdeaSourcesFailed("every idea source failed")
    return candidates


def idea_errors(ideas: IdeaList, urls: set[str]) -> list[str]:
    if not ideas.ideas:
        return ["propose at least one idea"]
    errors = []
    for n, idea in enumerate(ideas.ideas, 1):
        if len(idea.angles) != 3:
            errors.append(f"idea {n}: exactly 3 angles are required")
        if not 0 <= idea.score <= 100:
            errors.append(f"idea {n}: score must be 0-100")
        if not idea.evidence:
            errors.append(f"idea {n}: at least one evidence URL is required")
        unknown = [u for u in idea.evidence if u not in urls]
        if unknown:
            errors.append(f"idea {n}: evidence must be copied from the signals; not found: {', '.join(unknown[:3])}")
    return errors


def existing_titles(conn: sqlite3.Connection, channel_id: str) -> list[str]:
    rows = conn.execute(
        "SELECT title FROM episodes WHERE channel_id = ? ORDER BY created_at, rowid", (channel_id,)
    ).fetchall()
    return [row["title"] for row in rows]


def run_ideas(orch, claude: ClaudeBase, prompts: PromptLibrary, profile: ChannelProfile, youtube, reddit,
              *, dry: bool, limit: int | None = None, warn: Callable[[str], None] = print,
              pack_revision: str = "unknown") -> tuple[list[Idea], CallContext]:
    limit = limit or profile.ideas.per_run
    candidates = collect(profile, youtube, reddit, warn)[:MAX_CANDIDATES]
    if not candidates:
        raise PermanentError("the idea sources returned no candidates (no outliers, posts or search results)")
    existing = existing_titles(orch.conn, profile.id)
    cc = CallContext(overrides=dict(profile.models))
    urls = {c.url for c in candidates}
    result = claude.structured(
        cc, "idea", SYSTEM,
        prompts.render_idea(profile=profile, candidates=candidates, existing=existing, limit=limit),
        IdeaList, check=lambda r: idea_errors(r, urls),
    )
    seen = {title.casefold() for title in existing}
    ideas: list[Idea] = []
    for idea in sorted(result.ideas, key=lambda i: -i.score):
        if idea.title.casefold() in seen:
            continue
        seen.add(idea.title.casefold())
        ideas.append(idea)
    ideas = ideas[:limit]
    if not dry:
        for idea in ideas:
            topic = {"title": idea.title, "angles": idea.angles, "score": idea.score, "why": idea.why,
                     "evidence": idea.evidence, "source": "ideas"}
            orch.create_episode(profile.id, idea.title, topic, pack_revision=pack_revision)
    return ideas, cc
