# Sub-project 4: Pipeline Claude — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Thay các worker giả bằng worker thật (Claude, Remotion, YouTube/Reddit) để một episode đi từ ý tưởng tới `FINAL_REVIEW` với kịch bản có nguồn, cảnh, video dài, Shorts, packaging và phụ đề.

**Architecture:** Backend Python giữ nguyên state machine và orchestrator; thêm sản phẩm dạng thư mục (manifest), bảng chi phí, các adapter (`engine/adapters/`) có bản giả để test, và một `WorkerEnv` dùng chung cho các worker. Mọi lần gọi Claude đi qua một vòng "gửi lại kèm lỗi" chung (tối đa 2 lần sửa). Studio chỉ thêm một lệnh `validate-episode`.

**Tech Stack:** Python 3.12, pydantic 2, PyYAML, `anthropic` 2.19 (SDK; kéo theo `httpx2`), Jinja2 3.1, SQLite; studio Node + tsx + Remotion 4.0.549 + vitest.

**Spec:** `docs/superpowers/specs/2026-12-10-claude-pipeline-design.md`

## Global Constraints

- Mọi lệnh Python chạy bằng `backend/.venv/Scripts/python` (Windows, Git Bash). Test: `cd backend && .venv/Scripts/python -m pytest -q`. Python hệ thống không có pytest.
- Lệnh dài (pytest toàn bộ, render, npm test) chạy **foreground** với Bash timeout 600000. Không chạy nền.
- Không có lệnh nào trong test gọi mạng thật. Claude, Remotion, YouTube, Reddit trong test luôn là bản giả.
- `ANTHROPIC_API_KEY` và `YOUTUBE_API_KEY` chỉ đọc từ biến môi trường hoặc `<root>/.env`. Không bao giờ in, ghi log, đưa vào prompt, sản phẩm hay thông báo lỗi. Thông báo lỗi YouTube không được chứa URL (URL có `key=`).
- Model ID đúng nguyên văn: `claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-5-5`. Web search tool type: `web_search_20260318`.
- Giá mỗi 1M token: opus 4.00/20.00/cache read 0.20; sonnet 2.00/10.00/0.10; haiku 0.10/0.50/0.01. Ghi cache = 1.25 × giá input. Web search 10 USD / 1000 lượt.
- `max_tokens`: 16000 khi không stream (`structured`, `research`), 64000 khi stream (`text`).
- Sửa lỗi đầu ra Claude: tối đa 2 lần gửi lại (3 lần gọi), sau đó `PermanentError` và ghi output thô vào `storage/episodes/<channel>/<episode>/failed/<task>.<timestamp>.txt`.
- Lỗi Claude: 408, 429, ≥500, lỗi kết nối, timeout → `TransientError`; 400, 401, 403, 404 và các 4xx khác → `PermanentError`; `stop_reason` `refusal` (kèm category) và `max_tokens` → `PermanentError`.
- Render: cần ít nhất 5 GB trống trước khi render video (episode, short), nếu không `PermanentError`; render lỗi thì thử lại 1 lần rồi `TransientError`. Gọi `node` (tìm bằng `shutil.which`) + `studio/node_modules/tsx/dist/cli.mjs`, không qua shell.
- Voice nháp: 150 từ/phút (0,4 s/từ), +0,35 s sau `.`/`?`/`!`, +0,15 s sau `,`, +0,8 s trước mỗi chương trừ chương đầu; WAV 48 kHz mono 16-bit im lặng.
- Shorts: hook ≤ 80 ký tự; thumbnail headline ≤ 40 ký tự; SRT tối đa 6 từ/dòng, tách khi khoảng lặng > 0,6 s.
- Sản phẩm thư mục: `<channel>/<episode>/<kind>.v<n>/` + `manifest.json` `{"files": {...}}` khóa sắp xếp; sha256 trong bảng `artifacts` là sha256 của nội dung `manifest.json`.
- Commit message tiếng Anh, kết thúc bằng dòng `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Không push.
- Prose trong plan bằng tiếng Việt; code, comment, test, thông báo lỗi bằng tiếng Anh.

## Quyết định thêm so với spec (đã chốt khi viết plan)

1. **Fallback phía server (beta `server-side-fallback`) không bật** ở v1: giữ client đơn giản và test được bằng SDK giả. Retry của orchestrator đã lo lỗi tạm thời.
2. **Cảnh không có `end_sentence`:** mỗi cảnh chỉ khai báo `start_sentence`, kéo dài tới khi cảnh sau bắt đầu. Cách này bảo đảm các cảnh nối liền nhau mà không phải kiểm tra thêm.
3. **`props` của layer là chuỗi JSON** trong schema đầu ra Claude (structured output chặt chẽ không nhận object tự do); worker `json.loads` rồi kiểm.
4. **Sửa lỗi theo "check":** mọi kiểm tra ngữ nghĩa (≥ 5 nguồn, số từ, thẻ nguồn, độ dài Shorts, số tiêu đề...) chạy trong cùng vòng sửa của adapter Claude, nên "gửi lại kèm lỗi tối đa 2 lần" chỉ có một chỗ cài đặt.
5. **`engine dry-run` dùng worker mới với `FakeClaude` và format `explainer-test`**; cờ `--fake-workers` giữ đường cũ (FakeWorker một file) cho các test dùng cây cấu hình tạm. Thêm lệnh `engine run-episode` (Claude thật, tự duyệt cổng topic/script, dừng ở `FINAL_REVIEW`) để làm tiêu chí xong số 3.
6. **Sửa kịch bản bị từ chối** dùng lại `sources.json` của bản trước và bỏ qua research/outline (tiết kiệm Opus); chỉ chạy lại `write` và `factcheck`.
7. **Chi phí của `engine ideas`** không ghi vào bảng `costs` (chưa có episode); lệnh in token và USD ra màn hình.
8. Orchestrator dùng `episode.format_id` cho các bước của video dài (trước đây luôn lấy format dài của profile), và `create_episode` nhận `format_id` tùy chọn.

## File Structure

**Backend (`backend/`):**
- `pyproject.toml` — thêm `anthropic>=2.19,<3`, `jinja2>=3.1,<4`.
- `engine/settings.py` — thêm `tmp_dir`, `studio_dir`, `load_env()`.
- `engine/workers/base.py` — `CostLine`, `WorkerResult` hai dạng, `staging_dir()`, `input_path()`.
- `engine/core/artifacts.py` — `put_dir()`, `MANIFEST`.
- `engine/core/db.py` — bảng `costs`.
- `engine/core/costs.py` (mới) — `Pricing`, `CostLedger`.
- `engine/config/pricing.yaml`, `engine/config/models.yaml` (mới).
- `engine/config/models.py` (mới) — `TaskModel`, `ModelTable`.
- `engine/config/schemas.py` — `Ideas`, `FormatPack.prompts_from/chapters/web_search_max_uses`.
- `engine/config/loader.py` — kiểm `prompts_from`.
- `engine/prompts.py` (mới) — `PromptLibrary`, `base_vars()`.
- `engine/orchestrator.py` — kết quả thư mục, ghi chi phí, dọn `tmp`, `format_id`.
- `engine/adapters/__init__.py`, `http.py`, `claude.py`, `remotion.py`, `youtube.py`, `reddit.py` (mới).
- `engine/workers/env.py`, `narration.py`, `voice.py`, `script.py`, `scenes.py`, `render.py`, `shorts.py`, `packaging.py`, `registry.py` (mới).
- `engine/ideas.py` (mới).
- `engine/cli.py` — `dry-run --render/--fake-workers`, `run-episode`, `ideas`, `smoke claude`, `costs`.
- `README.md` (mới) — cài đặt khóa, lệnh.
- `tests/` — test mới theo từng task, `tests/worker_helpers.py`, `tests/fixtures/claude/*`.

**Packs (gốc repo):**
- `packs/formats/explainer-long/format.yaml` (+`chapters: 5`), `packs/formats/explainer-long/prompts/{system,research,outline,script,factcheck,scenes,packaging}.md.j2`.
- `packs/formats/explainer-test/format.yaml` (mới).
- `packs/formats/shorts-cutdown/prompts/{system,pick}.md.j2`.
- `packs/ideas/idea.md.j2`.

**Studio:**
- `studio/scripts/validate-episode.ts`, `studio/tests/validate-episode.test.ts`, `studio/package.json` (script `validate-episode`).

**Gốc:** `.env.example`.

---

### Task 1: Sản phẩm dạng thư mục

**Files:**
- Modify: `backend/engine/workers/base.py`
- Modify: `backend/engine/core/artifacts.py`
- Modify: `backend/engine/settings.py`
- Modify: `backend/engine/orchestrator.py`
- Test: `backend/tests/test_artifacts_dir.py`

**Interfaces:**
- Produces:
  - `CostLine(model: str, input_tokens=0, output_tokens=0, cache_read_tokens=0, cache_write_tokens=0, web_searches=0)` (frozen dataclass, `engine.workers.base`).
  - `WorkerResult(data: bytes | None = None, ext: str = "", usage: list[Usage] = [], dir: Path | None = None, costs: list[CostLine] = [])` — đúng một trong `data`/`dir`.
  - `staging_dir(tmp_root: Path, name: str)` — context manager, yield một thư mục mới trong `tmp_root`, xóa nếu khối lệnh ném lỗi.
  - `input_path(ctx: WorkerContext, kind: str, name: str | None = None) -> Path` — `PermanentError` nếu thiếu.
  - `ArtifactStore.put_dir(episode, kind, src_dir, now) -> Artifact`; hằng `MANIFEST = "manifest.json"`.
  - `Settings.tmp_dir` (= `storage_dir / "tmp"`), `Settings.studio_dir` (= `root / "studio"`).
  - `Orchestrator(..., tmp_dir: Path | None = None)`; `startup()` xóa mọi thứ bên trong `tmp_dir`.

- [ ] **Step 1: Viết test hỏng**

`backend/tests/test_artifacts_dir.py`:

```python
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from engine.core.artifacts import MANIFEST, ArtifactStore
from engine.core.episodes import EpisodeRepo
from engine.core.states import State
from engine.orchestrator import Orchestrator
from engine.workers.base import CostLine, WorkerResult, staging_dir
from engine.workers.fakes import fake_workers
from tests.factories import NOW, approve, load_test_config


def _episode(conn):
    return EpisodeRepo(conn).create("ch", "explainer-long", "T", "rev", NOW)


def _folder(tmp_path: Path, name: str, files: dict[str, str]) -> Path:
    folder = tmp_path / "tmp" / name
    for rel, text in files.items():
        path = folder / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return folder


def test_put_dir_moves_folder_and_writes_manifest(conn, tmp_path):
    store = ArtifactStore(conn, tmp_path / "episodes")
    ep = _episode(conn)
    src = _folder(tmp_path, "a", {"script.md": "hello", "sub/notes.txt": "n"})
    artifact = store.put_dir(ep, "script", src, NOW)
    assert not src.exists()
    assert artifact.path == tmp_path / "episodes" / "ch" / ep.id / "script.v1"
    assert artifact.path.is_dir()
    manifest = json.loads((artifact.path / MANIFEST).read_text(encoding="utf-8"))
    assert manifest == {"files": {
        "script.md": hashlib.sha256(b"hello").hexdigest(),
        "sub/notes.txt": hashlib.sha256(b"n").hexdigest(),
    }}
    assert artifact.sha256 == hashlib.sha256((artifact.path / MANIFEST).read_bytes()).hexdigest()
    assert store.latest(ep.id, "script") == artifact


def test_put_dir_hash_is_stable_and_versions_increase(conn, tmp_path):
    store = ArtifactStore(conn, tmp_path / "episodes")
    ep = _episode(conn)
    first = store.put_dir(ep, "voice", _folder(tmp_path, "a", {"b.txt": "2", "a.txt": "1"}), NOW)
    second = store.put_dir(ep, "voice", _folder(tmp_path, "b", {"a.txt": "1", "b.txt": "2"}), NOW)
    assert first.sha256 == second.sha256
    assert (first.version, second.version) == (1, 2)
    assert second.path.name == "voice.v2"


def test_put_dir_rejects_reserved_name_and_removes_source(conn, tmp_path):
    store = ArtifactStore(conn, tmp_path / "episodes")
    ep = _episode(conn)
    src = _folder(tmp_path, "bad", {MANIFEST: "{}"})
    with pytest.raises(ValueError, match="reserved"):
        store.put_dir(ep, "script", src, NOW)
    assert not src.exists()
    assert store.latest(ep.id, "script") is None


def test_staging_dir_is_removed_when_the_block_fails(tmp_path):
    seen = []
    with pytest.raises(RuntimeError):
        with staging_dir(tmp_path / "tmp", "voice") as out:
            seen.append(out)
            (out / "x.txt").write_text("x", encoding="utf-8")
            raise RuntimeError("boom")
    assert seen and not seen[0].exists()
    with staging_dir(tmp_path / "tmp", "voice") as out:
        (out / "y.txt").write_text("y", encoding="utf-8")
    assert out.exists() and out.name.startswith("voice-")


def test_worker_result_needs_exactly_one_payload(tmp_path):
    with pytest.raises(ValueError):
        WorkerResult()
    with pytest.raises(ValueError):
        WorkerResult(data=b"x", ext=".json", dir=tmp_path)
    assert WorkerResult(dir=tmp_path).usage == []
    assert WorkerResult(data=b"x", ext=".md", costs=[CostLine("m")]).costs[0].model == "m"


class DirScriptWorker:
    name = "script"

    def __init__(self, tmp: Path) -> None:
        self.tmp = tmp
        self.notes: list[str] = []

    def estimate(self, ctx):
        return []

    def run(self, ctx):
        self.notes.append(ctx.note)
        with staging_dir(self.tmp, "script") as out:
            (out / "script.md").write_text(f"draft {len(self.notes)} {ctx.note}", encoding="utf-8")
        return WorkerResult(dir=out)


def _orch(conn, tmp_path, clock, worker):
    workers = fake_workers()
    workers["script"] = worker
    config = load_test_config(tmp_path / "cfg")
    return Orchestrator(conn, config, tmp_path / "episodes", workers, clock=clock, tmp_dir=tmp_path / "tmp")


def test_orchestrator_stores_directory_results_and_rejects_them(conn, tmp_path, clock):
    worker = DirScriptWorker(tmp_path / "tmp")
    orch = _orch(conn, tmp_path, clock, worker)
    ep = orch.create_episode("test-channel", "T", {"title": "T"})
    approve(orch, ep.id)
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.SCRIPT_REVIEW
    first = orch.artifacts.latest(ep.id, "script")
    assert first.path.is_dir() and (first.path / "script.md").read_text(encoding="utf-8").startswith("draft 1")
    pending = orch.pending_approval(ep.id)
    orch.decide(pending.id, approve=False, expected_hash=pending.payload_hash, note="shorter please")
    orch.run_until_idle()
    second = orch.artifacts.latest(ep.id, "script")
    assert second.version == 2
    assert "shorter please" in (second.path / "script.md").read_text(encoding="utf-8")
    assert worker.notes == ["", "shorter please"]
    assert list((tmp_path / "tmp").iterdir()) == []


def test_startup_empties_tmp(conn, tmp_path, clock):
    leftover = tmp_path / "tmp" / "scenes-abc"
    leftover.mkdir(parents=True)
    (leftover / "half.json").write_text("{", encoding="utf-8")
    (tmp_path / "tmp" / "stray.txt").write_text("x", encoding="utf-8")
    orch = _orch(conn, tmp_path, clock, DirScriptWorker(tmp_path / "tmp"))
    orch.startup()
    assert (tmp_path / "tmp").is_dir()
    assert list((tmp_path / "tmp").iterdir()) == []


def test_settings_tmp_and_studio_dirs(tmp_path):
    from engine.settings import load_settings

    settings = load_settings(tmp_path, tmp_path / "s")
    assert settings.tmp_dir == tmp_path / "s" / "tmp"
    assert settings.studio_dir == tmp_path / "studio"
```

- [ ] **Step 2: Chạy test, xác nhận hỏng**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_artifacts_dir.py -q`
Expected: FAIL (ImportError `MANIFEST`, `staging_dir`, `CostLine`).

- [ ] **Step 3: Cài đặt**

`backend/engine/workers/base.py` — thay toàn bộ file:

```python
from __future__ import annotations

import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from engine.config.schemas import ChannelProfile, FormatPack
from engine.core.budget import Usage
from engine.core.episodes import Episode


class TransientError(Exception):
    """Worth retrying with backoff: network, 429, 5xx, no GPU available."""


class PermanentError(Exception):
    """Retrying will not help: bad credentials, bad config, invalid input."""


@dataclass(frozen=True)
class WorkerContext:
    episode: Episode
    profile: ChannelProfile
    format: FormatPack
    # Latest non-stale artifacts before this stage, keyed by kind, plus
    # "previous" (this stage's own last output) when the stage is being redone.
    inputs: dict[str, Path]
    # Rejection or edit note from the human; empty on a first run.
    note: str


@dataclass(frozen=True)
class CostLine:
    """Token counts of one model call; priced later from pricing.yaml."""

    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    web_searches: int = 0


@dataclass(frozen=True)
class WorkerResult:
    """Either one file (`data` + `ext`) or a folder (`dir`, made with staging_dir)."""

    data: bytes | None = None
    ext: str = ""
    usage: list[Usage] = field(default_factory=list)
    dir: Path | None = None
    costs: list[CostLine] = field(default_factory=list)

    def __post_init__(self) -> None:
        if (self.data is None) == (self.dir is None):
            raise ValueError("WorkerResult needs exactly one of 'data' or 'dir'")


class Worker(Protocol):
    """Workers never change episode state; the orchestrator does."""

    name: str

    def estimate(self, ctx: WorkerContext) -> list[Usage]: ...

    def run(self, ctx: WorkerContext) -> WorkerResult: ...


@contextmanager
def staging_dir(tmp_root: Path, name: str) -> Iterator[Path]:
    """A fresh folder under tmp_root for a directory artifact; removed if the block raises."""
    tmp_root = Path(tmp_root)
    tmp_root.mkdir(parents=True, exist_ok=True)
    path = Path(tempfile.mkdtemp(prefix=f"{name}-", dir=tmp_root))
    try:
        yield path
    except BaseException:
        shutil.rmtree(path, ignore_errors=True)
        raise


def input_path(ctx: WorkerContext, kind: str, name: str | None = None) -> Path:
    """Path of an input artifact (or a file inside a directory artifact)."""
    base = ctx.inputs.get(kind)
    if base is None:
        raise PermanentError(f"missing input artifact '{kind}'")
    path = Path(base) / name if name else Path(base)
    if not path.exists():
        raise PermanentError(f"input artifact '{kind}' has no '{name}'")
    return path
```

`backend/engine/core/artifacts.py` — thêm import `json`, `shutil`; thêm hằng và hàm, tách phần chèn dòng dùng chung. Thay hàm `put` hiện có bằng khối sau (giữ nguyên `latest`, `mark_stale`, `gate_hash`):

```python
MANIFEST = "manifest.json"


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()
```

(đặt `MANIFEST` và `_sha256_file` ở mức module, trước `class Artifact`), và trong `ArtifactStore`:

```python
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
        os.replace(tmp, target)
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
            os.replace(src_dir, target)
        except BaseException:
            shutil.rmtree(src_dir, ignore_errors=True)
            raise
        return self._insert(episode, kind, version, relative, hashlib.sha256(manifest).hexdigest(), now)
```

`backend/engine/settings.py` — thêm vào `Settings`:

```python
    @property
    def tmp_dir(self) -> Path:
        """Scratch space for directory artifacts; same volume as episodes so renames are atomic."""
        return self.storage_dir / "tmp"

    @property
    def studio_dir(self) -> Path:
        return self.root / "studio"
```

`backend/engine/orchestrator.py`:
- thêm `import shutil`;
- `__init__` nhận thêm tham số cuối `tmp_dir: Path | None = None`, lưu `self.tmp_dir = Path(tmp_dir) if tmp_dir is not None else None`;
- đầu `startup()` gọi `self._clean_tmp()`;
- trong `_run_job`, thay đoạn từ `self.budget.record(...)` tới `self.artifacts.put(...)` bằng:

```python
        now = self.clock()
        self.budget.record(episode.id, worker.name, result.usage, now)  # spent either way
        if not self._is_current(job):
            if result.dir is not None:
                shutil.rmtree(result.dir, ignore_errors=True)
            return  # cancelled or the episode moved while the worker ran: discard
        if result.dir is not None:
            self.artifacts.put_dir(episode, stage.produces, result.dir, now)
        else:
            self.artifacts.put(episode, stage.produces, result.data, result.ext, now)
```

- thêm helper:

```python
    def _clean_tmp(self) -> None:
        if self.tmp_dir is None:
            return
        self.tmp_dir.mkdir(parents=True, exist_ok=True)
        for child in self.tmp_dir.iterdir():
            if child.is_dir():
                shutil.rmtree(child, ignore_errors=True)
            else:
                child.unlink(missing_ok=True)
```

- [ ] **Step 4: Chạy test**

Run: `cd backend && .venv/Scripts/python -m pytest -q`
Expected: toàn bộ PASS (96 test cũ + test mới).

- [ ] **Step 5: Commit**

```bash
git add backend/engine/workers/base.py backend/engine/core/artifacts.py backend/engine/settings.py backend/engine/orchestrator.py backend/tests/test_artifacts_dir.py
git commit -m "feat(engine): directory artifacts with manifest and tmp staging"
```

---

### Task 2: Bảng chi phí và giá

**Files:**
- Modify: `backend/engine/core/db.py`
- Create: `backend/engine/core/costs.py`
- Create: `backend/engine/config/pricing.yaml`
- Modify: `backend/engine/orchestrator.py`
- Test: `backend/tests/test_costs.py`

**Interfaces:**
- Consumes: `CostLine`, `WorkerResult.costs` (Task 1).
- Produces:
  - `Price(input: float, output: float, cache_read: float)`.
  - `Pricing(models: dict[str, Price], cache_write_multiplier: float = 1.25, web_search_per_1k: float = 10.0)`; `Pricing.load(path: Path = DEFAULT_PRICING) -> Pricing`; `Pricing.usd(line: CostLine) -> float` (model không có trong bảng: chỉ tính web search).
  - `CostLedger(conn, pricing)`; `.record(episode_id, worker, lines: list[CostLine], now)`; `.by_worker(episode_id) -> list[dict]` với khóa `worker, model, input_tokens, output_tokens, cache_read_tokens, cache_write_tokens, web_searches, usd`.
  - `Orchestrator(..., pricing: Pricing | None = None)` ghi `result.costs` sau mỗi job (kể cả khi kết quả bị bỏ).

- [ ] **Step 1: Viết test hỏng**

`backend/tests/test_costs.py`:

```python
from __future__ import annotations

import pytest

from engine.core.costs import DEFAULT_PRICING, CostLedger, Price, Pricing
from engine.core.episodes import EpisodeRepo
from engine.core.states import State
from engine.workers.base import CostLine, WorkerResult
from engine.workers.fakes import fake_workers
from tests.factories import NOW, approve, build_orchestrator


def test_repo_pricing_file_has_the_three_models():
    pricing = Pricing.load(DEFAULT_PRICING)
    assert pricing.models["claude-opus-5-5"] == Price(4.0, 20.0, 0.2)
    assert pricing.models["claude-sonnet-5-5"] == Price(2.0, 10.0, 0.1)
    assert pricing.models["claude-haiku-5-5"] == Price(0.1, 0.5, 0.01)
    assert pricing.cache_write_multiplier == 1.25
    assert pricing.web_search_per_1k == 10.0


def test_usd_counts_every_part():
    pricing = Pricing.load(DEFAULT_PRICING)
    line = CostLine("claude-opus-5-5", input_tokens=1_000_000, output_tokens=100_000,
                    cache_read_tokens=2_000_000, cache_write_tokens=400_000, web_searches=3)
    # 4.00 + 2.00 + 0.40 + 0.4 * 4.00 * 1.25 + 3 * 10 / 1000
    assert pricing.usd(line) == pytest.approx(8.43)


def test_unknown_model_costs_only_its_searches():
    pricing = Pricing.load(DEFAULT_PRICING)
    assert pricing.usd(CostLine("fake", input_tokens=10**6, web_searches=2)) == pytest.approx(0.02)


def test_ledger_groups_by_worker_and_model(conn):
    ep = EpisodeRepo(conn).create("ch", "explainer-long", "T", "rev", NOW)
    ledger = CostLedger(conn, Pricing.load(DEFAULT_PRICING))
    ledger.record(ep.id, "script", [CostLine("claude-opus-5-5", 1000, 500),
                                    CostLine("claude-opus-5-5", 1000, 500, web_searches=4),
                                    CostLine("claude-sonnet-5-5", 2000, 100)], NOW)
    ledger.record(ep.id, "scenes", [CostLine("claude-sonnet-5-5", 10, 10)], NOW)
    rows = ledger.by_worker(ep.id)
    assert [(r["worker"], r["model"]) for r in rows] == [
        ("script", "claude-opus-5-5"), ("script", "claude-sonnet-5-5"), ("scenes", "claude-sonnet-5-5"),
    ]
    assert rows[0]["input_tokens"] == 2000 and rows[0]["web_searches"] == 4
    assert rows[0]["usd"] == pytest.approx((2000 * 4 + 1000 * 20) / 1e6 + 0.04)
    assert ledger.by_worker("nope") == []


class CostlyWorker:
    name = "script"

    def estimate(self, ctx):
        return []

    def run(self, ctx):
        return WorkerResult(data=b"# s", ext=".md", costs=[CostLine("claude-opus-5-5", 100, 50)])


def test_orchestrator_records_worker_costs(conn, tmp_path, clock):
    workers = fake_workers()
    workers["script"] = CostlyWorker()
    orch = build_orchestrator(conn, tmp_path, clock, workers=workers)
    ep = orch.create_episode("test-channel", "T", {"title": "T"})
    approve(orch, ep.id)
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.SCRIPT_REVIEW
    rows = orch.costs.by_worker(ep.id)
    assert [(r["worker"], r["input_tokens"], r["output_tokens"]) for r in rows] == [("script", 100, 50)]
```

- [ ] **Step 2: Chạy test, xác nhận hỏng**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_costs.py -q`
Expected: FAIL (`ModuleNotFoundError: engine.core.costs`).

- [ ] **Step 3: Cài đặt**

`backend/engine/config/pricing.yaml`:

```yaml
# USD per 1M tokens. Edit when Anthropic changes prices; no code change needed.
cache_write_multiplier: 1.25   # writing the prompt cache costs 1.25x the input price
web_search_per_1k: 10.0        # USD per 1000 web searches
models:
  claude-opus-5-5:   { input: 4.00, output: 20.00, cache_read: 0.20 }
  claude-sonnet-5-5: { input: 2.00, output: 10.00, cache_read: 0.10 }
  claude-haiku-5-5:  { input: 0.10, output: 0.50,  cache_read: 0.01 }
```

`backend/engine/core/db.py` — thêm vào cuối chuỗi `SCHEMA` (trước dấu `"""` đóng):

```sql
CREATE TABLE IF NOT EXISTS costs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    episode_id TEXT NOT NULL REFERENCES episodes(id) ON DELETE CASCADE,
    worker TEXT NOT NULL,
    model TEXT NOT NULL,
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    cache_read_tokens INTEGER NOT NULL DEFAULT 0,
    cache_write_tokens INTEGER NOT NULL DEFAULT 0,
    web_searches INTEGER NOT NULL DEFAULT 0,
    usd REAL NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
```

`backend/engine/core/costs.py`:

```python
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import yaml

from engine.util import iso
from engine.workers.base import CostLine

DEFAULT_PRICING = Path(__file__).resolve().parents[1] / "config" / "pricing.yaml"


@dataclass(frozen=True)
class Price:
    """USD per 1M tokens."""

    input: float
    output: float
    cache_read: float


@dataclass(frozen=True)
class Pricing:
    models: dict[str, Price] = field(default_factory=dict)
    cache_write_multiplier: float = 1.25
    web_search_per_1k: float = 10.0

    @classmethod
    def load(cls, path: Path = DEFAULT_PRICING) -> "Pricing":
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        models = {
            name: Price(float(p["input"]), float(p["output"]), float(p["cache_read"]))
            for name, p in (data.get("models") or {}).items()
        }
        return cls(
            models=models,
            cache_write_multiplier=float(data.get("cache_write_multiplier", 1.25)),
            web_search_per_1k=float(data.get("web_search_per_1k", 10.0)),
        )

    def usd(self, line: CostLine) -> float:
        total = line.web_searches * self.web_search_per_1k / 1000
        price = self.models.get(line.model)
        if price is None:
            return total
        tokens = (
            line.input_tokens * price.input
            + line.output_tokens * price.output
            + line.cache_read_tokens * price.cache_read
            + line.cache_write_tokens * price.input * self.cache_write_multiplier
        )
        return total + tokens / 1_000_000


class CostLedger:
    """Reporting only: budgets stay in tokens (BudgetGuard)."""

    def __init__(self, conn: sqlite3.Connection, pricing: Pricing) -> None:
        self.conn = conn
        self.pricing = pricing

    def record(self, episode_id: str, worker: str, lines: list[CostLine], now: datetime) -> None:
        if not lines:
            return
        with self.conn:
            self.conn.executemany(
                "INSERT INTO costs (episode_id, worker, model, input_tokens, output_tokens, "
                "cache_read_tokens, cache_write_tokens, web_searches, usd, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (episode_id, worker, ln.model, ln.input_tokens, ln.output_tokens,
                     ln.cache_read_tokens, ln.cache_write_tokens, ln.web_searches,
                     self.pricing.usd(ln), iso(now))
                    for ln in lines
                ],
            )

    def by_worker(self, episode_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT worker, model, SUM(input_tokens) AS input_tokens, SUM(output_tokens) AS output_tokens, "
            "SUM(cache_read_tokens) AS cache_read_tokens, SUM(cache_write_tokens) AS cache_write_tokens, "
            "SUM(web_searches) AS web_searches, SUM(usd) AS usd, MIN(id) AS first_id "
            "FROM costs WHERE episode_id = ? GROUP BY worker, model ORDER BY first_id",
            (episode_id,),
        ).fetchall()
        return [{k: row[k] for k in row.keys() if k != "first_id"} for row in rows]
```

`backend/engine/orchestrator.py`:
- import `from engine.core.costs import CostLedger, Pricing`;
- `__init__` thêm tham số `pricing: Pricing | None = None` (đặt **trước** `tmp_dir`), và `self.costs = CostLedger(conn, pricing or Pricing.load())`;
- ngay sau dòng `self.budget.record(...)` trong `_run_job` thêm `self.costs.record(episode.id, worker.name, result.costs, now)`.

- [ ] **Step 4: Chạy test**

Run: `cd backend && .venv/Scripts/python -m pytest -q`
Expected: PASS toàn bộ.

- [ ] **Step 5: Commit**

```bash
git add backend/engine/core/db.py backend/engine/core/costs.py backend/engine/config/pricing.yaml backend/engine/orchestrator.py backend/tests/test_costs.py
git commit -m "feat(engine): per-model cost ledger priced from pricing.yaml"
```

---

### Task 3: Cấu hình model, format thử, prompt library

**Files:**
- Modify: `backend/pyproject.toml`
- Create: `backend/engine/config/models.yaml`, `backend/engine/config/models.py`
- Modify: `backend/engine/config/schemas.py`, `backend/engine/config/loader.py`
- Create: `backend/engine/prompts.py`
- Modify: `backend/engine/orchestrator.py` (`create_episode(format_id)`, `_format_for`)
- Modify: `packs/formats/explainer-long/format.yaml`
- Create: `packs/formats/explainer-test/format.yaml`
- Create: `packs/formats/explainer-long/prompts/system.md.j2` (các prompt còn lại do Task 8–11 tạo)
- Test: `backend/tests/test_models_prompts.py`

**Interfaces:**
- Produces:
  - `TaskModel(model: str, effort: str | None, thinking: bool, estimate_tokens: int)`.
  - `ModelTable(tasks: dict[str, TaskModel])`; `ModelTable.load(path=DEFAULT_MODELS)`; `.for_task(task, overrides: Mapping[str, str] = {}) -> TaskModel` (ghi đè theo khóa task đầy đủ, rồi theo tiền tố trước dấu chấm); `.estimate(tasks: Iterable[str], overrides) -> int`. Task lạ → `ConfigError`.
  - Tên task: `idea`, `script.research`, `script.outline`, `script.write`, `script.factcheck`, `scenes`, `shorts`, `packaging`, `smoke`.
  - `Ideas(per_run: int = 5, outlier_ratio: float = 3.0)`; `ChannelProfile.ideas: Ideas`.
  - `FormatPack.prompts_from: str | None`, `FormatPack.chapters: int | None`, `FormatPack.web_search_max_uses: int = 20`.
  - `PromptLibrary(root: Path)`; `.render(fmt: FormatPack, name: str, **vars) -> str`; `.render_idea(**vars) -> str`. Template thiếu hoặc biến thiếu → `ConfigError`.
  - `base_vars(ctx: WorkerContext) -> dict` với khóa `profile`, `format`, `note`, `episode` (`{"id", "title"}`).
  - `Orchestrator.create_episode(channel_id, title, topic, pack_revision="unknown", format_id: str | None = None)`.

- [ ] **Step 1: Cài thư viện**

Sửa `backend/pyproject.toml`, mục `dependencies` thành:

```toml
dependencies = [
    "pydantic>=2.7,<3",
    "PyYAML>=6,<7",
    "anthropic>=2.19,<3",
    "jinja2>=3.1,<4",
]
```

Run: `cd backend && .venv/Scripts/pip install -e ".[dev]"`
Expected: cài xong, `anthropic 2.19.x`, `Jinja2 3.1.x` (nếu `[dev]` không tồn tại, chạy `.venv/Scripts/pip install -e .`).

- [ ] **Step 2: Viết test hỏng**

`backend/tests/test_models_prompts.py`:

```python
from __future__ import annotations

from pathlib import Path

import pytest

from engine.config.loader import ConfigError, load_config
from engine.config.models import DEFAULT_MODELS, ModelTable, TaskModel
from engine.config.schemas import FormatPack
from engine.core.states import State
from engine.prompts import PromptLibrary, base_vars
from engine.settings import DEFAULT_ROOT
from tests.factories import LONG_FORMAT, approve, build_orchestrator, load_test_config, make_config_tree, write_yaml


def test_model_table_defaults_follow_the_spec():
    table = ModelTable.load(DEFAULT_MODELS)
    assert table.for_task("script.write") == TaskModel("claude-opus-5-5", "high", True, table.tasks["script.write"].estimate_tokens)
    assert table.for_task("script.research").model == "claude-opus-5-5"
    for task in ("idea", "script.factcheck", "scenes", "shorts", "packaging"):
        assert table.for_task(task).model == "claude-sonnet-5-5"
        assert table.for_task(task).effort == "medium"
    smoke = table.for_task("smoke")
    assert smoke.model == "claude-haiku-5-5" and smoke.thinking is False and smoke.effort is None


def test_model_overrides_by_task_then_prefix():
    table = ModelTable.load(DEFAULT_MODELS)
    assert table.for_task("script.write", {"script": "claude-sonnet-5-5"}).model == "claude-sonnet-5-5"
    assert table.for_task("script.write", {"script": "x", "script.write": "y"}).model == "y"
    assert table.for_task("scenes", {"script": "x"}).model == "claude-sonnet-5-5"
    with pytest.raises(ConfigError, match="unknown model task"):
        table.for_task("nope")
    assert table.estimate(["scenes", "shorts"], {}) == (
        table.tasks["scenes"].estimate_tokens + table.tasks["shorts"].estimate_tokens
    )


def test_repo_config_has_explainer_test_and_idea_defaults():
    config = load_config(DEFAULT_ROOT)
    test_fmt = config.formats["explainer-test"]
    assert test_fmt.kind == "long"
    assert test_fmt.target_minutes == (2, 3)
    assert test_fmt.target_words == (300, 450)
    assert test_fmt.chapters == 2
    assert test_fmt.prompts_from == "explainer-long"
    assert config.formats["explainer-long"].chapters == 5
    profile = config.profiles["example-channel"]
    assert profile.ideas.per_run == 5 and profile.ideas.outlier_ratio == 3.0


def test_unknown_prompts_from_is_a_config_error(tmp_path):
    root = make_config_tree(tmp_path)
    write_yaml(root / "packs" / "formats" / "bad-long" / "format.yaml",
               {**LONG_FORMAT, "id": "bad-long", "prompts_from": "missing"})
    with pytest.raises(ConfigError, match="prompts_from"):
        load_config(root)


def _lib(tmp_path: Path) -> PromptLibrary:
    prompts = tmp_path / "packs" / "formats" / "explainer-long" / "prompts"
    prompts.mkdir(parents=True)
    (prompts / "hello.md.j2").write_text("Hi {{ episode.title }} ({{ format.id }})\n", encoding="utf-8")
    (prompts / "strict.md.j2").write_text("{{ missing_var }}", encoding="utf-8")
    ideas = tmp_path / "packs" / "ideas"
    ideas.mkdir(parents=True)
    (ideas / "idea.md.j2").write_text("Ideas for {{ name }}", encoding="utf-8")
    return PromptLibrary(tmp_path)


def test_prompt_library_follows_prompts_from(tmp_path):
    lib = _lib(tmp_path)
    test_fmt = FormatPack.model_validate({**LONG_FORMAT, "id": "explainer-test", "prompts_from": "explainer-long"})
    assert lib.render(test_fmt, "hello", episode={"title": "T"}, format=test_fmt) == "Hi T (explainer-test)"
    assert lib.render_idea(name="X") == "Ideas for X"


def test_prompt_library_errors_are_config_errors(tmp_path):
    lib = _lib(tmp_path)
    fmt = FormatPack.model_validate(LONG_FORMAT)
    with pytest.raises(ConfigError, match="strict.md.j2"):
        lib.render(fmt, "strict")
    with pytest.raises(ConfigError, match="nothere"):
        lib.render(fmt, "nothere")


def test_base_vars_and_repo_system_prompt(conn, tmp_path, clock):
    from engine.workers.base import WorkerContext

    config = load_config(DEFAULT_ROOT)
    orch = build_orchestrator(conn, tmp_path, clock)
    ep = orch.create_episode("test-channel", "Every Bus Explained", {"title": "x"})
    ctx = WorkerContext(episode=ep, profile=config.profiles["example-channel"],
                        format=config.formats["explainer-test"], inputs={}, note="tighter")
    variables = base_vars(ctx)
    assert variables["episode"] == {"id": ep.id, "title": "Every Bus Explained"}
    assert variables["note"] == "tighter"
    text = PromptLibrary(DEFAULT_ROOT).render(ctx.format, "system", **variables)
    assert "Example Channel" in text and "medical advice" in text


def test_create_episode_with_format_override(conn, tmp_path, clock):
    from engine.workers.base import WorkerResult

    root = make_config_tree(tmp_path / "cfg")
    write_yaml(root / "packs" / "formats" / "explainer-test" / "format.yaml",
               {**LONG_FORMAT, "id": "explainer-test", "target_minutes": [2, 3]})
    config = load_config(root)
    seen = []

    class Spy:
        name = "script"

        def estimate(self, ctx):
            return []

        def run(self, ctx):
            seen.append(ctx.format.id)
            return WorkerResult(data=b"# s", ext=".md")

    from engine.orchestrator import Orchestrator
    from engine.workers.fakes import fake_workers

    workers = fake_workers()
    workers["script"] = Spy()
    orch = Orchestrator(conn, config, tmp_path / "episodes", workers, clock=clock)
    ep = orch.create_episode("test-channel", "T", {"title": "T"}, format_id="explainer-test")
    assert ep.format_id == "explainer-test"
    approve(orch, ep.id)
    orch.run_until_idle()
    assert seen == ["explainer-test"]
    with pytest.raises(ValueError, match="not a long format"):
        orch.create_episode("test-channel", "T", {"title": "T"}, format_id="shorts-cutdown")
```

- [ ] **Step 3: Chạy test, xác nhận hỏng**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_models_prompts.py -q`
Expected: FAIL (`ModuleNotFoundError: engine.config.models`).

- [ ] **Step 4: Cài đặt**

`backend/engine/config/models.yaml`:

```yaml
# Model per Claude task. A channel profile can override with `models: {<task or prefix>: <model id>}`.
# estimate_tokens is the input+output a call usually needs; BudgetGuard checks it before a worker runs.
tasks:
  idea:             { model: claude-sonnet-5-5, effort: medium, thinking: true,  estimate_tokens: 60000 }
  script.research:  { model: claude-opus-5-5,   effort: high,   thinking: true,  estimate_tokens: 200000 }
  script.outline:   { model: claude-opus-5-5,   effort: high,   thinking: true,  estimate_tokens: 40000 }
  script.write:     { model: claude-opus-5-5,   effort: high,   thinking: true,  estimate_tokens: 80000 }
  script.factcheck: { model: claude-sonnet-5-5, effort: medium, thinking: true,  estimate_tokens: 40000 }
  scenes:           { model: claude-sonnet-5-5, effort: medium, thinking: true,  estimate_tokens: 300000 }
  shorts:           { model: claude-sonnet-5-5, effort: medium, thinking: true,  estimate_tokens: 40000 }
  packaging:        { model: claude-sonnet-5-5, effort: medium, thinking: true,  estimate_tokens: 60000 }
  smoke:            { model: claude-haiku-5-5,  effort: null,   thinking: false, estimate_tokens: 200 }
```

`backend/engine/config/models.py`:

```python
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path

import yaml

from engine.config.loader import ConfigError

DEFAULT_MODELS = Path(__file__).resolve().parent / "models.yaml"


@dataclass(frozen=True)
class TaskModel:
    model: str
    effort: str | None
    thinking: bool
    estimate_tokens: int


class ModelTable:
    def __init__(self, tasks: dict[str, TaskModel]) -> None:
        self.tasks = tasks

    @classmethod
    def load(cls, path: Path = DEFAULT_MODELS) -> "ModelTable":
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        tasks = {
            name: TaskModel(
                model=str(spec["model"]),
                effort=spec.get("effort"),
                thinking=bool(spec.get("thinking", True)),
                estimate_tokens=int(spec.get("estimate_tokens", 0)),
            )
            for name, spec in (data.get("tasks") or {}).items()
        }
        return cls(tasks)

    def for_task(self, task: str, overrides: Mapping[str, str] | None = None) -> TaskModel:
        base = self.tasks.get(task)
        if base is None:
            raise ConfigError(f"unknown model task '{task}'; known: {sorted(self.tasks)}")
        overrides = overrides or {}
        model = overrides.get(task) or overrides.get(task.split(".")[0]) or base.model
        return replace(base, model=model)

    def estimate(self, tasks: Iterable[str], overrides: Mapping[str, str] | None = None) -> int:
        return sum(self.for_task(t, overrides).estimate_tokens for t in tasks)
```

`backend/engine/config/schemas.py`:
- thêm trước `class ChannelProfile`:

```python
class Ideas(Strict):
    per_run: int = Field(default=5, ge=1, le=20)
    outlier_ratio: float = Field(default=3.0, gt=1)
```

- trong `ChannelProfile`, thêm trường `ideas: Ideas = Field(default_factory=Ideas)` ngay sau `idea_sources`;
- trong `FormatPack`, thêm sau `shorts`:

```python
    prompts_from: str | None = None
    chapters: int | None = Field(default=None, ge=1, le=12)
    web_search_max_uses: int = Field(default=20, ge=1, le=50)
```

`backend/engine/config/loader.py` — đầu `_check_refs`, thêm:

```python
    for fmt in cfg.formats.values():
        if fmt.prompts_from is not None and fmt.prompts_from not in cfg.formats:
            raise ConfigError(f"format '{fmt.id}': prompts_from '{fmt.prompts_from}' is not a known format")
```

`backend/engine/prompts.py`:

```python
from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, TemplateNotFound, UndefinedError

from engine.config.loader import ConfigError
from engine.config.schemas import FormatPack
from engine.workers.base import WorkerContext


class PromptLibrary:
    """Jinja2 prompt templates under <root>/packs. Missing variables are errors, never blanks."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.env = Environment(
            loader=FileSystemLoader(str(self.root / "packs")),
            undefined=StrictUndefined,
            autoescape=False,
            keep_trailing_newline=True,
            trim_blocks=True,
            lstrip_blocks=True,
        )

    def _render(self, name: str, variables: dict) -> str:
        try:
            return self.env.get_template(name).render(**variables).strip()
        except TemplateNotFound as exc:
            raise ConfigError(f"prompt template not found: packs/{name}") from exc
        except UndefinedError as exc:
            raise ConfigError(f"packs/{name}: {exc}") from exc

    def render(self, fmt: FormatPack, name: str, **variables) -> str:
        source = fmt.prompts_from or fmt.id
        return self._render(f"formats/{source}/prompts/{name}.md.j2", variables)

    def render_idea(self, **variables) -> str:
        return self._render("ideas/idea.md.j2", variables)


def base_vars(ctx: WorkerContext) -> dict:
    return {
        "profile": ctx.profile,
        "format": ctx.format,
        "note": ctx.note,
        "episode": {"id": ctx.episode.id, "title": ctx.episode.title},
    }
```

`backend/engine/orchestrator.py`:
- `create_episode` thêm tham số cuối `format_id: str | None = None`; thay đoạn tạo episode:

```python
        if format_id is None:
            format_id = self.config.long_format(profile).id
        fmt = self.config.formats.get(format_id)
        if fmt is None or fmt.kind != "long":
            raise ValueError(f"'{format_id}' is not a long format")
        now = self.clock()
        episode = self.episodes.create(channel_id, format_id, title, pack_revision, now)
```

- `_format_for` đổi chữ ký thành `_format_for(self, episode: Episode, profile: ChannelProfile, stage: State)`; nhánh không phải Shorts trả `self.config.formats[episode.format_id]`; cập nhật lời gọi trong `_run_job` thành `self._format_for(episode, profile, job.stage)`.

`packs/formats/explainer-long/format.yaml` — thêm dòng `chapters: 5`.

`packs/formats/explainer-test/format.yaml`:

```yaml
# Short test format for acceptance runs with real Claude (2-3 minutes). Uses explainer-long's prompts.
id: explainer-test
kind: long
aspect: "16:9"
target_minutes: [2, 3]
target_words: [300, 450]
structure: [hook, chapters, recap, cta]
chapters: 2
prompts_from: explainer-long
web_search_max_uses: 8
```

`packs/formats/explainer-long/prompts/system.md.j2`:

```jinja
You are the head writer and producer of "{{ profile.name }}", a faceless YouTube explainer channel for a US/UK audience.

Niche: {{ profile.positioning.niche }}
Audience: {{ profile.positioning.audience }}
Tone: {{ profile.positioning.tone }}
Never cover: {{ profile.positioning.banned_topics | join("; ") if profile.positioning.banned_topics else "nothing listed" }}

House rules:
- Plain US English written for the ear. Short sentences. No filler, no hype words, no "smash that like button".
- Every fact, number, name and date must come from the sources you are given or find. Never invent one.
- Respect people involved in accidents and disasters: no graphic detail, no blame beyond what the record shows.
- When asked for JSON, answer with JSON that matches the schema exactly and nothing else.
```

- [ ] **Step 5: Chạy test**

Run: `cd backend && .venv/Scripts/python -m pytest -q`
Expected: PASS toàn bộ.

- [ ] **Step 6: Commit**

```bash
git add backend/pyproject.toml backend/engine/config backend/engine/prompts.py backend/engine/orchestrator.py packs/formats backend/tests/test_models_prompts.py
git commit -m "feat(engine): model table, explainer-test format and Jinja prompt library"
```

---

### Task 4: Adapter Claude

**Files:**
- Create: `backend/engine/adapters/__init__.py` (rỗng), `backend/engine/adapters/claude.py`
- Test: `backend/tests/test_claude_adapter.py`

**Interfaces:**
- Consumes: `ModelTable`, `TaskModel` (Task 3); `CostLine`, `PermanentError`, `TransientError` (Task 1); `Usage` (`engine.core.budget`).
- Produces (`engine.adapters.claude`):
  - `Tally` — `.lines: list[CostLine]`, `.add(line)`, `.usage() -> list[Usage]` (một `Usage("claude_tokens", Σ input+output)`, rỗng nếu 0).
  - `CallContext(tally: Tally = Tally(), overrides: Mapping[str, str] = {}, failed_dir: Path | None = None)`.
  - `Out` — `BaseModel` với `extra="forbid"`; mọi schema đầu ra của Claude kế thừa `Out` và **không** đặt giá trị mặc định cho trường.
  - `ClaudeBase` với ba hàm công khai:
    - `structured(cc, task, system, prompt, schema, *, check=None, cached="") -> schema`
    - `research(cc, task, system, prompt, schema, *, check=None, max_uses=20) -> schema`
    - `text(cc, task, system, prompt, *, check=None, cached="") -> str`
    - `check: Callable[[value], list[str]]` trả danh sách lỗi; rỗng là đạt.
  - `ClaudeClient(sdk, models: ModelTable)` — gọi thật qua `sdk.messages.create` / `sdk.messages.stream`.
  - `FakeClaude(fixtures_dir: Path | None = None, responses: Mapping[str, list[str | dict]] | None = None)` — `.calls: list[dict]` (khóa `task, system, prompt, cached, mode`), `.prompts_for(task) -> list[str]`; mỗi lần gọi thêm `CostLine("fake", 100, 50)`.
  - `MAX_REPAIRS = 2`, `STRUCTURED_MAX_TOKENS = 16000`, `STREAM_MAX_TOKENS = 64000`.

- [ ] **Step 1: Viết test hỏng**

`backend/tests/test_claude_adapter.py`:

```python
from __future__ import annotations

import json
from types import SimpleNamespace

import anthropic
import httpx2 as httpx
import pytest

from engine.adapters.claude import (
    STREAM_MAX_TOKENS,
    STRUCTURED_MAX_TOKENS,
    CallContext,
    ClaudeClient,
    FakeClaude,
    Out,
    Tally,
)
from engine.config.models import DEFAULT_MODELS, ModelTable
from engine.workers.base import CostLine, PermanentError, TransientError


class Answer(Out):
    word: str
    count: int


def _usage(inp=10, out=5, read=0, write=0, searches=None):
    stu = SimpleNamespace(web_search_requests=searches) if searches is not None else None
    return SimpleNamespace(input_tokens=inp, output_tokens=out, cache_read_input_tokens=read,
                           cache_creation_input_tokens=write, server_tool_use=stu)


def msg(*texts, stop="end_turn", usage=None, details=None):
    return SimpleNamespace(
        content=[SimpleNamespace(type="text", text=t) for t in texts],
        stop_reason=stop, stop_details=details, usage=usage or _usage(),
    )


class FakeStream:
    def __init__(self, message):
        self.message = message

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def get_final_message(self):
        return self.message


class FakeMessages:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def _next(self, params):
        self.calls.append(params)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def create(self, **params):
        return self._next(params)

    def stream(self, **params):
        return FakeStream(self._next({**params, "_stream": True}))


def client(*replies):
    sdk = SimpleNamespace(messages=FakeMessages(replies))
    return ClaudeClient(sdk, ModelTable.load(DEFAULT_MODELS)), sdk.messages


REQ = httpx.Request("POST", "https://api.anthropic.com/v1/messages")


def status_error(cls, code):
    return cls("boom", response=httpx.Response(code, request=REQ), body=None)


def test_structured_sends_schema_effort_thinking_and_cache(tmp_path):
    claude, calls = client(msg('{"word": "hi", "count": 2}', usage=_usage(100, 20, read=30, write=40)))
    cc = CallContext()
    value = claude.structured(cc, "scenes", "SYSTEM", "PROMPT", Answer, cached="REGISTRY")
    assert value == Answer(word="hi", count=2)
    params = calls.calls[0]
    assert params["model"] == "claude-sonnet-5-5"
    assert params["max_tokens"] == STRUCTURED_MAX_TOKENS
    assert params["thinking"] == {"type": "adaptive"}
    assert params["output_config"]["effort"] == "medium"
    assert params["output_config"]["format"]["type"] == "json_schema"
    assert params["output_config"]["format"]["schema"]["additionalProperties"] is False
    assert params["system"] == [{"type": "text", "text": "SYSTEM", "cache_control": {"type": "ephemeral"}}]
    content = params["messages"][0]["content"]
    assert content[0] == {"type": "text", "text": "REGISTRY", "cache_control": {"type": "ephemeral"}}
    assert content[1] == {"type": "text", "text": "PROMPT"}
    assert cc.tally.lines == [CostLine("claude-sonnet-5-5", 100, 20, 30, 40, 0)]
    assert cc.tally.usage()[0].amount == 120


def test_profile_override_changes_the_model():
    claude, calls = client(msg('{"word": "a", "count": 1}'))
    claude.structured(CallContext(overrides={"scenes": "claude-opus-5-5"}), "scenes", "S", "P", Answer)
    assert calls.calls[0]["model"] == "claude-opus-5-5"


def test_schema_error_is_repaired_with_the_error_in_the_prompt():
    claude, calls = client(msg("not json"), msg('{"word": "ok", "count": 1}'))
    value = claude.structured(CallContext(), "shorts", "S", "ORIGINAL", Answer)
    assert value.word == "ok"
    second = calls.calls[1]["messages"][0]["content"][-1]["text"]
    assert second.startswith("ORIGINAL")
    assert "not json" in second and "Problems:" in second


def test_check_errors_are_repaired_too():
    claude, calls = client(msg('{"word": "a", "count": 1}'), msg('{"word": "b", "count": 5}'))
    value = claude.structured(CallContext(), "shorts", "S", "P", Answer,
                              check=lambda a: [] if a.count >= 5 else ["count must be at least 5"])
    assert value.count == 5
    assert "count must be at least 5" in calls.calls[1]["messages"][0]["content"][-1]["text"]


def test_gives_up_after_two_repairs_and_saves_raw_output(tmp_path):
    claude, calls = client(msg("bad 1"), msg("bad 2"), msg("bad 3"))
    cc = CallContext(failed_dir=tmp_path / "failed")
    with pytest.raises(PermanentError, match="after 2 repairs"):
        claude.structured(cc, "shorts", "S", "P", Answer)
    assert len(calls.calls) == 3
    saved = list((tmp_path / "failed").glob("shorts.*.txt"))
    assert len(saved) == 1 and saved[0].read_text(encoding="utf-8") == "bad 3"
    assert len(cc.tally.lines) == 3


@pytest.mark.parametrize("error, kind", [
    (status_error(anthropic.RateLimitError, 429), TransientError),
    (status_error(anthropic.InternalServerError, 500), TransientError),
    (status_error(anthropic.APIStatusError, 529), TransientError),
    (anthropic.APIConnectionError(request=REQ), TransientError),
    (anthropic.APITimeoutError(request=REQ), TransientError),
    (status_error(anthropic.AuthenticationError, 401), PermanentError),
    (status_error(anthropic.PermissionDeniedError, 403), PermanentError),
    (status_error(anthropic.BadRequestError, 400), PermanentError),
    (status_error(anthropic.NotFoundError, 404), PermanentError),
])
def test_sdk_errors_are_mapped(error, kind):
    claude, _ = client(error)
    with pytest.raises(kind):
        claude.structured(CallContext(), "shorts", "S", "P", Answer)


def test_refusal_and_max_tokens_are_permanent():
    claude, _ = client(msg("", stop="refusal", details=SimpleNamespace(category="cyber")))
    with pytest.raises(PermanentError, match="cyber"):
        claude.structured(CallContext(), "shorts", "S", "P", Answer)
    claude, _ = client(msg("{", stop="max_tokens"))
    with pytest.raises(PermanentError, match="max_tokens"):
        claude.text(CallContext(), "script.write", "S", "P")


def test_research_adds_web_search_and_reads_the_last_text_block():
    first = msg("Let me search.", stop="pause_turn", usage=_usage(5, 5, searches=2))
    final = msg("Found it.", '{"word": "src", "count": 7}', usage=_usage(50, 10, searches=1))
    claude, calls = client(first, final)
    cc = CallContext()
    value = claude.research(cc, "script.research", "S", "P", Answer, max_uses=8)
    assert value.count == 7
    tools = calls.calls[0]["tools"]
    assert tools == [{"type": "web_search_20260318", "name": "web_search", "max_uses": 8}]
    assert calls.calls[1]["messages"][-1]["role"] == "assistant"
    assert sum(line.web_searches for line in cc.tally.lines) == 3


def test_text_streams_with_the_large_limit():
    claude, calls = client(msg("## Chapter\nHello.", usage=_usage(10, 900)))
    out = claude.text(CallContext(), "script.write", "S", "P",
                      check=lambda t: [] if "Hello" in t else ["say hello"])
    assert out == "## Chapter\nHello."
    params = calls.calls[0]
    assert params["_stream"] is True and params["max_tokens"] == STREAM_MAX_TOKENS
    assert params["model"] == "claude-opus-5-5" and params["output_config"] == {"effort": "high"}


def test_smoke_task_sends_no_thinking_and_no_effort():
    claude, calls = client(msg("ok"))
    claude.text(CallContext(), "smoke", "S", "P")
    assert "thinking" not in calls.calls[0] and "output_config" not in calls.calls[0]


def test_fake_claude_uses_queue_then_fixture_and_records_prompts(tmp_path):
    (tmp_path / "shorts.json").write_text('{"word": "fixture", "count": 3}', encoding="utf-8")
    (tmp_path / "script.write.md").write_text("## A\nText.", encoding="utf-8")
    fake = FakeClaude(tmp_path, responses={"shorts": [{"word": "queued", "count": 1}]})
    cc = CallContext()
    assert fake.structured(cc, "shorts", "S", "P1", Answer).word == "queued"
    assert fake.structured(cc, "shorts", "S", "P2", Answer).word == "fixture"
    assert fake.text(cc, "script.write", "S", "P3") == "## A\nText."
    assert fake.prompts_for("shorts") == ["P1", "P2"]
    assert len(cc.tally.lines) == 3 and cc.tally.lines[0] == CostLine("fake", 100, 50)
    with pytest.raises(PermanentError, match="no response"):
        fake.text(cc, "packaging", "S", "P")


def test_fake_claude_runs_the_same_repair_loop(tmp_path):
    fake = FakeClaude(responses={"shorts": ["oops", json.dumps({"word": "w", "count": 1})]})
    assert fake.structured(CallContext(), "shorts", "S", "P", Answer).word == "w"
    assert "Problems:" in fake.prompts_for("shorts")[1]


def test_tally_usage_is_empty_when_nothing_was_spent():
    assert Tally().usage() == []
```

- [ ] **Step 2: Chạy test, xác nhận hỏng**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_claude_adapter.py -q`
Expected: FAIL (`ModuleNotFoundError: engine.adapters`).

- [ ] **Step 3: Cài đặt**

`backend/engine/adapters/__init__.py`: file rỗng.

`backend/engine/adapters/claude.py`:

```python
from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TypeVar

import anthropic
from pydantic import BaseModel, ConfigDict, ValidationError

from engine.config.models import ModelTable, TaskModel
from engine.core.budget import Usage
from engine.workers.base import CostLine, PermanentError, TransientError

T = TypeVar("T", bound=BaseModel)
Check = Callable[[Any], list[str]]

MAX_REPAIRS = 2
STRUCTURED_MAX_TOKENS = 16000
STREAM_MAX_TOKENS = 64000
MAX_PAUSE_RESUMES = 4
CACHE = {"type": "ephemeral"}


class Out(BaseModel):
    """Base for every schema Claude must return: no extra keys, so the JSON schema is strict."""

    model_config = ConfigDict(extra="forbid")


@dataclass
class Tally:
    lines: list[CostLine] = field(default_factory=list)

    def add(self, line: CostLine) -> None:
        self.lines.append(line)

    def usage(self) -> list[Usage]:
        tokens = sum(line.input_tokens + line.output_tokens for line in self.lines)
        return [Usage("claude_tokens", tokens)] if tokens else []


@dataclass
class CallContext:
    tally: Tally = field(default_factory=Tally)
    overrides: Mapping[str, str] = field(default_factory=dict)
    failed_dir: Path | None = None


def repair_prompt(prompt: str, raw: str, errors: list[str]) -> str:
    listed = "\n".join(f"- {e}" for e in errors)
    return (
        f"{prompt}\n\n---\nYour previous answer was rejected by automatic checks.\n"
        f"Previous answer:\n<<<\n{raw}\n>>>\nProblems:\n{listed}\n"
        "Write a corrected, complete answer that fixes every problem."
    )


_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$")


def _strip_fence(raw: str) -> str:
    return _FENCE.sub("", raw.strip())


class ClaudeBase:
    """The repair loop shared by the real client and the fake. Subclasses implement _complete()."""

    def structured(self, cc: CallContext, task: str, system: str, prompt: str, schema: type[T],
                   *, check: Check | None = None, cached: str = "") -> T:
        return self._loop(cc, task, system, prompt, cached, "json", schema, check, 0)

    def research(self, cc: CallContext, task: str, system: str, prompt: str, schema: type[T],
                 *, check: Check | None = None, max_uses: int = 20) -> T:
        return self._loop(cc, task, system, prompt, "", "research", schema, check, max_uses)

    def text(self, cc: CallContext, task: str, system: str, prompt: str,
             *, check: Check | None = None, cached: str = "") -> str:
        return self._loop(cc, task, system, prompt, cached, "text", None, check, 0)

    def _complete(self, cc: CallContext, task: str, system: str, prompt: str, cached: str,
                  mode: str, schema: type[BaseModel] | None, max_uses: int) -> str:
        raise NotImplementedError

    def _loop(self, cc, task, system, prompt, cached, mode, schema, check, max_uses):
        attempt_prompt = prompt
        raw = ""
        errors: list[str] = []
        for _ in range(MAX_REPAIRS + 1):
            raw = self._complete(cc, task, system, attempt_prompt, cached, mode, schema, max_uses)
            value, errors = self._accept(raw, mode, schema, check)
            if not errors:
                return value
            attempt_prompt = repair_prompt(prompt, raw, errors)
        saved = self._dump(cc, task, raw)
        joined = "; ".join(errors)[:500]
        raise PermanentError(f"{task}: output still invalid after {MAX_REPAIRS} repairs: {joined} (raw output: {saved})")

    @staticmethod
    def _accept(raw: str, mode: str, schema, check) -> tuple[Any, list[str]]:
        if mode == "text":
            value: Any = raw.strip()
        else:
            try:
                value = schema.model_validate_json(_strip_fence(raw))
            except ValidationError as exc:
                return None, [f"schema: {'.'.join(map(str, e['loc'])) or '(root)'}: {e['msg']}"
                              for e in exc.errors()][:20]
        errors = list(check(value)) if check else []
        return value, errors

    @staticmethod
    def _dump(cc: CallContext, task: str, raw: str) -> str:
        if cc.failed_dir is None:
            return "not saved"
        cc.failed_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
        path = cc.failed_dir / f"{task}.{stamp}.txt"
        path.write_text(raw, encoding="utf-8")
        return str(path)


def cost_line(model: str, usage: Any) -> CostLine:
    tools = getattr(usage, "server_tool_use", None)
    return CostLine(
        model=model,
        input_tokens=getattr(usage, "input_tokens", 0) or 0,
        output_tokens=getattr(usage, "output_tokens", 0) or 0,
        cache_read_tokens=getattr(usage, "cache_read_input_tokens", 0) or 0,
        cache_write_tokens=getattr(usage, "cache_creation_input_tokens", 0) or 0,
        web_searches=(getattr(tools, "web_search_requests", 0) or 0) if tools is not None else 0,
    )


def map_status_error(exc: anthropic.APIStatusError) -> Exception:
    status = exc.status_code
    message = f"claude: HTTP {status} {type(exc).__name__}"
    if status in (408, 429) or status >= 500:
        return TransientError(message)
    return PermanentError(message)


def check_stop(message: Any) -> None:
    reason = message.stop_reason
    if reason == "refusal":
        details = getattr(message, "stop_details", None)
        category = getattr(details, "category", None) or "unknown"
        raise PermanentError(f"claude refused the request (category: {category})")
    if reason == "max_tokens":
        raise PermanentError("claude hit max_tokens; shorten the prompt or raise the limit")
    if reason == "pause_turn":
        raise PermanentError("claude's server tool loop did not finish")


def text_blocks(message: Any) -> list[str]:
    return [b.text for b in message.content if getattr(b, "type", "") == "text"]


class ClaudeClient(ClaudeBase):
    def __init__(self, sdk: Any, models: ModelTable) -> None:
        self.sdk = sdk
        self.models = models

    def _params(self, tm: TaskModel, system: str, prompt: str, cached: str, max_tokens: int) -> dict:
        content = [{"type": "text", "text": cached, "cache_control": CACHE}] if cached else []
        content.append({"type": "text", "text": prompt})
        params: dict = {
            "model": tm.model,
            "max_tokens": max_tokens,
            "system": [{"type": "text", "text": system, "cache_control": CACHE}],
            "messages": [{"role": "user", "content": content}],
        }
        if tm.thinking:
            params["thinking"] = {"type": "adaptive"}
        if tm.effort:
            params["output_config"] = {"effort": tm.effort}
        return params

    def _complete(self, cc, task, system, prompt, cached, mode, schema, max_uses):
        tm = self.models.for_task(task, cc.overrides)
        stream = mode == "text"
        params = self._params(tm, system, prompt, cached, STREAM_MAX_TOKENS if stream else STRUCTURED_MAX_TOKENS)
        if mode in ("json", "research"):
            params.setdefault("output_config", {})["format"] = {
                "type": "json_schema", "schema": schema.model_json_schema(),
            }
        if mode == "research":
            params["tools"] = [{"type": "web_search_20260318", "name": "web_search", "max_uses": max_uses}]
        message = self._send(params, stream, cc, tm.model)
        blocks = text_blocks(message)
        if mode == "text":
            return "".join(blocks)
        return blocks[-1] if blocks else ""

    def _send(self, params: dict, stream: bool, cc: CallContext, model: str) -> Any:
        messages = list(params["messages"])
        message = None
        for _ in range(MAX_PAUSE_RESUMES + 1):
            message = self._call({**params, "messages": messages}, stream)
            cc.tally.add(cost_line(model, message.usage))
            if message.stop_reason != "pause_turn":
                break
            messages = messages + [{"role": "assistant", "content": message.content}]
        check_stop(message)
        return message

    def _call(self, params: dict, stream: bool) -> Any:
        try:
            if stream:
                with self.sdk.messages.stream(**params) as live:
                    return live.get_final_message()
            return self.sdk.messages.create(**params)
        except anthropic.APIStatusError as exc:
            raise map_status_error(exc) from exc
        except anthropic.APIConnectionError as exc:  # includes APITimeoutError
            raise TransientError(f"claude: {type(exc).__name__}") from exc


class FakeClaude(ClaudeBase):
    """Same interface as ClaudeClient; answers from queued responses, then fixture files."""

    def __init__(self, fixtures_dir: Path | None = None,
                 responses: Mapping[str, list[str | dict]] | None = None) -> None:
        self.fixtures_dir = Path(fixtures_dir) if fixtures_dir is not None else None
        self.queues = {task: list(items) for task, items in (responses or {}).items()}
        self.calls: list[dict] = []

    def prompts_for(self, task: str) -> list[str]:
        return [call["prompt"] for call in self.calls if call["task"] == task]

    def _complete(self, cc, task, system, prompt, cached, mode, schema, max_uses):
        self.calls.append({"task": task, "system": system, "prompt": prompt, "cached": cached, "mode": mode})
        cc.tally.add(CostLine("fake", 100, 50))
        queue = self.queues.get(task)
        item = queue.pop(0) if queue else self._fixture(task)
        return item if isinstance(item, str) else json.dumps(item)

    def _fixture(self, task: str) -> str:
        if self.fixtures_dir is not None:
            for ext in (".json", ".md"):
                path = self.fixtures_dir / f"{task}{ext}"
                if path.exists():
                    return path.read_text(encoding="utf-8")
        raise PermanentError(f"FakeClaude: no response queued or fixture found for task '{task}'")
```

- [ ] **Step 4: Chạy test**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_claude_adapter.py -q` rồi `cd backend && .venv/Scripts/python -m pytest -q`
Expected: PASS toàn bộ.

- [ ] **Step 5: Commit**

```bash
git add backend/engine/adapters backend/tests/test_claude_adapter.py
git commit -m "feat(adapters): Claude client with repair loop, error mapping and fake"
```

---
### Task 5: Adapter Remotion và lệnh `validate-episode` của studio

**Files:**
- Create: `studio/scripts/validate-episode.ts`
- Create: `studio/tests/validate-episode.test.ts`
- Modify: `studio/package.json` (thêm script)
- Create: `backend/engine/adapters/remotion.py`
- Test: `backend/tests/test_remotion_adapter.py`

**Interfaces:**
- Consumes: `PermanentError`, `TransientError` (Task 1).
- Produces:
  - Studio: `checkEpisodeFile(file: string): string[]` (export từ `scripts/validate-episode.ts`); CLI in `OK` và thoát 0, hoặc in mỗi lỗi một dòng `ERROR: <lỗi>` và thoát 1; thiếu tham số thoát 2.
  - Python `Renderer` (Protocol) và hai cài đặt `RemotionRenderer`, `FakeRenderer`, cùng chữ ký:
    - `validate(episode_json: Path) -> list[str]`
    - `render_episode(episode_json: Path, media: Mapping[str, Path], out: Path) -> Path`
    - `render_short(episode_json, media, start: float, end: float, hook: str | None, out: Path) -> Path`
    - `render_thumbnail(episode_json, media, props: dict, out: Path) -> Path`
    - `render_contact_sheet(episode_json, media, out: Path) -> Path`
    - `media`: khóa là đường dẫn tương đối mà `episode.json` dùng (vd. `voice/narration.wav`), giá trị là file nguồn.
  - `RemotionRenderer(studio_dir: Path, tmp_dir: Path, node: str | None = None, run=subprocess.run, disk_free=None, min_free_bytes=5 * 1024**3, timeout=6 * 3600)`.
  - `FakeRenderer(validate_results: list[list[str]] | None = None)` — `.calls: list[tuple[str, dict]]`; ghi `b"fake <kind>"` vào `out`; `validate` trả lần lượt các phần tử của `validate_results`, hết thì `[]`.

- [ ] **Step 1: Viết test studio hỏng**

`studio/tests/validate-episode.test.ts`:

```ts
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { describe, expect, it } from 'vitest';
import { checkEpisodeFile } from '../scripts/validate-episode';

const sample = JSON.parse(
  fs.readFileSync(path.join(__dirname, '..', 'fixtures', 'sample-1min', 'episode.json'), 'utf8'),
);

function write(spec: unknown): string {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'validate-'));
  const file = path.join(dir, 'episode.json');
  fs.writeFileSync(file, JSON.stringify(spec));
  return file;
}

describe('checkEpisodeFile', () => {
  it('accepts the sample episode', () => {
    expect(checkEpisodeFile(write(sample))).toEqual([]);
  });

  it('reports unknown components with the scene id', () => {
    const bad = structuredClone(sample);
    bad.scenes[1].layers[0].component = 'Nope';
    const errors = checkEpisodeFile(write(bad));
    expect(errors.some((e) => e.includes(`scene ${bad.scenes[1].id}`) && e.includes('Nope'))).toBe(true);
  });

  it('reports schema errors with their path', () => {
    const bad = structuredClone(sample);
    bad.scenes[2].start = 999;
    const errors = checkEpisodeFile(write(bad));
    expect(errors.some((e) => e.startsWith('scenes.2'))).toBe(true);
  });

  it('reports unreadable files', () => {
    expect(checkEpisodeFile(path.join(os.tmpdir(), 'missing-episode.json'))[0]).toMatch(/cannot read/);
  });
});
```

- [ ] **Step 2: Chạy, xác nhận hỏng**

Run: `cd studio && npx vitest run tests/validate-episode.test.ts`
Expected: FAIL (không tìm thấy `../scripts/validate-episode`).

- [ ] **Step 3: Cài đặt lệnh studio**

`studio/scripts/validate-episode.ts`:

```ts
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { getPack } from '../core/packs';
import { EpisodeSpecSchema } from '../core/schema/episode';
import { validateEpisode } from '../core/validate';

/** Every problem with an episode.json, as one line each; empty when it can be rendered. */
export function checkEpisodeFile(file: string): string[] {
  let raw: unknown;
  try {
    raw = JSON.parse(fs.readFileSync(file, 'utf8'));
  } catch (e) {
    return [`cannot read ${file}: ${(e as Error).message}`];
  }
  const parsed = EpisodeSpecSchema.safeParse(raw);
  if (!parsed.success) {
    return parsed.error.issues.map((i) => `${i.path.join('.') || '(root)'}: ${i.message}`);
  }
  try {
    return validateEpisode(parsed.data, getPack(parsed.data.style));
  } catch (e) {
    return [(e as Error).message];
  }
}

function main(): void {
  const file = process.argv[2];
  if (!file) {
    console.error('usage: validate-episode <episode.json>');
    process.exit(2);
  }
  const errors = checkEpisodeFile(path.resolve(file));
  if (errors.length) {
    for (const e of errors) console.log(`ERROR: ${e}`);
    process.exit(1);
  }
  console.log('OK');
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) main();
```

`studio/package.json` — thêm vào `scripts`: `"validate-episode": "tsx scripts/validate-episode.ts",`

- [ ] **Step 4: Chạy test studio**

Run: `cd studio && npx vitest run tests/validate-episode.test.ts && npm run typecheck && npx tsx scripts/validate-episode.ts fixtures/sample-1min/episode.json`
Expected: 4 test PASS, typecheck sạch, dòng cuối `OK`.

- [ ] **Step 5: Viết test Python hỏng**

`backend/tests/test_remotion_adapter.py`:

```python
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from engine.adapters.remotion import FakeRenderer, RemotionRenderer
from engine.workers.base import PermanentError, TransientError


class FakeRun:
    """Stands in for subprocess.run; each reply is (returncode, stdout, stderr) or an exception."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, cmd, **kwargs):
        self.calls.append((cmd, kwargs))
        work_files = sorted(p.relative_to(Path(cmd[3]).parent).as_posix()
                            for p in Path(cmd[3]).parent.rglob("*") if p.is_file()) if len(cmd) > 3 else []
        self.calls[-1] = (cmd, {**kwargs, "work_files": work_files})
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        code, out, err = reply
        return subprocess.CompletedProcess(cmd, code, out, err)


def _setup(tmp_path):
    studio = tmp_path / "studio"
    (studio / "node_modules" / "tsx" / "dist").mkdir(parents=True)
    episode = tmp_path / "scenes" / "episode.json"
    episode.parent.mkdir()
    episode.write_text("{}", encoding="utf-8")
    narration = tmp_path / "voice" / "narration.wav"
    narration.parent.mkdir()
    narration.write_bytes(b"RIFF")
    return studio, episode, {"voice/narration.wav": narration}


def _renderer(tmp_path, run, free=10 * 1024**3):
    studio, episode, media = _setup(tmp_path)
    renderer = RemotionRenderer(studio, tmp_path / "tmp", node="node-bin", run=run, disk_free=lambda p: free)
    return renderer, studio, episode, media


def test_render_episode_copies_media_and_calls_node_without_shell(tmp_path):
    run = FakeRun((0, "bundling...\nOK: x (bundle 1s, render 2s)\n", ""))
    renderer, studio, episode, media = _renderer(tmp_path, run)
    out = tmp_path / "out" / "long.mp4"
    assert renderer.render_episode(episode, media, out) == out
    cmd, kwargs = run.calls[0]
    assert cmd[0] == "node-bin"
    assert cmd[1] == str(studio / "node_modules" / "tsx" / "dist" / "cli.mjs")
    assert cmd[2] == "scripts/render.ts"
    assert Path(cmd[3]).name == "episode.json"
    assert cmd[4:] == ["--out", str(out)]
    assert kwargs["cwd"] == studio and "shell" not in kwargs
    assert kwargs["work_files"] == ["episode.json", "voice/narration.wav"]
    assert list((tmp_path / "tmp").iterdir()) == []


def test_short_thumbnail_and_contact_sheet_arguments(tmp_path):
    ok = (0, "OK: done\n", "")
    run = FakeRun(ok, ok, ok, ok)
    renderer, _, episode, media = _renderer(tmp_path, run)
    renderer.render_short(episode, media, 6.0, 37.25, "Why yellow?", tmp_path / "s.mp4")
    renderer.render_short(episode, media, 1.5, 40.0, None, tmp_path / "s2.mp4")
    renderer.render_thumbnail(episode, media, {"headline": "Bus", "object": "bus"}, tmp_path / "t.png")
    renderer.render_contact_sheet(episode, media, tmp_path / "c.png")
    assert run.calls[0][0][4:] == ["--short", "6.000-37.250", "--hook", "Why yellow?", "--out", str(tmp_path / "s.mp4")]
    assert run.calls[1][0][4:] == ["--short", "1.500-40.000", "--out", str(tmp_path / "s2.mp4")]
    assert run.calls[2][0][4] == "--thumbnail" and Path(run.calls[2][0][5]).name == "thumbnail.json"
    assert "thumbnail.json" in run.calls[2][1]["work_files"]
    assert run.calls[3][0][4:] == ["--contact-sheet", "--out", str(tmp_path / "c.png")]


def test_render_retries_once_then_is_transient(tmp_path):
    run = FakeRun((1, "", "Error: boom 1"), (1, "", "Error: boom 2"))
    renderer, _, episode, media = _renderer(tmp_path, run)
    with pytest.raises(TransientError, match="boom 2"):
        renderer.render_episode(episode, media, tmp_path / "long.mp4")
    assert len(run.calls) == 2


def test_render_succeeds_on_the_retry_and_timeouts_count_as_failures(tmp_path):
    run = FakeRun(subprocess.TimeoutExpired("node", 1), (0, "OK: fine\n", ""))
    renderer, _, episode, media = _renderer(tmp_path, run)
    renderer.render_episode(episode, media, tmp_path / "long.mp4")
    assert len(run.calls) == 2


def test_video_render_needs_five_gigabytes(tmp_path):
    run = FakeRun()
    renderer, _, episode, media = _renderer(tmp_path, run, free=4 * 1024**3)
    with pytest.raises(PermanentError, match="5 GB"):
        renderer.render_episode(episode, media, tmp_path / "long.mp4")
    with pytest.raises(PermanentError, match="5 GB"):
        renderer.render_short(episode, media, 0, 30, None, tmp_path / "s.mp4")
    assert run.calls == []


def test_media_paths_must_stay_inside_the_work_folder(tmp_path):
    renderer, _, episode, media = _renderer(tmp_path, FakeRun())
    for bad in ("../x.wav", "/abs.wav", "C:/abs.wav"):
        with pytest.raises(PermanentError, match="unsafe media path"):
            renderer.render_episode(episode, {bad: media["voice/narration.wav"]}, tmp_path / "l.mp4")


def test_validate_reads_error_lines(tmp_path):
    run = FakeRun((0, "OK\n", ""), (1, "ERROR: scene c0s1 layer 0: bad\nERROR: scenes.2.start: x\n", ""),
                  (2, "", "usage"))
    renderer, studio, episode, _ = _renderer(tmp_path, run)
    assert renderer.validate(episode) == []
    assert renderer.validate(episode) == ["scene c0s1 layer 0: bad", "scenes.2.start: x"]
    with pytest.raises(PermanentError, match="validate-episode"):
        renderer.validate(episode)
    assert run.calls[0][0][2:] == ["scripts/validate-episode.ts", str(episode)]


def test_missing_node_is_permanent(tmp_path, monkeypatch):
    studio, episode, media = _setup(tmp_path)
    monkeypatch.setattr("engine.adapters.remotion.shutil.which", lambda name: None)
    renderer = RemotionRenderer(studio, tmp_path / "tmp", run=FakeRun(), disk_free=lambda p: 10**12)
    with pytest.raises(PermanentError, match="node"):
        renderer.validate(episode)


def test_fake_renderer_writes_files_and_records_calls(tmp_path):
    fake = FakeRenderer(validate_results=[["scene c0s0 layer 0: bad"]])
    episode = tmp_path / "episode.json"
    assert fake.validate(episode) == ["scene c0s0 layer 0: bad"]
    assert fake.validate(episode) == []
    out = fake.render_short(episode, {}, 1.0, 31.0, "Hook", tmp_path / "a" / "s.mp4")
    assert out.read_bytes() == b"fake short"
    assert fake.calls[-1] == ("short", {"start": 1.0, "end": 31.0, "hook": "Hook", "out": out})
```

- [ ] **Step 6: Chạy, xác nhận hỏng**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_remotion_adapter.py -q`
Expected: FAIL (`ModuleNotFoundError: engine.adapters.remotion`).

- [ ] **Step 7: Cài đặt adapter**

`backend/engine/adapters/remotion.py`:

```python
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path, PurePosixPath
from typing import Protocol

from engine.workers.base import PermanentError, TransientError

GB = 1024**3


class Renderer(Protocol):
    def validate(self, episode_json: Path) -> list[str]: ...
    def render_episode(self, episode_json: Path, media: Mapping[str, Path], out: Path) -> Path: ...
    def render_short(self, episode_json: Path, media: Mapping[str, Path], start: float, end: float,
                     hook: str | None, out: Path) -> Path: ...
    def render_thumbnail(self, episode_json: Path, media: Mapping[str, Path], props: dict, out: Path) -> Path: ...
    def render_contact_sheet(self, episode_json: Path, media: Mapping[str, Path], out: Path) -> Path: ...


def _tail(text: str, lines: int = 8) -> str:
    return "\n".join((text or "").strip().splitlines()[-lines:])


def _safe_relative(rel: str) -> PurePosixPath:
    path = PurePosixPath(rel.replace("\\", "/"))
    if path.is_absolute() or ".." in path.parts or ":" in rel or not path.parts:
        raise PermanentError(f"unsafe media path '{rel}'")
    return path


class RemotionRenderer:
    """Runs the studio's tsx scripts with node, never through a shell."""

    def __init__(self, studio_dir: Path, tmp_dir: Path, node: str | None = None,
                 run: Callable[..., subprocess.CompletedProcess] = subprocess.run,
                 disk_free: Callable[[Path], int] | None = None,
                 min_free_bytes: int = 5 * GB, timeout: float = 6 * 3600) -> None:
        self.studio_dir = Path(studio_dir)
        self.tmp_dir = Path(tmp_dir)
        self.node = node
        self.run = run
        self.disk_free = disk_free or (lambda p: shutil.disk_usage(p).free)
        self.min_free_bytes = min_free_bytes
        self.timeout = timeout

    def _cmd(self, script: str, *args: str) -> list[str]:
        node = self.node or shutil.which("node")
        if not node:
            raise PermanentError("node was not found on PATH; install Node.js to render")
        cli = self.studio_dir / "node_modules" / "tsx" / "dist" / "cli.mjs"
        return [node, str(cli), f"scripts/{script}", *args]

    def _exec(self, cmd: list[str], timeout: float) -> subprocess.CompletedProcess:
        return self.run(cmd, cwd=self.studio_dir, capture_output=True, text=True,
                        encoding="utf-8", errors="replace", timeout=timeout, check=False)

    def validate(self, episode_json: Path) -> list[str]:
        proc = self._exec(self._cmd("validate-episode.ts", str(episode_json)), 600)
        if proc.returncode == 0:
            return []
        errors = [line[len("ERROR: "):] for line in proc.stdout.splitlines() if line.startswith("ERROR: ")]
        if proc.returncode == 1 and errors:
            return errors
        raise PermanentError(f"validate-episode failed (exit {proc.returncode}): {_tail(proc.stderr or proc.stdout)}")

    def _check_disk(self, out: Path) -> None:
        out.parent.mkdir(parents=True, exist_ok=True)
        free = self.disk_free(out.parent)
        if free < self.min_free_bytes:
            raise PermanentError(f"only {free / GB:.1f} GB free; rendering needs at least 5 GB")

    def _render(self, episode_json: Path, media: Mapping[str, Path], extra: list[str], out: Path,
                video: bool, files: Mapping[str, bytes] | None = None) -> Path:
        out = Path(out)
        if video:
            self._check_disk(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        self.tmp_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="render-", dir=self.tmp_dir) as work_name:
            work = Path(work_name)
            shutil.copy2(episode_json, work / "episode.json")
            for rel, src in media.items():
                target = work / _safe_relative(rel)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, target)
            args = list(extra)
            for name, data in (files or {}).items():
                (work / name).write_bytes(data)
                args = [str(work / name) if a == name else a for a in args]
            cmd = self._cmd("render.ts", str(work / "episode.json"), *args, "--out", str(out))
            last = ""
            for _ in range(2):
                try:
                    proc = self._exec(cmd, self.timeout)
                except subprocess.TimeoutExpired:
                    last = f"render timed out after {self.timeout:.0f}s"
                    continue
                if proc.returncode == 0 and any(line.startswith("OK: ") for line in proc.stdout.splitlines()):
                    return out
                last = _tail(proc.stderr or proc.stdout)
            raise TransientError(f"render failed twice: {last}")

    def render_episode(self, episode_json, media, out):
        return self._render(episode_json, media, [], out, video=True)

    def render_short(self, episode_json, media, start, end, hook, out):
        extra = ["--short", f"{start:.3f}-{end:.3f}"]
        if hook:
            extra += ["--hook", hook]
        return self._render(episode_json, media, extra, out, video=True)

    def render_thumbnail(self, episode_json, media, props, out):
        data = json.dumps(props, ensure_ascii=False).encode("utf-8")
        return self._render(episode_json, media, ["--thumbnail", "thumbnail.json"], out, video=False,
                            files={"thumbnail.json": data})

    def render_contact_sheet(self, episode_json, media, out):
        return self._render(episode_json, media, ["--contact-sheet"], out, video=False)


class FakeRenderer:
    """Writes tiny placeholder files; for tests and `engine dry-run` without --render."""

    def __init__(self, validate_results: list[list[str]] | None = None) -> None:
        self.validate_results = list(validate_results or [])
        self.calls: list[tuple[str, dict]] = []

    def validate(self, episode_json):
        self.calls.append(("validate", {"episode": Path(episode_json)}))
        return self.validate_results.pop(0) if self.validate_results else []

    def _write(self, kind: str, out: Path, **details) -> Path:
        out = Path(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(f"fake {kind}".encode("utf-8"))
        self.calls.append((kind, {**details, "out": out}))
        return out

    def render_episode(self, episode_json, media, out):
        return self._write("episode", out)

    def render_short(self, episode_json, media, start, end, hook, out):
        return self._write("short", out, start=start, end=end, hook=hook)

    def render_thumbnail(self, episode_json, media, props, out):
        return self._write("thumbnail", out, props=props)

    def render_contact_sheet(self, episode_json, media, out):
        return self._write("contact_sheet", out)
```

- [ ] **Step 8: Chạy test**

Run: `cd backend && .venv/Scripts/python -m pytest -q`
Expected: PASS toàn bộ.

- [ ] **Step 9: Commit**

```bash
git add studio/scripts/validate-episode.ts studio/tests/validate-episode.test.ts studio/package.json backend/engine/adapters/remotion.py backend/tests/test_remotion_adapter.py
git commit -m "feat(adapters): Remotion renderer over node+tsx and studio validate-episode"
```

---

### Task 6: Adapter YouTube và Reddit

**Files:**
- Create: `backend/engine/adapters/http.py`, `backend/engine/adapters/youtube.py`, `backend/engine/adapters/reddit.py`
- Test: `backend/tests/test_sources.py`

**Interfaces:**
- Produces:
  - `HttpStatusError(status: int, body: str)`; `get_json(url, headers=None, timeout=30, opener=urllib.request.urlopen) -> dict` — lỗi mạng hoặc JSON hỏng → `TransientError`; HTTP lỗi → `HttpStatusError`. Không chứa URL trong thông báo lỗi.
  - `Video(id, title, views: int, published_at, channel, url)` (frozen dataclass).
  - `YouTubeSearch(api_key: str | None, fetch=get_json)`; `.channel_uploads(handle, limit=50) -> list[Video]`; `.search(keyword, limit=25) -> list[Video]`. Thiếu key → `PermanentError`. 403 có `quotaExceeded`, 429, ≥500 → `TransientError`; lỗi khác → `PermanentError`.
  - `FakeYouTube(uploads: dict[str, list[Video]] | None = None, results: dict[str, list[Video]] | None = None, fail: set[str] | None = None)` — tên trong `fail` ném `TransientError`.
  - `Post(title, url, score: int, comments: int, subreddit)`; `RedditTop(fetch=get_json)`; `.top(subreddit, period="week", limit=25) -> list[Post]`; `USER_AGENT = "video-engine/0.1"`.
  - `FakeReddit(posts: dict[str, list[Post]] | None = None, fail: set[str] | None = None)`.

- [ ] **Step 1: Viết test hỏng**

`backend/tests/test_sources.py`:

```python
from __future__ import annotations

import io
import urllib.error
from urllib.parse import parse_qs, urlparse

import pytest

from engine.adapters.http import HttpStatusError, get_json
from engine.adapters.reddit import USER_AGENT, FakeReddit, Post, RedditTop
from engine.adapters.youtube import FakeYouTube, Video, YouTubeSearch
from engine.workers.base import PermanentError, TransientError


class Routes:
    """fetch() stand-in: picks a reply by URL path; records the URLs and headers it saw."""

    def __init__(self, routes):
        self.routes = routes
        self.seen = []

    def __call__(self, url, headers):
        self.seen.append((url, headers))
        reply = self.routes[urlparse(url).path.rsplit("/", 1)[-1]]
        if isinstance(reply, Exception):
            raise reply
        return reply


def _videos(*rows):
    return {"items": [{"id": vid, "snippet": {"title": title, "publishedAt": "2026-11-01T00:00:00Z",
                                              "channelTitle": "Chan"},
                       "statistics": {"viewCount": str(views)}} for vid, title, views in rows]}


def test_channel_uploads_follows_the_uploads_playlist():
    fetch = Routes({
        "channels": {"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU1"}}}]},
        "playlistItems": {"items": [{"contentDetails": {"videoId": "a"}}, {"contentDetails": {"videoId": "b"}}]},
        "videos": _videos(("a", "Every Bridge", 1000), ("b", "Every Dam", 50)),
    })
    yt = YouTubeSearch("SECRET", fetch=fetch)
    videos = yt.channel_uploads("@Seed")
    assert videos == [
        Video("a", "Every Bridge", 1000, "2026-11-01T00:00:00Z", "@Seed", "https://www.youtube.com/watch?v=a"),
        Video("b", "Every Dam", 50, "2026-11-01T00:00:00Z", "@Seed", "https://www.youtube.com/watch?v=b"),
    ]
    query = parse_qs(urlparse(fetch.seen[0][0]).query)
    assert query["forHandle"] == ["@Seed"] and query["key"] == ["SECRET"]
    assert parse_qs(urlparse(fetch.seen[1][0]).query)["playlistId"] == ["UU1"]
    assert parse_qs(urlparse(fetch.seen[2][0]).query)["id"] == ["a,b"]


def test_search_returns_videos_with_views():
    fetch = Routes({
        "search": {"items": [{"id": {"videoId": "z"}}, {"id": {"channelId": "skip"}}]},
        "videos": _videos(("z", "Written in blood", 77)),
    })
    videos = YouTubeSearch("K", fetch=fetch).search("written in blood")
    assert [(v.id, v.views, v.channel) for v in videos] == [("z", 77, "Chan")]
    assert parse_qs(urlparse(fetch.seen[0][0]).query)["q"] == ["written in blood"]


def test_youtube_errors_are_mapped_without_leaking_the_key():
    quota = HttpStatusError(403, '{"error": {"errors": [{"reason": "quotaExceeded"}]}}')
    with pytest.raises(TransientError) as info:
        YouTubeSearch("SECRET", fetch=Routes({"search": quota})).search("x")
    assert "SECRET" not in str(info.value)
    with pytest.raises(PermanentError) as info:
        YouTubeSearch("SECRET", fetch=Routes({"search": HttpStatusError(400, "keyInvalid SECRET")})).search("x")
    assert "SECRET" not in str(info.value)
    with pytest.raises(TransientError):
        YouTubeSearch("K", fetch=Routes({"search": HttpStatusError(503, "")})).search("x")
    with pytest.raises(PermanentError, match="YOUTUBE_API_KEY"):
        YouTubeSearch(None).search("x")
    with pytest.raises(PermanentError, match="no channel"):
        YouTubeSearch("K", fetch=Routes({"channels": {"items": []}})).channel_uploads("@ghost")


def test_reddit_top_parses_posts_and_sends_user_agent():
    payload = {"data": {"children": [{"data": {"title": "TIL buses", "permalink": "/r/til/comments/1/x/",
                                                "score": 900, "num_comments": 40}}]}}
    fetch = Routes({"top.json": payload})
    posts = RedditTop(fetch=fetch).top("todayilearned")
    assert posts == [Post("TIL buses", "https://www.reddit.com/r/til/comments/1/x/", 900, 40, "todayilearned")]
    url, headers = fetch.seen[0]
    assert urlparse(url).path == "/r/todayilearned/top.json"
    assert parse_qs(urlparse(url).query) == {"t": ["week"], "limit": ["25"]}
    assert headers["User-Agent"] == USER_AGENT == "video-engine/0.1"
    with pytest.raises(TransientError):
        RedditTop(fetch=Routes({"top.json": HttpStatusError(429, "")})).top("x")
    with pytest.raises(PermanentError):
        RedditTop(fetch=Routes({"top.json": HttpStatusError(404, "")})).top("x")


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_get_json_maps_transport_errors():
    assert get_json("https://x/y", opener=lambda req, timeout: FakeResponse(b'{"a": 1}')) == {"a": 1}

    def http_error(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 404, "nf", {}, io.BytesIO(b"missing"))

    with pytest.raises(HttpStatusError) as info:
        get_json("https://x/y?key=SECRET", opener=http_error)
    assert info.value.status == 404 and info.value.body == "missing"
    assert "SECRET" not in str(info.value)

    def offline(req, timeout):
        raise urllib.error.URLError("no route")

    with pytest.raises(TransientError):
        get_json("https://x/y", opener=offline)
    with pytest.raises(TransientError):
        get_json("https://x/y", opener=lambda req, timeout: FakeResponse(b"<html>"))


def test_fakes_fail_on_request():
    yt = FakeYouTube(uploads={"@a": []}, results={"k": []}, fail={"@b"})
    assert yt.channel_uploads("@a") == [] and yt.search("k") == []
    with pytest.raises(TransientError):
        yt.channel_uploads("@b")
    reddit = FakeReddit(posts={"x": []}, fail={"y"})
    assert reddit.top("x") == []
    with pytest.raises(TransientError):
        reddit.top("y")
```

- [ ] **Step 2: Chạy, xác nhận hỏng**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_sources.py -q`
Expected: FAIL (`ModuleNotFoundError`).

- [ ] **Step 3: Cài đặt**

`backend/engine/adapters/http.py`:

```python
from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping

from engine.workers.base import TransientError

Fetch = Callable[[str, Mapping[str, str]], dict]


class HttpStatusError(Exception):
    """An HTTP error status. Deliberately carries no URL (URLs may hold API keys)."""

    def __init__(self, status: int, body: str) -> None:
        super().__init__(f"HTTP {status}")
        self.status = status
        self.body = body


def get_json(url: str, headers: Mapping[str, str] | None = None, timeout: float = 30,
             opener: Callable = urllib.request.urlopen) -> dict:
    request = urllib.request.Request(url, headers={"Accept": "application/json", **(headers or {})})
    try:
        with opener(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:2000] if exc.fp is not None else ""
        raise HttpStatusError(exc.code, body) from None
    except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
        raise TransientError(f"network error: {type(exc).__name__}") from None
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise TransientError("response was not JSON") from None
```

`backend/engine/adapters/youtube.py`:

```python
from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlencode

from engine.adapters.http import Fetch, HttpStatusError, get_json
from engine.workers.base import PermanentError, TransientError

API = "https://www.googleapis.com/youtube/v3/"


@dataclass(frozen=True)
class Video:
    id: str
    title: str
    views: int
    published_at: str
    channel: str
    url: str


class YouTubeSearch:
    """Read-only YouTube Data API v3 with an API key (no OAuth)."""

    def __init__(self, api_key: str | None, fetch: Fetch = get_json) -> None:
        self.api_key = api_key
        self.fetch = fetch

    def _get(self, endpoint: str, **params) -> dict:
        if not self.api_key:
            raise PermanentError("YOUTUBE_API_KEY is not set (add it to .env)")
        url = API + endpoint + "?" + urlencode({**params, "key": self.api_key})
        try:
            return self.fetch(url, {})
        except HttpStatusError as exc:
            message = f"youtube {endpoint}: HTTP {exc.status}"
            if (exc.status == 403 and "quotaExceeded" in exc.body) or exc.status == 429 or exc.status >= 500:
                raise TransientError(message) from None
            raise PermanentError(message) from None

    def channel_uploads(self, handle: str, limit: int = 50) -> list[Video]:
        data = self._get("channels", part="contentDetails", forHandle=handle)
        items = data.get("items") or []
        if not items:
            raise PermanentError(f"youtube: no channel for handle {handle}")
        playlist = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]
        listing = self._get("playlistItems", part="contentDetails", playlistId=playlist, maxResults=min(limit, 50))
        ids = [item["contentDetails"]["videoId"] for item in listing.get("items", [])]
        return self._videos(ids, channel=handle)

    def search(self, keyword: str, limit: int = 25) -> list[Video]:
        data = self._get("search", part="snippet", type="video", q=keyword, maxResults=min(limit, 50),
                         order="relevance", relevanceLanguage="en", regionCode="US")
        ids = [item["id"]["videoId"] for item in data.get("items", []) if item.get("id", {}).get("videoId")]
        return self._videos(ids, channel="")

    def _videos(self, ids: list[str], channel: str) -> list[Video]:
        if not ids:
            return []
        data = self._get("videos", part="snippet,statistics", id=",".join(ids))
        return [
            Video(
                id=item["id"],
                title=item["snippet"]["title"],
                views=int(item.get("statistics", {}).get("viewCount", 0)),
                published_at=item["snippet"].get("publishedAt", ""),
                channel=channel or item["snippet"].get("channelTitle", ""),
                url=f"https://www.youtube.com/watch?v={item['id']}",
            )
            for item in data.get("items", [])
        ]


class FakeYouTube:
    def __init__(self, uploads: dict[str, list[Video]] | None = None,
                 results: dict[str, list[Video]] | None = None, fail: set[str] | None = None) -> None:
        self.uploads = uploads or {}
        self.results = results or {}
        self.fail = fail or set()

    def channel_uploads(self, handle: str, limit: int = 50) -> list[Video]:
        if handle in self.fail:
            raise TransientError(f"youtube channels: fake failure for {handle}")
        return list(self.uploads.get(handle, []))[:limit]

    def search(self, keyword: str, limit: int = 25) -> list[Video]:
        if keyword in self.fail:
            raise TransientError(f"youtube search: fake failure for {keyword}")
        return list(self.results.get(keyword, []))[:limit]
```

`backend/engine/adapters/reddit.py`:

```python
from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote, urlencode

from engine.adapters.http import Fetch, HttpStatusError, get_json
from engine.workers.base import PermanentError, TransientError

USER_AGENT = "video-engine/0.1"


@dataclass(frozen=True)
class Post:
    title: str
    url: str
    score: int
    comments: int
    subreddit: str


class RedditTop:
    """Public top.json listings; no login."""

    def __init__(self, fetch: Fetch = get_json) -> None:
        self.fetch = fetch

    def top(self, subreddit: str, period: str = "week", limit: int = 25) -> list[Post]:
        url = f"https://www.reddit.com/r/{quote(subreddit)}/top.json?" + urlencode({"t": period, "limit": limit})
        try:
            data = self.fetch(url, {"User-Agent": USER_AGENT})
        except HttpStatusError as exc:
            message = f"reddit r/{subreddit}: HTTP {exc.status}"
            if exc.status == 429 or exc.status >= 500:
                raise TransientError(message) from None
            raise PermanentError(message) from None
        posts = []
        for child in data.get("data", {}).get("children", []):
            item = child.get("data", {})
            posts.append(Post(
                title=item.get("title", ""),
                url="https://www.reddit.com" + item.get("permalink", ""),
                score=int(item.get("score", 0)),
                comments=int(item.get("num_comments", 0)),
                subreddit=subreddit,
            ))
        return posts


class FakeReddit:
    def __init__(self, posts: dict[str, list[Post]] | None = None, fail: set[str] | None = None) -> None:
        self.posts = posts or {}
        self.fail = fail or set()

    def top(self, subreddit: str, period: str = "week", limit: int = 25) -> list[Post]:
        if subreddit in self.fail:
            raise TransientError(f"reddit r/{subreddit}: fake failure")
        return list(self.posts.get(subreddit, []))[:limit]
```

- [ ] **Step 4: Chạy test**

Run: `cd backend && .venv/Scripts/python -m pytest -q`
Expected: PASS toàn bộ.

- [ ] **Step 5: Commit**

```bash
git add backend/engine/adapters/http.py backend/engine/adapters/youtube.py backend/engine/adapters/reddit.py backend/tests/test_sources.py
git commit -m "feat(adapters): read-only YouTube Data API and Reddit top listings"
```

---

### Task 7: WorkerEnv, phân tích kịch bản, VoiceWorker nháp

**Files:**
- Create: `backend/engine/workers/env.py`, `backend/engine/workers/narration.py`, `backend/engine/workers/voice.py`
- Create: `backend/tests/fixtures/claude/script.write.md`, `backend/tests/fixtures/claude/script.research.json`
- Create: `backend/tests/worker_helpers.py`
- Test: `backend/tests/test_narration.py`

**Interfaces:**
- Consumes: `ClaudeBase`, `CallContext`, `Tally`, `FakeClaude` (Task 4); `Renderer`, `FakeRenderer` (Task 5); `PromptLibrary` (Task 3); `ModelTable` (Task 3); `staging_dir`, `input_path`, `WorkerResult` (Task 1).
- Produces:
  - `WorkerEnv(claude, prompts, models, renderer, tmp_dir, episodes_dir, studio_dir)` (frozen dataclass) với:
    - `.call_context(ctx) -> CallContext` (overrides = `ctx.profile.models`; failed_dir = `episodes_dir/<channel>/<episode>/failed`);
    - `.estimate(ctx, *tasks) -> list[Usage]`;
    - `.style_dir(style) -> Path` (= `studio_dir/packs/styles/<style>`);
    - `.media(style, voice_dir) -> dict[str, Path]` với khóa `voice/narration.wav`, `voice/words.json` và, nếu có file `music/bed.wav` trong style, `music/bed.wav`.
  - `dir_result(out: Path, cc: CallContext | None = None) -> WorkerResult`.
  - `narration.py`:
    - `Chapter(title: str, sentences: list[str])`; tiêu đề chương có heading là câu đầu tiên (thêm dấu `.` nếu chưa có); phần trước heading đầu tiên là chương `"Intro"`, không có câu tiêu đề.
    - `parse_script(md: str, keep_tags: bool = False) -> list[Chapter]`
    - `word_count(md) -> int` (không tính heading, thẻ nguồn)
    - `source_tags(md) -> set[int]`
    - `Word(word: str, start: float, end: float)`
    - `estimate_words(chapters) -> tuple[list[Word], float]` (trả về từ và độ dài file WAV)
    - `sentence_spans(chapters, words) -> list[list[tuple[float, float]]]` — `ValueError` nếu số từ lệch
    - `load_words(path) -> list[Word]`, `wav_seconds(path) -> float`, `write_silent_wav(path, seconds, rate=48000)`
    - Hằng `WORD_SECONDS = 0.4`, `STOP_PAUSE = 0.35`, `COMMA_PAUSE = 0.15`, `CHAPTER_PAUSE = 0.8`, `LEAD_IN = 0.3`, `TAIL = 0.5`, `INTRO = "Intro"`.
  - `VoiceWorker(env)` — `name = "voice"`, ra thư mục `narration.wav` + `words.json`.
  - `tests/worker_helpers.py`: `REPO`, `FIXTURES`, `make_env(tmp_path, claude=None, renderer=None) -> WorkerEnv`, `make_ctx(inputs, note="", format_id="explainer-test", stage_format=None) -> WorkerContext`, `stage_script(tmp_path) -> Path`, `stage_voice(tmp_path, script_dir) -> Path`.

- [ ] **Step 1: Tạo fixture kịch bản và nguồn**

`backend/tests/fixtures/claude/script.write.md` (đúng nguyên văn; thẻ nguồn đặt trước dấu câu cuối):

```markdown
Every school day, nearly half a million yellow buses roll across America [s1]. They carry more children than any other vehicle on the road. And yet almost nobody knows the rules that shape every single trip. Why are they yellow, why no seatbelts, and why do cars stop? Each answer was written after something went wrong on a real road. Let's walk through every rule, one bus at a time.

## The Yellow Giant

In 1939, a rural education professor gathered experts for one week [s2]. They needed one color that every driver could spot at dawn. The winner was a shade now called National School Bus Yellow [s2]. Black lettering on that yellow stays readable in fog and early light. States adopted the color slowly, one rulebook and one county at a time. By the seventies, the yellow bus had become a national symbol. The color was only the beginning of a much longer story. Builders soon learned that bright paint could not stop a crash. Steel cages, high seat backs, and thick padding came next instead. Engineers called the idea compartmentalization, like eggs inside a sturdy carton [s3]. Children stay inside their padded box when the bus suddenly stops. That idea is why many large buses still have no seatbelts today.

## The Rules of the Road

The most famous rule belongs to the red stop arm [s4]. When it swings out, traffic in both directions must come to a stop. Every state enforces that law, but the fines vary a great deal. Some states can suspend a license after a single illegal pass [s4]. Cameras mounted on the arm now record drivers who ignore it. Inside, drivers train for weeks before they can carry a single child. They practice evacuation drills until an empty bus clears in seconds. Federal standards also set how strong the roof and windows must be [s5]. Those standards arrived in 1977 after years of crash testing [s5]. Statistically, a school bus is among the safest ways to travel [s1]. So next time you wait behind one, you know why. Every rule on that yellow giant was written to bring kids home.
```

`backend/tests/fixtures/claude/script.research.json`:

```json
{
  "notes": [
    "About 480,000 school buses carry roughly 25 million children each school day [s1].",
    "The 1939 conference led by Frank Cyr chose National School Bus Chrome yellow [s2].",
    "NHTSA describes compartmentalization: strong, closely spaced, high-backed padded seats [s3].",
    "All 50 states make it illegal to pass a stopped school bus with its stop arm out [s4].",
    "Federal Motor Vehicle Safety Standards for school buses took effect in 1977 [s5]."
  ],
  "sources": [
    {"id": 1, "url": "https://www.nhtsa.gov/road-safety/school-bus-safety", "title": "School Bus Safety | NHTSA", "quote": "School buses are the safest vehicle on the road"},
    {"id": 2, "url": "https://www.smithsonianmag.com/innovation/why-are-school-buses-yellow", "title": "Why Are School Buses Yellow?", "quote": "In 1939, Frank W. Cyr organized a conference"},
    {"id": 3, "url": "https://www.nhtsa.gov/school-buses/seat-belts-school-buses", "title": "Seat Belts on School Buses | NHTSA", "quote": "protected through compartmentalization"},
    {"id": 4, "url": "https://www.ncsl.org/transportation/school-bus-stop-arm-laws", "title": "School Bus Stop-Arm Laws | NCSL", "quote": "All 50 states have laws making it illegal to pass a school bus"},
    {"id": 5, "url": "https://www.ecfr.gov/current/title-49/subtitle-B/chapter-V/part-571", "title": "49 CFR Part 571 | eCFR", "quote": "Federal Motor Vehicle Safety Standards"}
  ]
}
```

- [ ] **Step 2: Viết helper test**

`backend/tests/worker_helpers.py`:

```python
from __future__ import annotations

import json
import shutil
from pathlib import Path

from engine.adapters.claude import FakeClaude
from engine.adapters.remotion import FakeRenderer
from engine.config.loader import load_config
from engine.config.models import ModelTable
from engine.core.episodes import Episode
from engine.core.states import State
from engine.prompts import PromptLibrary
from engine.settings import DEFAULT_ROOT
from engine.workers.base import WorkerContext
from engine.workers.env import WorkerEnv

REPO = DEFAULT_ROOT
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "claude"
_CONFIG = load_config(REPO)


def make_env(tmp_path: Path, claude=None, renderer=None) -> WorkerEnv:
    return WorkerEnv(
        claude=claude if claude is not None else FakeClaude(FIXTURES),
        prompts=PromptLibrary(REPO),
        models=ModelTable.load(),
        renderer=renderer if renderer is not None else FakeRenderer(),
        tmp_dir=Path(tmp_path) / "tmp",
        episodes_dir=Path(tmp_path) / "episodes",
        studio_dir=REPO / "studio",
    )


def make_ctx(inputs: dict[str, Path], note: str = "", format_id: str = "explainer-test",
             title: str = "Every School Bus Rule, Explained") -> WorkerContext:
    episode = Episode(id="ep1", channel_id="example-channel", format_id=format_id,
                      state=State.SCRIPT_DRAFTING, resume_state=None, title=title,
                      pack_revision="test", status_note=note)
    return WorkerContext(episode=episode, profile=_CONFIG.profiles["example-channel"],
                         format=_CONFIG.formats[format_id], inputs=dict(inputs), note=note)


def stage_script(tmp_path: Path) -> Path:
    """A finished script artifact folder built from the fixtures."""
    out = Path(tmp_path) / "artifacts" / "script.v1"
    out.mkdir(parents=True, exist_ok=True)
    shutil.copy(FIXTURES / "script.write.md", out / "script.md")
    research = json.loads((FIXTURES / "script.research.json").read_text(encoding="utf-8"))
    (out / "sources.json").write_text(json.dumps(research["sources"], indent=2), encoding="utf-8")
    (out / "factcheck.json").write_text('{"flags": []}', encoding="utf-8")
    return out


def stage_voice(tmp_path: Path, script_dir: Path) -> Path:
    from engine.workers.voice import VoiceWorker

    env = make_env(tmp_path)
    result = VoiceWorker(env).run(make_ctx({"script": script_dir}))
    target = Path(tmp_path) / "artifacts" / "voice.v1"
    shutil.move(str(result.dir), target)
    return target
```

- [ ] **Step 3: Viết test hỏng**

`backend/tests/test_narration.py`:

```python
from __future__ import annotations

import json
import wave

import pytest

from engine.workers.narration import (
    CHAPTER_PAUSE,
    INTRO,
    LEAD_IN,
    TAIL,
    Chapter,
    estimate_words,
    load_words,
    parse_script,
    sentence_spans,
    source_tags,
    wav_seconds,
    word_count,
    write_silent_wav,
)
from engine.workers.voice import VoiceWorker
from tests.worker_helpers import FIXTURES, make_ctx, make_env, stage_script

MD = (FIXTURES / "script.write.md").read_text(encoding="utf-8")


def test_parse_script_splits_chapters_and_sentences():
    chapters = parse_script(MD)
    assert [c.title for c in chapters] == [INTRO, "The Yellow Giant", "The Rules of the Road"]
    assert [len(c.sentences) for c in chapters] == [6, 13, 13]
    assert chapters[0].sentences[0] == "Every school day, nearly half a million yellow buses roll across America."
    assert chapters[1].sentences[0] == "The Yellow Giant."
    assert all("[s" not in s for c in chapters for s in c.sentences)


def test_keep_tags_keeps_source_markers():
    tagged = parse_script(MD, keep_tags=True)
    assert tagged[0].sentences[0].endswith("America [s1].")


def test_markdown_is_stripped_and_h1_ignored():
    md = "# Big title\n\nHello **bold** and [a link](https://x.y) here [s2].\n\n## Next!\n_One_ two."
    chapters = parse_script(md)
    assert chapters == [Chapter(INTRO, ["Hello bold and a link here."]), Chapter("Next!", ["Next!", "One two."])]


def test_word_count_and_tags():
    assert word_count("## Heading words\nOne two [s1] three.\n") == 3
    assert source_tags(MD) == {1, 2, 3, 4, 5}
    assert 300 <= word_count(MD) <= 450


def test_estimated_timing_matches_the_rules():
    chapters = [Chapter(INTRO, ["One two."]), Chapter("B", ["B.", "Three, four."])]
    words, duration = estimate_words(chapters)
    assert [w.word for w in words] == ["One", "two.", "B.", "Three,", "four."]
    assert words[0].start == LEAD_IN
    assert words[1].start == pytest.approx(LEAD_IN + 0.4)
    # "two." ends a sentence (+0.35), then a new chapter (+0.8)
    assert words[2].start == pytest.approx(LEAD_IN + 0.8 + 0.35 + CHAPTER_PAUSE)
    # "B." +0.35, then "Three," +0.15
    assert words[4].start == pytest.approx(words[2].start + 0.4 + 0.35 + 0.4 + 0.15)
    assert all(w.end > w.start for w in words)
    assert all(a.start < b.start for a, b in zip(words, words[1:]))
    assert duration == pytest.approx(words[-1].end + TAIL)


def test_sentence_spans_follow_the_words():
    chapters = parse_script(MD)
    words, _ = estimate_words(chapters)
    spans = sentence_spans(chapters, words)
    assert [len(s) for s in spans] == [6, 13, 13]
    assert spans[0][0][0] == words[0].start
    assert spans[-1][-1][1] == words[-1].end
    with pytest.raises(ValueError, match="fewer words"):
        sentence_spans(chapters, words[:-1])
    with pytest.raises(ValueError, match="more words"):
        sentence_spans(chapters[:-1], words)


def test_silent_wav_has_the_right_format(tmp_path):
    path = tmp_path / "n.wav"
    write_silent_wav(path, 2.5)
    with wave.open(str(path), "rb") as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()) == (1, 2, 48000, 120000)
    assert wav_seconds(path) == 2.5


def test_voice_worker_writes_wav_and_words(tmp_path):
    env = make_env(tmp_path)
    result = VoiceWorker(env).run(make_ctx({"script": stage_script(tmp_path)}))
    assert sorted(p.name for p in result.dir.iterdir()) == ["narration.wav", "words.json"]
    words = load_words(result.dir / "words.json")
    assert json.loads((result.dir / "words.json").read_text(encoding="utf-8"))[0] == {
        "word": "Every", "start": LEAD_IN, "end": words[0].end}
    assert wav_seconds(result.dir / "narration.wav") == pytest.approx(words[-1].end + TAIL, abs=0.001)
    assert 120 <= wav_seconds(result.dir / "narration.wav") <= 200
    assert VoiceWorker(env).estimate(make_ctx({})) == []
    assert result.usage == [] and result.costs == []
```

- [ ] **Step 4: Chạy, xác nhận hỏng**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_narration.py -q`
Expected: FAIL (`ModuleNotFoundError: engine.workers.env`).

- [ ] **Step 5: Cài đặt**

`backend/engine/workers/env.py`:

```python
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from engine.adapters.claude import CallContext, ClaudeBase, Tally
from engine.adapters.remotion import Renderer
from engine.config.models import ModelTable
from engine.core.budget import Usage
from engine.prompts import PromptLibrary
from engine.workers.base import WorkerContext, WorkerResult


@dataclass(frozen=True)
class WorkerEnv:
    """What every real worker needs: adapters plus where to put things."""

    claude: ClaudeBase
    prompts: PromptLibrary
    models: ModelTable
    renderer: Renderer
    tmp_dir: Path
    episodes_dir: Path
    studio_dir: Path

    def call_context(self, ctx: WorkerContext) -> CallContext:
        failed = self.episodes_dir / ctx.episode.channel_id / ctx.episode.id / "failed"
        return CallContext(tally=Tally(), overrides=dict(ctx.profile.models), failed_dir=failed)

    def estimate(self, ctx: WorkerContext, *tasks: str) -> list[Usage]:
        tokens = self.models.estimate(tasks, ctx.profile.models)
        return [Usage("claude_tokens", tokens)] if tokens else []

    def style_dir(self, style: str) -> Path:
        return self.studio_dir / "packs" / "styles" / style

    def media(self, style: str, voice_dir: Path) -> dict[str, Path]:
        media = {
            "voice/narration.wav": Path(voice_dir) / "narration.wav",
            "voice/words.json": Path(voice_dir) / "words.json",
        }
        bed = self.style_dir(style) / "music" / "bed.wav"
        if bed.exists():
            media["music/bed.wav"] = bed
        return media


def dir_result(out: Path, cc: CallContext | None = None) -> WorkerResult:
    if cc is None:
        return WorkerResult(dir=out)
    return WorkerResult(dir=out, usage=cc.tally.usage(), costs=list(cc.tally.lines))
```

`backend/engine/workers/narration.py`:

```python
from __future__ import annotations

import json
import re
import wave
from dataclasses import asdict, dataclass
from pathlib import Path

INTRO = "Intro"
WORD_SECONDS = 0.4      # 150 words per minute
WORD_FILL = 0.9         # a word sounds for 90% of its slot
STOP_PAUSE = 0.35       # after . ? !
COMMA_PAUSE = 0.15      # after ,
CHAPTER_PAUSE = 0.8     # before every chapter but the first
LEAD_IN = 0.3
TAIL = 0.5

TAG_RE = re.compile(r"\s*\[s(\d+)\]")
LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]*\)")
MARKUP_RE = re.compile(r"[*_`>#]")
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
CLOSERS = "\"')]\u201d\u2019"


@dataclass(frozen=True)
class Chapter:
    title: str
    sentences: list[str]


@dataclass(frozen=True)
class Word:
    word: str
    start: float
    end: float


def clean(text: str, keep_tags: bool = False) -> str:
    tags: list[str] = []
    if keep_tags:
        text = TAG_RE.sub(lambda m: tags.append(m.group(0)) or f"\x00{len(tags) - 1}\x00", text)
    else:
        text = TAG_RE.sub("", text)
    text = LINK_RE.sub(r"\1", text)
    text = MARKUP_RE.sub("", text)
    text = " ".join(text.split())
    for i, tag in enumerate(tags):
        text = text.replace(f"\x00{i}\x00", tag)
    return text


def parse_script(md: str, keep_tags: bool = False) -> list[Chapter]:
    """Chapters of spoken sentences. A '## ' heading starts a chapter and is read aloud first."""
    chapters: list[Chapter] = []
    title: str | None = None
    buffer: list[str] = []

    def flush() -> None:
        body = clean(" ".join(buffer), keep_tags)
        sentences = [s for s in SENTENCE_RE.split(body) if s.strip()]
        if title is None:
            if sentences:
                chapters.append(Chapter(INTRO, sentences))
            return
        heading = clean(title)
        spoken = heading if heading.endswith((".", "!", "?")) else heading + "."
        chapters.append(Chapter(heading, [spoken, *sentences]))

    for line in md.splitlines():
        stripped = line.strip()
        if stripped.startswith("## "):
            flush()
            title = stripped[3:]
            buffer = []
        elif stripped.startswith("#"):
            continue
        else:
            buffer.append(stripped)
    flush()
    return chapters


def word_count(md: str) -> int:
    return sum(len(clean(line).split()) for line in md.splitlines() if not line.strip().startswith("#"))


def source_tags(md: str) -> set[int]:
    return {int(n) for n in TAG_RE.findall(md)}


def estimate_words(chapters: list[Chapter]) -> tuple[list[Word], float]:
    """Draft timestamps at 150 wpm with pauses; returns the words and the audio length."""
    t = LEAD_IN
    words: list[Word] = []
    for index, chapter in enumerate(chapters):
        if index > 0:
            t += CHAPTER_PAUSE
        for sentence in chapter.sentences:
            for token in sentence.split():
                words.append(Word(token, round(t, 3), round(t + WORD_SECONDS * WORD_FILL, 3)))
                t += WORD_SECONDS
                core = token.rstrip(CLOSERS)
                if core.endswith((".", "?", "!")):
                    t += STOP_PAUSE
                elif core.endswith(","):
                    t += COMMA_PAUSE
    duration = round((words[-1].end if words else 0.0) + TAIL, 3)
    return words, duration


def sentence_spans(chapters: list[Chapter], words: list[Word]) -> list[list[tuple[float, float]]]:
    """(start, end) of every sentence, matching sentences to words by word count."""
    index = 0
    spans: list[list[tuple[float, float]]] = []
    for chapter in chapters:
        chapter_spans = []
        for sentence in chapter.sentences:
            count = len(sentence.split())
            if index + count > len(words):
                raise ValueError("words.json has fewer words than the script")
            chapter_spans.append((words[index].start, words[index + count - 1].end))
            index += count
        spans.append(chapter_spans)
    if index != len(words):
        raise ValueError("words.json has more words than the script")
    return spans


def load_words(path: Path) -> list[Word]:
    return [Word(w["word"], float(w["start"]), float(w["end"]))
            for w in json.loads(Path(path).read_text(encoding="utf-8"))]


def dump_words(words: list[Word]) -> str:
    return json.dumps([asdict(w) for w in words], indent=1)


def wav_seconds(path: Path) -> float:
    with wave.open(str(path), "rb") as w:
        return round(w.getnframes() / w.getframerate(), 3)


def write_silent_wav(path: Path, seconds: float, rate: int = 48000) -> None:
    frames = round(seconds * rate)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        full, rest = divmod(frames, rate)
        second = b"\x00\x00" * rate
        for _ in range(full):
            w.writeframes(second)
        w.writeframes(b"\x00\x00" * rest)
```

`backend/engine/workers/voice.py`:

```python
from __future__ import annotations

from engine.core.budget import Usage
from engine.workers.base import PermanentError, WorkerContext, WorkerResult, input_path, staging_dir
from engine.workers.env import WorkerEnv, dir_result
from engine.workers.narration import dump_words, estimate_words, parse_script, write_silent_wav


class VoiceWorker:
    """Draft voice: silent audio with estimated word timings. Sub-project 2 replaces it with real TTS."""

    name = "voice"

    def __init__(self, env: WorkerEnv) -> None:
        self.env = env

    def estimate(self, ctx: WorkerContext) -> list[Usage]:
        return []

    def run(self, ctx: WorkerContext) -> WorkerResult:
        chapters = parse_script(input_path(ctx, "script", "script.md").read_text(encoding="utf-8"))
        if not chapters:
            raise PermanentError("the script has no narration")
        words, duration = estimate_words(chapters)
        with staging_dir(self.env.tmp_dir, "voice") as out:
            write_silent_wav(out / "narration.wav", duration)
            (out / "words.json").write_text(dump_words(words), encoding="utf-8")
        return dir_result(out)
```

- [ ] **Step 6: Chạy test**

Run: `cd backend && .venv/Scripts/python -m pytest -q`
Expected: PASS toàn bộ. Nếu `test_parse_script_splits_chapters_and_sentences` lệch số câu, sửa **fixture** chứ không sửa test (số câu 6/13/13 là thiết kế của fixture, các task sau dựa vào nó).

- [ ] **Step 7: Commit**

```bash
git add backend/engine/workers/env.py backend/engine/workers/narration.py backend/engine/workers/voice.py backend/tests/worker_helpers.py backend/tests/test_narration.py backend/tests/fixtures/claude
git commit -m "feat(workers): worker env, script parsing and draft voice worker"
```

---

### Task 8: ScriptWorker

**Files:**
- Create: `backend/engine/workers/script.py`
- Create: `packs/formats/explainer-long/prompts/{research,outline,script,factcheck}.md.j2`
- Create: `backend/tests/fixtures/claude/script.outline.json`, `backend/tests/fixtures/claude/script.factcheck.json`
- Test: `backend/tests/test_script_worker.py`

**Interfaces:**
- Consumes: `WorkerEnv`, `dir_result` (Task 7); `parse_script`, `word_count`, `source_tags` (Task 7); `Out` (Task 4); `base_vars` (Task 3); `staging_dir`, `input_path` (Task 1).
- Produces:
  - Schema: `Source(id: int, url: str, title: str, quote: str)`, `Research(notes: list[str], sources: list[Source])`, `OutlineChapter(title: str, beats: list[str])`, `Outline(hook: str, chapters: list[OutlineChapter], recap: str, cta: str)`, `Flag(sentence_index: int, reason: str)`, `FactCheck(flags: list[Flag])`.
  - `research_errors(r: Research) -> list[str]`, `outline_errors(o: Outline, chapters: int) -> list[str]`, `script_errors(md: str, fmt: FormatPack, source_ids: set[int]) -> list[str]`.
  - `ScriptWorker(env)` — `name = "script"`, ra thư mục `script.md`, `sources.json` (danh sách `Source` dạng dict), `factcheck.json`.
  - `DEFAULT_CHAPTERS = 5`, `MIN_SOURCES = 5`, `WORD_TOLERANCE = 0.15`.

- [ ] **Step 1: Fixture**

`backend/tests/fixtures/claude/script.outline.json`:

```json
{
  "hook": "Nearly half a million yellow buses run every school day. Every rule they follow was written after something went wrong.",
  "chapters": [
    {"title": "The Yellow Giant", "beats": ["1939 conference picks the yellow [s2]", "Compartmentalization instead of seatbelts [s3]"]},
    {"title": "The Rules of the Road", "beats": ["Stop-arm laws in every state [s4]", "1977 federal standards [s5]", "Safest way to school [s1]"]}
  ],
  "recap": "Color, cages and stop arms: each rule came from a lesson.",
  "cta": "Subscribe for more rules written in the real world."
}
```

`backend/tests/fixtures/claude/script.factcheck.json`:

```json
{"flags": [{"sentence_index": 4, "reason": "The source does not say the color helps in fog."}]}
```

- [ ] **Step 2: Prompt**

`packs/formats/explainer-long/prompts/research.md.j2`:

```jinja
Research this episode for the channel.

Episode title: {{ episode.title }}
Topic card (JSON): {{ topic | tojson }}
Format: about {{ format.target_minutes[0] }}-{{ format.target_minutes[1] }} minutes, {{ format.target_words[0] }}-{{ format.target_words[1] }} words of narration.

Use web search. Prefer primary sources: government agencies, official reports, court records, peer-reviewed work, major newspapers and reference works. Find at least 5 and at most 15 distinct sources, each a real page you actually opened.

Return JSON:
- notes: short factual notes for the script writer; end each note with the tag of the source it comes from, like [s3].
- sources: [{id, url, title, quote}] with ids 1, 2, 3...; quote is a short exact passage (under 30 words) from that page supporting a note.
{% if note %}

Reviewer note to address: {{ note }}
{% endif %}
```

`packs/formats/explainer-long/prompts/outline.md.j2`:

```jinja
Plan the episode "{{ episode.title }}".

Research notes:
{% for item in research.notes %}
- {{ item }}
{% endfor %}

Structure: {{ format.structure | join(" -> ") }}. Use exactly {{ chapters }} chapters between the hook and the recap.

Return JSON:
- hook: 2-3 sentences that open the video with a concrete surprise.
- chapters: exactly {{ chapters }} items {title (at most 50 characters), beats (3-6 points, each ending with its source tag like [s2])}.
- recap: 1-2 sentences.
- cta: 1 sentence.
{% if note %}

Reviewer note to address: {{ note }}
{% endif %}
```

`packs/formats/explainer-long/prompts/script.md.j2`:

```jinja
Write the narration script for "{{ episode.title }}".

Length: {{ format.target_words[0] }}-{{ format.target_words[1] }} words (source tags and headings do not count).
{% if outline %}
Outline (JSON): {{ outline | tojson }}
{% endif %}

Sources you may cite:
{% for s in sources %}
[s{{ s.id }}] {{ s.title }}: "{{ s.quote }}"
{% endfor %}

Rules:
- Markdown only. Start with the hook as plain paragraphs, no heading. Then one "## " heading per chapter. Put the recap and the call to action at the end of the last chapter.
- Every sentence with a fact, number, name or date ends with its source tag before the final punctuation, like "...in 1977 [s5]." Use only the tags listed above.
- Spoken sentences of 8-20 words. No lists, tables, bold, links, emoji or stage directions.
- Write numbers the way a narrator says them. Write "US", not "U.S.".
{% if previous %}

This is a revision. Keep what works in the previous script and change what the reviewer asked for.
Previous script:
<<<
{{ previous }}
>>>
{% endif %}
{% if note %}

Reviewer note: {{ note }}
{% endif %}
```

`packs/formats/explainer-long/prompts/factcheck.md.j2`:

```jinja
Fact-check this narration script against its sources.

Sources:
{% for s in sources %}
[s{{ s.id }}] {{ s.title }} ({{ s.url }}): "{{ s.quote }}"
{% endfor %}

Sentences:
{% for sentence in sentences %}
[{{ loop.index0 }}] {{ sentence }}
{% endfor %}

Flag a sentence when its claim is not supported by the source it cites, when it states a specific fact with no source tag, or when it overstates its source. Do not flag opinions, transitions or the call to action.

Return JSON: flags [{sentence_index, reason}]; an empty list when everything is supported.
```

- [ ] **Step 3: Viết test hỏng**

`backend/tests/test_script_worker.py`:

```python
from __future__ import annotations

import json
import shutil

import pytest

from engine.adapters.claude import FakeClaude
from engine.workers.base import PermanentError
from engine.workers.script import (
    Outline,
    Research,
    ScriptWorker,
    outline_errors,
    research_errors,
    script_errors,
)
from tests.worker_helpers import FIXTURES, make_ctx, make_env, stage_script

MD = (FIXTURES / "script.write.md").read_text(encoding="utf-8")
RESEARCH = json.loads((FIXTURES / "script.research.json").read_text(encoding="utf-8"))


def _topic(tmp_path):
    path = tmp_path / "topic.v1.json"
    path.write_text(json.dumps({"title": "Every School Bus Rule, Explained", "angles": ["a", "b", "c"]}),
                    encoding="utf-8")
    return path


def test_first_run_researches_outlines_writes_and_checks(tmp_path):
    claude = FakeClaude(FIXTURES)
    env = make_env(tmp_path, claude=claude)
    result = ScriptWorker(env).run(make_ctx({"topic": _topic(tmp_path)}))
    assert sorted(p.name for p in result.dir.iterdir()) == ["factcheck.json", "script.md", "sources.json"]
    assert (result.dir / "script.md").read_text(encoding="utf-8").strip() == MD.strip()
    assert json.loads((result.dir / "sources.json").read_text(encoding="utf-8")) == RESEARCH["sources"]
    assert json.loads((result.dir / "factcheck.json").read_text(encoding="utf-8"))["flags"][0]["sentence_index"] == 4
    assert [c["task"] for c in claude.calls] == ["script.research", "script.outline", "script.write", "script.factcheck"]
    assert claude.calls[0]["mode"] == "research"
    assert "Every School Bus Rule, Explained" in claude.calls[0]["prompt"]
    assert "Example Channel" in claude.calls[0]["system"]
    assert "exactly 2 chapters" in claude.calls[1]["prompt"]
    assert "[s5]" in claude.calls[2]["prompt"]
    assert "[0] Every school day" in claude.calls[3]["prompt"]
    assert result.costs and result.usage[0].amount == 4 * 150


def test_bad_word_count_is_sent_back_once_then_fixed(tmp_path):
    claude = FakeClaude(FIXTURES, responses={"script.write": ["## Too short\nOnly a few words [s1].", MD]})
    result = ScriptWorker(make_env(tmp_path, claude=claude)).run(make_ctx({"topic": _topic(tmp_path)}))
    assert (result.dir / "script.md").exists()
    retry = claude.prompts_for("script.write")[1]
    assert "words" in retry and "Problems:" in retry


def test_revision_reuses_sources_and_sends_note_and_previous(tmp_path):
    previous = stage_script(tmp_path)
    claude = FakeClaude(FIXTURES)
    ctx = make_ctx({"topic": _topic(tmp_path), "previous": previous}, note="Make the hook punchier")
    result = ScriptWorker(make_env(tmp_path, claude=claude)).run(ctx)
    assert [c["task"] for c in claude.calls] == ["script.write", "script.factcheck"]
    prompt = claude.prompts_for("script.write")[0]
    assert "Make the hook punchier" in prompt
    assert "This is a revision" in prompt and "nearly half a million" in prompt
    assert json.loads((result.dir / "sources.json").read_text(encoding="utf-8")) == RESEARCH["sources"]


def test_too_few_sources_fails_after_repairs(tmp_path):
    thin = {"notes": ["n"], "sources": RESEARCH["sources"][:2]}
    claude = FakeClaude(FIXTURES, responses={"script.research": [thin, thin, thin]})
    with pytest.raises(PermanentError, match="at least 5 sources"):
        ScriptWorker(make_env(tmp_path, claude=claude)).run(make_ctx({"topic": _topic(tmp_path)}))
    assert not any((tmp_path / "tmp").glob("*"))


def test_checks():
    from engine.config.loader import load_config
    from engine.settings import DEFAULT_ROOT

    fmt = load_config(DEFAULT_ROOT).formats["explainer-test"]
    assert script_errors(MD, fmt, {1, 2, 3, 4, 5}) == []
    errors = script_errors(MD, fmt, {1, 2})
    assert any("[s3]" in e for e in errors)
    assert any("between" in e for e in script_errors("## A\nShort [s1].", fmt, {1}))
    assert any("chapter" in e for e in script_errors(" ".join(["word"] * 380) + ".", fmt, set()))
    research = Research.model_validate(RESEARCH)
    assert research_errors(research) == []
    dup = Research.model_validate({"notes": [], "sources": RESEARCH["sources"] + [RESEARCH["sources"][0]]})
    assert any("unique" in e for e in research_errors(dup))
    outline = Outline.model_validate(json.loads((FIXTURES / "script.outline.json").read_text(encoding="utf-8")))
    assert outline_errors(outline, 2) == []
    assert outline_errors(outline, 5) == ["the outline needs exactly 5 chapters, got 2"]


def test_estimate_covers_all_four_calls(tmp_path):
    env = make_env(tmp_path)
    tokens = env.models.estimate(["script.research", "script.outline", "script.write", "script.factcheck"])
    assert ScriptWorker(env).estimate(make_ctx({}))[0].amount == tokens
```

- [ ] **Step 4: Chạy, xác nhận hỏng**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_script_worker.py -q`
Expected: FAIL (`ModuleNotFoundError: engine.workers.script`).

- [ ] **Step 5: Cài đặt**

`backend/engine/workers/script.py`:

```python
from __future__ import annotations

import json

from engine.adapters.claude import Out
from engine.config.schemas import FormatPack
from engine.core.budget import Usage
from engine.prompts import base_vars
from engine.workers.base import PermanentError, WorkerContext, WorkerResult, input_path, staging_dir
from engine.workers.env import WorkerEnv, dir_result
from engine.workers.narration import parse_script, source_tags, word_count

DEFAULT_CHAPTERS = 5
MIN_SOURCES = 5
WORD_TOLERANCE = 0.15
TASKS = ("script.research", "script.outline", "script.write", "script.factcheck")


class Source(Out):
    id: int
    url: str
    title: str
    quote: str


class Research(Out):
    notes: list[str]
    sources: list[Source]


class OutlineChapter(Out):
    title: str
    beats: list[str]


class Outline(Out):
    hook: str
    chapters: list[OutlineChapter]
    recap: str
    cta: str


class Flag(Out):
    sentence_index: int
    reason: str


class FactCheck(Out):
    flags: list[Flag]


def research_errors(research: Research) -> list[str]:
    errors = []
    if len(research.sources) < MIN_SOURCES:
        errors.append(f"at least {MIN_SOURCES} sources are required, got {len(research.sources)}")
    ids = [s.id for s in research.sources]
    if len(set(ids)) != len(ids):
        errors.append("source ids must be unique")
    for source in research.sources:
        if not source.url.startswith(("http://", "https://")):
            errors.append(f"source {source.id}: url must start with http:// or https://")
    return errors


def outline_errors(outline: Outline, chapters: int) -> list[str]:
    if len(outline.chapters) != chapters:
        return [f"the outline needs exactly {chapters} chapters, got {len(outline.chapters)}"]
    return []


def script_errors(md: str, fmt: FormatPack, source_ids: set[int]) -> list[str]:
    errors = []
    if fmt.target_words:
        low = round(fmt.target_words[0] * (1 - WORD_TOLERANCE))
        high = round(fmt.target_words[1] * (1 + WORD_TOLERANCE))
        words = word_count(md)
        if not low <= words <= high:
            errors.append(f"the script has {words} words; it must have between {low} and {high}")
    unknown = sorted(source_tags(md) - source_ids)
    if unknown:
        errors.append("unknown source tags: " + ", ".join(f"[s{n}]" for n in unknown))
    if not any(line.strip().startswith("## ") for line in md.splitlines()):
        errors.append("the script needs at least one '## ' chapter heading")
    return errors


class ScriptWorker:
    name = "script"

    def __init__(self, env: WorkerEnv) -> None:
        self.env = env

    def estimate(self, ctx: WorkerContext) -> list[Usage]:
        return self.env.estimate(ctx, *TASKS)

    def run(self, ctx: WorkerContext) -> WorkerResult:
        env, fmt = self.env, ctx.format
        cc = env.call_context(ctx)
        variables = base_vars(ctx)
        system = env.prompts.render(fmt, "system", **variables)
        previous_dir = ctx.inputs.get("previous")
        previous_md = None
        if previous_dir is not None and (previous_dir / "script.md").exists():
            previous_md = (previous_dir / "script.md").read_text(encoding="utf-8")
            sources = [Source.model_validate(s) for s in
                       json.loads((previous_dir / "sources.json").read_text(encoding="utf-8"))]
            outline = None
        else:
            topic = json.loads(input_path(ctx, "topic").read_text(encoding="utf-8"))
            research = env.claude.research(
                cc, "script.research", system,
                env.prompts.render(fmt, "research", **variables, topic=topic),
                Research, check=research_errors, max_uses=fmt.web_search_max_uses,
            )
            sources = research.sources
            chapters = fmt.chapters or DEFAULT_CHAPTERS
            outline = env.claude.structured(
                cc, "script.outline", system,
                env.prompts.render(fmt, "outline", **variables, research=research.model_dump(), chapters=chapters),
                Outline, check=lambda o: outline_errors(o, chapters),
            )
        source_dicts = [s.model_dump() for s in sources]
        ids = {s.id for s in sources}
        script_md = env.claude.text(
            cc, "script.write", system,
            env.prompts.render(fmt, "script", **variables, sources=source_dicts,
                               outline=outline.model_dump() if outline else None, previous=previous_md),
            check=lambda md: script_errors(md, fmt, ids),
        )
        sentences = [s for ch in parse_script(script_md, keep_tags=True) for s in ch.sentences]
        if not sentences:
            raise PermanentError("the script has no sentences")
        factcheck = env.claude.structured(
            cc, "script.factcheck", system,
            env.prompts.render(fmt, "factcheck", **variables, sources=source_dicts, sentences=sentences),
            FactCheck,
        )
        with staging_dir(env.tmp_dir, "script") as out:
            (out / "script.md").write_text(script_md.strip() + "\n", encoding="utf-8")
            (out / "sources.json").write_text(json.dumps(source_dicts, indent=2, ensure_ascii=False), encoding="utf-8")
            (out / "factcheck.json").write_text(factcheck.model_dump_json(indent=2), encoding="utf-8")
        return dir_result(out, cc)
```

- [ ] **Step 6: Chạy test**

Run: `cd backend && .venv/Scripts/python -m pytest -q`
Expected: PASS toàn bộ.

- [ ] **Step 7: Commit**

```bash
git add backend/engine/workers/script.py packs/formats/explainer-long/prompts backend/tests/fixtures/claude backend/tests/test_script_worker.py
git commit -m "feat(workers): script worker with research, outline, write and fact-check"
```

---

### Task 9: SceneWorker

**Files:**
- Create: `backend/engine/workers/scenes.py`
- Create: `packs/formats/explainer-long/prompts/scenes.md.j2`
- Create: `backend/tests/fixtures/claude/scenes.json`
- Test: `backend/tests/test_scene_worker.py`

**Interfaces:**
- Consumes: `WorkerEnv.media/style_dir/call_context` (Task 7); `parse_script`, `load_words`, `sentence_spans`, `wav_seconds` (Task 7); `Renderer.validate`, `.render_contact_sheet` (Task 5); `Out` (Task 4).
- Produces:
  - Schema: `SceneLayer(component: str, props: str)`, `ScenePlan(start_sentence: int, transition: Literal["cut","fade","slide"], layers: list[SceneLayer], missing: str)`, `ChapterScenes(scenes: list[ScenePlan])`.
  - `chapter_errors(plan: ChapterScenes, sentences: int, components: set[str]) -> list[str]`.
  - `assemble(style: str, chapters, spans, plans: dict[int, ChapterScenes], duration: float, music: bool) -> dict` — `episode.json` hợp lệ; id cảnh `c<chương>s<k>`.
  - `errors_by_chapter(errors: list[str], scenes: list[dict]) -> tuple[dict[int, list[str]], list[str]]` (lỗi gắn được vào chương, lỗi không gắn được).
  - `SceneWorker(env)` — `name = "scenes"`, ra thư mục `episode.json`, `contact-sheet.png`, `missing.json`.
  - `MAX_ROUNDS = 3` (lần đầu + 2 lần sửa theo lỗi studio).

- [ ] **Step 1: Fixture và prompt**

`backend/tests/fixtures/claude/scenes.json` (dùng chung cho mọi chương; mỗi chương của fixture có ≥ 6 câu):

```json
{
  "scenes": [
    {"start_sentence": 0, "transition": "cut", "missing": "",
     "layers": [{"component": "TitleCard", "props": "{\"title\": \"Every School Bus Rule, Explained\", \"subtitle\": \"Why the yellow giant plays by its own rules\"}"}]},
    {"start_sentence": 2, "transition": "fade", "missing": "a crash-test dummy inside a bus seat",
     "layers": [{"component": "BackdropSet", "props": "{\"scene\": \"street\"}"},
                {"component": "VehicleSet", "props": "{\"object\": \"bus\", \"motion\": \"drive-in\", \"size\": 34}"}]}
  ]
}
```

`packs/formats/explainer-long/prompts/scenes.md.j2`:

```jinja
Plan the visuals for chapter {{ chapter_index + 1 }} of {{ chapter_count }}: "{{ chapter_title }}".
The component registry above lists every component you may use, with its props schema and an example. Use only those components, with props that match their schemas.

Sentences (index, start-end in seconds, text):
{% for s in sentences %}
[{{ s.index }}] {{ "%.1f" | format(s.start) }}-{{ "%.1f" | format(s.end) }} {{ s.text }}
{% endfor %}

Rules:
- Return scenes in order. The first scene starts at sentence 0; each scene lasts until the next scene starts. Change scene every 1-3 sentences, about every 5-12 seconds.
- Each scene has 1-3 layers, drawn back to front. Use at most one full-frame component per scene.
- props is a JSON object written as a string, for example "{\"title\": \"School buses\"}".
- transition is cut, fade or slide.
- missing: when no component can show what the narration needs, describe the visual you wanted in under 15 words; otherwise "".
{% if fix %}

Fix these problems from your last plan for this chapter:
{% for problem in fix %}
- {{ problem }}
{% endfor %}
{% endif %}
{% if note %}

Reviewer note: {{ note }}
{% endif %}
```

- [ ] **Step 2: Viết test hỏng**

`backend/tests/test_scene_worker.py`:

```python
from __future__ import annotations

import json

import pytest

from engine.adapters.claude import FakeClaude
from engine.adapters.remotion import FakeRenderer
from engine.workers.base import PermanentError
from engine.workers.narration import load_words, parse_script, sentence_spans, wav_seconds
from engine.workers.scenes import ChapterScenes, SceneWorker, assemble, chapter_errors, errors_by_chapter
from tests.worker_helpers import FIXTURES, make_ctx, make_env, stage_script, stage_voice

PLAN = json.loads((FIXTURES / "scenes.json").read_text(encoding="utf-8"))
NAMES = {"TitleCard", "BackdropSet", "VehicleSet"}


def _inputs(tmp_path):
    script = stage_script(tmp_path)
    return {"script": script, "voice": stage_voice(tmp_path, script)}


def test_scene_worker_builds_a_continuous_episode(tmp_path):
    claude, renderer = FakeClaude(FIXTURES), FakeRenderer()
    inputs = _inputs(tmp_path)
    result = SceneWorker(make_env(tmp_path, claude=claude, renderer=renderer)).run(make_ctx(inputs))
    assert sorted(p.name for p in result.dir.iterdir()) == ["contact-sheet.png", "episode.json", "missing.json"]
    spec = json.loads((result.dir / "episode.json").read_text(encoding="utf-8"))
    assert spec["version"] == 1 and spec["style"] == "flat-vector" and spec["fps"] == 30
    assert spec["captions"] is True
    assert spec["audio"] == {"narration": "voice/narration.wav", "words": "voice/words.json"}
    assert spec["duration"] == wav_seconds(inputs["voice"] / "narration.wav")
    scenes = spec["scenes"]
    assert len(scenes) == 6 and scenes[0]["start"] == 0
    assert all(a["end"] == b["start"] for a, b in zip(scenes, scenes[1:]))
    assert scenes[-1]["end"] == spec["duration"]
    assert [s["id"] for s in scenes[:3]] == ["c0s0", "c0s1", "c1s0"]
    assert scenes[1]["layers"][1] == {"component": "VehicleSet", "props": {"object": "bus", "motion": "drive-in", "size": 34}}
    assert [c["title"] for c in spec["chapters"]] == ["Intro", "The Yellow Giant", "The Rules of the Road"]
    assert spec["chapters"][0]["start"] == 0 and spec["chapters"][1]["start"] == scenes[2]["start"]
    missing = json.loads((result.dir / "missing.json").read_text(encoding="utf-8"))
    assert len(missing) == 3 and missing[0] == {"chapter": "Intro", "scene": "c0s1",
                                               "missing": "a crash-test dummy inside a bus seat"}
    assert len(claude.prompts_for("scenes")) == 3
    call = claude.calls[0]
    assert '"components"' in call["cached"] and "[0] 0.3-" in call["prompt"]
    assert [k for k, _ in renderer.calls] == ["validate", "contact_sheet"]


def test_studio_errors_send_only_the_broken_chapter_back(tmp_path):
    renderer = FakeRenderer(validate_results=[["scene c1s1 layer 1 (VehicleSet): size: too big"]])
    claude = FakeClaude(FIXTURES)
    SceneWorker(make_env(tmp_path, claude=claude, renderer=renderer)).run(make_ctx(_inputs(tmp_path)))
    prompts = claude.prompts_for("scenes")
    assert len(prompts) == 4
    assert "size: too big" in prompts[3] and "chapter 2 of 3" in prompts[3]


def test_studio_errors_that_never_go_away_fail(tmp_path):
    bad = ["scene c0s0 layer 0 (TitleCard): title: required"]
    renderer = FakeRenderer(validate_results=[bad, bad, bad])
    with pytest.raises(PermanentError, match="still invalid"):
        SceneWorker(make_env(tmp_path, renderer=renderer)).run(make_ctx(_inputs(tmp_path)))
    assert not any((tmp_path / "tmp").glob("*"))


def test_chapter_errors():
    plan = ChapterScenes.model_validate(PLAN)
    assert chapter_errors(plan, 6, NAMES) == []
    assert any("sentence 0" in e for e in chapter_errors(
        ChapterScenes.model_validate({"scenes": PLAN["scenes"][1:]}), 6, NAMES))
    assert any("between 0 and 1" in e for e in chapter_errors(plan, 2, NAMES))
    assert any("unknown component" in e for e in chapter_errors(plan, 6, {"TitleCard"}))
    broken = json.loads(json.dumps(PLAN))
    broken["scenes"][0]["layers"][0]["props"] = "{not json"
    assert any("not valid JSON" in e for e in chapter_errors(ChapterScenes.model_validate(broken), 6, NAMES))
    swapped = json.loads(json.dumps(PLAN))
    swapped["scenes"][1]["start_sentence"] = 0
    assert any("increase" in e for e in chapter_errors(ChapterScenes.model_validate(swapped), 6, NAMES))


def test_assemble_and_error_mapping(tmp_path):
    chapters = parse_script((FIXTURES / "script.write.md").read_text(encoding="utf-8"))
    voice = stage_voice(tmp_path, stage_script(tmp_path))
    spans = sentence_spans(chapters, load_words(voice / "words.json"))
    plan = ChapterScenes.model_validate(PLAN)
    spec = assemble("flat-vector", chapters, spans, {0: plan, 1: plan, 2: plan}, 160.0, music=True)
    assert spec["audio"]["music"] == "music/bed.wav"
    assert spec["scenes"][1]["start"] == spans[0][2][0]
    mapped, unmapped = errors_by_chapter(
        ["scene c2s1 layer 0 (X): bad", "scenes.2.start: off", "style mismatch"], spec["scenes"])
    assert mapped == {2: ["scene c2s1 layer 0 (X): bad"], 1: ["scenes.2.start: off"]}
    assert unmapped == ["style mismatch"]
```

- [ ] **Step 3: Chạy, xác nhận hỏng**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_scene_worker.py -q`
Expected: FAIL (`ModuleNotFoundError: engine.workers.scenes`).

- [ ] **Step 4: Cài đặt**

`backend/engine/workers/scenes.py`:

```python
from __future__ import annotations

import json
import re
from typing import Literal

from engine.adapters.claude import Out
from engine.core.budget import Usage
from engine.prompts import base_vars
from engine.workers.base import PermanentError, WorkerContext, WorkerResult, input_path, staging_dir
from engine.workers.env import WorkerEnv, dir_result
from engine.workers.narration import Chapter, load_words, parse_script, sentence_spans, wav_seconds

MAX_ROUNDS = 3
SCENE_ID_RE = re.compile(r"\bscene c(\d+)s\d+\b")
SCENE_INDEX_RE = re.compile(r"^scenes\.(\d+)\b")


class SceneLayer(Out):
    component: str
    props: str


class ScenePlan(Out):
    start_sentence: int
    transition: Literal["cut", "fade", "slide"]
    layers: list[SceneLayer]
    missing: str


class ChapterScenes(Out):
    scenes: list[ScenePlan]


def chapter_errors(plan: ChapterScenes, sentences: int, components: set[str]) -> list[str]:
    if not plan.scenes:
        return ["at least one scene is required"]
    errors = []
    starts = [s.start_sentence for s in plan.scenes]
    if starts[0] != 0:
        errors.append("the first scene must start at sentence 0")
    if any(b <= a for a, b in zip(starts, starts[1:])):
        errors.append("start_sentence values must strictly increase")
    if any(s < 0 or s >= sentences for s in starts):
        errors.append(f"start_sentence must be between 0 and {sentences - 1}")
    for k, scene in enumerate(plan.scenes):
        if not scene.layers:
            errors.append(f"scene {k}: needs at least one layer")
        for i, layer in enumerate(scene.layers):
            if layer.component not in components:
                errors.append(f"scene {k} layer {i}: unknown component '{layer.component}'")
            try:
                props = json.loads(layer.props)
            except json.JSONDecodeError:
                errors.append(f"scene {k} layer {i}: props is not valid JSON")
                continue
            if not isinstance(props, dict):
                errors.append(f"scene {k} layer {i}: props must be a JSON object")
    return errors


def assemble(style: str, chapters: list[Chapter], spans: list[list[tuple[float, float]]],
             plans: dict[int, ChapterScenes], duration: float, music: bool) -> dict:
    scenes: list[dict] = []
    marks: list[dict] = []
    for ci, chapter in enumerate(chapters):
        for k, plan in enumerate(plans[ci].scenes):
            start = 0.0 if not scenes else round(spans[ci][plan.start_sentence][0], 3)
            if k == 0:
                marks.append({"title": chapter.title[:60], "start": start})
            scenes.append({
                "id": f"c{ci}s{k}",
                "start": start,
                "transition": plan.transition,
                "layers": [{"component": layer.component, "props": json.loads(layer.props)}
                           for layer in plan.layers],
            })
    for i, scene in enumerate(scenes):
        scene["end"] = scenes[i + 1]["start"] if i + 1 < len(scenes) else duration
    audio = {"narration": "voice/narration.wav", "words": "voice/words.json"}
    if music:
        audio["music"] = "music/bed.wav"
    return {"version": 1, "style": style, "fps": 30, "audio": audio, "chapters": marks,
            "captions": True, "duration": duration, "scenes": scenes}


def errors_by_chapter(errors: list[str], scenes: list[dict]) -> tuple[dict[int, list[str]], list[str]]:
    mapped: dict[int, list[str]] = {}
    unmapped: list[str] = []
    for error in errors:
        chapter = None
        match = SCENE_ID_RE.search(error)
        if match:
            chapter = int(match.group(1))
        else:
            index = SCENE_INDEX_RE.match(error)
            if index and int(index.group(1)) < len(scenes):
                chapter = int(scenes[int(index.group(1))]["id"][1:].split("s")[0])
        if chapter is None:
            unmapped.append(error)
        else:
            mapped.setdefault(chapter, []).append(error)
    return mapped, unmapped


class SceneWorker:
    name = "scenes"

    def __init__(self, env: WorkerEnv) -> None:
        self.env = env

    def estimate(self, ctx: WorkerContext) -> list[Usage]:
        return self.env.estimate(ctx, "scenes")

    def run(self, ctx: WorkerContext) -> WorkerResult:
        env, fmt = self.env, ctx.format
        style = ctx.profile.style
        chapters = parse_script(input_path(ctx, "script", "script.md").read_text(encoding="utf-8"))
        voice_dir = input_path(ctx, "voice")
        words = load_words(input_path(ctx, "voice", "words.json"))
        try:
            spans = sentence_spans(chapters, words)
        except ValueError as exc:
            raise PermanentError(f"voice does not match the script: {exc}") from exc
        duration = wav_seconds(input_path(ctx, "voice", "narration.wav"))
        registry_path = env.style_dir(style) / "registry.json"
        registry_text = registry_path.read_text(encoding="utf-8")
        components = {c["name"] for c in json.loads(registry_text)["components"]}
        media = env.media(style, voice_dir)
        cc = env.call_context(ctx)
        variables = base_vars(ctx)
        system = env.prompts.render(fmt, "system", **variables)

        def plan_chapter(ci: int, fix: list[str]) -> ChapterScenes:
            sentences = [{"index": i, "start": start, "end": end, "text": text}
                         for i, (text, (start, end)) in enumerate(zip(chapters[ci].sentences, spans[ci]))]
            prompt = env.prompts.render(fmt, "scenes", **variables, chapter_index=ci,
                                        chapter_count=len(chapters), chapter_title=chapters[ci].title,
                                        sentences=sentences, fix=fix)
            count = len(chapters[ci].sentences)
            return env.claude.structured(cc, "scenes", system, prompt, ChapterScenes, cached=registry_text,
                                         check=lambda p: chapter_errors(p, count, components))

        with staging_dir(env.tmp_dir, "scenes") as out:
            plans = {ci: plan_chapter(ci, []) for ci in range(len(chapters))}
            episode_json = out / "episode.json"
            for round_no in range(MAX_ROUNDS):
                spec = assemble(style, chapters, spans, plans, duration, "music/bed.wav" in media)
                episode_json.write_text(json.dumps(spec, indent=2, ensure_ascii=False), encoding="utf-8")
                errors = env.renderer.validate(episode_json)
                if not errors:
                    break
                mapped, unmapped = errors_by_chapter(errors, spec["scenes"])
                if unmapped or round_no == MAX_ROUNDS - 1:
                    raise PermanentError("episode.json still invalid: " + "; ".join(errors)[:800])
                for ci, chapter_errs in mapped.items():
                    plans[ci] = plan_chapter(ci, chapter_errs)
            missing = [
                {"chapter": chapters[ci].title, "scene": f"c{ci}s{k}", "missing": scene.missing}
                for ci in range(len(chapters)) for k, scene in enumerate(plans[ci].scenes) if scene.missing.strip()
            ]
            (out / "missing.json").write_text(json.dumps(missing, indent=2, ensure_ascii=False), encoding="utf-8")
            env.renderer.render_contact_sheet(episode_json, media, out / "contact-sheet.png")
        return dir_result(out, cc)
```

- [ ] **Step 5: Chạy test**

Run: `cd backend && .venv/Scripts/python -m pytest -q`
Expected: PASS toàn bộ.

- [ ] **Step 6: Commit**

```bash
git add backend/engine/workers/scenes.py packs/formats/explainer-long/prompts/scenes.md.j2 backend/tests/fixtures/claude/scenes.json backend/tests/test_scene_worker.py
git commit -m "feat(workers): scene worker planning chapters against the component registry"
```

---
### Task 10: RenderWorker và ShortsWorker

**Files:**
- Create: `backend/engine/workers/render.py`, `backend/engine/workers/shorts.py`
- Create: `packs/formats/shorts-cutdown/prompts/system.md.j2`, `packs/formats/shorts-cutdown/prompts/pick.md.j2`
- Create: `backend/tests/fixtures/claude/shorts.json`
- Test: `backend/tests/test_render_shorts.py`

**Interfaces:**
- Consumes: `WorkerEnv`, `dir_result` (Task 7); `parse_script`, `load_words`, `sentence_spans` (Task 7); `Renderer.render_episode/render_short` (Task 5); `ShortsRules` (`engine.config.schemas`); `Out` (Task 4).
- Produces:
  - `RenderWorker(env)` — `name = "render"`, ra thư mục `long.mp4`.
  - `Line(index: int, text: str, start: float, end: float)`; `flat_sentences(chapters, spans) -> list[Line]`.
  - Schema `Pick(start_sentence: int, end_sentence: int, hook: str, why: str)`, `Picks(picks: list[Pick])`.
  - `pick_errors(picks: Picks, lines: list[Line], rules: ShortsRules) -> list[str]`; `HOOK_MAX = 80`.
  - `ShortsWorker(env)` — `name = "shorts"`, ra thư mục `short_1.mp4 ... short_<count>.mp4` và `picks.json` (danh sách `{n, start_sentence, end_sentence, start, end, hook, why, file}`), các đoạn xếp theo thời gian.

- [ ] **Step 1: Fixture và prompt**

`backend/tests/fixtures/claude/shorts.json` (với fixture kịch bản, ba đoạn dài khoảng 37 s, 39 s, 40 s):

```json
{
  "picks": [
    {"start_sentence": 0, "end_sentence": 7, "hook": "Why are school buses yellow?", "why": "Opens on a familiar mystery and answers it."},
    {"start_sentence": 8, "end_sentence": 15, "hook": "The color was a 1939 decision", "why": "A surprising origin with a clear payoff."},
    {"start_sentence": 20, "end_sentence": 27, "hook": "Never pass a stopped school bus", "why": "Practical rule every driver needs."}
  ]
}
```

`packs/formats/shorts-cutdown/prompts/system.md.j2`:

```jinja
You cut YouTube Shorts for "{{ profile.name }}", a faceless explainer channel.
Audience: {{ profile.positioning.audience }}
Tone: {{ profile.positioning.tone }}
A good Short stands alone: it opens on a question or a surprise and ends on a payoff, with no "as we saw earlier".
When asked for JSON, answer with JSON that matches the schema exactly and nothing else.
```

`packs/formats/shorts-cutdown/prompts/pick.md.j2`:

```jinja
Choose {{ rules.count }} YouTube Shorts from the episode "{{ episode.title }}".

Sentences (index, start-end in seconds, text):
{% for s in sentences %}
[{{ s.index }}] {{ "%.1f" | format(s.start) }}-{{ "%.1f" | format(s.end) }} {{ s.text }}
{% endfor %}

Rules:
- Each Short is a run of consecutive sentences from start_sentence to end_sentence. It lasts from the start of the first sentence to the end of the last: between {{ rules.min_seconds }} and {{ rules.max_seconds }} seconds.
- Shorts must not overlap.
- hook: an on-screen line of at most 80 characters{% if not rules.allow_hook_line %} (it will not be shown, keep it short){% endif %}.
- why: one sentence on why this clip works on its own.

Return JSON: picks [{start_sentence, end_sentence, hook, why}] with exactly {{ rules.count }} items.
{% if note %}

Reviewer note: {{ note }}
{% endif %}
```

- [ ] **Step 2: Viết test hỏng**

`backend/tests/test_render_shorts.py`:

```python
from __future__ import annotations

import json

import pytest

from engine.adapters.claude import FakeClaude
from engine.adapters.remotion import FakeRenderer
from engine.config.schemas import ShortsRules
from engine.workers.base import PermanentError
from engine.workers.narration import load_words, parse_script, sentence_spans
from engine.workers.render import RenderWorker
from engine.workers.shorts import Line, Picks, ShortsWorker, flat_sentences, pick_errors
from tests.worker_helpers import FIXTURES, make_ctx, make_env, stage_script, stage_voice

PICKS = json.loads((FIXTURES / "shorts.json").read_text(encoding="utf-8"))


def _inputs(tmp_path):
    script = stage_script(tmp_path)
    voice = stage_voice(tmp_path, script)
    scenes = tmp_path / "artifacts" / "scenes.v1"
    scenes.mkdir(parents=True)
    (scenes / "episode.json").write_text("{}", encoding="utf-8")
    return {"script": script, "voice": voice, "scenes": scenes}


def _lines(inputs):
    chapters = parse_script((inputs["script"] / "script.md").read_text(encoding="utf-8"))
    return flat_sentences(chapters, sentence_spans(chapters, load_words(inputs["voice"] / "words.json")))


def test_render_worker_renders_the_long_video(tmp_path):
    renderer = FakeRenderer()
    inputs = _inputs(tmp_path)
    result = RenderWorker(make_env(tmp_path, renderer=renderer)).run(make_ctx(inputs))
    assert [p.name for p in result.dir.iterdir()] == ["long.mp4"]
    assert renderer.calls == [("episode", {"out": result.dir / "long.mp4"})]
    assert RenderWorker(make_env(tmp_path)).estimate(make_ctx({})) == []


def test_shorts_worker_renders_each_pick(tmp_path):
    renderer, claude = FakeRenderer(), FakeClaude(FIXTURES)
    inputs = _inputs(tmp_path)
    ctx = make_ctx(inputs, format_id="shorts-cutdown")
    result = ShortsWorker(make_env(tmp_path, claude=claude, renderer=renderer)).run(ctx)
    names = sorted(p.name for p in result.dir.iterdir())
    assert names == ["picks.json", "short_1.mp4", "short_2.mp4", "short_3.mp4"]
    lines = _lines(inputs)
    picks = json.loads((result.dir / "picks.json").read_text(encoding="utf-8"))
    assert [(p["n"], p["start_sentence"], p["end_sentence"], p["file"]) for p in picks] == [
        (1, 0, 7, "short_1.mp4"), (2, 8, 15, "short_2.mp4"), (3, 20, 27, "short_3.mp4")]
    assert picks[0]["start"] == lines[0].start and picks[0]["end"] == lines[7].end
    shorts = [details for kind, details in renderer.calls if kind == "short"]
    assert [(d["start"], d["end"], d["hook"]) for d in shorts][0] == (lines[0].start, lines[7].end,
                                                                     "Why are school buses yellow?")
    prompt = claude.prompts_for("shorts")[0]
    assert "between 30 and 59 seconds" in prompt and "[31]" in prompt
    assert "Short" in claude.calls[0]["system"]


def test_overlapping_picks_are_sent_back(tmp_path):
    overlapping = json.loads(json.dumps(PICKS))
    overlapping["picks"][1]["start_sentence"] = 5
    claude = FakeClaude(FIXTURES, responses={"shorts": [overlapping, PICKS]})
    ShortsWorker(make_env(tmp_path, claude=claude)).run(make_ctx(_inputs(tmp_path), format_id="shorts-cutdown"))
    assert "overlap" in claude.prompts_for("shorts")[1]


def test_pick_errors(tmp_path):
    lines = [Line(i, f"s{i}", i * 5.0, i * 5.0 + 4.5) for i in range(30)]
    rules = ShortsRules(count=2, min_seconds=30, max_seconds=59)
    good = Picks.model_validate({"picks": [
        {"start_sentence": 0, "end_sentence": 6, "hook": "h", "why": "w"},
        {"start_sentence": 10, "end_sentence": 16, "hook": "h", "why": "w"}]})
    assert pick_errors(good, lines, rules) == []
    assert any("exactly 3" in e for e in pick_errors(good, lines, ShortsRules(count=3)))
    short = Picks.model_validate({"picks": [
        {"start_sentence": 0, "end_sentence": 1, "hook": "h", "why": "w"},
        {"start_sentence": 10, "end_sentence": 16, "hook": "x" * 81, "why": "w"}]})
    errors = pick_errors(short, lines, rules)
    assert any("lasts 9.5s" in e for e in errors) and any("81 characters" in e for e in errors)
    out_of_range = Picks.model_validate({"picks": [
        {"start_sentence": 25, "end_sentence": 40, "hook": "h", "why": "w"},
        {"start_sentence": 0, "end_sentence": 6, "hook": "h", "why": "w"}]})
    assert any("<= 29" in e for e in pick_errors(out_of_range, lines, rules))


def test_short_format_is_required(tmp_path):
    with pytest.raises(PermanentError, match="shorts rules"):
        ShortsWorker(make_env(tmp_path)).run(make_ctx(_inputs(tmp_path)))
```

- [ ] **Step 3: Chạy, xác nhận hỏng**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_render_shorts.py -q`
Expected: FAIL (`ModuleNotFoundError: engine.workers.render`).

- [ ] **Step 4: Cài đặt**

`backend/engine/workers/render.py`:

```python
from __future__ import annotations

from engine.core.budget import Usage
from engine.workers.base import WorkerContext, WorkerResult, input_path, staging_dir
from engine.workers.env import WorkerEnv, dir_result


class RenderWorker:
    """Renders the long video. The studio checks duration and size with ffprobe."""

    name = "render"

    def __init__(self, env: WorkerEnv) -> None:
        self.env = env

    def estimate(self, ctx: WorkerContext) -> list[Usage]:
        return []

    def run(self, ctx: WorkerContext) -> WorkerResult:
        episode_json = input_path(ctx, "scenes", "episode.json")
        media = self.env.media(ctx.profile.style, input_path(ctx, "voice"))
        with staging_dir(self.env.tmp_dir, "render") as out:
            self.env.renderer.render_episode(episode_json, media, out / "long.mp4")
        return dir_result(out)
```

`backend/engine/workers/shorts.py`:

```python
from __future__ import annotations

import json
from dataclasses import asdict, dataclass

from engine.adapters.claude import Out
from engine.config.schemas import ShortsRules
from engine.core.budget import Usage
from engine.prompts import base_vars
from engine.workers.base import PermanentError, WorkerContext, WorkerResult, input_path, staging_dir
from engine.workers.env import WorkerEnv, dir_result
from engine.workers.narration import Chapter, load_words, parse_script, sentence_spans

HOOK_MAX = 80


@dataclass(frozen=True)
class Line:
    index: int
    text: str
    start: float
    end: float


class Pick(Out):
    start_sentence: int
    end_sentence: int
    hook: str
    why: str


class Picks(Out):
    picks: list[Pick]


def flat_sentences(chapters: list[Chapter], spans: list[list[tuple[float, float]]]) -> list[Line]:
    lines: list[Line] = []
    for chapter, chapter_spans in zip(chapters, spans):
        for text, (start, end) in zip(chapter.sentences, chapter_spans):
            lines.append(Line(len(lines), text, start, end))
    return lines


def pick_errors(picks: Picks, lines: list[Line], rules: ShortsRules) -> list[str]:
    errors = []
    if len(picks.picks) != rules.count:
        errors.append(f"exactly {rules.count} picks are required, got {len(picks.picks)}")
    last = len(lines) - 1
    valid = []
    for n, pick in enumerate(picks.picks, 1):
        if not 0 <= pick.start_sentence <= pick.end_sentence <= last:
            errors.append(f"pick {n}: sentences must satisfy 0 <= start_sentence <= end_sentence <= {last}")
            continue
        valid.append(pick)
        length = lines[pick.end_sentence].end - lines[pick.start_sentence].start
        if not rules.min_seconds <= length <= rules.max_seconds:
            errors.append(f"pick {n}: lasts {length:.1f}s; it must last {rules.min_seconds}-{rules.max_seconds}s")
        if len(pick.hook) > HOOK_MAX:
            errors.append(f"pick {n}: hook is {len(pick.hook)} characters; the limit is {HOOK_MAX}")
        if rules.allow_hook_line and not pick.hook.strip():
            errors.append(f"pick {n}: hook must not be empty")
    ordered = sorted(valid, key=lambda p: p.start_sentence)
    for a, b in zip(ordered, ordered[1:]):
        if b.start_sentence <= a.end_sentence:
            errors.append(f"picks starting at sentences {a.start_sentence} and {b.start_sentence} overlap")
    return errors


class ShortsWorker:
    name = "shorts"

    def __init__(self, env: WorkerEnv) -> None:
        self.env = env

    def estimate(self, ctx: WorkerContext) -> list[Usage]:
        return self.env.estimate(ctx, "shorts")

    def run(self, ctx: WorkerContext) -> WorkerResult:
        env, fmt = self.env, ctx.format
        rules = fmt.shorts
        if rules is None:
            raise PermanentError(f"format '{fmt.id}' has no shorts rules")
        chapters = parse_script(input_path(ctx, "script", "script.md").read_text(encoding="utf-8"))
        words = load_words(input_path(ctx, "voice", "words.json"))
        try:
            lines = flat_sentences(chapters, sentence_spans(chapters, words))
        except ValueError as exc:
            raise PermanentError(f"voice does not match the script: {exc}") from exc
        episode_json = input_path(ctx, "scenes", "episode.json")
        media = env.media(ctx.profile.style, input_path(ctx, "voice"))
        cc = env.call_context(ctx)
        variables = base_vars(ctx)
        picks = env.claude.structured(
            cc, "shorts", env.prompts.render(fmt, "system", **variables),
            env.prompts.render(fmt, "pick", **variables, rules=rules, sentences=[asdict(line) for line in lines]),
            Picks, check=lambda p: pick_errors(p, lines, rules),
        )
        ordered = sorted(picks.picks, key=lambda p: p.start_sentence)
        with staging_dir(env.tmp_dir, "shorts") as out:
            records = []
            for n, pick in enumerate(ordered, 1):
                start, end = lines[pick.start_sentence].start, lines[pick.end_sentence].end
                hook = pick.hook if rules.allow_hook_line else None
                env.renderer.render_short(episode_json, media, start, end, hook, out / f"short_{n}.mp4")
                records.append({"n": n, "start_sentence": pick.start_sentence, "end_sentence": pick.end_sentence,
                                "start": start, "end": end, "hook": pick.hook, "why": pick.why,
                                "file": f"short_{n}.mp4"})
            (out / "picks.json").write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
        return dir_result(out, cc)
```

- [ ] **Step 5: Chạy test**

Run: `cd backend && .venv/Scripts/python -m pytest -q`
Expected: PASS toàn bộ.

- [ ] **Step 6: Commit**

```bash
git add backend/engine/workers/render.py backend/engine/workers/shorts.py packs/formats/shorts-cutdown/prompts backend/tests/fixtures/claude/shorts.json backend/tests/test_render_shorts.py
git commit -m "feat(workers): render and shorts workers"
```

---

### Task 11: PackagingWorker và phụ đề

**Files:**
- Create: `backend/engine/workers/packaging.py`
- Create: `packs/formats/explainer-long/prompts/packaging.md.j2`
- Create: `backend/tests/fixtures/claude/packaging.json`
- Test: `backend/tests/test_packaging.py`

**Interfaces:**
- Consumes: `WorkerEnv` (Task 7); `load_words`, `Word` (Task 7); `Renderer.render_thumbnail` (Task 5); `Out` (Task 4).
- Produces:
  - Schema `Thumb(headline: str, object: str)`, `PackagingOut(titles: list[str], thumbnails: list[Thumb], description: str, tags: list[str])`.
  - `packaging_errors(p: PackagingOut, objects: set[str]) -> list[str]`; `TITLE_COUNT = 10`, `THUMB_COUNT = 5`, `HEADLINE_MAX = 40`, `TITLE_MAX = 100`, `ACCENTS` (5 mã hex).
  - `timestamp(seconds: float) -> str` (`m:ss`, hoặc `h:mm:ss` khi ≥ 1 giờ).
  - `full_description(text: str, chapters: list[dict], sources: list[dict]) -> str`.
  - `srt_time(seconds) -> str` (`HH:MM:SS,mmm`); `build_srt(words, max_words=6, gap=0.6) -> str`.
  - `fluent_objects(style_dir: Path) -> list[str]` (slug trong `assets/fluent/manifest.json`).
  - `PackagingWorker(env)` — `name = "packaging"`, ra thư mục `packaging.json`, `thumb_1.png ... thumb_5.png`, `captions.srt`.

- [ ] **Step 1: Fixture và prompt**

`backend/tests/fixtures/claude/packaging.json`:

```json
{
  "titles": [
    "Every School Bus Rule, Explained",
    "Why School Buses Are Yellow (and Other Rules)",
    "The Hidden Rules of the School Bus",
    "Every School Bus Law, Explained",
    "Why School Buses Have No Seatbelts",
    "The 1939 Meeting That Made Buses Yellow",
    "Every Rule Behind the Yellow Bus",
    "School Bus Rules Written After Accidents",
    "What Every Driver Should Know About School Buses",
    "The Yellow Giant: Every Rule Explained"
  ],
  "thumbnails": [
    {"headline": "Every Bus Rule", "object": "bus"},
    {"headline": "Why Yellow?", "object": "school"},
    {"headline": "No Seatbelts?!", "object": "bus"},
    {"headline": "Stop Means Stop", "object": "automobile"},
    {"headline": "Written After Crashes", "object": "police-car"}
  ],
  "description": "Nearly half a million yellow buses carry America's kids every school day, and every rule they follow has a story.\n\nWe go through the color, the seats and the stop arm, and where each rule came from.",
  "tags": ["school bus", "school bus rules", "why are school buses yellow", "stop arm law", "school bus safety", "explained"]
}
```

`packs/formats/explainer-long/prompts/packaging.md.j2`:

```jinja
Write the YouTube packaging for the episode "{{ episode.title }}".

Title patterns this channel uses: {{ profile.packaging.title_patterns | join("; ") if profile.packaging.title_patterns else "none" }}

Chapters:
{% for c in chapters %}
- {{ c.title }}
{% endfor %}

Script:
<<<
{{ script }}
>>>

Thumbnail objects you may use (copy one name exactly): {{ objects | join(", ") }}

Return JSON:
- titles: exactly 10 options, at most 70 characters each, accurate to what the video delivers.
- thumbnails: exactly 5 options {headline: 2-5 words, at most 40 characters; object: one name from the list}.
- description: two short paragraphs for viewers. No chapter list and no links; they are added automatically.
- tags: 10-15 search phrases.
{% if note %}

Reviewer note: {{ note }}
{% endif %}
```

- [ ] **Step 2: Viết test hỏng**

`backend/tests/test_packaging.py`:

```python
from __future__ import annotations

import json

from engine.adapters.claude import FakeClaude
from engine.adapters.remotion import FakeRenderer
from engine.workers.narration import Word
from engine.workers.packaging import (
    ACCENTS,
    PackagingOut,
    PackagingWorker,
    build_srt,
    fluent_objects,
    full_description,
    packaging_errors,
    srt_time,
    timestamp,
)
from tests.worker_helpers import FIXTURES, REPO, make_ctx, make_env, stage_script, stage_voice

PACK = json.loads((FIXTURES / "packaging.json").read_text(encoding="utf-8"))
CHAPTERS = [{"title": "Intro", "start": 0}, {"title": "The Yellow Giant", "start": 31.25},
            {"title": "The Rules of the Road", "start": 3725.0}]


def _inputs(tmp_path):
    script = stage_script(tmp_path)
    voice = stage_voice(tmp_path, script)
    scenes = tmp_path / "artifacts" / "scenes.v1"
    scenes.mkdir(parents=True)
    (scenes / "episode.json").write_text(json.dumps({"chapters": CHAPTERS[:2]}), encoding="utf-8")
    return {"script": script, "voice": voice, "scenes": scenes}


def test_packaging_worker_writes_everything(tmp_path):
    renderer, claude = FakeRenderer(), FakeClaude(FIXTURES)
    result = PackagingWorker(make_env(tmp_path, claude=claude, renderer=renderer)).run(make_ctx(_inputs(tmp_path)))
    names = sorted(p.name for p in result.dir.iterdir())
    assert names == ["captions.srt", "packaging.json"] + [f"thumb_{n}.png" for n in range(1, 6)]
    data = json.loads((result.dir / "packaging.json").read_text(encoding="utf-8"))
    assert data["titles"] == PACK["titles"] and data["tags"] == PACK["tags"]
    assert data["thumbnails"][0] == {"headline": "Every Bus Rule", "object": "bus", "accent": ACCENTS[0]}
    assert "Chapters\n0:00 Intro\n0:31 The Yellow Giant" in data["description"]
    assert "- School Bus Safety | NHTSA: https://www.nhtsa.gov/road-safety/school-bus-safety" in data["description"]
    thumbs = [d["props"] for kind, d in renderer.calls if kind == "thumbnail"]
    assert len(thumbs) == 5 and thumbs[4]["object"] == "police-car"
    prompt = claude.prompts_for("packaging")[0]
    assert "bus, " in prompt or ", bus" in prompt
    assert "- The Yellow Giant" in prompt
    srt = (result.dir / "captions.srt").read_text(encoding="utf-8")
    assert srt.startswith("1\n00:00:00,300 --> ")


def test_packaging_errors():
    objects = set(fluent_objects(REPO / "studio" / "packs" / "styles" / "flat-vector"))
    assert {"bus", "school", "automobile", "police-car"} <= objects
    good = PackagingOut.model_validate(PACK)
    assert packaging_errors(good, objects) == []
    bad = PackagingOut.model_validate({**PACK, "titles": PACK["titles"][:9],
                                       "thumbnails": PACK["thumbnails"][:4] + [{"headline": "x" * 41, "object": "unicorn-x"}],
                                       "tags": []})
    errors = packaging_errors(bad, objects)
    assert any("exactly 10 titles" in e for e in errors)
    assert any("41 characters" in e for e in errors)
    assert any("unicorn-x" in e for e in errors)
    assert any("tag" in e for e in errors)


def test_timestamps_and_description():
    assert timestamp(0) == "0:00" and timestamp(31.9) == "0:31" and timestamp(3725) == "1:02:05"
    text = full_description("Body.", CHAPTERS, [{"title": "T", "url": "https://u"}])
    assert text == "Body.\n\nChapters\n0:00 Intro\n0:31 The Yellow Giant\n1:02:05 The Rules of the Road\n\nSources\n- T: https://u"


def test_srt_groups_six_words_and_breaks_on_gaps():
    words = [Word(f"w{i}", i * 0.4, i * 0.4 + 0.36) for i in range(8)]
    words.append(Word("late", 10.0, 10.4))
    srt = build_srt(words)
    blocks = srt.strip().split("\n\n")
    assert len(blocks) == 3
    assert blocks[0] == "1\n00:00:00,000 --> 00:00:02,360\nw0 w1 w2 w3 w4 w5"
    assert blocks[1] == "2\n00:00:02,400 --> 00:00:03,160\nw6 w7"
    assert blocks[2] == "3\n00:00:10,000 --> 00:00:10,400\nlate"
    assert srt_time(3725.5) == "01:02:05,500"
```

- [ ] **Step 3: Chạy, xác nhận hỏng**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_packaging.py -q`
Expected: FAIL (`ModuleNotFoundError: engine.workers.packaging`).

- [ ] **Step 4: Cài đặt**

`backend/engine/workers/packaging.py`:

```python
from __future__ import annotations

import json
from pathlib import Path

from engine.adapters.claude import Out
from engine.core.budget import Usage
from engine.prompts import base_vars
from engine.workers.base import WorkerContext, WorkerResult, input_path, staging_dir
from engine.workers.env import WorkerEnv, dir_result
from engine.workers.narration import Word, load_words

TITLE_COUNT = 10
THUMB_COUNT = 5
HEADLINE_MAX = 40
TITLE_MAX = 100
ACCENTS = ["#F4B400", "#E4572E", "#2E86AB", "#1FA463", "#8E44AD"]


class Thumb(Out):
    headline: str
    object: str


class PackagingOut(Out):
    titles: list[str]
    thumbnails: list[Thumb]
    description: str
    tags: list[str]


def packaging_errors(pack: PackagingOut, objects: set[str]) -> list[str]:
    errors = []
    if len(pack.titles) != TITLE_COUNT:
        errors.append(f"exactly {TITLE_COUNT} titles are required, got {len(pack.titles)}")
    for n, title in enumerate(pack.titles, 1):
        if not title.strip() or len(title) > TITLE_MAX:
            errors.append(f"title {n} must be 1-{TITLE_MAX} characters")
    if len(pack.thumbnails) != THUMB_COUNT:
        errors.append(f"exactly {THUMB_COUNT} thumbnails are required, got {len(pack.thumbnails)}")
    for n, thumb in enumerate(pack.thumbnails, 1):
        if not thumb.headline.strip() or len(thumb.headline) > HEADLINE_MAX:
            errors.append(f"thumbnail {n}: headline is {len(thumb.headline)} characters; it must be 1-{HEADLINE_MAX}")
        if thumb.object not in objects:
            errors.append(f"thumbnail {n}: object '{thumb.object}' is not in the list")
    if not pack.tags:
        errors.append("at least one tag is required")
    if sum(len(t) for t in pack.tags) > 450:
        errors.append("tags are too long in total; keep them under 450 characters")
    if not pack.description.strip():
        errors.append("the description must not be empty")
    return errors


def timestamp(seconds: float) -> str:
    total = int(seconds)
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def full_description(text: str, chapters: list[dict], sources: list[dict]) -> str:
    parts = [text.strip()]
    if chapters:
        parts.append("Chapters\n" + "\n".join(f"{timestamp(c['start'])} {c['title']}" for c in chapters))
    if sources:
        parts.append("Sources\n" + "\n".join(f"- {s['title']}: {s['url']}" for s in sources))
    return "\n\n".join(parts)


def srt_time(seconds: float) -> str:
    ms = round(seconds * 1000)
    hours, ms = divmod(ms, 3_600_000)
    minutes, ms = divmod(ms, 60_000)
    secs, ms = divmod(ms, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def build_srt(words: list[Word], max_words: int = 6, gap: float = 0.6) -> str:
    cues: list[list[Word]] = []
    current: list[Word] = []
    for word in words:
        if current and (len(current) >= max_words or word.start - current[-1].end > gap):
            cues.append(current)
            current = []
        current.append(word)
    if current:
        cues.append(current)
    return "\n".join(
        f"{n}\n{srt_time(cue[0].start)} --> {srt_time(cue[-1].end)}\n{' '.join(w.word for w in cue)}\n"
        for n, cue in enumerate(cues, 1)
    )


def fluent_objects(style_dir: Path) -> list[str]:
    manifest = json.loads((Path(style_dir) / "assets" / "fluent" / "manifest.json").read_text(encoding="utf-8"))
    return [item["slug"] for item in manifest["objects"]]


class PackagingWorker:
    name = "packaging"

    def __init__(self, env: WorkerEnv) -> None:
        self.env = env

    def estimate(self, ctx: WorkerContext) -> list[Usage]:
        return self.env.estimate(ctx, "packaging")

    def run(self, ctx: WorkerContext) -> WorkerResult:
        env, fmt, style = self.env, ctx.format, ctx.profile.style
        script_md = input_path(ctx, "script", "script.md").read_text(encoding="utf-8")
        sources = json.loads(input_path(ctx, "script", "sources.json").read_text(encoding="utf-8"))
        episode_json = input_path(ctx, "scenes", "episode.json")
        chapters = json.loads(episode_json.read_text(encoding="utf-8")).get("chapters", [])
        voice_dir = input_path(ctx, "voice")
        words = load_words(input_path(ctx, "voice", "words.json"))
        objects = fluent_objects(env.style_dir(style))
        cc = env.call_context(ctx)
        variables = base_vars(ctx)
        pack = env.claude.structured(
            cc, "packaging", env.prompts.render(fmt, "system", **variables),
            env.prompts.render(fmt, "packaging", **variables, script=script_md, chapters=chapters, objects=objects),
            PackagingOut, check=lambda p: packaging_errors(p, set(objects)),
        )
        media = env.media(style, voice_dir)
        thumbnails = [{"headline": t.headline, "object": t.object, "accent": ACCENTS[n % len(ACCENTS)]}
                      for n, t in enumerate(pack.thumbnails)]
        with staging_dir(env.tmp_dir, "packaging") as out:
            for n, props in enumerate(thumbnails, 1):
                env.renderer.render_thumbnail(episode_json, media, props, out / f"thumb_{n}.png")
            data = {
                "titles": pack.titles,
                "thumbnails": thumbnails,
                "description": full_description(pack.description, chapters, sources),
                "tags": pack.tags,
            }
            (out / "packaging.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
            (out / "captions.srt").write_text(build_srt(words), encoding="utf-8")
        return dir_result(out, cc)
```

- [ ] **Step 5: Chạy test**

Run: `cd backend && .venv/Scripts/python -m pytest -q`
Expected: PASS toàn bộ.

- [ ] **Step 6: Commit**

```bash
git add backend/engine/workers/packaging.py packs/formats/explainer-long/prompts/packaging.md.j2 backend/tests/fixtures/claude/packaging.json backend/tests/test_packaging.py
git commit -m "feat(workers): packaging worker with titles, thumbnails, description and SRT"
```

---

### Task 12: IdeaWorker (`engine.ideas`)

**Files:**
- Create: `backend/engine/ideas.py`
- Create: `packs/ideas/idea.md.j2`
- Test: `backend/tests/test_ideas.py`

**Interfaces:**
- Consumes: `Video`, `FakeYouTube` (Task 6); `Post`, `FakeReddit` (Task 6); `CallContext`, `Out`, `FakeClaude` (Task 4); `PromptLibrary.render_idea` (Task 3); `Orchestrator.create_episode` (Task 3).
- Produces:
  - `Candidate(source: str, signal: str, title: str, url: str)`.
  - `outliers(videos: list[Video], ratio: float) -> list[tuple[Video, float]]` (video và bội số so với trung vị).
  - `collect(profile, youtube, reddit, warn: Callable[[str], None]) -> list[Candidate]`; `IdeaSourcesFailed(PermanentError)` khi mọi nguồn lỗi; `PermanentError` khi profile không có nguồn nào.
  - Schema `Idea(title: str, angles: list[str], score: int, why: str, evidence: list[str])`, `IdeaList(ideas: list[Idea])`.
  - `idea_errors(ideas: IdeaList, urls: set[str]) -> list[str]`.
  - `existing_titles(conn, channel_id) -> list[str]`.
  - `run_ideas(orch, claude, prompts, profile, youtube, reddit, *, dry: bool, limit: int | None = None, warn=print, pack_revision="unknown") -> tuple[list[Idea], CallContext]`.
  - `SYSTEM` (chuỗi system prompt), `MAX_CANDIDATES = 150`.

- [ ] **Step 1: Prompt**

`packs/ideas/idea.md.j2`:

```jinja
Propose new episode ideas for "{{ profile.name }}".

Niche: {{ profile.positioning.niche }}
Audience: {{ profile.positioning.audience }}
Tone: {{ profile.positioning.tone }}
Banned topics: {{ profile.positioning.banned_topics | join("; ") if profile.positioning.banned_topics else "none" }}
Title patterns: {{ profile.packaging.title_patterns | join("; ") if profile.packaging.title_patterns else "none" }}

Already made or proposed (do not repeat or closely copy):
{% for title in existing %}
- {{ title }}
{% else %}
- (none yet)
{% endfor %}

Demand signals (source | signal | title | url):
{% for c in candidates %}
- {{ c.source }} | {{ c.signal }} | {{ c.title }} | {{ c.url }}
{% endfor %}

Return JSON: ideas, at most {{ limit }} items, best first. Each idea:
- title: the working title.
- angles: exactly 3 alternative titles, following the title patterns where they fit.
- score: 0-100, expected US/UK demand times fit with this channel.
- why: 1-2 sentences.
- evidence: 1-5 URLs copied exactly from the signals above.
Skip banned topics and anything too close to an existing title.
```

- [ ] **Step 2: Viết test hỏng**

`backend/tests/test_ideas.py`:

```python
from __future__ import annotations

import pytest

from engine.adapters.claude import FakeClaude
from engine.adapters.reddit import FakeReddit, Post
from engine.adapters.youtube import FakeYouTube, Video
from engine.core.states import State
from engine.ideas import (
    IdeaList,
    IdeaSourcesFailed,
    collect,
    existing_titles,
    idea_errors,
    outliers,
    run_ideas,
)
from engine.prompts import PromptLibrary
from engine.settings import DEFAULT_ROOT
from engine.workers.base import PermanentError
from tests.factories import build_orchestrator, profile_dict


def _video(vid, views, title=None):
    return Video(vid, title or f"Video {vid}", views, "2026-11-01", "@Seed", f"https://www.youtube.com/watch?v={vid}")


SEED = [_video("a", 100), _video("b", 120), _video("c", 90), _video("d", 1000, "Every Dam Failure Explained")]
POST = Post("TIL school buses are yellow because of a 1939 meeting", "https://www.reddit.com/r/til/1", 5000, 300, "til")


def _profile(**sources):
    data = profile_dict()
    data["idea_sources"] = {"youtube_seed_channels": ["@Seed"], "subreddits": ["til"], "keywords": ["every state"],
                            **sources}
    data["packaging"] = {"thumbnail_template": "bold-object-label", "title_patterns": ["Every {X} Explained"]}
    return data


def _idea(title, score, url):
    return {"title": title, "angles": ["A", "B", "C"], "score": score, "why": "w", "evidence": [url]}


def test_outliers_use_the_channel_median():
    found = outliers(SEED, 3.0)
    assert [(v.id, round(x, 1)) for v, x in found] == [("d", 9.1)]
    assert outliers([], 3.0) == []
    assert outliers([_video("z", 0)], 3.0) == []


def test_collect_reads_every_source_and_survives_one_failure(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock, profiles=[_profile()])
    profile = orch.config.profiles["test-channel"]
    youtube = FakeYouTube(uploads={"@Seed": SEED}, fail={"every state"})
    warnings = []
    found = collect(profile, youtube, FakeReddit(posts={"til": [POST]}), warnings.append)
    assert [(c.source, c.url) for c in found] == [
        ("youtube:@Seed", "https://www.youtube.com/watch?v=d"),
        ("reddit:r/til", "https://www.reddit.com/r/til/1"),
    ]
    assert found[0].signal.startswith("1,000 views, 9.1x")
    assert len(warnings) == 1 and "every state" in warnings[0]
    with pytest.raises(IdeaSourcesFailed):
        collect(profile, FakeYouTube(fail={"@Seed", "every state"}), FakeReddit(fail={"til"}), warnings.append)


def test_profile_without_sources_is_an_error(conn, tmp_path, clock):
    data = profile_dict()
    orch = build_orchestrator(conn, tmp_path, clock, profiles=[data])
    with pytest.raises(PermanentError, match="idea_sources"):
        collect(orch.config.profiles["test-channel"], FakeYouTube(), FakeReddit(), print)


def test_run_ideas_creates_episodes_sorted_by_score(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock, profiles=[_profile(keywords=[])])
    orch.create_episode("test-channel", "Every Bridge Collapse Explained", {"title": "x"})
    profile = orch.config.profiles["test-channel"]
    claude = FakeClaude(responses={"idea": [{"ideas": [
        _idea("Every Dam Failure Explained", 70, "https://www.youtube.com/watch?v=d"),
        _idea("Every School Bus Rule, Explained", 90, "https://www.reddit.com/r/til/1"),
        _idea("every bridge collapse explained", 99, "https://www.reddit.com/r/til/1"),
    ]}]})
    ideas, cc = run_ideas(orch, claude, PromptLibrary(DEFAULT_ROOT), profile, FakeYouTube(uploads={"@Seed": SEED}),
                          FakeReddit(posts={"til": [POST]}), dry=False, limit=5)
    assert [i.title for i in ideas] == ["Every School Bus Rule, Explained", "Every Dam Failure Explained"]
    titles = existing_titles(conn, "test-channel")
    assert titles == ["Every Bridge Collapse Explained", "Every School Bus Rule, Explained", "Every Dam Failure Explained"]
    prompt = claude.prompts_for("idea")[0]
    assert "Every Bridge Collapse Explained" in prompt and "9.1x" in prompt and "Every {X} Explained" in prompt
    row = conn.execute("SELECT id, state FROM episodes WHERE title = ?", ("Every Dam Failure Explained",)).fetchone()
    assert row["state"] == State.IDEA_PROPOSED
    topic = orch.artifacts.latest(row["id"], "topic").path.read_text(encoding="utf-8")
    assert '"source": "ideas"' in topic and "watch?v=d" in topic
    assert cc.tally.lines


def test_dry_run_creates_nothing_and_limit_applies(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock, profiles=[_profile(keywords=[])])
    claude = FakeClaude(responses={"idea": [{"ideas": [
        _idea("One", 50, "https://www.reddit.com/r/til/1"), _idea("Two", 60, "https://www.reddit.com/r/til/1")]}]})
    ideas, _ = run_ideas(orch, claude, PromptLibrary(DEFAULT_ROOT), orch.config.profiles["test-channel"],
                         FakeYouTube(uploads={"@Seed": SEED}), FakeReddit(posts={"til": [POST]}), dry=True, limit=1)
    assert [i.title for i in ideas] == ["Two"]
    assert existing_titles(conn, "test-channel") == []


def test_idea_errors():
    urls = {"https://u/1"}
    good = IdeaList.model_validate({"ideas": [_idea("T", 50, "https://u/1")]})
    assert idea_errors(good, urls) == []
    bad = IdeaList.model_validate({"ideas": [{"title": "T", "angles": ["A"], "score": 150, "why": "w",
                                              "evidence": ["https://made.up"]}]})
    errors = idea_errors(bad, urls)
    assert any("3 angles" in e for e in errors)
    assert any("0-100" in e for e in errors)
    assert any("made.up" in e for e in errors)
    assert idea_errors(IdeaList.model_validate({"ideas": []}), urls) == ["propose at least one idea"]
```

- [ ] **Step 3: Chạy, xác nhận hỏng**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_ideas.py -q`
Expected: FAIL (`ModuleNotFoundError: engine.ideas`).

- [ ] **Step 4: Cài đặt**

`backend/engine/ideas.py`:

```python
from __future__ import annotations

import sqlite3
import statistics
from collections.abc import Callable
from dataclasses import dataclass

from engine.adapters.claude import CallContext, ClaudeBase, Out
from engine.adapters.youtube import Video
from engine.config.schemas import ChannelProfile
from engine.prompts import PromptLibrary
from engine.workers.base import PermanentError, TransientError

MAX_CANDIDATES = 150
SYSTEM = (
    "You are the content strategist of a faceless YouTube explainer channel for a US/UK audience. "
    "You pick topics with proven demand and a clear, honest angle. "
    "When asked for JSON, answer with JSON that matches the schema exactly and nothing else."
)


class IdeaSourcesFailed(PermanentError):
    """Every configured idea source failed."""


@dataclass(frozen=True)
class Candidate:
    source: str
    signal: str
    title: str
    url: str


class Idea(Out):
    title: str
    angles: list[str]
    score: int
    why: str
    evidence: list[str]


class IdeaList(Out):
    ideas: list[Idea]


def outliers(videos: list[Video], ratio: float) -> list[tuple[Video, float]]:
    """Videos with at least `ratio` times the channel's median views, with their multiple."""
    if not videos:
        return []
    median = statistics.median(v.views for v in videos)
    if median <= 0:
        return []
    return [(v, v.views / median) for v in videos if v.views >= ratio * median]


def collect(profile: ChannelProfile, youtube, reddit, warn: Callable[[str], None]) -> list[Candidate]:
    sources = profile.idea_sources
    jobs = ([("youtube channel", h) for h in sources.youtube_seed_channels]
            + [("reddit", s) for s in sources.subreddits]
            + [("youtube search", k) for k in sources.keywords])
    if not jobs:
        raise PermanentError(f"channel '{profile.id}' has no idea_sources")
    candidates: list[Candidate] = []
    succeeded = 0
    for kind, name in jobs:
        try:
            if kind == "youtube channel":
                for video, multiple in outliers(youtube.channel_uploads(name, 50), profile.ideas.outlier_ratio):
                    candidates.append(Candidate(f"youtube:{name}",
                                                f"{video.views:,} views, {multiple:.1f}x channel median",
                                                video.title, video.url))
            elif kind == "reddit":
                for post in reddit.top(name, "week", 25):
                    candidates.append(Candidate(f"reddit:r/{name}",
                                                f"{post.score:,} upvotes, {post.comments:,} comments",
                                                post.title, post.url))
            else:
                for video in youtube.search(name, 25):
                    candidates.append(Candidate(f"search:{name}", f"{video.views:,} views", video.title, video.url))
            succeeded += 1
        except (TransientError, PermanentError) as exc:
            warn(f"WARNING: {kind} '{name}' failed: {exc}")
    if succeeded == 0:
        raise IdeaSourcesFailed("every idea source failed")
    return candidates


def idea_errors(ideas: IdeaList, urls: set[str]) -> list[str]:
    if not ideas.ideas:
        return ["propose at least one idea"]
    errors = []
    for n, idea in enumerate(ideas.ideas, 1):
        if len(idea.angles) != 3:
            errors.append(f"idea {n}: exactly 3 angles are required")
        if not 0 <= idea.score <= 100:
            errors.append(f"idea {n}: score must be 0-100")
        if not idea.evidence:
            errors.append(f"idea {n}: at least one evidence URL is required")
        unknown = [u for u in idea.evidence if u not in urls]
        if unknown:
            errors.append(f"idea {n}: evidence must be copied from the signals; not found: {', '.join(unknown[:3])}")
    return errors


def existing_titles(conn: sqlite3.Connection, channel_id: str) -> list[str]:
    rows = conn.execute(
        "SELECT title FROM episodes WHERE channel_id = ? ORDER BY created_at, rowid", (channel_id,)
    ).fetchall()
    return [row["title"] for row in rows]


def run_ideas(orch, claude: ClaudeBase, prompts: PromptLibrary, profile: ChannelProfile, youtube, reddit,
              *, dry: bool, limit: int | None = None, warn: Callable[[str], None] = print,
              pack_revision: str = "unknown") -> tuple[list[Idea], CallContext]:
    limit = limit or profile.ideas.per_run
    candidates = collect(profile, youtube, reddit, warn)[:MAX_CANDIDATES]
    if not candidates:
        raise PermanentError("the idea sources returned no candidates (no outliers, posts or search results)")
    existing = existing_titles(orch.conn, profile.id)
    cc = CallContext(overrides=dict(profile.models))
    urls = {c.url for c in candidates}
    result = claude.structured(
        cc, "idea", SYSTEM,
        prompts.render_idea(profile=profile, candidates=candidates, existing=existing, limit=limit),
        IdeaList, check=lambda r: idea_errors(r, urls),
    )
    seen = {title.casefold() for title in existing}
    ideas: list[Idea] = []
    for idea in sorted(result.ideas, key=lambda i: -i.score):
        if idea.title.casefold() in seen:
            continue
        seen.add(idea.title.casefold())
        ideas.append(idea)
    ideas = ideas[:limit]
    if not dry:
        for idea in ideas:
            topic = {"title": idea.title, "angles": idea.angles, "score": idea.score, "why": idea.why,
                     "evidence": idea.evidence, "source": "ideas"}
            orch.create_episode(profile.id, idea.title, topic, pack_revision=pack_revision)
    return ideas, cc
```

- [ ] **Step 5: Chạy test**

Run: `cd backend && .venv/Scripts/python -m pytest -q`
Expected: PASS toàn bộ.

- [ ] **Step 6: Commit**

```bash
git add backend/engine/ideas.py packs/ideas backend/tests/test_ideas.py
git commit -m "feat(engine): idea worker from YouTube outliers, Reddit and search"
```

---

### Task 13: Đăng ký worker và CLI

**Files:**
- Create: `backend/engine/workers/registry.py`
- Modify: `backend/engine/settings.py` (`load_env`)
- Modify: `backend/engine/cli.py` (viết lại)
- Modify: `backend/tests/test_cli.py` (thêm `--fake-workers` cho các test dùng cây cấu hình tạm)
- Test: `backend/tests/test_registry_cli.py`

**Interfaces:**
- Consumes: mọi worker (Task 7–11), `run_ideas` (Task 12), adapter (Task 4–6), `CostLedger`/`Pricing` (Task 2).
- Produces:
  - `load_env(root: Path) -> None` — đọc `<root>/.env` (`KEY=VALUE`, bỏ dòng trống/`#`, bỏ tiền tố `export `, bỏ nháy) vào `os.environ` bằng `setdefault`.
  - `MODES = ("real", "dry", "dry-render")`; `real_claude(models) -> ClaudeClient` (`PermanentError` khi thiếu `ANTHROPIC_API_KEY`); `build_env(settings, mode, *, claude=None, renderer=None) -> WorkerEnv`; `build_workers(settings, mode, *, claude=None, renderer=None) -> dict[str, Worker]` với khóa `script, voice, scenes, render, shorts, packaging, upload` (`upload` là `FakeWorker("upload", ".json")`).
  - Fixture của chế độ dry: `<root>/backend/tests/fixtures/claude`.
  - CLI:
    - `engine dry-run --channel C [--title T] [--storage S] [--render] [--fake-workers]` — mặc định dùng worker mới (`dry`, hoặc `dry-render` với `--render`) và format `explainer-test`; duyệt mọi cổng với `decided_by="dry-run"`; mã 0 khi tới `UPLOADED_PRIVATE`.
    - `engine run-episode --channel C --title T [--format F] [--storage S]` — chế độ `real`, tự duyệt cổng topic và script, dừng ở `FINAL_REVIEW` (mã 0 khi tới đó).
    - `engine ideas <channel> [--dry] [--limit N] [--storage S]`.
    - `engine smoke claude`.
    - `engine costs <episode> [--storage S]`.
    - Hàm module `_idea_sources() -> (youtube, reddit)` và `_claude(settings)` để test thay thế.

- [ ] **Step 1: Sửa test CLI cũ**

Trong `backend/tests/test_cli.py`, thêm `"--fake-workers"` vào danh sách tham số của ba test dùng `make_config_tree`: `test_dry_run_reaches_uploaded_private`, `test_dry_run_recovers_jobs_left_running` (biến `argv`), `test_dry_run_unknown_channel`. Không sửa test nào khác.

- [ ] **Step 2: Viết test hỏng**

`backend/tests/test_registry_cli.py`:

```python
from __future__ import annotations

import json
import os

import pytest

from engine.adapters.claude import ClaudeClient, FakeClaude
from engine.adapters.reddit import FakeReddit, Post
from engine.adapters.remotion import FakeRenderer, RemotionRenderer
from engine.adapters.youtube import FakeYouTube, Video
from engine.cli import main
from engine.core.costs import CostLedger, Pricing
from engine.core.db import open_db
from engine.settings import DEFAULT_ROOT, load_env, load_settings
from engine.workers.base import CostLine, PermanentError
from engine.workers.registry import build_env, build_workers
from tests.factories import NOW


def test_build_workers_dry_uses_fakes(tmp_path):
    settings = load_settings(DEFAULT_ROOT, tmp_path)
    workers = build_workers(settings, "dry")
    assert sorted(workers) == ["packaging", "render", "scenes", "script", "shorts", "upload", "voice"]
    env = build_env(settings, "dry")
    assert isinstance(env.claude, FakeClaude) and isinstance(env.renderer, FakeRenderer)
    assert isinstance(build_env(settings, "dry-render").renderer, RemotionRenderer)
    with pytest.raises(ValueError, match="mode"):
        build_env(settings, "wet")


def test_real_mode_needs_the_api_key(tmp_path, monkeypatch):
    settings = load_settings(DEFAULT_ROOT, tmp_path)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(PermanentError, match="ANTHROPIC_API_KEY"):
        build_env(settings, "real")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-real")
    assert isinstance(build_env(settings, "real").claude, ClaudeClient)


def test_load_env_reads_without_overriding(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text('# c\nexport A_TEST_KEY="one"\nB_TEST_KEY=two\n\nbad line\n', encoding="utf-8")
    monkeypatch.delenv("A_TEST_KEY", raising=False)
    monkeypatch.setenv("B_TEST_KEY", "kept")
    load_env(tmp_path)
    assert os.environ["A_TEST_KEY"] == "one" and os.environ["B_TEST_KEY"] == "kept"
    monkeypatch.delenv("A_TEST_KEY")
    load_env(tmp_path / "nowhere")


def test_dry_run_runs_every_new_worker(tmp_path, capsys):
    assert main(["dry-run", "--channel", "example-channel", "--storage", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "Final state: UPLOADED_PRIVATE" in out
    episode_dir = next((tmp_path / "episodes" / "example-channel").iterdir())
    expected = {
        "script.v1": ["factcheck.json", "manifest.json", "script.md", "sources.json"],
        "voice.v1": ["manifest.json", "narration.wav", "words.json"],
        "scenes.v1": ["contact-sheet.png", "episode.json", "manifest.json", "missing.json"],
        "render.v1": ["long.mp4", "manifest.json"],
        "shorts.v1": ["manifest.json", "picks.json", "short_1.mp4", "short_2.mp4", "short_3.mp4"],
        "packaging.v1": ["captions.srt", "manifest.json", "packaging.json"] + [f"thumb_{n}.png" for n in range(1, 6)],
    }
    for name, files in expected.items():
        assert sorted(p.name for p in (episode_dir / name).iterdir()) == files, name
    assert "script" in out and "fake" in out and "Total:" in out
    assert list((tmp_path / "tmp").iterdir()) == []


def test_costs_command(tmp_path, capsys):
    settings = load_settings(DEFAULT_ROOT, tmp_path)
    conn = open_db(settings.db_path)
    from engine.core.episodes import EpisodeRepo

    ep = EpisodeRepo(conn).create("example-channel", "explainer-test", "T", "rev", NOW)
    CostLedger(conn, Pricing.load()).record(ep.id, "script", [CostLine("claude-opus-5-5", 1_000_000, 0)], NOW)
    conn.close()
    assert main(["costs", ep.id, "--storage", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "claude-opus-5-5" in out and "Total: $4.0000" in out
    assert main(["costs", "missing", "--storage", str(tmp_path)]) == 0
    assert "No costs recorded" in capsys.readouterr().out


def test_ideas_command_dry(tmp_path, capsys, monkeypatch):
    seed = [Video("a", "A", 10, "", "@AverdictYt", "https://www.youtube.com/watch?v=a"),
            Video("b", "B", 11, "", "@AverdictYt", "https://www.youtube.com/watch?v=b"),
            Video("c", "Every Dam Explained", 500, "", "@AverdictYt", "https://www.youtube.com/watch?v=c")]
    monkeypatch.setattr("engine.cli._idea_sources", lambda: (
        FakeYouTube(uploads={"@AverdictYt": seed}, fail={"@InkFrameYT", "written in blood", "every state"}),
        FakeReddit(posts={"todayilearned": [Post("TIL", "https://www.reddit.com/r/til/9", 1, 1, "todayilearned")]},
                   fail={"CatastrophicFailure"}),
    ))
    idea = {"title": "Every Dam Failure Explained", "angles": ["a", "b", "c"], "score": 88, "why": "w",
            "evidence": ["https://www.youtube.com/watch?v=c"]}
    monkeypatch.setattr("engine.cli._claude", lambda settings: FakeClaude(responses={"idea": [{"ideas": [idea]}]}))
    assert main(["ideas", "example-channel", "--dry", "--storage", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "88  Every Dam Failure Explained" in out and "watch?v=c" in out and "USD" in out
    conn = open_db(tmp_path / "app.sqlite3")
    assert conn.execute("SELECT COUNT(*) FROM episodes").fetchone()[0] == 0


def test_ideas_command_fails_when_every_source_fails(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr("engine.cli._idea_sources", lambda: (
        FakeYouTube(fail={"@AverdictYt", "@InkFrameYT", "written in blood", "every state"}),
        FakeReddit(fail={"todayilearned", "CatastrophicFailure"})))
    monkeypatch.setattr("engine.cli._claude", lambda settings: FakeClaude())
    assert main(["ideas", "example-channel", "--dry", "--storage", str(tmp_path)]) == 1
    assert "every idea source failed" in capsys.readouterr().err


def test_smoke_and_run_episode_without_key_exit_2(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr("engine.cli.load_env", lambda root: None)
    assert main(["smoke", "claude"]) == 2
    assert main(["run-episode", "--channel", "example-channel", "--title", "T", "--storage", str(tmp_path)]) == 2
    assert "ANTHROPIC_API_KEY" in capsys.readouterr().err
```

- [ ] **Step 3: Chạy, xác nhận hỏng**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_registry_cli.py -q`
Expected: FAIL (`ModuleNotFoundError: engine.workers.registry`).

- [ ] **Step 4: Cài đặt**

`backend/engine/settings.py` — thêm hàm:

```python
def load_env(root: Path) -> None:
    """Read KEY=VALUE lines from <root>/.env into os.environ; never overrides variables already set."""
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
            os.environ.setdefault(key, value)
```

`backend/engine/workers/registry.py`:

```python
from __future__ import annotations

import os

from engine.adapters.claude import ClaudeBase, ClaudeClient, FakeClaude
from engine.adapters.remotion import FakeRenderer, RemotionRenderer, Renderer
from engine.config.models import ModelTable
from engine.prompts import PromptLibrary
from engine.settings import Settings
from engine.workers.base import PermanentError, Worker
from engine.workers.env import WorkerEnv
from engine.workers.fakes import FakeWorker
from engine.workers.packaging import PackagingWorker
from engine.workers.render import RenderWorker
from engine.workers.scenes import SceneWorker
from engine.workers.script import ScriptWorker
from engine.workers.shorts import ShortsWorker
from engine.workers.voice import VoiceWorker

MODES = ("real", "dry", "dry-render")


def real_claude(models: ModelTable) -> ClaudeClient:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise PermanentError("ANTHROPIC_API_KEY is not set (add it to .env at the repo root)")
    import anthropic

    return ClaudeClient(anthropic.Anthropic(), models)


def build_env(settings: Settings, mode: str, *, claude: ClaudeBase | None = None,
              renderer: Renderer | None = None) -> WorkerEnv:
    if mode not in MODES:
        raise ValueError(f"unknown worker mode '{mode}'; use one of {MODES}")
    models = ModelTable.load()
    if claude is None:
        claude = real_claude(models) if mode == "real" else FakeClaude(
            settings.root / "backend" / "tests" / "fixtures" / "claude")
    if renderer is None:
        renderer = FakeRenderer() if mode == "dry" else RemotionRenderer(settings.studio_dir, settings.tmp_dir)
    return WorkerEnv(claude=claude, prompts=PromptLibrary(settings.root), models=models, renderer=renderer,
                     tmp_dir=settings.tmp_dir, episodes_dir=settings.episodes_dir, studio_dir=settings.studio_dir)


def build_workers(settings: Settings, mode: str, *, claude: ClaudeBase | None = None,
                  renderer: Renderer | None = None) -> dict[str, Worker]:
    env = build_env(settings, mode, claude=claude, renderer=renderer)
    return {
        "script": ScriptWorker(env),
        "voice": VoiceWorker(env),
        "scenes": SceneWorker(env),
        "render": RenderWorker(env),
        "shorts": ShortsWorker(env),
        "packaging": PackagingWorker(env),
        "upload": FakeWorker("upload", ".json"),  # sub-project 5
    }
```

`backend/engine/cli.py` — thay toàn bộ file:

```python
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from engine.config.loader import ConfigError, ConfigSet, load_config
from engine.core.audit import list_events
from engine.core.costs import CostLedger, Pricing
from engine.core.db import open_db
from engine.core.states import State
from engine.orchestrator import Orchestrator
from engine.settings import DEFAULT_ROOT, Settings, load_env, load_settings, repo_revision
from engine.workers.base import PermanentError, TransientError
from engine.workers.fakes import fake_workers

MAX_APPROVAL_ROUNDS = 10
DRY_FORMAT = "explainer-test"
ARTIFACT_KINDS = ("script", "voice", "scenes", "render", "shorts", "packaging")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="engine", description="Video engine command line")
    parser.add_argument("--root", type=Path, default=None, help="repo root (default: this checkout)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("validate", help="load and check every profile and pack")

    dry = sub.add_parser("dry-run", help="run one episode end to end without calling Claude")
    dry.add_argument("--channel", required=True)
    dry.add_argument("--title", default="Dry run episode")
    dry.add_argument("--storage", type=Path, default=None, help="storage folder (default: <root>/storage/dry-run)")
    dry.add_argument("--render", action="store_true", help="render real video with Remotion")
    dry.add_argument("--fake-workers", action="store_true", help="use the one-file fake workers (no prompts needed)")

    run = sub.add_parser("run-episode", help="run one episode with real Claude up to the final review")
    run.add_argument("--channel", required=True)
    run.add_argument("--title", required=True)
    run.add_argument("--format", default=None, help="long format id (default: the channel's)")
    run.add_argument("--storage", type=Path, default=None)

    ideas = sub.add_parser("ideas", help="propose episode ideas from YouTube, Reddit and Claude")
    ideas.add_argument("channel")
    ideas.add_argument("--dry", action="store_true", help="print the ideas without creating episodes")
    ideas.add_argument("--limit", type=int, default=None)
    ideas.add_argument("--storage", type=Path, default=None)

    smoke = sub.add_parser("smoke", help="one cheap real call to check a connection")
    smoke.add_argument("target", choices=["claude"])

    costs = sub.add_parser("costs", help="token and USD cost of an episode, by worker")
    costs.add_argument("episode")
    costs.add_argument("--storage", type=Path, default=None)
    return parser


def _idea_sources():
    from engine.adapters.reddit import RedditTop
    from engine.adapters.youtube import YouTubeSearch

    return YouTubeSearch(os.environ.get("YOUTUBE_API_KEY")), RedditTop()


def _claude(settings: Settings):
    from engine.config.models import ModelTable
    from engine.workers.registry import real_claude

    return real_claude(ModelTable.load())


def _print_costs(conn, episode_id: str) -> None:
    rows = CostLedger(conn, Pricing.load()).by_worker(episode_id)
    if not rows:
        print("No costs recorded.")
        return
    print(f"{'worker':<10} {'model':<18} {'input':>9} {'output':>8} {'cache_r':>9} {'cache_w':>8} {'search':>6} {'usd':>9}")
    for r in rows:
        print(f"{r['worker']:<10} {r['model']:<18} {r['input_tokens']:>9} {r['output_tokens']:>8} "
              f"{r['cache_read_tokens']:>9} {r['cache_write_tokens']:>8} {r['web_searches']:>6} {r['usd']:>9.4f}")
    print(f"Total: ${sum(r['usd'] for r in rows):.4f}")


def _run_episode(root: Path, config: ConfigSet, args: argparse.Namespace, settings: Settings, workers: dict,
                 format_id: str | None, approve_final: bool, decided_by: str) -> int:
    conn = open_db(settings.db_path)
    try:
        orch = Orchestrator(conn, config, settings.episodes_dir, workers, tmp_dir=settings.tmp_dir)
        orch.startup()
        episode = orch.create_episode(
            args.channel, args.title, {"title": args.title, "source": decided_by},
            pack_revision=repo_revision(root), format_id=format_id,
        )
        for _ in range(MAX_APPROVAL_ROUNDS):
            orch.run_until_idle()
            pending = orch.pending_approval(episode.id)
            if pending is None or (str(pending.gate) == "final" and not approve_final):
                break
            orch.decide(pending.id, approve=True, expected_hash=pending.payload_hash, decided_by=decided_by)
        for event in list_events(conn, target_id=episode.id):
            if event["event_type"] == "episode.state":
                print(f"{event['payload']['from']} -> {event['payload']['to']}")
        final = orch.episode(episode.id)
        print(f"Episode id: {episode.id}")
        print(f"Final state: {final.state}")
        if final.state in (State.FAILED, State.BLOCKED):
            print(f"Note: {final.status_note}")
        for kind in ARTIFACT_KINDS:
            artifact = orch.artifacts.latest(episode.id, kind)
            if artifact is not None:
                print(f"{kind}: {artifact.path}")
        _print_costs(conn, episode.id)
        target = State.UPLOADED_PRIVATE if approve_final else State.FINAL_REVIEW
        return 0 if final.state == target else 1
    finally:
        conn.close()


def _dry_run(root: Path, config: ConfigSet, args: argparse.Namespace) -> int:
    from engine.workers.registry import build_workers

    if args.channel not in config.profiles:
        print(f"unknown channel '{args.channel}'; known: {sorted(config.profiles)}", file=sys.stderr)
        return 2
    settings = load_settings(root, args.storage or root / "storage" / "dry-run")
    if args.fake_workers:
        return _run_episode(root, config, args, settings, fake_workers(), None, True, "dry-run")
    if DRY_FORMAT not in config.formats:
        print(f"format '{DRY_FORMAT}' is missing; use --fake-workers", file=sys.stderr)
        return 2
    workers = build_workers(settings, "dry-render" if args.render else "dry")
    return _run_episode(root, config, args, settings, workers, DRY_FORMAT, True, "dry-run")


def _run_real(root: Path, config: ConfigSet, args: argparse.Namespace) -> int:
    from engine.workers.registry import build_workers

    if args.channel not in config.profiles:
        print(f"unknown channel '{args.channel}'; known: {sorted(config.profiles)}", file=sys.stderr)
        return 2
    settings = load_settings(root, args.storage)
    try:
        workers = build_workers(settings, "real")
    except PermanentError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    return _run_episode(root, config, args, settings, workers, args.format, False, "run-episode")


def _ideas(root: Path, config: ConfigSet, args: argparse.Namespace) -> int:
    from engine.ideas import run_ideas
    from engine.prompts import PromptLibrary

    profile = config.profiles.get(args.channel)
    if profile is None:
        print(f"unknown channel '{args.channel}'; known: {sorted(config.profiles)}", file=sys.stderr)
        return 2
    settings = load_settings(root, args.storage)
    try:
        claude = _claude(settings)
    except PermanentError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    youtube, reddit = _idea_sources()
    conn = open_db(settings.db_path)
    try:
        orch = Orchestrator(conn, config, settings.episodes_dir, {}, tmp_dir=settings.tmp_dir)
        try:
            ideas, cc = run_ideas(orch, claude, PromptLibrary(root), profile, youtube, reddit,
                                  dry=args.dry, limit=args.limit,
                                  warn=lambda m: print(m, file=sys.stderr), pack_revision=repo_revision(root))
        except (PermanentError, TransientError) as exc:
            print(f"IDEAS FAILED: {exc}", file=sys.stderr)
            return 1
    finally:
        conn.close()
    for idea in ideas:
        print(f"{idea.score:>3}  {idea.title}")
        for angle in idea.angles:
            print(f"       - {angle}")
        print(f"       why: {idea.why}")
        print(f"       evidence: {', '.join(idea.evidence)}")
    pricing = Pricing.load()
    tokens = sum(line.input_tokens + line.output_tokens for line in cc.tally.lines)
    usd = sum(pricing.usd(line) for line in cc.tally.lines)
    print(f"{len(ideas)} idea(s){' (dry run, nothing created)' if args.dry else ' created'}; "
          f"tokens {tokens}, USD {usd:.4f}")
    return 0


def _smoke(root: Path) -> int:
    from engine.adapters.claude import CallContext

    try:
        claude = _claude(load_settings(root))
    except PermanentError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    cc = CallContext()
    try:
        reply = claude.text(cc, "smoke", "You are a connection check. Follow the instruction exactly.",
                            "Reply with the single word: ok")
    except (PermanentError, TransientError) as exc:
        print(f"SMOKE FAILED: {exc}", file=sys.stderr)
        return 1
    pricing = Pricing.load()
    line = cc.tally.lines[-1]
    print(f"Reply: {reply}")
    print(f"Model: {line.model}")
    print(f"Tokens: input {line.input_tokens}, output {line.output_tokens}")
    print(f"USD: {sum(pricing.usd(x) for x in cc.tally.lines):.6f}")
    return 0


def _costs(root: Path, args: argparse.Namespace) -> int:
    settings = load_settings(root, args.storage)
    conn = open_db(settings.db_path)
    try:
        _print_costs(conn, args.episode)
    finally:
        conn.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    root = (args.root or DEFAULT_ROOT).resolve()
    load_env(root)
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
    if args.command == "dry-run":
        return _dry_run(root, config, args)
    if args.command == "run-episode":
        return _run_real(root, config, args)
    if args.command == "ideas":
        return _ideas(root, config, args)
    if args.command == "smoke":
        return _smoke(root)
    return _costs(root, args)


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 5: Chạy test**

Run: `cd backend && .venv/Scripts/python -m pytest -q`
Expected: PASS toàn bộ (gồm `test_repo_example_channel_dry_run` giờ chạy qua worker mới).

- [ ] **Step 6: Chạy thử dry run bằng tay**

Run: `cd backend && .venv/Scripts/python -m engine.cli dry-run --channel example-channel --storage ../storage/dry-run-check`
Expected: in ra các chuyển trạng thái, `Final state: UPLOADED_PRIVATE`, đường dẫn từng sản phẩm, bảng chi phí model `fake`, xong trong vài giây. Sau đó xóa `storage/dry-run-check` (thư mục `storage/` đã bị git bỏ qua).

- [ ] **Step 7: Commit**

```bash
git add backend/engine/settings.py backend/engine/workers/registry.py backend/engine/cli.py backend/tests/test_cli.py backend/tests/test_registry_cli.py
git commit -m "feat(cli): worker registry, dry-run with new workers, run-episode, ideas, smoke and costs"
```

---

### Task 14: README backend và `.env.example`

**Files:**
- Create: `backend/README.md`
- Create: `.env.example`

**Interfaces:**
- Consumes: các lệnh CLI của Task 13.
- Produces: tài liệu; không có code.

- [ ] **Step 1: Viết `.env.example`**

```dotenv
# Copy to .env (never commit .env). The engine reads it at start-up.
# Anthropic API key: https://console.anthropic.com/settings/keys
ANTHROPIC_API_KEY=
# YouTube Data API v3 key (read-only, for `engine ideas`). See backend/README.md.
YOUTUBE_API_KEY=
```

- [ ] **Step 2: Viết `backend/README.md`**

```markdown
# Video engine backend

Python engine that moves each episode through the pipeline: idea → script → voice → scenes → render → shorts → packaging → final review. Workers call Claude (Anthropic API), the Remotion studio in `../studio`, and read-only YouTube/Reddit data.

## Setup

1. Python 3.12: `python -m venv .venv` then `.venv/Scripts/pip install -e .` (add `pytest` for tests).
2. Studio: `cd ../studio && npm install` (rendering needs Node.js on PATH).
3. Keys: copy `../.env.example` to `../.env` and fill it in. `.env` is git-ignored. The engine never prints or logs keys.
   - `ANTHROPIC_API_KEY`: create one at console.anthropic.com → Settings → API keys.
   - `YOUTUBE_API_KEY`: Google Cloud Console → create a project → APIs & Services → Library → enable "YouTube Data API v3" → Credentials → Create credentials → API key. Restrict it to the YouTube Data API v3. The free quota (10,000 units a day) covers several `engine ideas` runs.

## Commands

Run from `backend/` with `.venv/Scripts/python -m engine.cli <command>`:

| Command | What it does | Costs money |
|---|---|---|
| `validate` | Loads every profile and pack | no |
| `dry-run --channel example-channel` | Whole pipeline with canned Claude answers and fake renders, a few seconds | no |
| `dry-run --channel example-channel --render` | Same, but renders real video (about 2.5 minutes long plus 3 Shorts; takes several minutes) | no |
| `smoke claude` | One tiny Haiku call; prints tokens and USD | under $0.001 |
| `ideas example-channel --dry` | Collects YouTube outliers, Reddit top posts and search results, asks Claude for ideas, prints them | a few cents |
| `ideas example-channel` | Same, and creates the ideas as episodes waiting at the topic gate | a few cents |
| `run-episode --channel example-channel --title "..." --format explainer-test` | Real Claude episode, approving topic and script gates automatically, stopping at the final review | roughly $1–3 for explainer-test |
| `costs <episode id>` | Tokens and USD per worker | no |

Storage defaults to `../storage` (`ENGINE_STORAGE_DIR` or `--storage` override it). Every artifact is a folder `storage/episodes/<channel>/<episode>/<kind>.v<n>/` with a `manifest.json`. When Claude's output still fails its checks after two repairs, the raw output is saved in `storage/episodes/<channel>/<episode>/failed/`.

## Configuration

- `engine/config/models.yaml`: model, effort and token estimate per Claude task. A profile overrides with `models: {script: claude-sonnet-5-5}`.
- `engine/config/pricing.yaml`: USD per 1M tokens; edit when prices change. Budgets stay in tokens (`budgets.claude_tokens_per_episode`).
- Prompts: `../packs/formats/<format>/prompts/*.md.j2` and `../packs/ideas/idea.md.j2` (Jinja2; a missing variable is an error).

## Tests

`.venv/Scripts/python -m pytest -q` — no test touches the network.
```

- [ ] **Step 3: Kiểm tra lệnh validate vẫn chạy**

Run: `cd backend && .venv/Scripts/python -m engine.cli validate`
Expected: `OK: 1 channel(s), 3 format(s), 1 style(s)`.

- [ ] **Step 4: Commit**

```bash
git add backend/README.md .env.example
git commit -m "docs(backend): setup, keys and commands for the Claude pipeline"
```

---

### Task 15: Nghiệm thu (controller làm, không giao subagent)

Task này cần khóa của người dùng và chạy thật; controller tự làm sau khi review tổng. Không có code mới, trừ ghi chú kết quả.

- [ ] **Step 1: Toàn bộ test**

Run: `cd backend && .venv/Scripts/python -m pytest -q` và `cd studio && npm test && npm run typecheck`
Expected: tất cả PASS.

- [ ] **Step 2: Dry run có render thật**

Run (foreground, timeout 600000): `cd backend && .venv/Scripts/python -m engine.cli dry-run --channel example-channel --render --storage ../storage/dry-render`
Expected: `Final state: UPLOADED_PRIVATE`; mở được `render.v1/long.mp4` và `shorts.v1/short_1.mp4`. Nếu quá 10 phút, chạy lại với `run_in_background` và chờ thông báo.

- [ ] **Step 3: Smoke với Claude thật** (cần `ANTHROPIC_API_KEY` trong `.env`, người dùng tự điền)

Run: `cd backend && .venv/Scripts/python -m engine.cli smoke claude`
Expected: `Reply: ok`, token và USD.

- [ ] **Step 4: Ý tưởng với API thật** (cần thêm `YOUTUBE_API_KEY`)

Run: `cd backend && .venv/Scripts/python -m engine.cli ideas example-channel --dry`
Expected: ít nhất 5 ý tưởng, mỗi ý tưởng có URL bằng chứng.

- [ ] **Step 5: Episode thật**

Run: `cd backend && .venv/Scripts/python -m engine.cli run-episode --channel example-channel --title "Every School Bus Rule, Explained" --format explainer-test`
Expected: `Final state: FINAL_REVIEW`; có `long.mp4`, 3 Shorts, 5 thumbnail, `captions.srt`.

- [ ] **Step 6: Ghi kết quả**

Tạo `docs/superpowers/notes/2026-12-10-first-real-episode.md`: bảng `engine costs <id>` (token, USD theo worker), tổng USD, số mục trong `missing.json` và danh sách mục, thời gian render, nhận xét chất lượng kịch bản/cảnh. Commit:

```bash
git add docs/superpowers/notes/2026-12-10-first-real-episode.md
git commit -m "docs: first real episode costs and missing components"
```
