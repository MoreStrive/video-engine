from __future__ import annotations

import argparse
import sys
from pathlib import Path

from engine.config.loader import ConfigError, ConfigSet, load_config
from engine.core.audit import list_events
from engine.core.db import open_db
from engine.core.states import State
from engine.orchestrator import Orchestrator
from engine.settings import DEFAULT_ROOT, load_settings, repo_revision
from engine.workers.fakes import fake_workers

MAX_APPROVAL_ROUNDS = 10


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="engine", description="Video engine command line")
    parser.add_argument("--root", type=Path, default=None, help="repo root (default: this checkout)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("validate", help="load and check every profile and pack")
    dry = sub.add_parser("dry-run", help="run one episode end to end with fake workers")
    dry.add_argument("--channel", required=True)
    dry.add_argument("--title", default="Dry run episode")
    dry.add_argument("--storage", type=Path, default=None,
                     help="storage folder (default: <root>/storage/dry-run)")
    return parser


def _dry_run(root: Path, config: ConfigSet, args: argparse.Namespace) -> int:
    if args.channel not in config.profiles:
        print(f"unknown channel '{args.channel}'; known: {sorted(config.profiles)}", file=sys.stderr)
        return 2
    settings = load_settings(root, args.storage or root / "storage" / "dry-run")
    conn = open_db(settings.db_path)
    try:
        orch = Orchestrator(conn, config, settings.episodes_dir, fake_workers())
        orch.startup()
        episode = orch.create_episode(
            args.channel, args.title, {"title": args.title, "source": "dry-run"},
            pack_revision=repo_revision(root),
        )
        for _ in range(MAX_APPROVAL_ROUNDS):
            orch.run_until_idle()
            pending = orch.pending_approval(episode.id)
            if pending is None:
                break
            orch.decide(pending.id, approve=True, expected_hash=pending.payload_hash, decided_by="dry-run")
        for event in list_events(conn, target_id=episode.id):
            if event["event_type"] == "episode.state":
                print(f"{event['payload']['from']} -> {event['payload']['to']}")
        final = orch.episode(episode.id).state
        print(f"Episode id: {episode.id}")
        print(f"Final state: {final}")
        return 0 if final == State.UPLOADED_PRIVATE else 1
    finally:
        conn.close()


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    root = (args.root or DEFAULT_ROOT).resolve()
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
    return _dry_run(root, config, args)
