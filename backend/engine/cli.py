from __future__ import annotations

import argparse
import os
import sys
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from engine.config.loader import ConfigError, ConfigSet, load_config
from engine.core.audit import list_events
from engine.core.costs import CostLedger, Pricing
from engine.core.db import open_db
from engine.core.jobs import JobStatus
from engine.core.states import State
from engine.orchestrator import Orchestrator
from engine.util import utc_now
from engine.settings import DEFAULT_ROOT, Settings, load_env, load_settings, repo_revision
from engine.workers.base import PermanentError, TransientError
from engine.workers.fakes import fake_workers

MAX_APPROVAL_ROUNDS = 10
MAX_WAIT_SECONDS = 15 * 60
DRY_FORMAT = "explainer-test"
ARTIFACT_KINDS = ("script", "voice", "scenes", "render", "shorts", "packaging")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="engine", description="Video engine command line")
    parser.add_argument("--root", type=Path, default=None, help="repo root (default: this checkout)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("validate", help="load and check every profile and pack")

    dry = sub.add_parser("dry-run", help="run one episode end to end without calling Claude")
    dry.add_argument("--channel", required=True)
    dry.add_argument("--title", default="Dry run episode")
    dry.add_argument("--storage", type=Path, default=None, help="storage folder (default: <root>/storage/dry-run)")
    dry.add_argument("--render", action="store_true", help="render real video with Remotion")
    dry.add_argument("--fake-workers", action="store_true", help="use the one-file fake workers (no prompts needed)")

    run = sub.add_parser("run-episode", help="run one episode with real Claude up to the final review")
    run.add_argument("--channel", required=True)
    run.add_argument("--title", required=True)
    run.add_argument("--format", default=None, help="long format id (default: the channel's)")
    run.add_argument("--storage", type=Path, default=None)

    ideas = sub.add_parser("ideas", help="propose episode ideas from YouTube, Reddit and Claude")
    ideas.add_argument("channel")
    ideas.add_argument("--dry", action="store_true", help="print the ideas without creating episodes")
    ideas.add_argument("--limit", type=int, default=None)
    ideas.add_argument("--storage", type=Path, default=None)

    smoke = sub.add_parser("smoke", help="one cheap real call to check a connection")
    smoke.add_argument("target", choices=["claude"])

    costs = sub.add_parser("costs", help="token and USD cost of an episode, by worker")
    costs.add_argument("episode")
    costs.add_argument("--storage", type=Path, default=None)
    return parser


def _idea_sources():
    from engine.adapters.reddit import RedditTop
    from engine.adapters.youtube import YouTubeSearch

    return YouTubeSearch(os.environ.get("YOUTUBE_API_KEY")), RedditTop()


def _claude(settings: Settings):
    from engine.config.models import ModelTable
    from engine.workers.registry import real_claude

    return real_claude(ModelTable.load())


def _print_costs(conn, episode_id: str) -> None:
    rows = CostLedger(conn, Pricing.load()).by_worker(episode_id)
    if not rows:
        print("No costs recorded.")
        return
    print(f"{'worker':<10} {'model':<18} {'input':>9} {'output':>8} {'cache_r':>9} {'cache_w':>8} {'search':>6} {'usd':>9}")
    for r in rows:
        print(f"{r['worker']:<10} {r['model']:<18} {r['input_tokens']:>9} {r['output_tokens']:>8} "
              f"{r['cache_read_tokens']:>9} {r['cache_write_tokens']:>8} {r['web_searches']:>6} {r['usd']:>9.4f}")
    print(f"Total: ${sum(r['usd'] for r in rows):.4f}")


def _run_until_settled(orch: Orchestrator, episode_id: str, sleep: Callable[[float], None],
                       clock: Callable[[], datetime]) -> None:
    """Run jobs; when one is waiting out a retry backoff, sleep until it is due and go on."""
    while True:
        orch.run_until_idle()
        job = orch.jobs.open_job(episode_id)
        if job is None or job.status != JobStatus.QUEUED:
            return
        wait = (job.next_run_at - clock()).total_seconds()
        if wait <= 0:
            return
        print(f"Waiting {min(wait, MAX_WAIT_SECONDS):.0f}s to retry {job.stage} ({job.last_error})")
        sleep(min(wait, MAX_WAIT_SECONDS))


def _run_episode(root: Path, config: ConfigSet, args: argparse.Namespace, settings: Settings, workers: dict,
                 format_id: str | None, approve_final: bool, decided_by: str,
                 sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], datetime] = utc_now) -> int:
    conn = open_db(settings.db_path)
    try:
        orch = Orchestrator(conn, config, settings.episodes_dir, workers, tmp_dir=settings.tmp_dir,
                            clock=clock)
        orch.startup()
        episode = orch.create_episode(
            args.channel, args.title, {"title": args.title, "source": decided_by},
            pack_revision=repo_revision(root), format_id=format_id,
        )
        for _ in range(MAX_APPROVAL_ROUNDS):
            _run_until_settled(orch, episode.id, sleep, clock)
            pending = orch.pending_approval(episode.id)
            if pending is None or (str(pending.gate) == "final" and not approve_final):
                break
            orch.decide(pending.id, approve=True, expected_hash=pending.payload_hash, decided_by=decided_by)
        else:
            print(f"Stopped after {MAX_APPROVAL_ROUNDS} approval rounds; the episode may not be finished.")
        for event in list_events(conn, target_id=episode.id):
            if event["event_type"] == "episode.state":
                print(f"{event['payload']['from']} -> {event['payload']['to']}")
        final = orch.episode(episode.id)
        print(f"Episode id: {episode.id}")
        print(f"Final state: {final.state}")
        if final.state in (State.FAILED, State.BLOCKED):
            print(f"Note: {final.status_note}")
        for kind in ARTIFACT_KINDS:
            artifact = orch.artifacts.latest(episode.id, kind)
            if artifact is not None:
                print(f"{kind}: {artifact.path}")
        _print_costs(conn, episode.id)
        target = State.UPLOADED_PRIVATE if approve_final else State.FINAL_REVIEW
        return 0 if final.state == target else 1
    finally:
        conn.close()


def _dry_run(root: Path, config: ConfigSet, args: argparse.Namespace) -> int:
    from engine.workers.registry import build_workers

    if args.channel not in config.profiles:
        print(f"unknown channel '{args.channel}'; known: {sorted(config.profiles)}", file=sys.stderr)
        return 2
    settings = load_settings(root, args.storage or root / "storage" / "dry-run")
    if args.fake_workers:
        return _run_episode(root, config, args, settings, fake_workers(), None, True, "dry-run")
    if DRY_FORMAT not in config.formats:
        print(f"format '{DRY_FORMAT}' is missing; use --fake-workers", file=sys.stderr)
        return 2
    workers = build_workers(settings, "dry-render" if args.render else "dry")
    return _run_episode(root, config, args, settings, workers, DRY_FORMAT, True, "dry-run")


def _run_real(root: Path, config: ConfigSet, args: argparse.Namespace) -> int:
    from engine.workers.registry import build_workers

    if args.channel not in config.profiles:
        print(f"unknown channel '{args.channel}'; known: {sorted(config.profiles)}", file=sys.stderr)
        return 2
    settings = load_settings(root, args.storage)
    try:
        workers = build_workers(settings, "real")
    except PermanentError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    return _run_episode(root, config, args, settings, workers, args.format, False, "run-episode")


def _ideas(root: Path, config: ConfigSet, args: argparse.Namespace) -> int:
    from engine.ideas import run_ideas
    from engine.prompts import PromptLibrary

    profile = config.profiles.get(args.channel)
    if profile is None:
        print(f"unknown channel '{args.channel}'; known: {sorted(config.profiles)}", file=sys.stderr)
        return 2
    settings = load_settings(root, args.storage)
    try:
        claude = _claude(settings)
    except PermanentError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    youtube, reddit = _idea_sources()
    conn = open_db(settings.db_path)
    try:
        orch = Orchestrator(conn, config, settings.episodes_dir, {}, tmp_dir=settings.tmp_dir)
        try:
            ideas, cc = run_ideas(orch, claude, PromptLibrary(root), profile, youtube, reddit,
                                  dry=args.dry, limit=args.limit,
                                  warn=lambda m: print(m, file=sys.stderr), pack_revision=repo_revision(root))
        except (PermanentError, TransientError) as exc:
            print(f"IDEAS FAILED: {exc}", file=sys.stderr)
            return 1
    finally:
        conn.close()
    for idea in ideas:
        print(f"{idea.score:>3}  {idea.title}")
        for angle in idea.angles:
            print(f"       - {angle}")
        print(f"       why: {idea.why}")
        print(f"       evidence: {', '.join(idea.evidence)}")
    pricing = Pricing.load()
    tokens = sum(line.input_tokens + line.output_tokens for line in cc.tally.lines)
    usd = sum(pricing.usd(line) for line in cc.tally.lines)
    print(f"{len(ideas)} idea(s){' (dry run, nothing created)' if args.dry else ' created'}; "
          f"tokens {tokens}, USD {usd:.4f}")
    return 0


def _smoke(root: Path) -> int:
    from engine.adapters.claude import CallContext

    try:
        claude = _claude(load_settings(root))
    except PermanentError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    cc = CallContext()
    try:
        reply = claude.text(cc, "smoke", "You are a connection check. Follow the instruction exactly.",
                            "Reply with the single word: ok")
    except (PermanentError, TransientError) as exc:
        print(f"SMOKE FAILED: {exc}", file=sys.stderr)
        return 1
    pricing = Pricing.load()
    print(f"Reply: {reply}")
    if cc.tally.lines:
        line = cc.tally.lines[-1]
        print(f"Model: {line.model}")
        print(f"Tokens: input {line.input_tokens}, output {line.output_tokens}")
    print(f"USD: {sum(pricing.usd(x) for x in cc.tally.lines):.6f}")
    return 0


def _costs(root: Path, args: argparse.Namespace) -> int:
    settings = load_settings(root, args.storage)
    conn = open_db(settings.db_path)
    try:
        _print_costs(conn, args.episode)
    finally:
        conn.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    root = (args.root or DEFAULT_ROOT).resolve()
    load_env(root)
    try:
        config = load_config(root)
    except ConfigError as exc:
        print(f"CONFIG ERROR: {exc}", file=sys.stderr)
        return 2
    if args.command == "validate":
        print(
            f"OK: {len(config.profiles)} channel(s), {len(config.formats)} format(s), "
            f"{len(config.styles)} style(s)"
        )
        return 0
    if args.command == "dry-run":
        return _dry_run(root, config, args)
    if args.command == "run-episode":
        return _run_real(root, config, args)
    if args.command == "ideas":
        return _ideas(root, config, args)
    if args.command == "smoke":
        return _smoke(root)
    return _costs(root, args)


if __name__ == "__main__":
    sys.exit(main())
