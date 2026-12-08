# Nền backend (sub-project 1): kế hoạch triển khai

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Xây lõi Python của Video Engine: nạp và kiểm tra cấu hình kênh, lưu trạng thái trong SQLite, chạy state machine có cổng duyệt theo hash, hàng đợi job có giới hạn tài nguyên, kiểm soát ngân sách, audit log, và một lệnh dry run chạy trọn pipeline bằng worker giả.

**Architecture:** Package Python `engine` trong `backend/`. Các module lõi (`engine/core/`) mỗi file một trách nhiệm và chỉ nói chuyện với SQLite qua một `sqlite3.Connection` dùng chung. `engine/orchestrator.py` ghép chúng lại: nó là nơi duy nhất chuyển trạng thái episode; worker chỉ nhận đầu vào và trả về bytes cùng usage. Sub-project này chưa có FastAPI (thuộc sub-project 5) và chưa gọi mạng; mọi worker đều là bản giả.

**Tech Stack:** Python 3.12, sqlite3 (thư viện chuẩn), pydantic 2, PyYAML 6, pytest 8.

**Spec:** `docs/superpowers/specs/2026-12-08-video-engine-design.md` (mục 5, 6, 7, 10, 11, 14.1)

## Global Constraints

- Python `>=3.12` (máy đã có 3.12; tạo venv bằng `py -3.12 -m venv .venv`).
- Phụ thuộc: `pydantic>=2.7,<3`, `PyYAML>=6,<7`; dev: `pytest>=8,<9`. Không thêm thư viện khác.
- SQLite chế độ WAL, `foreign_keys=ON`. File DB tên `app.sqlite3` trong `storage/`.
- Sub-project 1 không gọi mạng, không gọi Claude, RunPod, Remotion hay YouTube.
- Chạy trên Windows; đọc ghi file luôn `encoding="utf-8"`; JSON ghi với `ensure_ascii=False`.
- Thời gian luôn là `datetime` có múi giờ UTC; lưu dạng ISO `YYYY-MM-DDTHH:MM:SS+00:00`. Datetime không có múi giờ thì báo lỗi.
- 3 cổng duyệt: `topic`, `script`, `final`. Cổng `final` là bắt buộc; cổng tắt thì engine tự duyệt với `decided_by="auto"`.
- v1: mỗi Profile phải có đúng một Format `long` và một Format `short`; Format short phải `derive_from` Format long của chính Profile đó.
- Giới hạn tài nguyên mặc định: `claude=2`, `gpu=1`, `render=1`, `net=1`.
- Engine không bao giờ dùng artifact `stale`.
- Văn xuôi trong tài liệu bằng tiếng Việt; code, tên định danh, thông báo lỗi và commit message bằng tiếng Anh.
- Mọi lệnh trong kế hoạch chạy bằng Git Bash từ thư mục gốc repo `D:\Works\dutup\shorts`.

---

## Phạm vi

**Trong kế hoạch này:** schemas và loader cấu hình, SQLite schema, audit, state machine, kho artifact có version, approvals theo hash, ngân sách, hàng đợi job, interface worker và worker giả, orchestrator (tiến, duyệt, từ chối, sửa tay, retry, resume, khôi phục sau khởi động lại), CLI `validate` và `dry-run`.

**Để lại cho sub-project sau:** FastAPI và dashboard (5), webhook n8n và Telegram (5), worker thật (2, 3, 4, 5), backup (5, dùng lại script UCOS).

**Quyết định thiết kế được chốt ở đây (bám spec mục 6):**

- Từ chối ở một cổng: episode quay về bước soạn (`REJECT_TARGET`). Chỉ các sản phẩm *phía sau* sản phẩm của bước đó bị đánh dấu stale. Sản phẩm cũ của chính bước đó vẫn giữ và được đưa vào worker dưới khóa `previous`, kèm ghi chú từ chối, để worker sửa thay vì viết lại từ đầu. Ví dụ từ chối ở cổng `final` quay về `SCENE_PLANNING`: render, Shorts, packaging thành stale; kịch bản, voice và `scenes` cũ giữ nguyên (spec: "Kịch bản và voice giữ nguyên").
- Từ chối ở cổng `topic` thì episode bị `CANCELLED`.
- Sửa tay sau khi đã duyệt (`revise`, chỉ cho `topic` và `script`): ghi version mới, đánh dấu stale mọi sản phẩm phía sau, hủy job đang mở, cho hết hạn approval đang chờ, rồi lùi episode về cổng tương ứng.
- Phiên bản pack được ghim bằng commit hash của repo (`git rev-parse --short HEAD`) lúc tạo episode. Hash riêng cho từng pack để sau.

## Cấu trúc file

```
backend/
├── pyproject.toml
├── README.md
├── engine/
│   ├── __init__.py
│   ├── __main__.py          python -m engine
│   ├── util.py              utc_now, iso, parse_iso, new_id
│   ├── settings.py          đường dẫn root/storage, repo_revision
│   ├── cli.py               validate, dry-run
│   ├── orchestrator.py      nơi duy nhất chuyển trạng thái episode
│   ├── config/
│   │   ├── __init__.py
│   │   ├── schemas.py       pydantic: ChannelProfile, FormatPack, StylePack
│   │   └── loader.py        load_config, ConfigSet, ConfigError
│   ├── core/
│   │   ├── __init__.py
│   │   ├── db.py            open_db + SCHEMA
│   │   ├── audit.py         write_event, list_events
│   │   ├── states.py        State, Gate, bảng chuyển trạng thái
│   │   ├── episodes.py      EpisodeRepo
│   │   ├── artifacts.py     ArtifactStore (file có version + sha256)
│   │   ├── approvals.py     ApprovalService (hash, idempotent, hết hạn)
│   │   ├── budget.py        BudgetGuard, Usage
│   │   └── jobs.py          JobQueue (giới hạn tài nguyên, backoff)
│   └── workers/
│       ├── __init__.py
│       ├── base.py          Worker protocol, WorkerContext, WorkerResult, lỗi
│       └── fakes.py         FakeWorker, fake_workers()
└── tests/
    ├── __init__.py
    ├── conftest.py
    ├── factories.py
    └── test_*.py
channels/example-channel/profile.yaml
packs/formats/explainer-long/format.yaml
packs/formats/shorts-cutdown/format.yaml
studio/packs/styles/flat-vector/registry.json
```

Thiết lập môi trường (làm một lần ở Task 1):

```bash
cd backend && py -3.12 -m venv .venv && .venv/Scripts/python -m pip install -e ".[dev]"
```

Lệnh chạy test chung: `cd backend && .venv/Scripts/python -m pytest <đường dẫn> -v`.

---

### Task 1: Khung dự án, tiện ích thời gian, SQLite và audit

**Files:**
- Create: `backend/pyproject.toml`
- Create: `backend/engine/__init__.py`, `backend/engine/util.py`
- Create: `backend/engine/core/__init__.py`, `backend/engine/core/db.py`, `backend/engine/core/audit.py`
- Create: `backend/tests/__init__.py`, `backend/tests/factories.py`, `backend/tests/conftest.py`
- Test: `backend/tests/test_db_audit.py`
- Modify: `.gitignore` (thêm `*.egg-info/`, `.pytest_cache/`)

**Interfaces:**
- Consumes: không có.
- Produces:
  - `engine.util.utc_now() -> datetime`, `iso(dt: datetime) -> str` (raise `ValueError` nếu naive), `parse_iso(s: str) -> datetime`, `new_id() -> str` (uuid4 hex).
  - `engine.core.db.open_db(path: Path) -> sqlite3.Connection` (row_factory `sqlite3.Row`, WAL, foreign keys, tạo schema; tạo thư mục cha).
  - `engine.core.audit.write_event(conn, event_type: str, target_type: str, target_id: str, payload: dict, now: datetime) -> None`. **Không tự commit**: người gọi bọc trong `with conn:` để ghi cùng transaction với thay đổi chính.
  - `engine.core.audit.list_events(conn, target_id: str | None = None) -> list[dict]`, mỗi dict có khóa `event_type`, `target_type`, `target_id`, `payload` (dict), `created_at` (str); sắp theo id tăng dần.
  - `tests.factories.NOW` (2026-12-08 12:00 UTC), `tests.factories.MutableClock` (`__call__()`, `.now`, `.advance(seconds)`).
  - Fixture `conn` (DB tạm, tự đóng) và `clock` (`MutableClock`).

- [ ] **Step 1: Tạo `backend/pyproject.toml`**

```toml
[build-system]
requires = ["setuptools>=69"]
build-backend = "setuptools.build_meta"

[project]
name = "video-engine"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
    "pydantic>=2.7,<3",
    "PyYAML>=6,<7",
]

[project.optional-dependencies]
dev = ["pytest>=8,<9"]

[project.scripts]
engine = "engine.cli:main"

[tool.setuptools.packages.find]
include = ["engine*"]

[tool.pytest.ini_options]
testpaths = ["tests"]
```

Tạo các file package rỗng: `backend/engine/__init__.py`, `backend/engine/core/__init__.py`, `backend/tests/__init__.py` (nội dung rỗng).

Thêm vào cuối `.gitignore` ở gốc repo:

```
*.egg-info/
.pytest_cache/
```

- [ ] **Step 2: Tạo venv và cài package**

Run: `cd backend && py -3.12 -m venv .venv && .venv/Scripts/python -m pip install -e ".[dev]"`
Expected: kết thúc bằng `Successfully installed ... video-engine-0.1.0`.

- [ ] **Step 3: Viết fixture và factories cho test**

`backend/tests/factories.py`:

```python
from __future__ import annotations

from datetime import datetime, timedelta, timezone

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)


class MutableClock:
    """Deterministic clock for tests: call it to read the time, advance() to move it."""

    def __init__(self, now: datetime = NOW) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now = self.now + timedelta(seconds=seconds)
```

`backend/tests/conftest.py`:

```python
from __future__ import annotations

import pytest

from engine.core.db import open_db
from tests.factories import MutableClock


@pytest.fixture
def conn(tmp_path):
    connection = open_db(tmp_path / "test.sqlite3")
    yield connection
    connection.close()


@pytest.fixture
def clock():
    return MutableClock()
```

- [ ] **Step 4: Viết test thất bại**

`backend/tests/test_db_audit.py`:

```python
from __future__ import annotations

from datetime import datetime

import pytest

from engine.core.audit import list_events, write_event
from engine.core.db import open_db
from engine.util import iso, new_id, parse_iso
from tests.factories import NOW

EXPECTED_TABLES = {"episodes", "artifacts", "approvals", "jobs", "usage", "audit_events"}


def test_schema_creates_all_tables(conn):
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    assert EXPECTED_TABLES <= {row["name"] for row in rows}


def test_pragmas_are_set(conn):
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"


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
```

- [ ] **Step 5: Chạy test để thấy thất bại**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_db_audit.py -v`
Expected: FAIL (lỗi collect `ModuleNotFoundError: No module named 'engine.core.db'`).

- [ ] **Step 6: Viết `engine/util.py`**

```python
from __future__ import annotations

import uuid
from datetime import datetime, timezone


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    """Serialize an aware datetime as UTC ISO-8601 with second precision."""
    if dt.tzinfo is None:
        raise ValueError("naive datetime is not allowed; use timezone-aware UTC")
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value)


def new_id() -> str:
    return uuid.uuid4().hex
```

- [ ] **Step 7: Viết `engine/core/db.py`**

```python
from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS episodes (
    id TEXT PRIMARY KEY,
    channel_id TEXT NOT NULL,
    format_id TEXT NOT NULL,
    state TEXT NOT NULL,
    resume_state TEXT,
    title TEXT NOT NULL,
    pack_revision TEXT NOT NULL DEFAULT 'unknown',
    status_note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS artifacts (
    id TEXT PRIMARY KEY,
    episode_id TEXT NOT NULL REFERENCES episodes(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    version INTEGER NOT NULL,
    relative_path TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    stale INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    UNIQUE (episode_id, kind, version)
);

CREATE TABLE IF NOT EXISTS approvals (
    id TEXT PRIMARY KEY,
    episode_id TEXT NOT NULL REFERENCES episodes(id) ON DELETE CASCADE,
    gate TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    status TEXT NOT NULL,
    decided_by TEXT,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    decided_at TEXT
);

CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    episode_id TEXT NOT NULL REFERENCES episodes(id) ON DELETE CASCADE,
    stage TEXT NOT NULL,
    worker TEXT NOT NULL,
    resource TEXT NOT NULL,
    status TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    next_run_at TEXT NOT NULL,
    last_error TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_jobs_status_next ON jobs (status, next_run_at);

CREATE TABLE IF NOT EXISTS usage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    episode_id TEXT NOT NULL REFERENCES episodes(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    amount REAL NOT NULL,
    worker TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type TEXT NOT NULL,
    target_type TEXT NOT NULL,
    target_id TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def open_db(path: Path) -> sqlite3.Connection:
    """Open (and create if needed) the engine database."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.executescript(SCHEMA)
    return conn
```

- [ ] **Step 8: Viết `engine/core/audit.py`**

```python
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
```

- [ ] **Step 9: Chạy test để thấy pass**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_db_audit.py -v`
Expected: 7 passed.

- [ ] **Step 10: Commit**

```bash
git add .gitignore backend/pyproject.toml backend/engine backend/tests
git commit -m "feat(backend): scaffold engine package with SQLite schema and audit log"
```

---

### Task 2: Schemas và loader cấu hình (Profile, Format, Style)

**Files:**
- Create: `backend/engine/config/__init__.py` (rỗng), `backend/engine/config/schemas.py`, `backend/engine/config/loader.py`
- Create: `channels/example-channel/profile.yaml`, `packs/formats/explainer-long/format.yaml`, `packs/formats/shorts-cutdown/format.yaml`, `studio/packs/styles/flat-vector/registry.json`
- Modify: `backend/tests/factories.py` (thêm helper cấu hình)
- Test: `backend/tests/test_config.py`

**Interfaces:**
- Consumes: không có.
- Produces:
  - `engine.config.schemas`: `ID_PATTERN`, `ALLOWED_GATES = ("topic", "script", "final")`, các model `Positioning`, `Voice`, `Cadence`, `IdeaSources`, `Packaging`, `Budgets(claude_tokens_per_episode: int, gpu_minutes_per_episode: float)`, `ChannelProfile` (trường: `id`, `name`, `language`, `youtube_credential`, `positioning`, `voice`, `formats: list[str]`, `style: str`, `approval_gates: list[str]`, `cadence`, `idea_sources`, `packaging`, `budgets`, `models: dict[str, str]`), `ShortsRules`, `FormatPack` (trường: `id`, `kind: "long"|"short"`, `aspect: "16:9"|"9:16"`, `target_minutes`, `target_words`, `structure`, `derive_from`, `shorts`), `RegistryEntry`, `StylePack(id, components)`.
  - `engine.config.loader.ConfigError(Exception)`.
  - `engine.config.loader.ConfigSet` (frozen dataclass): `profiles: dict[str, ChannelProfile]`, `formats: dict[str, FormatPack]`, `styles: dict[str, StylePack]`; phương thức `long_format(profile) -> FormatPack`, `short_format(profile) -> FormatPack`.
  - `engine.config.loader.load_config(root: Path) -> ConfigSet`.
  - `tests.factories`: `write_yaml(path, data)`, `profile_dict(channel_id="test-channel", gates=("topic", "script", "final"), claude=5_000_000, gpu=60.0) -> dict`, `LONG_FORMAT`, `SHORT_FORMAT`, `make_config_tree(root, profiles=None) -> Path`, `load_test_config(root, profiles=None) -> ConfigSet`.

- [ ] **Step 1: Thêm helper cấu hình vào `backend/tests/factories.py`**

Thay toàn bộ file bằng:

```python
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
```

- [ ] **Step 2: Viết test thất bại**

`backend/tests/test_config.py`:

```python
from __future__ import annotations

import json
from pathlib import Path

import pytest

from engine.config.loader import ConfigError, load_config
from tests.factories import (
    SHORT_FORMAT,
    load_test_config,
    make_config_tree,
    profile_dict,
    write_yaml,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_valid_tree_loads(tmp_path):
    cfg = load_test_config(tmp_path)
    assert set(cfg.profiles) == {"test-channel"}
    profile = cfg.profiles["test-channel"]
    assert cfg.long_format(profile).id == "explainer-long"
    assert cfg.long_format(profile).aspect == "16:9"
    assert cfg.short_format(profile).shorts.count == 3
    assert cfg.styles["flat-vector"].components == []


def test_repo_example_config_is_valid():
    cfg = load_config(REPO_ROOT)
    assert "example-channel" in cfg.profiles
    assert cfg.profiles["example-channel"].approval_gates == ["topic", "script", "final"]


def test_final_gate_is_mandatory(tmp_path):
    with pytest.raises(ConfigError, match="'final' gate is mandatory"):
        load_test_config(tmp_path, [profile_dict(gates=("topic", "script"))])


def test_unknown_gate_is_rejected(tmp_path):
    with pytest.raises(ConfigError, match="unknown gates"):
        load_test_config(tmp_path, [profile_dict(gates=("topic", "final", "publish"))])


def test_duplicate_gate_is_rejected(tmp_path):
    with pytest.raises(ConfigError, match="duplicate gates"):
        load_test_config(tmp_path, [profile_dict(gates=("final", "final"))])


def test_unknown_format_is_rejected(tmp_path):
    profile = profile_dict()
    profile["formats"] = ["explainer-long", "nope"]
    with pytest.raises(ConfigError, match="unknown format 'nope'"):
        load_test_config(tmp_path, [profile])


def test_unknown_style_is_rejected(tmp_path):
    profile = profile_dict()
    profile["style"] = "neon"
    with pytest.raises(ConfigError, match="unknown style 'neon'"):
        load_test_config(tmp_path, [profile])


def test_profile_id_must_match_folder(tmp_path):
    root = make_config_tree(tmp_path)
    write_yaml(root / "channels" / "other-folder" / "profile.yaml", profile_dict("another"))
    with pytest.raises(ConfigError, match="must match folder name"):
        load_config(root)


def test_requires_one_long_and_one_short_format(tmp_path):
    profile = profile_dict()
    profile["formats"] = ["explainer-long"]
    with pytest.raises(ConfigError, match="exactly one 'long' and one 'short'"):
        load_test_config(tmp_path, [profile])


def test_extra_keys_are_rejected(tmp_path):
    profile = profile_dict()
    profile["surprise"] = 1
    with pytest.raises(ConfigError, match="surprise"):
        load_test_config(tmp_path, [profile])


def test_invalid_yaml_reports_path(tmp_path):
    root = make_config_tree(tmp_path)
    (root / "channels" / "test-channel" / "profile.yaml").write_text("id: [unclosed", encoding="utf-8")
    with pytest.raises(ConfigError, match="invalid YAML"):
        load_config(root)


def test_invalid_registry_json(tmp_path):
    root = make_config_tree(tmp_path)
    (root / "studio" / "packs" / "styles" / "flat-vector" / "registry.json").write_text("{", encoding="utf-8")
    with pytest.raises(ConfigError, match="invalid JSON"):
        load_config(root)


def test_short_format_needs_shorts_rules(tmp_path):
    root = make_config_tree(tmp_path)
    bad = {k: v for k, v in SHORT_FORMAT.items() if k != "shorts"}
    write_yaml(root / "packs" / "formats" / "shorts-cutdown" / "format.yaml", bad)
    with pytest.raises(ConfigError, match="needs 'shorts'"):
        load_config(root)


def test_short_format_must_derive_from_profile_long_format(tmp_path):
    root = make_config_tree(tmp_path)
    bad = dict(SHORT_FORMAT, derive_from="some-other-long")
    write_yaml(root / "packs" / "formats" / "shorts-cutdown" / "format.yaml", bad)
    with pytest.raises(ConfigError, match="derives from 'some-other-long'"):
        load_config(root)


def test_registry_entry_accepts_camel_case_keys(tmp_path):
    root = make_config_tree(tmp_path)
    registry = {
        "components": [
            {
                "name": "StatNumber",
                "description": "Big animated number with a label",
                "aspects": ["16:9", "9:16"],
                "propsSchema": {"type": "object"},
                "exampleProps": {"value": 42},
            }
        ]
    }
    (root / "studio" / "packs" / "styles" / "flat-vector" / "registry.json").write_text(
        json.dumps(registry), encoding="utf-8"
    )
    cfg = load_config(root)
    entry = cfg.styles["flat-vector"].components[0]
    assert entry.props_schema == {"type": "object"}
    assert entry.example_props == {"value": 42}
```

- [ ] **Step 3: Chạy test để thấy thất bại**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_config.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'engine.config'`).

- [ ] **Step 4: Viết `engine/config/schemas.py`**

```python
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ID_PATTERN = r"^[a-z0-9][a-z0-9-]*$"
ALLOWED_GATES = ("topic", "script", "final")
Aspect = Literal["16:9", "9:16"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Positioning(Strict):
    niche: str
    audience: str
    tone: str
    banned_topics: list[str] = Field(default_factory=list)


class Voice(Strict):
    model: str
    reference_sample: str
    speed: float = Field(default=1.0, gt=0, le=2)
    pronunciations: dict[str, str] = Field(default_factory=dict)


class Cadence(Strict):
    videos_per_week: int = Field(ge=1, le=14)
    publish_slots_us_eastern: list[str] = Field(default_factory=list)


class IdeaSources(Strict):
    youtube_seed_channels: list[str] = Field(default_factory=list)
    subreddits: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)


class Packaging(Strict):
    title_patterns: list[str] = Field(default_factory=list)
    thumbnail_template: str


class Budgets(Strict):
    claude_tokens_per_episode: int = Field(gt=0)
    gpu_minutes_per_episode: float = Field(gt=0)


class ChannelProfile(Strict):
    id: str = Field(pattern=ID_PATTERN)
    name: str
    language: str = "en-US"
    youtube_credential: str
    positioning: Positioning
    voice: Voice
    formats: list[str] = Field(min_length=1)
    style: str
    approval_gates: list[str]
    cadence: Cadence
    idea_sources: IdeaSources = Field(default_factory=IdeaSources)
    packaging: Packaging
    budgets: Budgets
    models: dict[str, str] = Field(default_factory=dict)

    @field_validator("approval_gates")
    @classmethod
    def _check_gates(cls, gates: list[str]) -> list[str]:
        unknown = sorted(set(gates) - set(ALLOWED_GATES))
        if unknown:
            raise ValueError(f"unknown gates: {unknown}; allowed: {list(ALLOWED_GATES)}")
        if len(set(gates)) != len(gates):
            raise ValueError("duplicate gates")
        if "final" not in gates:
            raise ValueError("the 'final' gate is mandatory")
        return gates


class ShortsRules(Strict):
    count: int = Field(default=3, ge=1, le=5)
    min_seconds: int = Field(default=30, ge=5)
    max_seconds: int = Field(default=59, le=59)
    allow_hook_line: bool = True

    @model_validator(mode="after")
    def _check_range(self) -> "ShortsRules":
        if self.min_seconds >= self.max_seconds:
            raise ValueError("shorts.min_seconds must be below shorts.max_seconds")
        return self


class FormatPack(Strict):
    id: str = Field(pattern=ID_PATTERN)
    kind: Literal["long", "short"]
    aspect: Aspect
    target_minutes: tuple[float, float] | None = None
    target_words: tuple[int, int] | None = None
    structure: list[str] = Field(default_factory=list)
    derive_from: str | None = None
    shorts: ShortsRules | None = None

    @model_validator(mode="after")
    def _check_kind(self) -> "FormatPack":
        if self.kind == "short":
            if self.shorts is None:
                raise ValueError("a short format needs 'shorts' rules")
            if not self.derive_from:
                raise ValueError("a short format needs 'derive_from'")
        if self.kind == "long" and self.target_minutes is None:
            raise ValueError("a long format needs 'target_minutes'")
        return self


class RegistryEntry(Strict):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    name: str
    description: str
    aspects: list[Aspect] = Field(min_length=1)
    props_schema: dict = Field(alias="propsSchema")
    example_props: dict = Field(alias="exampleProps")


class StylePack(Strict):
    id: str = Field(pattern=ID_PATTERN)
    components: list[RegistryEntry] = Field(default_factory=list)
```

- [ ] **Step 5: Viết `engine/config/loader.py`**

```python
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

import yaml
from pydantic import BaseModel, ValidationError

from engine.config.schemas import ChannelProfile, FormatPack, StylePack

M = TypeVar("M", bound=BaseModel)


class ConfigError(Exception):
    """Raised when a profile or pack is invalid. The message names the file."""


@dataclass(frozen=True)
class ConfigSet:
    profiles: dict[str, ChannelProfile]
    formats: dict[str, FormatPack]
    styles: dict[str, StylePack]

    def _format_of_kind(self, profile: ChannelProfile, kind: str) -> FormatPack:
        for format_id in profile.formats:
            fmt = self.formats[format_id]
            if fmt.kind == kind:
                return fmt
        raise ConfigError(f"channel '{profile.id}': no '{kind}' format")

    def long_format(self, profile: ChannelProfile) -> FormatPack:
        return self._format_of_kind(profile, "long")

    def short_format(self, profile: ChannelProfile) -> FormatPack:
        return self._format_of_kind(profile, "short")


def _read_yaml(path: Path) -> dict:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path}: invalid YAML: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: expected a mapping at the top level")
    return data


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{path}: invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: expected a JSON object")
    return data


def _validate(model: type[M], data: dict, path: Path) -> M:
    try:
        obj = model.model_validate(data)
    except ValidationError as exc:
        raise ConfigError(f"{path}: {exc}") from exc
    folder = path.parent.name
    if getattr(obj, "id") != folder:
        raise ConfigError(f"{path}: id '{getattr(obj, 'id')}' must match folder name '{folder}'")
    return obj


def _check_refs(cfg: ConfigSet) -> None:
    for profile in cfg.profiles.values():
        where = f"channel '{profile.id}'"
        for format_id in profile.formats:
            if format_id not in cfg.formats:
                raise ConfigError(f"{where}: unknown format '{format_id}'")
        if profile.style not in cfg.styles:
            raise ConfigError(f"{where}: unknown style '{profile.style}'")
        kinds = sorted(cfg.formats[f].kind for f in profile.formats)
        if kinds != ["long", "short"]:
            raise ConfigError(f"{where}: v1 requires exactly one 'long' and one 'short' format, got {kinds}")
        long_fmt = cfg.long_format(profile)
        short_fmt = cfg.short_format(profile)
        if short_fmt.derive_from != long_fmt.id:
            raise ConfigError(
                f"{where}: format '{short_fmt.id}' derives from '{short_fmt.derive_from}', "
                f"which is not this profile's long format '{long_fmt.id}'"
            )


def load_config(root: Path) -> ConfigSet:
    """Load every format pack, style pack and channel profile under `root`."""
    root = Path(root)
    formats: dict[str, FormatPack] = {}
    for path in sorted((root / "packs" / "formats").glob("*/format.yaml")):
        fmt = _validate(FormatPack, _read_yaml(path), path)
        formats[fmt.id] = fmt

    styles: dict[str, StylePack] = {}
    for path in sorted((root / "studio" / "packs" / "styles").glob("*/registry.json")):
        data = _read_json(path)
        data["id"] = path.parent.name
        style = _validate(StylePack, data, path)
        styles[style.id] = style

    profiles: dict[str, ChannelProfile] = {}
    for path in sorted((root / "channels").glob("*/profile.yaml")):
        profile = _validate(ChannelProfile, _read_yaml(path), path)
        profiles[profile.id] = profile

    cfg = ConfigSet(profiles=profiles, formats=formats, styles=styles)
    _check_refs(cfg)
    return cfg
```

- [ ] **Step 6: Tạo cấu hình mẫu ở gốc repo**

`packs/formats/explainer-long/format.yaml`:

```yaml
id: explainer-long
kind: long
aspect: "16:9"            # luôn để trong ngoặc kép: YAML hiểu 16:9 không ngoặc là số
target_minutes: [15, 20]
target_words: [2200, 3000]
structure: [hook, chapters, recap, cta]
```

`packs/formats/shorts-cutdown/format.yaml`:

```yaml
id: shorts-cutdown
kind: short
aspect: "9:16"
derive_from: explainer-long
shorts:
  count: 3
  min_seconds: 30
  max_seconds: 59
  allow_hook_line: true
```

`studio/packs/styles/flat-vector/registry.json`:

```json
{
  "components": []
}
```

`channels/example-channel/profile.yaml`:

```yaml
id: example-channel
name: "Example Channel"
language: en-US
youtube_credential: yt_example_channel   # khóa tham chiếu tới storage/secrets, không phải token
positioning:
  niche: "Disasters, accidents and the rules written after them; plus Americana"
  audience: "US adults 18-45, curiosity-driven"
  tone: "calm, precise, lightly dry humor; no sensationalism"
  banned_topics: ["graphic violence detail", "medical advice"]
voice:
  model: chatterbox
  reference_sample: voices/narrator.wav
  speed: 1.0
  pronunciations: { "Tenerife": "ten-uh-REEF" }
formats: [explainer-long, shorts-cutdown]
style: flat-vector
approval_gates: [topic, script, final]    # bắt buộc phải có 'final'
cadence: { videos_per_week: 2, publish_slots_us_eastern: ["Tue 12:00", "Fri 18:00"] }
idea_sources:
  youtube_seed_channels: ["@AverdictYt", "@InkFrameYT"]
  subreddits: ["todayilearned", "CatastrophicFailure"]
  keywords: ["written in blood", "every state"]
packaging:
  title_patterns: ["Every {X} Explained", "The Worst {X} From Every US State"]
  thumbnail_template: bold-object-label
budgets: { claude_tokens_per_episode: 5000000, gpu_minutes_per_episode: 60 }
models: {}
```

- [ ] **Step 7: Chạy test để thấy pass**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_config.py -v`
Expected: 15 passed.

- [ ] **Step 8: Commit**

```bash
git add backend/engine/config backend/tests/factories.py backend/tests/test_config.py channels packs studio
git commit -m "feat(backend): validated channel profile, format and style pack config"
```

---

### Task 3: State machine (bảng trạng thái và cổng)

**Files:**
- Create: `backend/engine/core/states.py`
- Test: `backend/tests/test_states.py`

**Interfaces:**
- Consumes: không có.
- Produces (`engine.core.states`):
  - `State(StrEnum)`: `IDEA_PROPOSED, SCRIPT_DRAFTING, SCRIPT_REVIEW, SCRIPT_LOCKED, VOICING, SCENE_PLANNING, RENDERING, SHORTS_CUTTING, PACKAGING, FINAL_REVIEW, UPLOADING, UPLOADED_PRIVATE, PUBLISHED, FAILED, BLOCKED, CANCELLED` (giá trị trùng tên).
  - `Gate(StrEnum)`: `TOPIC="topic"`, `SCRIPT="script"`, `FINAL="final"`.
  - `PIPELINE: tuple[State, ...]` (13 trạng thái chính theo thứ tự), `SIDE_STATES`, `HOLD_STATES` (frozenset).
  - `GATE_AT: dict[State, Gate]`, `PASSTHROUGH: frozenset[State]`.
  - `Stage(worker: str, resource: str, produces: str)` (frozen dataclass); `WORK: dict[State, Stage]`.
  - `ARTIFACT_ORDER: tuple[str, ...]`, `GATE_ARTIFACTS: dict[Gate, tuple[str, ...]]`, `REJECT_TARGET: dict[Gate, State]`, `REVISABLE: dict[str, State]`.
  - `state_index(state) -> int`, `next_state(state) -> State`, `downstream_kinds(kind) -> tuple[str, ...]`.

- [ ] **Step 1: Viết test thất bại**

`backend/tests/test_states.py`:

```python
from __future__ import annotations

import pytest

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
    Gate,
    State,
    downstream_kinds,
    next_state,
    state_index,
)


def test_pipeline_order_matches_spec():
    assert [s.value for s in PIPELINE] == [
        "IDEA_PROPOSED", "SCRIPT_DRAFTING", "SCRIPT_REVIEW", "SCRIPT_LOCKED", "VOICING",
        "SCENE_PLANNING", "RENDERING", "SHORTS_CUTTING", "PACKAGING", "FINAL_REVIEW",
        "UPLOADING", "UPLOADED_PRIVATE", "PUBLISHED",
    ]
    assert SIDE_STATES == {State.FAILED, State.BLOCKED, State.CANCELLED}


def test_every_pipeline_state_has_exactly_one_role():
    for state in PIPELINE:
        roles = [state in GATE_AT, state in PASSTHROUGH, state in WORK, state in HOLD_STATES]
        assert roles.count(True) == 1, state


def test_work_stages_produce_artifacts_in_order():
    produced = [WORK[s].produces for s in PIPELINE if s in WORK]
    assert produced == list(ARTIFACT_ORDER[1:])


def test_resources_are_known():
    assert {stage.resource for stage in WORK.values()} <= {"claude", "gpu", "render", "net"}
    assert WORK[State.VOICING].resource == "gpu"


def test_gate_artifacts_exist_before_their_gate():
    producer = {stage.produces: state for state, stage in WORK.items()}
    for gate_state, gate in GATE_AT.items():
        for kind in GATE_ARTIFACTS[gate]:
            if kind == "topic":
                continue  # topic is written when the episode is created
            assert state_index(producer[kind]) < state_index(gate_state), (gate, kind)


def test_next_state():
    assert next_state(State.IDEA_PROPOSED) == State.SCRIPT_DRAFTING
    assert next_state(State.UPLOADED_PRIVATE) == State.PUBLISHED
    with pytest.raises(ValueError):
        next_state(State.PUBLISHED)
    with pytest.raises(ValueError):
        next_state(State.FAILED)


def test_downstream_kinds():
    assert downstream_kinds("script") == ("voice", "scenes", "render", "shorts", "packaging", "upload")
    assert downstream_kinds("upload") == ()


def test_reject_and_revise_targets():
    assert REJECT_TARGET == {
        Gate.TOPIC: State.CANCELLED,
        Gate.SCRIPT: State.SCRIPT_DRAFTING,
        Gate.FINAL: State.SCENE_PLANNING,
    }
    assert REVISABLE == {"topic": State.IDEA_PROPOSED, "script": State.SCRIPT_REVIEW}
    for target in REJECT_TARGET.values():
        assert target == State.CANCELLED or target in WORK
```

- [ ] **Step 2: Chạy test để thấy thất bại**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_states.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'engine.core.states'`).

- [ ] **Step 3: Viết `engine/core/states.py`**

```python
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class State(StrEnum):
    IDEA_PROPOSED = "IDEA_PROPOSED"
    SCRIPT_DRAFTING = "SCRIPT_DRAFTING"
    SCRIPT_REVIEW = "SCRIPT_REVIEW"
    SCRIPT_LOCKED = "SCRIPT_LOCKED"
    VOICING = "VOICING"
    SCENE_PLANNING = "SCENE_PLANNING"
    RENDERING = "RENDERING"
    SHORTS_CUTTING = "SHORTS_CUTTING"
    PACKAGING = "PACKAGING"
    FINAL_REVIEW = "FINAL_REVIEW"
    UPLOADING = "UPLOADING"
    UPLOADED_PRIVATE = "UPLOADED_PRIVATE"
    PUBLISHED = "PUBLISHED"
    FAILED = "FAILED"
    BLOCKED = "BLOCKED"
    CANCELLED = "CANCELLED"


class Gate(StrEnum):
    TOPIC = "topic"
    SCRIPT = "script"
    FINAL = "final"


PIPELINE: tuple[State, ...] = (
    State.IDEA_PROPOSED,
    State.SCRIPT_DRAFTING,
    State.SCRIPT_REVIEW,
    State.SCRIPT_LOCKED,
    State.VOICING,
    State.SCENE_PLANNING,
    State.RENDERING,
    State.SHORTS_CUTTING,
    State.PACKAGING,
    State.FINAL_REVIEW,
    State.UPLOADING,
    State.UPLOADED_PRIVATE,
    State.PUBLISHED,
)
SIDE_STATES = frozenset({State.FAILED, State.BLOCKED, State.CANCELLED})
# States where the engine waits for a human outside the engine (YouTube Studio).
HOLD_STATES = frozenset({State.UPLOADED_PRIVATE, State.PUBLISHED})

GATE_AT: dict[State, Gate] = {
    State.IDEA_PROPOSED: Gate.TOPIC,
    State.SCRIPT_REVIEW: Gate.SCRIPT,
    State.FINAL_REVIEW: Gate.FINAL,
}
# States that need no work and no approval: the engine steps straight through.
PASSTHROUGH = frozenset({State.SCRIPT_LOCKED})


@dataclass(frozen=True)
class Stage:
    worker: str
    resource: str
    produces: str


WORK: dict[State, Stage] = {
    State.SCRIPT_DRAFTING: Stage("script", "claude", "script"),
    State.VOICING: Stage("voice", "gpu", "voice"),
    State.SCENE_PLANNING: Stage("scenes", "claude", "scenes"),
    State.RENDERING: Stage("render", "render", "render"),
    State.SHORTS_CUTTING: Stage("shorts", "render", "shorts"),
    State.PACKAGING: Stage("packaging", "claude", "packaging"),
    State.UPLOADING: Stage("upload", "net", "upload"),
}

ARTIFACT_ORDER: tuple[str, ...] = (
    "topic", "script", "voice", "scenes", "render", "shorts", "packaging", "upload",
)

GATE_ARTIFACTS: dict[Gate, tuple[str, ...]] = {
    Gate.TOPIC: ("topic",),
    Gate.SCRIPT: ("script",),
    Gate.FINAL: ("render", "shorts", "packaging"),
}

REJECT_TARGET: dict[Gate, State] = {
    Gate.TOPIC: State.CANCELLED,
    Gate.SCRIPT: State.SCRIPT_DRAFTING,
    Gate.FINAL: State.SCENE_PLANNING,
}

# Artifacts a human may replace by hand, and the gate state the episode rewinds to.
REVISABLE: dict[str, State] = {
    "topic": State.IDEA_PROPOSED,
    "script": State.SCRIPT_REVIEW,
}


def state_index(state: State) -> int:
    """Position in PIPELINE. Raises ValueError for side states."""
    return PIPELINE.index(state)


def next_state(state: State) -> State:
    if state in SIDE_STATES:
        raise ValueError(f"{state} has no next state")
    index = PIPELINE.index(state)
    if index == len(PIPELINE) - 1:
        raise ValueError(f"{state} is the last state")
    return PIPELINE[index + 1]


def downstream_kinds(kind: str) -> tuple[str, ...]:
    """Artifact kinds produced after `kind`; they go stale when `kind` changes."""
    return ARTIFACT_ORDER[ARTIFACT_ORDER.index(kind) + 1:]
```

- [ ] **Step 4: Chạy test để thấy pass**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_states.py -v`
Expected: 8 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/engine/core/states.py backend/tests/test_states.py
git commit -m "feat(backend): episode state machine tables"
```

---

### Task 4: Kho episode (`EpisodeRepo`)

**Files:**
- Create: `backend/engine/core/episodes.py`
- Test: `backend/tests/test_episodes.py`

**Interfaces:**
- Consumes: `open_db`, `write_event`, `list_events` (Task 1); `State` (Task 3); `iso`, `new_id` (Task 1).
- Produces (`engine.core.episodes`):
  - `Episode` (frozen dataclass): `id: str`, `channel_id: str`, `format_id: str`, `state: State`, `resume_state: State | None`, `title: str`, `pack_revision: str`, `status_note: str`.
  - `EpisodeNotFound(KeyError)`.
  - `EpisodeRepo(conn)`: `create(channel_id, format_id, title, pack_revision, now) -> Episode` (trạng thái `IDEA_PROPOSED`, audit `episode.created`); `get(episode_id) -> Episode`; `list_active() -> list[Episode]` (bỏ `PUBLISHED`, `CANCELLED`; sắp theo thời điểm tạo); `set_state(episode_id, state, now, *, note="", resume_state=None) -> Episode` (ghi đè `status_note` và `resume_state`; audit `episode.state` với payload `{"from", "to", "note"}`).

- [ ] **Step 1: Viết test thất bại**

`backend/tests/test_episodes.py`:

```python
from __future__ import annotations

import pytest

from engine.core.audit import list_events
from engine.core.episodes import EpisodeNotFound, EpisodeRepo
from engine.core.states import State
from tests.factories import NOW


def test_create_starts_at_idea_proposed(conn):
    repo = EpisodeRepo(conn)
    ep = repo.create("chan", "explainer-long", "Every Bridge Collapse Explained", "abc123", NOW)
    assert ep.state == State.IDEA_PROPOSED
    assert ep.resume_state is None
    assert ep.pack_revision == "abc123"
    assert ep.status_note == ""
    assert repo.get(ep.id) == ep
    assert [e["event_type"] for e in list_events(conn, ep.id)] == ["episode.created"]


def test_set_state_records_transition_and_resume_state(conn):
    repo = EpisodeRepo(conn)
    ep = repo.create("chan", "explainer-long", "T", "rev", NOW)
    failed = repo.set_state(ep.id, State.FAILED, NOW, note="boom", resume_state=State.VOICING)
    assert failed.state == State.FAILED
    assert failed.resume_state == State.VOICING
    assert failed.status_note == "boom"
    assert list_events(conn, ep.id)[-1]["payload"] == {
        "from": "IDEA_PROPOSED",
        "to": "FAILED",
        "note": "boom",
    }
    back = repo.set_state(ep.id, State.VOICING, NOW)
    assert back.resume_state is None
    assert back.status_note == ""


def test_get_missing_raises(conn):
    with pytest.raises(EpisodeNotFound):
        EpisodeRepo(conn).get("nope")


def test_list_active_excludes_finished(conn):
    repo = EpisodeRepo(conn)
    a = repo.create("chan", "explainer-long", "A", "rev", NOW)
    b = repo.create("chan", "explainer-long", "B", "rev", NOW)
    c = repo.create("chan", "explainer-long", "C", "rev", NOW)
    repo.set_state(b.id, State.CANCELLED, NOW)
    repo.set_state(c.id, State.PUBLISHED, NOW)
    assert [e.id for e in repo.list_active()] == [a.id]
```

- [ ] **Step 2: Chạy test để thấy thất bại**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_episodes.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'engine.core.episodes'`).

- [ ] **Step 3: Viết `engine/core/episodes.py`**

```python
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
```

- [ ] **Step 4: Chạy test để thấy pass**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_episodes.py -v`
Expected: 4 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/engine/core/episodes.py backend/tests/test_episodes.py
git commit -m "feat(backend): episode repository with audited state changes"
```

---

### Task 5: Kho artifact có version (`ArtifactStore`)

**Files:**
- Create: `backend/engine/core/artifacts.py`
- Test: `backend/tests/test_artifacts.py`

**Interfaces:**
- Consumes: `Episode`, `EpisodeRepo` (Task 4); `iso`, `new_id` (Task 1).
- Produces (`engine.core.artifacts`):
  - `Artifact` (frozen dataclass): `id: str`, `episode_id: str`, `kind: str`, `version: int`, `path: Path` (tuyệt đối), `sha256: str`, `stale: bool`.
  - `MissingArtifact(LookupError)`.
  - `ArtifactStore(conn, episodes_dir: Path)`:
    - `put(episode: Episode, kind: str, data: bytes, ext: str, now) -> Artifact`: version kế tiếp; file `episodes_dir/{channel_id}/{episode_id}/{kind}.v{n}{ext}`; ghi vào `.tmp` rồi `os.replace` (atomic).
    - `latest(episode_id, kind) -> Artifact | None`: version cao nhất **không stale**.
    - `mark_stale(episode_id, kinds: Iterable[str]) -> int`: đánh dấu mọi version của các kind đó; trả số dòng đổi.
    - `gate_hash(episode_id, kinds: Iterable[str]) -> str`: sha256 hex trên các dòng `"{kind}:{sha256}\n"` của bản latest; thiếu thì raise `MissingArtifact`.

- [ ] **Step 1: Viết test thất bại**

`backend/tests/test_artifacts.py`:

```python
from __future__ import annotations

import hashlib

import pytest

from engine.core.artifacts import ArtifactStore, MissingArtifact
from engine.core.episodes import EpisodeRepo
from tests.factories import NOW


@pytest.fixture
def setup(conn, tmp_path):
    episode = EpisodeRepo(conn).create("chan", "explainer-long", "T", "rev", NOW)
    return episode, ArtifactStore(conn, tmp_path / "episodes")


def test_put_writes_versioned_file(setup, tmp_path):
    ep, store = setup
    first = store.put(ep, "script", b"v1", ".md", NOW)
    second = store.put(ep, "script", "v2 – café".encode("utf-8"), ".md", NOW)
    assert (first.version, second.version) == (1, 2)
    assert second.path == tmp_path / "episodes" / "chan" / ep.id / "script.v2.md"
    assert second.path.read_bytes() == "v2 – café".encode("utf-8")
    assert second.sha256 == hashlib.sha256("v2 – café".encode("utf-8")).hexdigest()
    assert not second.stale
    assert not list(second.path.parent.glob("*.tmp"))
    assert store.latest(ep.id, "script") == second


def test_latest_is_none_when_missing(setup):
    ep, store = setup
    assert store.latest(ep.id, "voice") is None


def test_mark_stale_hides_artifacts(setup):
    ep, store = setup
    store.put(ep, "script", b"s", ".md", NOW)
    store.put(ep, "voice", b"v", ".json", NOW)
    assert store.mark_stale(ep.id, ("voice", "scenes")) == 1
    assert store.latest(ep.id, "voice") is None
    assert store.latest(ep.id, "script") is not None
    fresh = store.put(ep, "voice", b"v2", ".json", NOW)
    assert fresh.version == 2
    assert store.latest(ep.id, "voice") == fresh
    assert store.mark_stale(ep.id, ()) == 0


def test_gate_hash_tracks_content(setup):
    ep, store = setup
    store.put(ep, "script", b"a", ".md", NOW)
    first = store.gate_hash(ep.id, ("script",))
    assert first == store.gate_hash(ep.id, ["script"])
    store.put(ep, "script", b"b", ".md", NOW)
    second = store.gate_hash(ep.id, ("script",))
    assert first != second
    assert len(second) == 64


def test_gate_hash_requires_every_kind(setup):
    ep, store = setup
    store.put(ep, "render", b"r", ".json", NOW)
    with pytest.raises(MissingArtifact, match="shorts"):
        store.gate_hash(ep.id, ("render", "shorts"))
```

- [ ] **Step 2: Chạy test để thấy thất bại**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_artifacts.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'engine.core.artifacts'`).

- [ ] **Step 3: Viết `engine/core/artifacts.py`**

```python
from __future__ import annotations

import hashlib
import os
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from engine.core.episodes import Episode
from engine.util import iso, new_id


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

    def put(self, episode: Episode, kind: str, data: bytes, ext: str, now: datetime) -> Artifact:
        version = self.conn.execute(
            "SELECT COALESCE(MAX(version), 0) + 1 FROM artifacts WHERE episode_id = ? AND kind = ?",
            (episode.id, kind),
        ).fetchone()[0]
        relative = f"{episode.channel_id}/{episode.id}/{kind}.v{version}{ext}"
        target = self.episodes_dir / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(target.name + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, target)
        artifact_id = new_id()
        with self.conn:
            self.conn.execute(
                "INSERT INTO artifacts (id, episode_id, kind, version, relative_path, sha256, stale, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, 0, ?)",
                (artifact_id, episode.id, kind, version, relative,
                 hashlib.sha256(data).hexdigest(), iso(now)),
            )
        row = self.conn.execute("SELECT * FROM artifacts WHERE id = ?", (artifact_id,)).fetchone()
        return self._from_row(row)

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
```

- [ ] **Step 4: Chạy test để thấy pass**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_artifacts.py -v`
Expected: 5 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/engine/core/artifacts.py backend/tests/test_artifacts.py
git commit -m "feat(backend): versioned artifact store with atomic writes and gate hashes"
```

---

### Task 6: Approval theo hash (`ApprovalService`)

**Files:**
- Create: `backend/engine/core/approvals.py`
- Test: `backend/tests/test_approvals.py`

**Interfaces:**
- Consumes: `Gate` (Task 3); `write_event`, `list_events` (Task 1); `EpisodeRepo` (Task 4, chỉ trong test).
- Produces (`engine.core.approvals`):
  - Hằng trạng thái: `PENDING = "PENDING"`, `APPROVED = "APPROVED"`, `REJECTED = "REJECTED"`, `EXPIRED = "EXPIRED"`.
  - `ApprovalError(Exception)`.
  - `Approval` (frozen dataclass): `id`, `episode_id`, `gate: Gate`, `payload_hash`, `status`, `decided_by: str | None`, `note: str`.
  - `ApprovalService(conn)`:
    - `request(episode_id, gate, payload_hash, now) -> Approval`: đã có PENDING cùng hash thì trả lại nó; nếu không, cho hết hạn PENDING cũ của cổng đó rồi tạo mới; audit `approval.requested`.
    - `get(approval_id) -> Approval` (không có thì `ApprovalError`).
    - `pending(episode_id, gate) -> Approval | None`; `pending_for_episode(episode_id) -> list[Approval]`.
    - `decide(approval_id, *, approve: bool, expected_hash: str, decided_by: str, note: str, now) -> Approval`: đã ở trạng thái đích thì trả lại (idempotent); không còn PENDING hoặc sai hash thì `ApprovalError`; audit `approval.decided` với `{"gate", "status", "decided_by", "note"}`.
    - `expire_pending(episode_id, now) -> int`.

- [ ] **Step 1: Viết test thất bại**

`backend/tests/test_approvals.py`:

```python
from __future__ import annotations

import pytest

from engine.core.approvals import (
    APPROVED,
    EXPIRED,
    PENDING,
    ApprovalError,
    ApprovalService,
)
from engine.core.audit import list_events
from engine.core.episodes import EpisodeRepo
from engine.core.states import Gate
from tests.factories import NOW


@pytest.fixture
def svc_ep(conn):
    episode = EpisodeRepo(conn).create("chan", "explainer-long", "T", "rev", NOW)
    return ApprovalService(conn), episode


def test_request_creates_pending(svc_ep):
    svc, ep = svc_ep
    approval = svc.request(ep.id, Gate.SCRIPT, "h1", NOW)
    assert approval.status == PENDING
    assert approval.gate == Gate.SCRIPT
    assert svc.pending(ep.id, Gate.SCRIPT) == approval
    assert svc.pending(ep.id, Gate.FINAL) is None


def test_request_with_same_hash_is_idempotent(svc_ep):
    svc, ep = svc_ep
    assert svc.request(ep.id, Gate.SCRIPT, "h1", NOW).id == svc.request(ep.id, Gate.SCRIPT, "h1", NOW).id


def test_request_with_new_hash_expires_old(svc_ep):
    svc, ep = svc_ep
    old = svc.request(ep.id, Gate.SCRIPT, "h1", NOW)
    new = svc.request(ep.id, Gate.SCRIPT, "h2", NOW)
    assert svc.get(old.id).status == EXPIRED
    assert svc.pending(ep.id, Gate.SCRIPT) == new


def test_decide_approve_is_audited(svc_ep, conn):
    svc, ep = svc_ep
    approval = svc.request(ep.id, Gate.SCRIPT, "h1", NOW)
    decided = svc.decide(approval.id, approve=True, expected_hash="h1", decided_by="user", note="ok", now=NOW)
    assert decided.status == APPROVED
    assert decided.decided_by == "user"
    assert list_events(conn, approval.id)[-1] == {
        "event_type": "approval.decided",
        "target_type": "approval",
        "target_id": approval.id,
        "payload": {"gate": "script", "status": "APPROVED", "decided_by": "user", "note": "ok"},
        "created_at": "2026-12-08T12:00:00+00:00",
    }


def test_decide_is_idempotent(svc_ep, conn):
    svc, ep = svc_ep
    approval = svc.request(ep.id, Gate.TOPIC, "h1", NOW)
    for _ in range(2):
        svc.decide(approval.id, approve=True, expected_hash="h1", decided_by="user", note="", now=NOW)
    decided_events = [e for e in list_events(conn, approval.id) if e["event_type"] == "approval.decided"]
    assert len(decided_events) == 1


def test_decide_rejects_wrong_hash(svc_ep):
    svc, ep = svc_ep
    approval = svc.request(ep.id, Gate.SCRIPT, "h1", NOW)
    with pytest.raises(ApprovalError, match="hash"):
        svc.decide(approval.id, approve=True, expected_hash="stale", decided_by="user", note="", now=NOW)


def test_decide_rejects_non_pending(svc_ep):
    svc, ep = svc_ep
    approval = svc.request(ep.id, Gate.SCRIPT, "h1", NOW)
    svc.expire_pending(ep.id, NOW)
    with pytest.raises(ApprovalError, match="EXPIRED"):
        svc.decide(approval.id, approve=True, expected_hash="h1", decided_by="user", note="", now=NOW)


def test_expire_pending_clears_all_gates(svc_ep):
    svc, ep = svc_ep
    svc.request(ep.id, Gate.SCRIPT, "h1", NOW)
    svc.request(ep.id, Gate.FINAL, "h2", NOW)
    assert svc.expire_pending(ep.id, NOW) == 2
    assert svc.pending_for_episode(ep.id) == []


def test_get_missing_raises(svc_ep):
    svc, _ = svc_ep
    with pytest.raises(ApprovalError, match="not found"):
        svc.get("nope")
```

- [ ] **Step 2: Chạy test để thấy thất bại**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_approvals.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'engine.core.approvals'`).

- [ ] **Step 3: Viết `engine/core/approvals.py`**

```python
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
```

- [ ] **Step 4: Chạy test để thấy pass**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_approvals.py -v`
Expected: 9 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/engine/core/approvals.py backend/tests/test_approvals.py
git commit -m "feat(backend): hash-bound approvals with expiry and idempotent decisions"
```

---

### Task 7: Kiểm soát ngân sách (`BudgetGuard`)

**Files:**
- Create: `backend/engine/core/budget.py`
- Test: `backend/tests/test_budget.py`

**Interfaces:**
- Consumes: `Budgets` (Task 2); `EpisodeRepo` (Task 4, trong test); `iso` (Task 1).
- Produces (`engine.core.budget`):
  - `USAGE_KINDS = ("claude_tokens", "gpu_minutes")`.
  - `Usage(kind: str, amount: float)` (frozen dataclass; kind lạ hoặc amount âm thì `ValueError`).
  - `BudgetExceeded(Exception)` (thông báo chứa tên kind).
  - `BudgetGuard(conn)`: `spent(episode_id, kind) -> float`; `check(episode_id, budgets: Budgets, estimate: list[Usage]) -> None` (raise nếu đã dùng + ước tính > hạn mức; bằng hạn mức vẫn qua); `record(episode_id, worker, usages: list[Usage], now) -> None`; `month_total(kind, year, month) -> float`.

- [ ] **Step 1: Viết test thất bại**

`backend/tests/test_budget.py`:

```python
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from engine.config.schemas import Budgets
from engine.core.budget import BudgetExceeded, BudgetGuard, Usage
from engine.core.episodes import EpisodeRepo
from tests.factories import NOW


@pytest.fixture
def guard_ep(conn):
    return BudgetGuard(conn), EpisodeRepo(conn).create("chan", "explainer-long", "T", "rev", NOW)


def test_usage_validates_kind_and_amount():
    with pytest.raises(ValueError):
        Usage("dollars", 1)
    with pytest.raises(ValueError):
        Usage("claude_tokens", -1)


def test_record_and_spent(guard_ep):
    guard, ep = guard_ep
    guard.record(ep.id, "script", [Usage("claude_tokens", 1000), Usage("gpu_minutes", 2.5)], NOW)
    guard.record(ep.id, "scenes", [Usage("claude_tokens", 500)], NOW)
    assert guard.spent(ep.id, "claude_tokens") == 1500
    assert guard.spent(ep.id, "gpu_minutes") == 2.5


def test_check_allows_up_to_limit_and_raises_above(guard_ep):
    guard, ep = guard_ep
    budgets = Budgets(claude_tokens_per_episode=2000, gpu_minutes_per_episode=10)
    guard.record(ep.id, "script", [Usage("claude_tokens", 1500)], NOW)
    guard.check(ep.id, budgets, [Usage("claude_tokens", 500)])
    with pytest.raises(BudgetExceeded, match="claude_tokens"):
        guard.check(ep.id, budgets, [Usage("claude_tokens", 501)])
    with pytest.raises(BudgetExceeded, match="gpu_minutes"):
        guard.check(ep.id, budgets, [Usage("gpu_minutes", 10.5)])


def test_month_total(guard_ep):
    guard, ep = guard_ep
    guard.record(ep.id, "script", [Usage("claude_tokens", 700)], NOW)
    guard.record(ep.id, "script", [Usage("claude_tokens", 300)],
                 datetime(2026, 11, 30, 23, 0, tzinfo=timezone.utc))
    assert guard.month_total("claude_tokens", 2026, 12) == 700
    assert guard.month_total("claude_tokens", 2026, 11) == 300
```

- [ ] **Step 2: Chạy test để thấy thất bại**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_budget.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'engine.core.budget'`).

- [ ] **Step 3: Viết `engine/core/budget.py`**

```python
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime

from engine.config.schemas import Budgets
from engine.util import iso

USAGE_KINDS = ("claude_tokens", "gpu_minutes")
_LIMIT_FIELD = {
    "claude_tokens": "claude_tokens_per_episode",
    "gpu_minutes": "gpu_minutes_per_episode",
}


@dataclass(frozen=True)
class Usage:
    kind: str
    amount: float

    def __post_init__(self) -> None:
        if self.kind not in USAGE_KINDS:
            raise ValueError(f"unknown usage kind '{self.kind}'; allowed: {USAGE_KINDS}")
        if self.amount < 0:
            raise ValueError("usage amount must be >= 0")


class BudgetExceeded(Exception):
    pass


class BudgetGuard:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def spent(self, episode_id: str, kind: str) -> float:
        return self.conn.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM usage WHERE episode_id = ? AND kind = ?",
            (episode_id, kind),
        ).fetchone()[0]

    def check(self, episode_id: str, budgets: Budgets, estimate: list[Usage]) -> None:
        for usage in estimate:
            limit = getattr(budgets, _LIMIT_FIELD[usage.kind])
            spent = self.spent(episode_id, usage.kind)
            if spent + usage.amount > limit:
                raise BudgetExceeded(
                    f"{usage.kind}: spent {spent:g} + estimate {usage.amount:g} exceeds limit {limit:g}"
                )

    def record(self, episode_id: str, worker: str, usages: list[Usage], now: datetime) -> None:
        if not usages:
            return
        with self.conn:
            self.conn.executemany(
                "INSERT INTO usage (episode_id, kind, amount, worker, created_at) VALUES (?, ?, ?, ?, ?)",
                [(episode_id, u.kind, u.amount, worker, iso(now)) for u in usages],
            )

    def month_total(self, kind: str, year: int, month: int) -> float:
        prefix = f"{year:04d}-{month:02d}-"
        return self.conn.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM usage WHERE kind = ? AND substr(created_at, 1, 8) = ?",
            (kind, prefix),
        ).fetchone()[0]
```

- [ ] **Step 4: Chạy test để thấy pass**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_budget.py -v`
Expected: 4 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/engine/core/budget.py backend/tests/test_budget.py
git commit -m "feat(backend): per-episode budget guard and usage ledger"
```

---

### Task 8: Hàng đợi job (`JobQueue`)

**Files:**
- Create: `backend/engine/core/jobs.py`
- Test: `backend/tests/test_jobs.py`

**Interfaces:**
- Consumes: `State` (Task 3); `EpisodeRepo` (Task 4, trong test); `iso`, `parse_iso`, `new_id` (Task 1).
- Produces (`engine.core.jobs`):
  - `RESOURCE_LIMITS = {"claude": 2, "gpu": 1, "render": 1, "net": 1}`.
  - `JobStatus(StrEnum)`: `QUEUED, RUNNING, DONE, FAILED, CANCELLED`.
  - `Job` (frozen dataclass): `id`, `episode_id`, `stage: State`, `worker`, `resource`, `status: JobStatus`, `attempts: int`, `max_attempts: int`, `next_run_at: datetime`, `last_error: str`, `note: str`.
  - `JobQueue(conn, limits=RESOURCE_LIMITS)`:
    - `enqueue(episode_id, stage, worker, resource, now, note="", max_attempts=3) -> Job` (đã có job mở cùng episode và stage thì trả lại job đó).
    - `get(job_id) -> Job`; `open_job(episode_id) -> Job | None` (QUEUED hoặc RUNNING); `latest_for(episode_id, stage) -> Job | None`.
    - `claim_next(now) -> Job | None`: job QUEUED đầu tiên có `next_run_at <= now` và tài nguyên còn chỗ; chuyển RUNNING, tăng `attempts`.
    - `complete(job_id, now)`; `fail(job_id, error, now)`.
    - `retry_later(job_id, error, now, base_seconds=30) -> bool`: còn lượt thì QUEUED lại sau `base_seconds * 2**(attempts-1)` giây và trả True; hết lượt thì FAILED và trả False.
    - `cancel(job_id, now)`; `cancel_open(episode_id, now) -> int`; `recover_running(now) -> int` (RUNNING → QUEUED, chạy ngay).

- [ ] **Step 1: Viết test thất bại**

`backend/tests/test_jobs.py`:

```python
from __future__ import annotations

from datetime import timedelta

import pytest

from engine.core.episodes import EpisodeRepo
from engine.core.jobs import JobQueue, JobStatus
from engine.core.states import State
from tests.factories import NOW


@pytest.fixture
def q_ep(conn):
    return JobQueue(conn), EpisodeRepo(conn).create("chan", "explainer-long", "T", "rev", NOW)


def test_enqueue_dedupes_open_job(q_ep):
    q, ep = q_ep
    first = q.enqueue(ep.id, State.SCRIPT_DRAFTING, "script", "claude", NOW, note="n")
    second = q.enqueue(ep.id, State.SCRIPT_DRAFTING, "script", "claude", NOW)
    assert first.id == second.id
    assert first.note == "n"
    assert first.status == JobStatus.QUEUED
    assert q.open_job(ep.id).id == first.id


def test_claim_marks_running(q_ep):
    q, ep = q_ep
    q.enqueue(ep.id, State.SCRIPT_DRAFTING, "script", "claude", NOW)
    job = q.claim_next(NOW)
    assert job.status == JobStatus.RUNNING
    assert job.attempts == 1
    assert q.claim_next(NOW) is None


def test_resource_limits(conn):
    repo, q = EpisodeRepo(conn), JobQueue(conn)
    episodes = [repo.create("chan", "explainer-long", f"T{i}", "rev", NOW) for i in range(3)]
    for ep in episodes:
        q.enqueue(ep.id, State.SCRIPT_DRAFTING, "script", "claude", NOW)
    for ep in episodes[:2]:
        q.enqueue(ep.id, State.VOICING, "voice", "gpu", NOW)
    claimed = []
    while (job := q.claim_next(NOW)) is not None:
        claimed.append(job.resource)
    assert sorted(claimed) == ["claude", "claude", "gpu"]


def test_retry_backoff_then_fail(q_ep):
    q, ep = q_ep
    job = q.enqueue(ep.id, State.VOICING, "voice", "gpu", NOW, max_attempts=3)
    q.claim_next(NOW)
    assert q.retry_later(job.id, "429", NOW, base_seconds=30) is True
    assert q.get(job.id).next_run_at == NOW + timedelta(seconds=30)
    assert q.claim_next(NOW + timedelta(seconds=29)) is None
    q.claim_next(NOW + timedelta(seconds=30))
    assert q.retry_later(job.id, "429", NOW, base_seconds=30) is True
    assert q.get(job.id).next_run_at == NOW + timedelta(seconds=60)
    q.claim_next(NOW + timedelta(seconds=60))
    assert q.retry_later(job.id, "429 again", NOW, base_seconds=30) is False
    final = q.get(job.id)
    assert final.status == JobStatus.FAILED
    assert final.attempts == 3
    assert final.last_error == "429 again"


def test_recover_running(q_ep):
    q, ep = q_ep
    job = q.enqueue(ep.id, State.RENDERING, "render", "render", NOW)
    q.claim_next(NOW)
    assert q.recover_running(NOW) == 1
    assert q.get(job.id).status == JobStatus.QUEUED
    assert q.claim_next(NOW).attempts == 2


def test_cancel_open_and_complete(q_ep):
    q, ep = q_ep
    job = q.enqueue(ep.id, State.RENDERING, "render", "render", NOW)
    assert q.cancel_open(ep.id, NOW) == 1
    assert q.open_job(ep.id) is None
    assert q.get(job.id).status == JobStatus.CANCELLED
    again = q.enqueue(ep.id, State.RENDERING, "render", "render", NOW)
    assert again.id != job.id
    q.claim_next(NOW)
    q.complete(again.id, NOW)
    assert q.get(again.id).status == JobStatus.DONE
    assert q.latest_for(ep.id, State.RENDERING).id == again.id
    assert q.latest_for(ep.id, State.VOICING) is None
```

- [ ] **Step 2: Chạy test để thấy thất bại**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_jobs.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'engine.core.jobs'`).

- [ ] **Step 3: Viết `engine/core/jobs.py`**

```python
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
                    "UPDATE jobs SET status = ?, updated_at = ? WHERE id = ?",
                    (str(status), iso(now), job_id),
                )
            else:
                self.conn.execute(
                    "UPDATE jobs SET status = ?, last_error = ?, updated_at = ? WHERE id = ?",
                    (str(status), error, iso(now), job_id),
                )

    def complete(self, job_id: str, now: datetime) -> None:
        self._set_status(job_id, JobStatus.DONE, now)

    def fail(self, job_id: str, error: str, now: datetime) -> None:
        self._set_status(job_id, JobStatus.FAILED, now, error)

    def retry_later(self, job_id: str, error: str, now: datetime, base_seconds: float = 30) -> bool:
        job = self.get(job_id)
        if job.attempts >= job.max_attempts:
            self.fail(job_id, error, now)
            return False
        delay = base_seconds * 2 ** (job.attempts - 1)
        with self.conn:
            self.conn.execute(
                "UPDATE jobs SET status = ?, last_error = ?, next_run_at = ?, updated_at = ? WHERE id = ?",
                (str(JobStatus.QUEUED), error, iso(now + timedelta(seconds=delay)), iso(now), job_id),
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
```

- [ ] **Step 4: Chạy test để thấy pass**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_jobs.py -v`
Expected: 6 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/engine/core/jobs.py backend/tests/test_jobs.py
git commit -m "feat(backend): SQLite job queue with resource limits, backoff and recovery"
```

---

### Task 9: Interface worker và worker giả

**Files:**
- Create: `backend/engine/workers/__init__.py` (rỗng), `backend/engine/workers/base.py`, `backend/engine/workers/fakes.py`
- Test: `backend/tests/test_workers.py`

**Interfaces:**
- Consumes: `Episode` (Task 4); `ChannelProfile`, `FormatPack` (Task 2); `Usage` (Task 7); `WORK`, `State` (Task 3); `load_test_config` (Task 2).
- Produces:
  - `engine.workers.base`: `TransientError(Exception)` (đáng retry), `PermanentError(Exception)`; `WorkerContext(episode: Episode, profile: ChannelProfile, format: FormatPack, inputs: dict[str, Path], note: str)` (frozen dataclass; `inputs` khóa theo kind artifact, cộng khóa `"previous"` nếu đang làm lại); `WorkerResult(data: bytes, ext: str, usage: list[Usage])` (frozen dataclass); `Worker` (Protocol: thuộc tính `name: str`, `estimate(ctx) -> list[Usage]`, `run(ctx) -> WorkerResult`).
  - `engine.workers.fakes`: `FakeWorker(name, ext=".json", claude_tokens=1000, gpu_minutes=0.0, fail_times=0, permanent=False, calls=0)` (dataclass, thay đổi được); `fake_workers() -> dict[str, FakeWorker]` với khóa trùng `Stage.worker`.
  - Nội dung `FakeWorker.run`: JSON UTF-8 (sort_keys, indent 2) với khóa `worker`, `episode_id`, `channel_id`, `format_id`, `inputs` (danh sách khóa đã sắp), `note`.

- [ ] **Step 1: Viết test thất bại**

`backend/tests/test_workers.py`:

```python
from __future__ import annotations

import json

import pytest

from engine.core.budget import Usage
from engine.core.episodes import Episode
from engine.core.states import WORK, State
from engine.workers.base import PermanentError, TransientError, WorkerContext
from engine.workers.fakes import FakeWorker, fake_workers
from tests.factories import load_test_config


@pytest.fixture
def ctx(tmp_path):
    cfg = load_test_config(tmp_path / "cfg")
    profile = cfg.profiles["test-channel"]
    episode = Episode(
        id="ep1", channel_id="test-channel", format_id="explainer-long",
        state=State.SCRIPT_DRAFTING, resume_state=None, title="T",
        pack_revision="rev", status_note="",
    )
    topic = tmp_path / "topic.v1.json"
    topic.write_text("{}", encoding="utf-8")
    return WorkerContext(
        episode=episode, profile=profile, format=cfg.long_format(profile),
        inputs={"topic": topic}, note="shorter hook",
    )


def test_fake_worker_output_is_deterministic(ctx):
    worker = FakeWorker("script", ext=".md", claude_tokens=50_000)
    first, second = worker.run(ctx), worker.run(ctx)
    assert first.data == second.data
    assert first.ext == ".md"
    assert json.loads(first.data) == {
        "worker": "script",
        "episode_id": "ep1",
        "channel_id": "test-channel",
        "format_id": "explainer-long",
        "inputs": ["topic"],
        "note": "shorter hook",
    }
    assert first.usage == [Usage("claude_tokens", 50_000)]
    assert worker.estimate(ctx) == first.usage


def test_fake_worker_transient_then_success(ctx):
    worker = FakeWorker("voice", fail_times=2)
    for _ in range(2):
        with pytest.raises(TransientError):
            worker.run(ctx)
    worker.run(ctx)
    assert worker.calls == 3


def test_fake_worker_permanent(ctx):
    with pytest.raises(PermanentError):
        FakeWorker("voice", permanent=True).run(ctx)


def test_fake_workers_cover_every_stage():
    workers = fake_workers()
    assert set(workers) == {stage.worker for stage in WORK.values()}
    assert all(name == worker.name for name, worker in workers.items())
    assert workers["voice"].gpu_minutes == 5
    assert workers["voice"].claude_tokens == 0
    assert workers["script"].ext == ".md"
```

- [ ] **Step 2: Chạy test để thấy thất bại**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_workers.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'engine.workers'`).

- [ ] **Step 3: Viết `engine/workers/base.py`**

```python
from __future__ import annotations

from dataclasses import dataclass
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
class WorkerResult:
    data: bytes
    ext: str
    usage: list[Usage]


class Worker(Protocol):
    """Workers never change episode state; the orchestrator does."""

    name: str

    def estimate(self, ctx: WorkerContext) -> list[Usage]: ...

    def run(self, ctx: WorkerContext) -> WorkerResult: ...
```

- [ ] **Step 4: Viết `engine/workers/fakes.py`**

```python
from __future__ import annotations

import json
from dataclasses import dataclass

from engine.core.budget import Usage
from engine.workers.base import PermanentError, TransientError, WorkerContext, WorkerResult


@dataclass
class FakeWorker:
    """Deterministic stand-in for a real worker, used by tests and `engine dry-run`."""

    name: str
    ext: str = ".json"
    claude_tokens: int = 1000
    gpu_minutes: float = 0.0
    fail_times: int = 0
    permanent: bool = False
    calls: int = 0

    def _usage(self) -> list[Usage]:
        usage = []
        if self.claude_tokens:
            usage.append(Usage("claude_tokens", self.claude_tokens))
        if self.gpu_minutes:
            usage.append(Usage("gpu_minutes", self.gpu_minutes))
        return usage

    def estimate(self, ctx: WorkerContext) -> list[Usage]:
        return self._usage()

    def run(self, ctx: WorkerContext) -> WorkerResult:
        self.calls += 1
        if self.permanent:
            raise PermanentError(f"{self.name}: simulated permanent failure")
        if self.calls <= self.fail_times:
            raise TransientError(f"{self.name}: simulated transient failure #{self.calls}")
        body = {
            "worker": self.name,
            "episode_id": ctx.episode.id,
            "channel_id": ctx.profile.id,
            "format_id": ctx.format.id,
            "inputs": sorted(ctx.inputs),
            "note": ctx.note,
        }
        data = json.dumps(body, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
        return WorkerResult(data=data, ext=self.ext, usage=self._usage())


def fake_workers() -> dict[str, FakeWorker]:
    workers = [
        FakeWorker("script", ext=".md", claude_tokens=50_000),
        FakeWorker("voice", claude_tokens=0, gpu_minutes=5),
        FakeWorker("scenes", claude_tokens=80_000),
        FakeWorker("render", claude_tokens=0),
        FakeWorker("shorts", claude_tokens=0),
        FakeWorker("packaging", claude_tokens=10_000),
        FakeWorker("upload", claude_tokens=0),
    ]
    return {worker.name: worker for worker in workers}
```

- [ ] **Step 5: Chạy test để thấy pass**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_workers.py -v`
Expected: 4 passed.

- [ ] **Step 6: Commit**

```bash
git add backend/engine/workers backend/tests/test_workers.py
git commit -m "feat(backend): worker interface and deterministic fake workers"
```

---

### Task 10: Orchestrator: tiến trình, cổng duyệt, từ chối

**Files:**
- Create: `backend/engine/orchestrator.py`
- Modify: `backend/tests/factories.py` (thêm `build_orchestrator`, `approve`)
- Test: `backend/tests/test_orchestrator.py`

**Interfaces:**
- Consumes: mọi thứ từ Task 1–9: `ConfigSet` (`profiles`, `long_format`, `short_format`), `EpisodeRepo`, `ArtifactStore`, `ApprovalService` (`APPROVED`, `REJECTED`, `ApprovalError`), `JobQueue`, `BudgetGuard`, `BudgetExceeded`, `State`, `Gate`, các bảng trong `states`, `WorkerContext`, `TransientError`, `utc_now`.
- Produces (`engine.orchestrator.Orchestrator`):
  - `Orchestrator(conn, config: ConfigSet, episodes_dir: Path, workers: dict[str, Worker], clock=utc_now, backoff_seconds: float = 30)`; thuộc tính công khai `conn`, `config`, `episodes`, `artifacts`, `approvals`, `jobs`, `budget`.
  - `episode(episode_id) -> Episode`; `pending_approval(episode_id) -> Approval | None`.
  - `create_episode(channel_id, title, topic: dict, pack_revision="unknown") -> Episode` (kênh lạ thì `KeyError`).
  - `advance(episode_id) -> Episode`: đi qua cổng tắt và bước passthrough, xếp job cho bước làm việc, dừng ở cổng bật, trạng thái phụ và trạng thái chờ.
  - `decide(approval_id, approve: bool, expected_hash: str, note="", decided_by="user") -> Episode`.
  - `run_once() -> bool` (False khi không có job nào nhận được); `run_until_idle(max_steps=1000) -> int`.
  - `tests.factories.build_orchestrator(conn, tmp_path, clock, profiles=None, workers=None) -> Orchestrator` (cấu hình ở `tmp_path/"cfg"`, artifact ở `tmp_path/"episodes"`); `tests.factories.approve(orch, episode_id) -> Approval`.
- Task 11 thêm `startup`, `revise`, `resume`, `mark_published` vào cùng class.

- [ ] **Step 1: Thêm helper orchestrator vào cuối `backend/tests/factories.py`**

Import nằm trong hàm để các test của Task 1–9 vẫn chạy khi module này chưa có.

```python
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
```

- [ ] **Step 2: Viết test thất bại**

`backend/tests/test_orchestrator.py`:

```python
from __future__ import annotations

import json

import pytest

from engine.core.approvals import ApprovalError
from engine.core.audit import list_events
from engine.core.states import ARTIFACT_ORDER, Gate, State
from tests.factories import approve, build_orchestrator, profile_dict

TOPIC = {"title": "Every Plane Crash That Changed Aviation", "angle": "rules written after"}


def _body(artifact) -> dict:
    return json.loads(artifact.path.read_text(encoding="utf-8"))


def _to_final_review(orch, ep_id):
    approve(orch, ep_id)  # topic
    orch.run_until_idle()
    approve(orch, ep_id)  # script
    orch.run_until_idle()
    assert orch.episode(ep_id).state == State.FINAL_REVIEW


def test_full_pipeline_through_all_gates(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock)
    ep = orch.create_episode("test-channel", "Every Plane Crash Explained", TOPIC, pack_revision="abc123")
    assert ep.state == State.IDEA_PROPOSED
    assert ep.pack_revision == "abc123"
    assert orch.pending_approval(ep.id).gate == Gate.TOPIC

    approve(orch, ep.id)
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.SCRIPT_REVIEW

    approve(orch, ep.id)
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.FINAL_REVIEW
    assert orch.pending_approval(ep.id).gate == Gate.FINAL

    approve(orch, ep.id)
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.UPLOADED_PRIVATE
    for kind in ARTIFACT_ORDER:
        assert orch.artifacts.latest(ep.id, kind) is not None, kind
    shorts = _body(orch.artifacts.latest(ep.id, "shorts"))
    assert shorts["format_id"] == "shorts-cutdown"
    assert shorts["inputs"] == ["render", "scenes", "script", "topic", "voice"]


def test_disabled_gates_are_auto_approved(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock, profiles=[profile_dict(gates=("final",))])
    ep = orch.create_episode("test-channel", "T", TOPIC)
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.FINAL_REVIEW
    auto = [
        e for e in list_events(conn)
        if e["event_type"] == "approval.decided" and e["payload"]["decided_by"] == "auto"
    ]
    assert sorted(e["payload"]["gate"] for e in auto) == ["script", "topic"]


def test_reject_topic_cancels_episode(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    pending = orch.pending_approval(ep.id)
    orch.decide(pending.id, approve=False, expected_hash=pending.payload_hash, note="off-brand")
    after = orch.episode(ep.id)
    assert after.state == State.CANCELLED
    assert after.status_note == "off-brand"
    assert orch.jobs.open_job(ep.id) is None


def test_reject_script_redrafts_with_note(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    approve(orch, ep.id)
    orch.run_until_idle()
    pending = orch.pending_approval(ep.id)
    orch.decide(pending.id, approve=False, expected_hash=pending.payload_hash, note="Make the hook shorter")
    assert orch.episode(ep.id).state == State.SCRIPT_DRAFTING
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.SCRIPT_REVIEW
    script = orch.artifacts.latest(ep.id, "script")
    assert script.version == 2
    body = _body(script)
    assert body["note"] == "Make the hook shorter"
    assert "previous" in body["inputs"]
    assert orch.pending_approval(ep.id).payload_hash != pending.payload_hash


def test_reject_final_replans_scenes_and_keeps_voice(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    _to_final_review(orch, ep.id)
    pending = orch.pending_approval(ep.id)
    orch.decide(pending.id, approve=False, expected_hash=pending.payload_hash,
                note="Scene 4: the plane faces the wrong way")
    assert orch.episode(ep.id).state == State.SCENE_PLANNING
    for kind in ("render", "shorts", "packaging"):
        assert orch.artifacts.latest(ep.id, kind) is None, kind
    assert orch.artifacts.latest(ep.id, "scenes").version == 1
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.FINAL_REVIEW
    scenes = orch.artifacts.latest(ep.id, "scenes")
    assert scenes.version == 2
    assert _body(scenes)["note"] == "Scene 4: the plane faces the wrong way"
    assert "previous" in _body(scenes)["inputs"]
    assert orch.artifacts.latest(ep.id, "voice").version == 1
    assert orch.artifacts.latest(ep.id, "script").version == 1


def test_decide_rejects_stale_hash_and_wrong_gate(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    pending = orch.pending_approval(ep.id)
    with pytest.raises(ApprovalError, match="changed"):
        orch.decide(pending.id, approve=True, expected_hash="0" * 64)
    approve(orch, ep.id)
    with pytest.raises(ApprovalError, match="not at the 'topic' gate"):
        orch.decide(pending.id, approve=False, expected_hash=pending.payload_hash)


def test_decide_is_idempotent(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    pending = orch.pending_approval(ep.id)
    orch.decide(pending.id, approve=True, expected_hash=pending.payload_hash)
    orch.decide(pending.id, approve=True, expected_hash=pending.payload_hash)
    count = conn.execute("SELECT COUNT(*) FROM jobs WHERE episode_id = ?", (ep.id,)).fetchone()[0]
    assert count == 1
    assert orch.episode(ep.id).state == State.SCRIPT_DRAFTING


def test_two_channels_share_one_engine(conn, tmp_path, clock):
    orch = build_orchestrator(
        conn, tmp_path, clock,
        profiles=[profile_dict("chan-a", gates=("final",)), profile_dict("chan-b", gates=("final",))],
    )
    a = orch.create_episode("chan-a", "A", TOPIC)
    b = orch.create_episode("chan-b", "B", TOPIC)
    orch.run_until_idle()
    for ep, channel in ((a, "chan-a"), (b, "chan-b")):
        assert orch.episode(ep.id).state == State.FINAL_REVIEW
        render = orch.artifacts.latest(ep.id, "render")
        assert render.path.parent.parent.name == channel
        assert _body(render)["channel_id"] == channel


def test_unknown_channel_raises(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock)
    with pytest.raises(KeyError, match="nope"):
        orch.create_episode("nope", "T", TOPIC)
```

- [ ] **Step 3: Chạy test để thấy thất bại**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_orchestrator.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'engine.orchestrator'`).

- [ ] **Step 4: Viết `engine/orchestrator.py`**

```python
from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from engine.config.loader import ConfigSet
from engine.config.schemas import ChannelProfile, FormatPack
from engine.core.approvals import APPROVED, REJECTED, Approval, ApprovalError, ApprovalService
from engine.core.artifacts import ArtifactStore
from engine.core.budget import BudgetExceeded, BudgetGuard
from engine.core.episodes import Episode, EpisodeRepo
from engine.core.jobs import JobQueue
from engine.core.states import (
    ARTIFACT_ORDER,
    GATE_ARTIFACTS,
    GATE_AT,
    HOLD_STATES,
    PASSTHROUGH,
    REJECT_TARGET,
    SIDE_STATES,
    WORK,
    State,
    downstream_kinds,
    next_state,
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
    ) -> None:
        self.conn = conn
        self.config = config
        self.workers = workers
        self.clock = clock
        self.backoff_seconds = backoff_seconds
        self.episodes = EpisodeRepo(conn)
        self.artifacts = ArtifactStore(conn, episodes_dir)
        self.approvals = ApprovalService(conn)
        self.jobs = JobQueue(conn)
        self.budget = BudgetGuard(conn)

    # ---- queries -------------------------------------------------------

    def episode(self, episode_id: str) -> Episode:
        return self.episodes.get(episode_id)

    def pending_approval(self, episode_id: str) -> Approval | None:
        pending = self.approvals.pending_for_episode(episode_id)
        return pending[-1] if pending else None

    # ---- commands ------------------------------------------------------

    def create_episode(
        self, channel_id: str, title: str, topic: dict, pack_revision: str = "unknown"
    ) -> Episode:
        profile = self.config.profiles.get(channel_id)
        if profile is None:
            raise KeyError(f"unknown channel '{channel_id}'")
        now = self.clock()
        episode = self.episodes.create(
            channel_id, self.config.long_format(profile).id, title, pack_revision, now
        )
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

    # ---- job execution -------------------------------------------------

    def run_once(self) -> bool:
        now = self.clock()
        job = self.jobs.claim_next(now)
        if job is None:
            return False
        episode = self.episodes.get(job.episode_id)
        if episode.state != job.stage:
            self.jobs.cancel(job.id, now)
            return True
        stage = WORK[job.stage]
        profile = self._profile(episode)
        worker = self.workers.get(stage.worker)
        if worker is None:
            self._fail(episode, job.id, f"ConfigurationError: no worker registered for '{stage.worker}'")
            return True
        ctx = WorkerContext(
            episode=episode,
            profile=profile,
            format=self._format_for(profile, job.stage),
            inputs=self._inputs(episode.id, stage.produces),
            note=job.note,
        )
        try:
            self.budget.check(episode.id, profile.budgets, worker.estimate(ctx))
        except BudgetExceeded as exc:
            self.jobs.fail(job.id, str(exc), now)
            self.episodes.set_state(
                episode.id, State.BLOCKED, now, note=f"budget: {exc}", resume_state=episode.state
            )
            return True
        try:
            result = worker.run(ctx)
        except TransientError as exc:
            message = f"TransientError: {exc}"
            if not self.jobs.retry_later(job.id, message, self.clock(), self.backoff_seconds):
                self.episodes.set_state(
                    episode.id, State.FAILED, self.clock(), note=message, resume_state=episode.state
                )
            return True
        except Exception as exc:  # noqa: BLE001 - any other failure stops the episode
            self._fail(episode, job.id, f"{type(exc).__name__}: {exc}")
            return True
        now = self.clock()
        self.budget.record(episode.id, worker.name, result.usage, now)
        self.artifacts.put(episode, stage.produces, result.data, result.ext, now)
        self.jobs.complete(job.id, now)
        self.episodes.set_state(episode.id, next_state(episode.state), now)
        self.advance(episode.id)
        return True

    def run_until_idle(self, max_steps: int = 1000) -> int:
        steps = 0
        while steps < max_steps and self.run_once():
            steps += 1
        return steps

    # ---- helpers -------------------------------------------------------

    def _profile(self, episode: Episode) -> ChannelProfile:
        return self.config.profiles[episode.channel_id]

    def _format_for(self, profile: ChannelProfile, stage: State) -> FormatPack:
        if stage == State.SHORTS_CUTTING:
            return self.config.short_format(profile)
        return self.config.long_format(profile)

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

    def _fail(self, episode: Episode, job_id: str, message: str) -> None:
        now = self.clock()
        self.jobs.fail(job_id, message, now)
        self.episodes.set_state(episode.id, State.FAILED, now, note=message, resume_state=episode.state)
```

- [ ] **Step 5: Chạy test để thấy pass**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_orchestrator.py -v`
Expected: 9 passed.

- [ ] **Step 6: Chạy toàn bộ test**

Run: `cd backend && .venv/Scripts/python -m pytest -v`
Expected: tất cả pass (khoảng 71 test).

- [ ] **Step 7: Commit**

```bash
git add backend/engine/orchestrator.py backend/tests/factories.py backend/tests/test_orchestrator.py
git commit -m "feat(backend): orchestrator with gates, auto-approval and rejection loops"
```

---

### Task 11: Orchestrator: lỗi, ngân sách, khôi phục, sửa tay, đánh dấu đã đăng

**Files:**
- Modify: `backend/engine/orchestrator.py` (thêm 4 phương thức vào class `Orchestrator`, và import `PIPELINE`, `REVISABLE`, `state_index`)
- Test: `backend/tests/test_orchestrator_failures.py`

**Interfaces:**
- Consumes: `Orchestrator` (Task 10); `JobQueue.recover_running`, `JobQueue.latest_for`, `JobQueue.cancel_open` (Task 8); `ApprovalService.expire_pending` (Task 6); `REVISABLE`, `PIPELINE`, `state_index` (Task 3).
- Produces (phương thức mới của `Orchestrator`):
  - `startup() -> int`: đưa job RUNNING về hàng đợi, gọi `advance` cho mọi episode đang hoạt động; trả số job được khôi phục.
  - `resume(episode_id) -> Episode`: chỉ cho `FAILED` hoặc `BLOCKED`; trả về `resume_state` với ghi chú của job gần nhất ở bước đó, rồi `advance`. Trạng thái khác thì `ValueError`.
  - `revise(episode_id, kind: str, data: bytes, ext: str) -> Episode`: chỉ `topic`/`script`; xem phần "Quyết định thiết kế" ở đầu kế hoạch. Không hợp lệ thì `ValueError`.
  - `mark_published(episode_id) -> Episode`: chỉ từ `UPLOADED_PRIVATE`, nếu không thì `ValueError`.

- [ ] **Step 1: Viết test thất bại**

`backend/tests/test_orchestrator_failures.py`:

```python
from __future__ import annotations

import pytest

from engine.core.approvals import EXPIRED
from engine.core.jobs import JobStatus
from engine.core.states import Gate, State
from engine.orchestrator import Orchestrator
from engine.workers.fakes import fake_workers
from tests.factories import approve, build_orchestrator, load_test_config, profile_dict

TOPIC = {"title": "Every Bridge Collapse Explained"}
AUTO = [profile_dict(gates=("final",))]


def test_transient_failure_retries_after_backoff(conn, tmp_path, clock):
    workers = fake_workers()
    workers["script"].fail_times = 1
    orch = build_orchestrator(conn, tmp_path, clock, profiles=AUTO, workers=workers)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.SCRIPT_DRAFTING
    assert orch.jobs.open_job(ep.id).status == JobStatus.QUEUED
    clock.advance(31)
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.FINAL_REVIEW
    assert orch.jobs.latest_for(ep.id, State.SCRIPT_DRAFTING).attempts == 2


def test_exhausted_retries_fail_then_resume(conn, tmp_path, clock):
    workers = fake_workers()
    workers["script"].fail_times = 3
    orch = build_orchestrator(conn, tmp_path, clock, profiles=AUTO, workers=workers)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    orch.run_until_idle()
    clock.advance(31)
    orch.run_until_idle()
    clock.advance(61)
    orch.run_until_idle()
    failed = orch.episode(ep.id)
    assert failed.state == State.FAILED
    assert failed.resume_state == State.SCRIPT_DRAFTING
    assert failed.status_note.startswith("TransientError")
    orch.resume(ep.id)
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.FINAL_REVIEW


def test_permanent_failure_marks_failed(conn, tmp_path, clock):
    workers = fake_workers()
    workers["voice"].permanent = True
    orch = build_orchestrator(conn, tmp_path, clock, profiles=AUTO, workers=workers)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    orch.run_until_idle()
    failed = orch.episode(ep.id)
    assert failed.state == State.FAILED
    assert failed.resume_state == State.VOICING
    assert failed.status_note.startswith("PermanentError")


def test_resume_keeps_rejection_note(conn, tmp_path, clock):
    workers = fake_workers()
    orch = build_orchestrator(conn, tmp_path, clock, workers=workers)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    approve(orch, ep.id)
    orch.run_until_idle()
    pending = orch.pending_approval(ep.id)
    workers["script"].permanent = True
    orch.decide(pending.id, approve=False, expected_hash=pending.payload_hash, note="cut chapter 3")
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.FAILED
    workers["script"].permanent = False
    orch.resume(ep.id)
    assert orch.jobs.open_job(ep.id).note == "cut chapter 3"


def test_budget_blocks_then_resumes_with_higher_limit(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock, profiles=[profile_dict(gates=("final",), claude=60_000)])
    ep = orch.create_episode("test-channel", "T", TOPIC)
    orch.run_until_idle()
    blocked = orch.episode(ep.id)
    assert blocked.state == State.BLOCKED
    assert blocked.resume_state == State.SCENE_PLANNING
    assert "claude_tokens" in blocked.status_note

    raised = load_test_config(tmp_path / "cfg2", [profile_dict(gates=("final",), claude=5_000_000)])
    orch2 = Orchestrator(conn, raised, tmp_path / "episodes", fake_workers(), clock=clock)
    orch2.resume(ep.id)
    orch2.run_until_idle()
    assert orch2.episode(ep.id).state == State.FINAL_REVIEW


def test_startup_recovers_running_jobs(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock, profiles=AUTO)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    assert orch.jobs.claim_next(clock()) is not None  # simulate a crash mid-job
    orch2 = Orchestrator(conn, orch.config, tmp_path / "episodes", fake_workers(), clock=clock)
    assert orch2.startup() == 1
    orch2.run_until_idle()
    assert orch2.episode(ep.id).state == State.FINAL_REVIEW


def test_revise_script_after_approval_rewinds_and_invalidates(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    approve(orch, ep.id)
    orch.run_until_idle()
    approve(orch, ep.id)
    orch.run_until_idle()
    final = orch.pending_approval(ep.id)
    assert final.gate == Gate.FINAL

    after = orch.revise(ep.id, "script", "# Edited script\n".encode("utf-8"), ".md")
    assert after.state == State.SCRIPT_REVIEW
    assert orch.approvals.get(final.id).status == EXPIRED
    for kind in ("voice", "scenes", "render", "shorts", "packaging"):
        assert orch.artifacts.latest(ep.id, kind) is None, kind
    script = orch.artifacts.latest(ep.id, "script")
    assert script.version == 2
    pending = orch.pending_approval(ep.id)
    assert pending.gate == Gate.SCRIPT
    assert pending.payload_hash == orch.artifacts.gate_hash(ep.id, ("script",))

    approve(orch, ep.id)
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.FINAL_REVIEW
    assert orch.artifacts.latest(ep.id, "voice").version == 2


def test_revise_is_refused_when_not_possible(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    with pytest.raises(ValueError, match="no script to revise yet"):
        orch.revise(ep.id, "script", b"x", ".md")
    with pytest.raises(ValueError, match="cannot be revised"):
        orch.revise(ep.id, "voice", b"x", ".json")
    pending = orch.pending_approval(ep.id)
    orch.decide(pending.id, approve=False, expected_hash=pending.payload_hash)
    with pytest.raises(ValueError, match="cannot revise"):
        orch.revise(ep.id, "topic", b"{}", ".json")


def test_revise_topic_replaces_pending_approval(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    old = orch.pending_approval(ep.id)
    orch.revise(ep.id, "topic", b'{"title": "Better angle"}', ".json")
    assert orch.approvals.get(old.id).status == EXPIRED
    new = orch.pending_approval(ep.id)
    assert new.gate == Gate.TOPIC and new.payload_hash != old.payload_hash


def test_mark_published(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock, profiles=AUTO)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    orch.run_until_idle()
    with pytest.raises(ValueError, match="UPLOADED_PRIVATE"):
        orch.mark_published(ep.id)
    approve(orch, ep.id)
    orch.run_until_idle()
    assert orch.episode(ep.id).state == State.UPLOADED_PRIVATE
    assert orch.mark_published(ep.id).state == State.PUBLISHED


def test_resume_requires_failed_or_blocked(conn, tmp_path, clock):
    orch = build_orchestrator(conn, tmp_path, clock)
    ep = orch.create_episode("test-channel", "T", TOPIC)
    with pytest.raises(ValueError, match="FAILED or BLOCKED"):
        orch.resume(ep.id)
```

- [ ] **Step 2: Chạy test để thấy thất bại**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_orchestrator_failures.py -v`
Expected: FAIL. `test_transient_failure_retries_after_backoff` và `test_permanent_failure_marks_failed` pass ngay (logic đã có từ Task 10); 9 test còn lại báo `AttributeError: 'Orchestrator' object has no attribute 'resume'` (hoặc `startup`, `revise`, `mark_published`).

- [ ] **Step 3: Sửa import trong `engine/orchestrator.py`**

Thay khối import từ `engine.core.states` bằng:

```python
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
```

- [ ] **Step 4: Thêm 4 phương thức vào `Orchestrator`**

Đặt ngay trước dòng `# ---- job execution ----`:

```python
    def startup(self) -> int:
        """Call once when the worker process starts (e.g. after a reboot)."""
        recovered = self.jobs.recover_running(self.clock())
        for episode in self.episodes.list_active():
            self.advance(episode.id)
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
        self.artifacts.mark_stale(episode.id, downstream_kinds(kind))
        self.artifacts.put(episode, kind, data, ext, now)
        self.episodes.set_state(episode.id, target, now, note=f"{kind} revised by hand")
        return self.advance(episode.id)

    def mark_published(self, episode_id: str) -> Episode:
        """v1: the human publishes in YouTube Studio, then records it here."""
        episode = self.episodes.get(episode_id)
        if episode.state != State.UPLOADED_PRIVATE:
            raise ValueError(f"episode must be UPLOADED_PRIVATE to publish (state is {episode.state})")
        return self.episodes.set_state(episode.id, State.PUBLISHED, self.clock())
```

- [ ] **Step 5: Chạy test để thấy pass**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_orchestrator_failures.py -v`
Expected: 11 passed.

- [ ] **Step 6: Chạy toàn bộ test**

Run: `cd backend && .venv/Scripts/python -m pytest -v`
Expected: tất cả pass.

- [ ] **Step 7: Commit**

```bash
git add backend/engine/orchestrator.py backend/tests/test_orchestrator_failures.py
git commit -m "feat(backend): retries, budget blocks, crash recovery and manual revisions"
```

---

### Task 12: Settings, CLI (`validate`, `dry-run`) và README

**Files:**
- Create: `backend/engine/settings.py`, `backend/engine/cli.py`, `backend/engine/__main__.py`, `backend/README.md`
- Test: `backend/tests/test_cli.py`

**Interfaces:**
- Consumes: `load_config`, `ConfigError` (Task 2); `open_db` (Task 1); `list_events` (Task 1); `Orchestrator` (Task 10–11); `fake_workers` (Task 9); `State` (Task 3); `make_config_tree`, `profile_dict` (Task 2, trong test).
- Produces:
  - `engine.settings.DEFAULT_ROOT: Path` (gốc repo, `Path(__file__).resolve().parents[2]`).
  - `engine.settings.Settings(root: Path, storage_dir: Path)` (frozen dataclass) với property `db_path` (`storage_dir/"app.sqlite3"`) và `episodes_dir` (`storage_dir/"episodes"`).
  - `engine.settings.load_settings(root: Path | None = None, storage_dir: Path | None = None) -> Settings` (thứ tự ưu tiên của storage: tham số, biến môi trường `ENGINE_STORAGE_DIR`, `root/"storage"`).
  - `engine.settings.repo_revision(root: Path) -> str` (`git rev-parse --short HEAD`, lỗi thì `"unknown"`).
  - `engine.cli.main(argv: list[str] | None = None) -> int`; lệnh `engine` (pyproject) và `python -m engine`.

- [ ] **Step 1: Viết test thất bại**

`backend/tests/test_cli.py`:

```python
from __future__ import annotations

from engine.cli import main
from engine.settings import load_settings
from tests.factories import make_config_tree, profile_dict


def test_validate_ok(tmp_path, capsys):
    make_config_tree(tmp_path)
    assert main(["--root", str(tmp_path), "validate"]) == 0
    assert "OK: 1 channel(s), 2 format(s), 1 style(s)" in capsys.readouterr().out


def test_validate_reports_config_error(tmp_path, capsys):
    make_config_tree(tmp_path, [profile_dict(gates=("topic",))])
    assert main(["--root", str(tmp_path), "validate"]) == 2
    assert "CONFIG ERROR" in capsys.readouterr().err


def test_dry_run_reaches_uploaded_private(tmp_path, capsys):
    root = make_config_tree(tmp_path / "cfg")
    code = main([
        "--root", str(root), "dry-run",
        "--channel", "test-channel", "--storage", str(tmp_path / "storage"),
    ])
    out = capsys.readouterr().out
    assert code == 0
    assert "IDEA_PROPOSED -> SCRIPT_DRAFTING" in out
    assert "FINAL_REVIEW -> UPLOADING" in out
    assert "Final state: UPLOADED_PRIVATE" in out
    assert (tmp_path / "storage" / "app.sqlite3").exists()


def test_dry_run_unknown_channel(tmp_path, capsys):
    root = make_config_tree(tmp_path / "cfg")
    code = main(["--root", str(root), "dry-run", "--channel", "nope", "--storage", str(tmp_path / "s")])
    assert code == 2
    assert "unknown channel 'nope'" in capsys.readouterr().err


def test_repo_example_channel_dry_run(tmp_path, capsys):
    assert main(["dry-run", "--channel", "example-channel", "--storage", str(tmp_path)]) == 0
    assert "Final state: UPLOADED_PRIVATE" in capsys.readouterr().out


def test_settings_storage_precedence(tmp_path, monkeypatch):
    monkeypatch.delenv("ENGINE_STORAGE_DIR", raising=False)
    assert load_settings(root=tmp_path).storage_dir == tmp_path / "storage"
    monkeypatch.setenv("ENGINE_STORAGE_DIR", str(tmp_path / "env"))
    settings = load_settings(root=tmp_path)
    assert settings.storage_dir == tmp_path / "env"
    assert settings.db_path == tmp_path / "env" / "app.sqlite3"
    assert settings.episodes_dir == tmp_path / "env" / "episodes"
    assert load_settings(root=tmp_path, storage_dir=tmp_path / "arg").storage_dir == tmp_path / "arg"
```

- [ ] **Step 2: Chạy test để thấy thất bại**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_cli.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'engine.cli'`).

- [ ] **Step 3: Viết `engine/settings.py`**

```python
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
```

- [ ] **Step 4: Viết `engine/cli.py` và `engine/__main__.py`**

`backend/engine/cli.py`:

```python
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from engine.config.loader import ConfigError, ConfigSet, load_config
from engine.core.audit import list_events
from engine.core.db import open_db
from engine.core.states import State
from engine.orchestrator import Orchestrator
from engine.settings import DEFAULT_ROOT, load_settings, repo_revision
from engine.workers.fakes import fake_workers

MAX_APPROVAL_ROUNDS = 10


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="engine", description="Video engine command line")
    parser.add_argument("--root", type=Path, default=None, help="repo root (default: this checkout)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("validate", help="load and check every profile and pack")
    dry = sub.add_parser("dry-run", help="run one episode end to end with fake workers")
    dry.add_argument("--channel", required=True)
    dry.add_argument("--title", default="Dry run episode")
    dry.add_argument("--storage", type=Path, default=None,
                     help="storage folder (default: <root>/storage/dry-run)")
    return parser


def _dry_run(root: Path, config: ConfigSet, args: argparse.Namespace) -> int:
    if args.channel not in config.profiles:
        print(f"unknown channel '{args.channel}'; known: {sorted(config.profiles)}", file=sys.stderr)
        return 2
    settings = load_settings(root, args.storage or root / "storage" / "dry-run")
    conn = open_db(settings.db_path)
    try:
        orch = Orchestrator(conn, config, settings.episodes_dir, fake_workers())
        episode = orch.create_episode(
            args.channel, args.title, {"title": args.title, "source": "dry-run"},
            pack_revision=repo_revision(root),
        )
        for _ in range(MAX_APPROVAL_ROUNDS):
            orch.run_until_idle()
            pending = orch.pending_approval(episode.id)
            if pending is None:
                break
            orch.decide(pending.id, approve=True, expected_hash=pending.payload_hash, decided_by="dry-run")
        for event in list_events(conn, target_id=episode.id):
            if event["event_type"] == "episode.state":
                print(f"{event['payload']['from']} -> {event['payload']['to']}")
        final = orch.episode(episode.id).state
        print(f"Episode id: {episode.id}")
        print(f"Final state: {final}")
        return 0 if final == State.UPLOADED_PRIVATE else 1
    finally:
        conn.close()


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    root = (args.root or DEFAULT_ROOT).resolve()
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
    return _dry_run(root, config, args)
```

`backend/engine/__main__.py`:

```python
from engine.cli import main

raise SystemExit(main())
```

- [ ] **Step 5: Chạy test để thấy pass**

Run: `cd backend && .venv/Scripts/python -m pytest tests/test_cli.py -v`
Expected: 6 passed.

- [ ] **Step 6: Viết `backend/README.md`**

````markdown
# Video Engine backend

Lõi Python điều phối pipeline video: cấu hình kênh, state machine, cổng duyệt, hàng đợi job, ngân sách và audit. Thiết kế: `docs/superpowers/specs/2026-12-08-video-engine-design.md`.

## Cài đặt

```bash
cd backend
py -3.12 -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"
```

## Kiểm thử

```bash
cd backend && .venv/Scripts/python -m pytest -v
```

## Dùng

Kiểm tra mọi Profile và Pack trong repo:

```bash
cd backend && .venv/Scripts/python -m engine validate
```

Chạy thử trọn một episode bằng worker giả (không tốn tiền, không gọi mạng; mọi cổng được tự duyệt với `decided_by=dry-run`):

```bash
cd backend && .venv/Scripts/python -m engine dry-run --channel example-channel
```

Dữ liệu dry run nằm ở `storage/dry-run/` (đã gitignore). Đặt biến môi trường `ENGINE_STORAGE_DIR` để đổi thư mục storage mặc định.

## Thêm kênh mới

1. Tạo `channels/<slug>/profile.yaml` (chép từ `channels/example-channel/`; `id` phải trùng tên thư mục).
2. Chạy `validate`, rồi `dry-run --channel <slug>`.

Không cần sửa code engine.
````

- [ ] **Step 7: Chạy toàn bộ test và thử CLI trên repo thật**

Run: `cd backend && .venv/Scripts/python -m pytest -v`
Expected: tất cả pass.

Run: `cd backend && .venv/Scripts/python -m engine validate`
Expected: `OK: 1 channel(s), 2 format(s), 1 style(s)`.

Run: `cd backend && .venv/Scripts/python -m engine dry-run --channel example-channel --storage ../storage/dry-run`
Expected: danh sách chuyển trạng thái từ `IDEA_PROPOSED -> SCRIPT_DRAFTING` tới `UPLOADING -> UPLOADED_PRIVATE`, rồi `Final state: UPLOADED_PRIVATE`; mã thoát 0.

Run: `git status --short`
Expected: không có file nào dưới `storage/` (đã gitignore).

- [ ] **Step 8: Commit**

```bash
git add backend/engine/settings.py backend/engine/cli.py backend/engine/__main__.py backend/README.md backend/tests/test_cli.py
git commit -m "feat(backend): engine CLI with validate and fake-worker dry run"
```

---

## Nghiệm thu sub-project 1

- [ ] `cd backend && .venv/Scripts/python -m pytest -v`: toàn bộ pass.
- [ ] `engine validate` báo OK trên repo.
- [ ] `engine dry-run --channel example-channel` kết thúc ở `UPLOADED_PRIVATE`.
- [ ] Tiêu chí 3 của spec (phần dry run): test `test_two_channels_share_one_engine` và thêm một Profile thứ hai chỉ bằng YAML rồi `dry-run` được. Phần "render được 1 phút thật" thuộc sub-project 3.
