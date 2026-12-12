from __future__ import annotations

import json
import shutil
import sqlite3
import tempfile
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from engine.adapters.claude import Tally
from engine.config.loader import ConfigSet
from engine.config.schemas import ChannelProfile, FormatPack
from engine.core.approvals import APPROVED, REJECTED, Approval, ApprovalError, ApprovalService
from engine.core.artifacts import ArtifactStore
from engine.core.budget import BudgetExceeded, BudgetGuard
from engine.core.costs import CostLedger, Pricing
from engine.core.episodes import Episode, EpisodeRepo
from engine.core.jobs import Job, JobQueue, JobStatus
from engine.core.states import (
    ARTIFACT_ORDER,
    GATE_ARTIFACTS,
    GATE_AT,
    HOLD_STATES,
    PASSTHROUGH,
    PIPELINE,
    REJECT_TARGET,
    REVISABLE,
    SIDE_STATES,
    WORK,
    State,
    downstream_kinds,
    next_state,
    state_index,
)
from engine.util import utc_now
from engine.workers.base import TransientError, Worker, WorkerContext


class Orchestrator:
    """The only component that moves episodes between states."""

    def __init__(
        self,
        conn: sqlite3.Connection,
        config: ConfigSet,
        episodes_dir: Path,
        workers: dict[str, Worker],
        clock: Callable[[], datetime] = utc_now,
        backoff_seconds: float = 30,
        pricing: Pricing | None = None,
        tmp_dir: Path | None = None,
    ) -> None:
        self.conn = conn
        self.config = config
        self.workers = workers
        self.clock = clock
        self.backoff_seconds = backoff_seconds
        self.tmp_dir = Path(tmp_dir) if tmp_dir is not None else None
        self.episodes = EpisodeRepo(conn)
        self.artifacts = ArtifactStore(conn, episodes_dir)
        self.approvals = ApprovalService(conn)
        self.jobs = JobQueue(conn)
        self.budget = BudgetGuard(conn)
        self.costs = CostLedger(conn, pricing or Pricing.load())

    # ---- queries -------------------------------------------------------

    def episode(self, episode_id: str) -> Episode:
        return self.episodes.get(episode_id)

    def pending_approval(self, episode_id: str) -> Approval | None:
        pending = self.approvals.pending_for_episode(episode_id)
        return pending[-1] if pending else None

    # ---- commands ------------------------------------------------------

    def create_episode(
        self,
        channel_id: str,
        title: str,
        topic: dict,
        pack_revision: str = "unknown",
        format_id: str | None = None,
    ) -> Episode:
        profile = self.config.profiles.get(channel_id)
        if profile is None:
            raise KeyError(f"unknown channel '{channel_id}'")
        if format_id is None:
            format_id = self.config.long_format(profile).id
        fmt = self.config.formats.get(format_id)
        if fmt is None or fmt.kind != "long":
            raise ValueError(f"'{format_id}' is not a long format")
        now = self.clock()
        episode = self.episodes.create(channel_id, format_id, title, pack_revision, now)
        data = json.dumps(topic, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
        self.artifacts.put(episode, "topic", data, ".json", now)
        return self.advance(episode.id)

    def advance(self, episode_id: str) -> Episode:
        """Move forward until the episode needs a human, a job, or is finished."""
        while True:
            episode = self.episodes.get(episode_id)
            state = episode.state
            now = self.clock()
            if state in SIDE_STATES or state in HOLD_STATES:
                return episode
            if state in GATE_AT:
                gate = GATE_AT[state]
                payload_hash = self.artifacts.gate_hash(episode.id, GATE_ARTIFACTS[gate])
                approval = self.approvals.request(episode.id, gate, payload_hash, now)
                if str(gate) in self._profile(episode).approval_gates:
                    return episode
                self.approvals.decide(
                    approval.id, approve=True, expected_hash=payload_hash,
                    decided_by="auto", note="gate disabled in channel profile", now=now,
                )
                self.episodes.set_state(episode.id, next_state(state), now)
                continue
            if state in PASSTHROUGH:
                self.episodes.set_state(episode.id, next_state(state), now)
                continue
            if state in WORK:
                if self.jobs.open_job(episode.id) is None:
                    stage = WORK[state]
                    self.jobs.enqueue(
                        episode.id, state, stage.worker, stage.resource, now, note=episode.status_note
                    )
                return episode
            raise RuntimeError(f"unhandled state {state}")

    def decide(
        self,
        approval_id: str,
        approve: bool,
        expected_hash: str,
        note: str = "",
        decided_by: str = "user",
    ) -> Episode:
        approval = self.approvals.get(approval_id)
        if approval.status == (APPROVED if approve else REJECTED):
            return self.episodes.get(approval.episode_id)
        episode = self.episodes.get(approval.episode_id)
        if GATE_AT.get(episode.state) != approval.gate:
            raise ApprovalError(
                f"episode is at {episode.state}, not at the '{approval.gate}' gate"
            )
        current = self.artifacts.gate_hash(episode.id, GATE_ARTIFACTS[approval.gate])
        if current != expected_hash:
            raise ApprovalError("the content changed since it was shown; reload and review again")
        now = self.clock()
        self.approvals.decide(
            approval_id, approve=approve, expected_hash=expected_hash,
            decided_by=decided_by, note=note, now=now,
        )
        if approve:
            self.episodes.set_state(episode.id, next_state(episode.state), now)
        else:
            target = REJECT_TARGET[approval.gate]
            if target == State.CANCELLED:
                self.jobs.cancel_open(episode.id, now)
                self.episodes.set_state(episode.id, State.CANCELLED, now, note=note)
            else:
                self.artifacts.mark_stale(episode.id, downstream_kinds(WORK[target].produces))
                self.episodes.set_state(episode.id, target, now, note=note)
        return self.advance(episode.id)

    def startup(self) -> int:
        """Call once when the worker process starts (e.g. after a reboot)."""
        self._clean_tmp()
        recovered = self.jobs.recover_running(self.clock())
        for episode in self.episodes.list_active():
            try:
                self.advance(episode.id)
            except Exception as exc:  # noqa: BLE001 - one broken episode must not block the rest
                self._fail_episode(episode, f"{type(exc).__name__}: {exc}")
        return recovered

    def resume(self, episode_id: str) -> Episode:
        episode = self.episodes.get(episode_id)
        if episode.state not in (State.FAILED, State.BLOCKED) or episode.resume_state is None:
            raise ValueError(f"only FAILED or BLOCKED episodes can resume (state is {episode.state})")
        last_job = self.jobs.latest_for(episode.id, episode.resume_state)
        note = last_job.note if last_job is not None else ""
        self.episodes.set_state(episode.id, episode.resume_state, self.clock(), note=note)
        return self.advance(episode.id)

    def revise(self, episode_id: str, kind: str, data: bytes, ext: str) -> Episode:
        """Replace an artifact by hand. Everything after it goes stale."""
        if kind not in REVISABLE:
            raise ValueError(f"'{kind}' cannot be revised by hand; allowed: {sorted(REVISABLE)}")
        episode = self.episodes.get(episode_id)
        effective = (
            episode.resume_state if episode.state in (State.FAILED, State.BLOCKED) else episode.state
        )
        if effective is None or effective not in PIPELINE:
            raise ValueError(f"cannot revise an episode in state {episode.state}")
        target = REVISABLE[kind]
        if state_index(effective) < state_index(target):
            raise ValueError(f"no {kind} to revise yet (episode is at {effective})")
        if state_index(effective) >= state_index(State.UPLOADING):
            raise ValueError(f"cannot revise an episode in state {effective}: upload has started")
        now = self.clock()
        self.jobs.cancel_open(episode.id, now)
        self.approvals.expire_pending(episode.id, now)
        current = self.artifacts.latest(episode.id, kind)
        staged = self._staged_revision(current.path, data) if current is not None else None
        self.artifacts.mark_stale(episode.id, downstream_kinds(kind))
        if staged is not None:
            self.artifacts.put_dir(episode, kind, staged, now)
        else:
            self.artifacts.put(episode, kind, data, ext, now)
        self.episodes.set_state(episode.id, target, now, note=f"{kind} revised by hand")
        return self.advance(episode.id)

    def _staged_revision(self, current: Path, data: bytes) -> Path | None:
        """For a directory artifact (the script): a copy with script.md replaced by the revision."""
        current = Path(current)
        if not (current.is_dir() and (current / "manifest.json").exists()):
            return None
        root = self.tmp_dir if self.tmp_dir is not None else self.artifacts.episodes_dir.parent / "tmp"
        root.mkdir(parents=True, exist_ok=True)
        staged = Path(tempfile.mkdtemp(prefix="revise-", dir=root))
        try:
            shutil.copytree(current, staged, dirs_exist_ok=True)
            for stale in ("manifest.json", "factcheck.json"):  # the fact-check no longer matches
                (staged / stale).unlink(missing_ok=True)
            (staged / "script.md").write_bytes(data)
        except BaseException:
            shutil.rmtree(staged, ignore_errors=True)
            raise
        return staged

    def mark_published(self, episode_id: str) -> Episode:
        """v1: the human publishes in YouTube Studio, then records it here."""
        episode = self.episodes.get(episode_id)
        if episode.state != State.UPLOADED_PRIVATE:
            raise ValueError(f"episode must be UPLOADED_PRIVATE to publish (state is {episode.state})")
        return self.episodes.set_state(episode.id, State.PUBLISHED, self.clock())

    # ---- job execution -------------------------------------------------

    def run_once(self) -> bool:
        job = self.jobs.claim_next(self.clock())
        if job is None:
            return False
        try:
            self._run_job(job)
        except Exception as exc:  # noqa: BLE001 - never leave a claimed job RUNNING
            self._fail(job, f"{type(exc).__name__}: {exc}")
        return True

    def _run_job(self, job: Job) -> None:
        now = self.clock()
        episode = self.episodes.get(job.episode_id)
        if episode.state != job.stage:
            self.jobs.cancel(job.id, now)
            return
        stage = WORK[job.stage]
        profile = self._profile(episode)
        worker = self.workers.get(stage.worker)
        if worker is None:
            self._fail(job, f"ConfigurationError: no worker registered for '{stage.worker}'")
            return
        tally = Tally()
        ctx = WorkerContext(
            episode=episode,
            profile=profile,
            format=self._format_for(episode, profile, job.stage),
            inputs=self._inputs(episode.id, stage.produces),
            note=job.note,
            tally=tally,
        )
        try:
            self.budget.check(episode.id, profile.budgets, worker.estimate(ctx))
        except BudgetExceeded as exc:
            if self._is_current(job):
                self.jobs.fail(job.id, str(exc), now)
                self.episodes.set_state(
                    episode.id, State.BLOCKED, now, note=f"budget: {exc}", resume_state=episode.state
                )
            return
        try:
            try:
                result = worker.run(ctx)
            finally:
                self._record_spend(episode.id, worker.name, tally)  # spent even when the job fails
        except TransientError as exc:
            message = f"TransientError: {exc}"
            if self._is_current(job) and not self.jobs.retry_later(
                job.id, message, self.clock(), self.backoff_seconds
            ):
                self.episodes.set_state(
                    episode.id, State.FAILED, self.clock(), note=message, resume_state=episode.state
                )
            return
        except Exception as exc:  # noqa: BLE001 - any other failure stops the episode
            self._fail(job, f"{type(exc).__name__}: {exc}")
            return
        now = self.clock()
        if not tally.lines:  # a worker that reports usage without using the tally
            self.budget.record(episode.id, worker.name, result.usage, now)
            self.costs.record(episode.id, worker.name, result.costs, now)
        if not self._is_current(job):
            if result.dir is not None:
                shutil.rmtree(result.dir, ignore_errors=True)
            return  # cancelled or the episode moved while the worker ran: discard
        if result.dir is not None:
            self.artifacts.put_dir(episode, stage.produces, result.dir, now)
        else:
            self.artifacts.put(episode, stage.produces, result.data, result.ext, now)
        self.jobs.complete(job.id, now)
        self.episodes.set_state(episode.id, next_state(episode.state), now)
        self.advance(episode.id)

    def _record_spend(self, episode_id: str, worker: str, tally: Tally) -> None:
        if not tally.lines:
            return
        now = self.clock()
        self.budget.record(episode_id, worker, tally.usage(), now)
        self.costs.record(episode_id, worker, list(tally.lines), now)

    def _clean_tmp(self) -> None:
        if self.tmp_dir is None:
            return
        self.tmp_dir.mkdir(parents=True, exist_ok=True)
        for child in self.tmp_dir.iterdir():
            if child.is_dir():
                shutil.rmtree(child, ignore_errors=True)
            else:
                child.unlink(missing_ok=True)

    def run_until_idle(self, max_steps: int = 1000) -> int:
        steps = 0
        while steps < max_steps and self.run_once():
            steps += 1
        return steps

    # ---- helpers -------------------------------------------------------

    def _profile(self, episode: Episode) -> ChannelProfile:
        return self.config.profiles[episode.channel_id]

    def _format_for(self, episode: Episode, profile: ChannelProfile, stage: State) -> FormatPack:
        if stage == State.SHORTS_CUTTING:
            return self.config.short_format(profile)
        return self.config.formats[episode.format_id]

    def _inputs(self, episode_id: str, produces: str) -> dict[str, Path]:
        inputs: dict[str, Path] = {}
        for kind in ARTIFACT_ORDER[: ARTIFACT_ORDER.index(produces)]:
            artifact = self.artifacts.latest(episode_id, kind)
            if artifact is not None:
                inputs[kind] = artifact.path
        previous = self.artifacts.latest(episode_id, produces)
        if previous is not None:
            inputs["previous"] = previous.path
        return inputs

    def _fail_episode(self, episode: Episode, message: str) -> None:
        current = self.episodes.get(episode.id)
        self.episodes.set_state(
            current.id, State.FAILED, self.clock(), note=message,
            resume_state=current.state if current.state in PIPELINE else None,
        )

    def _is_current(self, job: Job) -> bool:
        """True while the job is still RUNNING and its episode is still at the job's stage."""
        if self.jobs.get(job.id).status != JobStatus.RUNNING:
            return False
        return self.episodes.get(job.episode_id).state == job.stage

    def _fail(self, job: Job, message: str) -> None:
        now = self.clock()
        current = self._is_current(job)
        self.jobs.fail(job.id, message, now)
        if current:
            self.episodes.set_state(
                job.episode_id, State.FAILED, now, note=message, resume_state=job.stage
            )
