from __future__ import annotations

import json
import sqlite3
from datetime import datetime

from engine.util import iso


def write_event(
    conn: sqlite3.Connection,
    event_type: str,
    target_type: str,
    target_id: str,
    payload: dict,
    now: datetime,
) -> None:
    """Append an audit event. Does not commit: wrap the caller in `with conn:`."""
    conn.execute(
        "INSERT INTO audit_events (event_type, target_type, target_id, payload_json, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (
            event_type,
            target_type,
            target_id,
            json.dumps(payload, ensure_ascii=False, sort_keys=True),
            iso(now),
        ),
    )


def list_events(conn: sqlite3.Connection, target_id: str | None = None) -> list[dict]:
    if target_id is None:
        rows = conn.execute("SELECT * FROM audit_events ORDER BY id").fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM audit_events WHERE target_id = ? ORDER BY id", (target_id,)
        ).fetchall()
    return [
        {
            "event_type": row["event_type"],
            "target_type": row["target_type"],
            "target_id": row["target_id"],
            "payload": json.loads(row["payload_json"]),
            "created_at": row["created_at"],
        }
        for row in rows
    ]
