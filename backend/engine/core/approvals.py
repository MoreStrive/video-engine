from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime

from engine.core.audit import write_event
from engine.core.states import Gate
from engine.util import iso, new_id

PENDING = "PENDING"
APPROVED = "APPROVED"
REJECTED = "REJECTED"
EXPIRED = "EXPIRED"


class ApprovalError(Exception):
    pass


@dataclass(frozen=True)
class Approval:
    id: str
    episode_id: str
    gate: Gate
    payload_hash: str
    status: str
    decided_by: str | None
    note: str


def _from_row(row: sqlite3.Row) -> Approval:
    return Approval(
        id=row["id"],
        episode_id=row["episode_id"],
        gate=Gate(row["gate"]),
        payload_hash=row["payload_hash"],
        status=row["status"],
        decided_by=row["decided_by"],
        note=row["note"],
    )


class ApprovalService:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def get(self, approval_id: str) -> Approval:
        row = self.conn.execute("SELECT * FROM approvals WHERE id = ?", (approval_id,)).fetchone()
        if row is None:
            raise ApprovalError(f"approval {approval_id} not found")
        return _from_row(row)

    def pending(self, episode_id: str, gate: Gate) -> Approval | None:
        row = self.conn.execute(
            "SELECT * FROM approvals WHERE episode_id = ? AND gate = ? AND status = ? "
            "ORDER BY created_at DESC, rowid DESC LIMIT 1",
            (episode_id, str(gate), PENDING),
        ).fetchone()
        return _from_row(row) if row else None

    def pending_for_episode(self, episode_id: str) -> list[Approval]:
        rows = self.conn.execute(
            "SELECT * FROM approvals WHERE episode_id = ? AND status = ? ORDER BY created_at, rowid",
            (episode_id, PENDING),
        ).fetchall()
        return [_from_row(row) for row in rows]

    def request(self, episode_id: str, gate: Gate, payload_hash: str, now: datetime) -> Approval:
        existing = self.pending(episode_id, gate)
        if existing is not None and existing.payload_hash == payload_hash:
            return existing
        approval_id = new_id()
        with self.conn:
            self.conn.execute(
                "UPDATE approvals SET status = ?, decided_at = ? "
                "WHERE episode_id = ? AND gate = ? AND status = ?",
                (EXPIRED, iso(now), episode_id, str(gate), PENDING),
            )
            self.conn.execute(
                "INSERT INTO approvals (id, episode_id, gate, payload_hash, status, decided_by, note, created_at, decided_at) "
                "VALUES (?, ?, ?, ?, ?, NULL, '', ?, NULL)",
                (approval_id, episode_id, str(gate), payload_hash, PENDING, iso(now)),
            )
            write_event(
                self.conn, "approval.requested", "approval", approval_id,
                {"episode_id": episode_id, "gate": str(gate), "payload_hash": payload_hash},
                now,
            )
        return self.get(approval_id)

    def decide(
        self,
        approval_id: str,
        *,
        approve: bool,
        expected_hash: str,
        decided_by: str,
        note: str,
        now: datetime,
    ) -> Approval:
        approval = self.get(approval_id)
        target = APPROVED if approve else REJECTED
        if approval.status == target:
            return approval
        if approval.status != PENDING:
            raise ApprovalError(f"approval {approval_id} is {approval.status}, not {PENDING}")
        if approval.payload_hash != expected_hash:
            raise ApprovalError("payload hash mismatch: the content changed since it was shown")
        with self.conn:
            self.conn.execute(
                "UPDATE approvals SET status = ?, decided_by = ?, note = ?, decided_at = ? WHERE id = ?",
                (target, decided_by, note, iso(now), approval_id),
            )
            write_event(
                self.conn, "approval.decided", "approval", approval_id,
                {"gate": str(approval.gate), "status": target, "decided_by": decided_by, "note": note},
                now,
            )
        return self.get(approval_id)

    def expire_pending(self, episode_id: str, now: datetime) -> int:
        with self.conn:
            cursor = self.conn.execute(
                "UPDATE approvals SET status = ?, decided_at = ? WHERE episode_id = ? AND status = ?",
                (EXPIRED, iso(now), episode_id, PENDING),
            )
        return cursor.rowcount
