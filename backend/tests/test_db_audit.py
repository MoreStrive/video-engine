from __future__ import annotations

from datetime import datetime

import pytest

from engine.core.audit import list_events, write_event
from engine.core.db import SCHEMA_VERSION, open_db
from engine.util import iso, new_id, parse_iso
from tests.factories import NOW

EXPECTED_TABLES = {"episodes", "artifacts", "approvals", "jobs", "usage", "audit_events"}


def test_schema_creates_all_tables(conn):
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    assert EXPECTED_TABLES <= {row["name"] for row in rows}


def test_pragmas_are_set(conn):
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"


def test_schema_version_is_set(conn):
    assert conn.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION


def test_open_db_creates_parent_and_is_idempotent(tmp_path):
    path = tmp_path / "nested" / "dir" / "app.sqlite3"
    open_db(path).close()
    again = open_db(path)
    try:
        assert again.execute("SELECT COUNT(*) FROM episodes").fetchone()[0] == 0
    finally:
        again.close()


def test_audit_roundtrip(conn):
    with conn:
        write_event(conn, "episode.created", "episode", "ep1", {"title": "Café"}, NOW)
        write_event(conn, "episode.created", "episode", "ep2", {"title": "Other"}, NOW)
    assert list_events(conn, target_id="ep1") == [
        {
            "event_type": "episode.created",
            "target_type": "episode",
            "target_id": "ep1",
            "payload": {"title": "Café"},
            "created_at": "2026-12-08T12:00:00+00:00",
        }
    ]
    assert len(list_events(conn)) == 2


def test_iso_rejects_naive_datetime():
    with pytest.raises(ValueError):
        iso(datetime(2026, 12, 8, 12, 0))


def test_iso_parse_roundtrip():
    assert parse_iso(iso(NOW)) == NOW


def test_new_id_is_unique_hex():
    a, b = new_id(), new_id()
    assert a != b and len(a) == 32 and int(a, 16) >= 0
