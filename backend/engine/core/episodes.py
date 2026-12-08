from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime

from engine.core.audit import write_event
from engine.core.states import State
from engine.util import iso, new_id


@dataclass(frozen=True)
class Episode:
    id: str
    channel_id: str
    format_id: str
    state: State
    resume_state: State | None
    title: str
    pack_revision: str
    status_note: str


class EpisodeNotFound(KeyError):
    pass


def _from_row(row: sqlite3.Row) -> Episode:
    return Episode(
        id=row["id"],
        channel_id=row["channel_id"],
        format_id=row["format_id"],
        state=State(row["state"]),
        resume_state=State(row["resume_state"]) if row["resume_state"] else None,
        title=row["title"],
        pack_revision=row["pack_revision"],
        status_note=row["status_note"],
    )


class EpisodeRepo:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def create(
        self, channel_id: str, format_id: str, title: str, pack_revision: str, now: datetime
    ) -> Episode:
        episode_id = new_id()
        stamp = iso(now)
        with self.conn:
            self.conn.execute(
                "INSERT INTO episodes (id, channel_id, format_id, state, resume_state, title, "
                "pack_revision, status_note, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, NULL, ?, ?, '', ?, ?)",
                (episode_id, channel_id, format_id, str(State.IDEA_PROPOSED), title,
                 pack_revision, stamp, stamp),
            )
            write_event(
                self.conn, "episode.created", "episode", episode_id,
                {"channel_id": channel_id, "format_id": format_id, "title": title,
                 "pack_revision": pack_revision},
                now,
            )
        return self.get(episode_id)

    def get(self, episode_id: str) -> Episode:
        row = self.conn.execute("SELECT * FROM episodes WHERE id = ?", (episode_id,)).fetchone()
        if row is None:
            raise EpisodeNotFound(episode_id)
        return _from_row(row)

    def list_active(self) -> list[Episode]:
        rows = self.conn.execute(
            "SELECT * FROM episodes WHERE state NOT IN (?, ?) ORDER BY created_at, rowid",
            (str(State.PUBLISHED), str(State.CANCELLED)),
        ).fetchall()
        return [_from_row(row) for row in rows]

    def set_state(
        self,
        episode_id: str,
        state: State,
        now: datetime,
        *,
        note: str = "",
        resume_state: State | None = None,
    ) -> Episode:
        current = self.get(episode_id)
        with self.conn:
            self.conn.execute(
                "UPDATE episodes SET state = ?, resume_state = ?, status_note = ?, updated_at = ? "
                "WHERE id = ?",
                (str(state), str(resume_state) if resume_state else None, note, iso(now), episode_id),
            )
            write_event(
                self.conn, "episode.state", "episode", episode_id,
                {"from": str(current.state), "to": str(state), "note": note},
                now,
            )
        return self.get(episode_id)
