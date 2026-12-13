from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    root: Path
    storage_dir: Path

    @property
    def db_path(self) -> Path:
        return self.storage_dir / "app.sqlite3"

    @property
    def episodes_dir(self) -> Path:
        return self.storage_dir / "episodes"

    @property
    def tmp_dir(self) -> Path:
        """Scratch space for directory artifacts; same volume as episodes so renames are atomic."""
        return self.storage_dir / "tmp"

    @property
    def studio_dir(self) -> Path:
        return self.root / "studio"


def load_settings(root: Path | None = None, storage_dir: Path | None = None) -> Settings:
    root = Path(root) if root is not None else DEFAULT_ROOT
    if storage_dir is None:
        env = os.environ.get("ENGINE_STORAGE_DIR")
        storage_dir = Path(env) if env else root / "storage"
    return Settings(root=root, storage_dir=Path(storage_dir))


def repo_revision(root: Path) -> str:
    """Short commit hash pinned on each episode, or 'unknown' outside git."""
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, timeout=10, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return result.stdout.strip() if result.returncode == 0 and result.stdout.strip() else "unknown"


def load_env(root: Path) -> None:
    """Read KEY=VALUE lines from <root>/.env into os.environ; never overrides variables that are set and non-empty."""
    path = Path(root) / ".env"
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().removeprefix("export ").strip()
        value = value.strip().strip('"').strip("'")
        if key:
            if not os.environ.get(key):
                os.environ[key] = value
