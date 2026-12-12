from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import time
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from engine.core.episodes import Episode
from engine.util import iso, new_id


MANIFEST = "manifest.json"


def _replace(src: Path, dst: Path, attempts: int = 5, delay: float = 0.2) -> None:
    """os.replace, retried on PermissionError (Windows antivirus or indexer briefly locking files)."""
    for attempt in range(attempts):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(delay)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True)
class Artifact:
    id: str
    episode_id: str
    kind: str
    version: int
    path: Path
    sha256: str
    stale: bool


class MissingArtifact(LookupError):
    pass


class ArtifactStore:
    def __init__(self, conn: sqlite3.Connection, episodes_dir: Path) -> None:
        self.conn = conn
        self.episodes_dir = Path(episodes_dir)

    def _from_row(self, row: sqlite3.Row) -> Artifact:
        return Artifact(
            id=row["id"],
            episode_id=row["episode_id"],
            kind=row["kind"],
            version=row["version"],
            path=self.episodes_dir / row["relative_path"],
            sha256=row["sha256"],
            stale=bool(row["stale"]),
        )

    def _next_version(self, episode_id: str, kind: str) -> int:
        return self.conn.execute(
            "SELECT COALESCE(MAX(version), 0) + 1 FROM artifacts WHERE episode_id = ? AND kind = ?",
            (episode_id, kind),
        ).fetchone()[0]

    def _insert(
        self, episode: Episode, kind: str, version: int, relative: str, sha256: str, now: datetime
    ) -> Artifact:
        artifact_id = new_id()
        with self.conn:
            self.conn.execute(
                "INSERT INTO artifacts (id, episode_id, kind, version, relative_path, sha256, stale, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, 0, ?)",
                (artifact_id, episode.id, kind, version, relative, sha256, iso(now)),
            )
        row = self.conn.execute("SELECT * FROM artifacts WHERE id = ?", (artifact_id,)).fetchone()
        return self._from_row(row)

    def put(self, episode: Episode, kind: str, data: bytes, ext: str, now: datetime) -> Artifact:
        version = self._next_version(episode.id, kind)
        relative = f"{episode.channel_id}/{episode.id}/{kind}.v{version}{ext}"
        target = self.episodes_dir / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(target.name + ".tmp")
        tmp.write_bytes(data)
        _replace(tmp, target)
        return self._insert(episode, kind, version, relative, hashlib.sha256(data).hexdigest(), now)

    def put_dir(self, episode: Episode, kind: str, src_dir: Path, now: datetime) -> Artifact:
        """Move a finished folder into place in one rename; its hash is the manifest's hash."""
        src_dir = Path(src_dir)
        try:
            files: dict[str, str] = {}
            for path in sorted(p for p in src_dir.rglob("*") if p.is_file()):
                name = path.relative_to(src_dir).as_posix()
                if name == MANIFEST:
                    raise ValueError(f"'{MANIFEST}' is reserved in directory artifacts")
                files[name] = _sha256_file(path)
            manifest = json.dumps({"files": files}, sort_keys=True, indent=2).encode("utf-8")
            (src_dir / MANIFEST).write_bytes(manifest)
            version = self._next_version(episode.id, kind)
            relative = f"{episode.channel_id}/{episode.id}/{kind}.v{version}"
            target = self.episodes_dir / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            _replace(src_dir, target)
        except BaseException:
            shutil.rmtree(src_dir, ignore_errors=True)
            raise
        return self._insert(episode, kind, version, relative, hashlib.sha256(manifest).hexdigest(), now)

    def latest(self, episode_id: str, kind: str) -> Artifact | None:
        row = self.conn.execute(
            "SELECT * FROM artifacts WHERE episode_id = ? AND kind = ? AND stale = 0 "
            "ORDER BY version DESC LIMIT 1",
            (episode_id, kind),
        ).fetchone()
        return self._from_row(row) if row else None

    def mark_stale(self, episode_id: str, kinds: Iterable[str]) -> int:
        kinds = list(kinds)
        if not kinds:
            return 0
        placeholders = ", ".join("?" for _ in kinds)
        with self.conn:
            cursor = self.conn.execute(
                f"UPDATE artifacts SET stale = 1 WHERE episode_id = ? AND stale = 0 AND kind IN ({placeholders})",
                (episode_id, *kinds),
            )
        return cursor.rowcount

    def gate_hash(self, episode_id: str, kinds: Iterable[str]) -> str:
        digest = hashlib.sha256()
        for kind in kinds:
            artifact = self.latest(episode_id, kind)
            if artifact is None:
                raise MissingArtifact(f"episode {episode_id} has no current '{kind}' artifact")
            digest.update(f"{kind}:{artifact.sha256}\n".encode("utf-8"))
        return digest.hexdigest()
