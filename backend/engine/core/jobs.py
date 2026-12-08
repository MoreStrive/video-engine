from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from engine.core.states import State
from engine.util import iso, new_id, parse_iso

RESOURCE_LIMITS: dict[str, int] = {"claude": 2, "gpu": 1, "render": 1, "net": 1}


class JobStatus(StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    DONE = "DONE"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


_OPEN = (str(JobStatus.QUEUED), str(JobStatus.RUNNING))


@dataclass(frozen=True)
class Job:
    id: str
    episode_id: str
    stage: State
    worker: str
    resource: str
    status: JobStatus
    attempts: int
    max_attempts: int
    next_run_at: datetime
    last_error: str
    note: str


def _from_row(row: sqlite3.Row) -> Job:
    return Job(
        id=row["id"],
        episode_id=row["episode_id"],
        stage=State(row["stage"]),
        worker=row["worker"],
        resource=row["resource"],
        status=JobStatus(row["status"]),
        attempts=row["attempts"],
        max_attempts=row["max_attempts"],
        next_run_at=parse_iso(row["next_run_at"]),
        last_error=row["last_error"],
        note=row["note"],
    )


class JobQueue:
    def __init__(self, conn: sqlite3.Connection, limits: dict[str, int] | None = None) -> None:
        self.conn = conn
        self.limits = dict(RESOURCE_LIMITS if limits is None else limits)

    def get(self, job_id: str) -> Job:
        row = self.conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            raise KeyError(job_id)
        return _from_row(row)

    def open_job(self, episode_id: str) -> Job | None:
        row = self.conn.execute(
            "SELECT * FROM jobs WHERE episode_id = ? AND status IN (?, ?) "
            "ORDER BY created_at DESC, rowid DESC LIMIT 1",
            (episode_id, *_OPEN),
        ).fetchone()
        return _from_row(row) if row else None

    def latest_for(self, episode_id: str, stage: State) -> Job | None:
        row = self.conn.execute(
            "SELECT * FROM jobs WHERE episode_id = ? AND stage = ? "
            "ORDER BY created_at DESC, rowid DESC LIMIT 1",
            (episode_id, str(stage)),
        ).fetchone()
        return _from_row(row) if row else None

    def enqueue(
        self,
        episode_id: str,
        stage: State,
        worker: str,
        resource: str,
        now: datetime,
        note: str = "",
        max_attempts: int = 3,
    ) -> Job:
        row = self.conn.execute(
            "SELECT * FROM jobs WHERE episode_id = ? AND stage = ? AND status IN (?, ?)",
            (episode_id, str(stage), *_OPEN),
        ).fetchone()
        if row is not None:
            return _from_row(row)
        job_id = new_id()
        stamp = iso(now)
        with self.conn:
            self.conn.execute(
                "INSERT INTO jobs (id, episode_id, stage, worker, resource, status, attempts, max_attempts, "
                "next_run_at, last_error, note, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, '', ?, ?, ?)",
                (job_id, episode_id, str(stage), worker, resource, str(JobStatus.QUEUED),
                 max_attempts, stamp, note, stamp, stamp),
            )
        return self.get(job_id)

    def claim_next(self, now: datetime) -> Job | None:
        running = {
            row["resource"]: row["n"]
            for row in self.conn.execute(
                "SELECT resource, COUNT(*) AS n FROM jobs WHERE status = ? GROUP BY resource",
                (str(JobStatus.RUNNING),),
            )
        }
        candidates = self.conn.execute(
            "SELECT * FROM jobs WHERE status = ? AND next_run_at <= ? ORDER BY created_at, rowid",
            (str(JobStatus.QUEUED), iso(now)),
        ).fetchall()
        for row in candidates:
            if running.get(row["resource"], 0) >= self.limits.get(row["resource"], 1):
                continue
            with self.conn:
                cursor = self.conn.execute(
                    "UPDATE jobs SET status = ?, attempts = attempts + 1, updated_at = ? "
                    "WHERE id = ? AND status = ?",
                    (str(JobStatus.RUNNING), iso(now), row["id"], str(JobStatus.QUEUED)),
                )
            if cursor.rowcount == 1:
                return self.get(row["id"])
        return None

    def _set_status(self, job_id: str, status: JobStatus, now: datetime, error: str | None = None) -> None:
        with self.conn:
            if error is None:
                self.conn.execute(
                    "UPDATE jobs SET status = ?, updated_at = ? WHERE id = ? AND status = ?",
                    (str(status), iso(now), job_id, str(JobStatus.RUNNING)),
                )
            else:
                self.conn.execute(
                    "UPDATE jobs SET status = ?, last_error = ?, updated_at = ? WHERE id = ? AND status = ?",
                    (str(status), error, iso(now), job_id, str(JobStatus.RUNNING)),
                )

    def complete(self, job_id: str, now: datetime) -> None:
        self._set_status(job_id, JobStatus.DONE, now)

    def fail(self, job_id: str, error: str, now: datetime) -> None:
        self._set_status(job_id, JobStatus.FAILED, now, error)

    def retry_later(self, job_id: str, error: str, now: datetime, base_seconds: float = 30) -> bool:
        job = self.get(job_id)
        if job.status != JobStatus.RUNNING:
            return True
        if job.attempts >= job.max_attempts:
            self.fail(job_id, error, now)
            return False
        delay = base_seconds * 2 ** (job.attempts - 1)
        with self.conn:
            self.conn.execute(
                "UPDATE jobs SET status = ?, last_error = ?, next_run_at = ?, updated_at = ? "
                "WHERE id = ? AND status = ?",
                (str(JobStatus.QUEUED), error, iso(now + timedelta(seconds=delay)), iso(now), job_id,
                 str(JobStatus.RUNNING)),
            )
        return True

    def cancel(self, job_id: str, now: datetime) -> None:
        with self.conn:
            self.conn.execute(
                "UPDATE jobs SET status = ?, updated_at = ? WHERE id = ? AND status IN (?, ?)",
                (str(JobStatus.CANCELLED), iso(now), job_id, *_OPEN),
            )

    def cancel_open(self, episode_id: str, now: datetime) -> int:
        with self.conn:
            cursor = self.conn.execute(
                "UPDATE jobs SET status = ?, updated_at = ? WHERE episode_id = ? AND status IN (?, ?)",
                (str(JobStatus.CANCELLED), iso(now), episode_id, *_OPEN),
            )
        return cursor.rowcount

    def recover_running(self, now: datetime) -> int:
        """After a crash or reboot: put RUNNING jobs back in the queue."""
        with self.conn:
            cursor = self.conn.execute(
                "UPDATE jobs SET status = ?, next_run_at = ?, updated_at = ? WHERE status = ?",
                (str(JobStatus.QUEUED), iso(now), iso(now), str(JobStatus.RUNNING)),
            )
        return cursor.rowcount
