from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)


class MutableClock:
    """Deterministic clock for tests: call it to read the time, advance() to move it."""

    def __init__(self, now: datetime = NOW) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now = self.now + timedelta(seconds=seconds)


LONG_FORMAT = {
    "id": "explainer-long",
    "kind": "long",
    "aspect": "16:9",
    "target_minutes": [15, 20],
    "target_words": [2200, 3000],
    "structure": ["hook", "chapters", "recap", "cta"],
}

SHORT_FORMAT = {
    "id": "shorts-cutdown",
    "kind": "short",
    "aspect": "9:16",
    "derive_from": "explainer-long",
    "shorts": {"count": 3, "min_seconds": 30, "max_seconds": 59, "allow_hook_line": True},
}


def write_yaml(path: Path, data: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")


def profile_dict(
    channel_id: str = "test-channel",
    gates: tuple[str, ...] = ("topic", "script", "final"),
    claude: int = 5_000_000,
    gpu: float = 60.0,
) -> dict:
    return {
        "id": channel_id,
        "name": channel_id.replace("-", " ").title(),
        "language": "en-US",
        "youtube_credential": "yt_" + channel_id.replace("-", "_"),
        "positioning": {"niche": "test niche", "audience": "test audience", "tone": "calm"},
        "voice": {"model": "chatterbox", "reference_sample": "voices/narrator.wav"},
        "formats": ["explainer-long", "shorts-cutdown"],
        "style": "flat-vector",
        "approval_gates": list(gates),
        "cadence": {"videos_per_week": 2},
        "packaging": {"thumbnail_template": "bold-object-label"},
        "budgets": {"claude_tokens_per_episode": claude, "gpu_minutes_per_episode": gpu},
    }


def make_config_tree(root: Path, profiles: list[dict] | None = None) -> Path:
    root = Path(root)
    write_yaml(root / "packs" / "formats" / "explainer-long" / "format.yaml", LONG_FORMAT)
    write_yaml(root / "packs" / "formats" / "shorts-cutdown" / "format.yaml", SHORT_FORMAT)
    registry = root / "studio" / "packs" / "styles" / "flat-vector" / "registry.json"
    registry.parent.mkdir(parents=True, exist_ok=True)
    registry.write_text(json.dumps({"components": []}), encoding="utf-8")
    for profile in profiles if profiles is not None else [profile_dict()]:
        write_yaml(root / "channels" / profile["id"] / "profile.yaml", profile)
    return root


def load_test_config(root: Path, profiles: list[dict] | None = None):
    from engine.config.loader import load_config

    return load_config(make_config_tree(root, profiles))


def build_orchestrator(conn, tmp_path: Path, clock, profiles: list[dict] | None = None, workers=None):
    from engine.orchestrator import Orchestrator
    from engine.workers.fakes import fake_workers

    config = load_test_config(Path(tmp_path) / "cfg", profiles)
    return Orchestrator(
        conn,
        config,
        Path(tmp_path) / "episodes",
        workers if workers is not None else fake_workers(),
        clock=clock,
    )


def approve(orch, episode_id: str):
    pending = orch.pending_approval(episode_id)
    assert pending is not None, f"no pending approval; episode is {orch.episode(episode_id).state}"
    orch.decide(pending.id, approve=True, expected_hash=pending.payload_hash)
    return pending
