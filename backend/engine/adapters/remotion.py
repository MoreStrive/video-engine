from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path, PurePosixPath
from typing import Protocol

from engine.workers.base import PermanentError, TransientError

GB = 1024**3
SECRET_ENV = ('ANTHROPIC_API_KEY', 'YOUTUBE_API_KEY')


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
        env = {k: v for k, v in os.environ.items() if k not in SECRET_ENV}
        return self.run(cmd, cwd=self.studio_dir, capture_output=True, text=True, env=env,
                        encoding="utf-8", errors="replace", timeout=timeout, check=False)

    def validate(self, episode_json: Path) -> list[str]:
        try:
            proc = self._exec(self._cmd("validate-episode.ts", str(episode_json)), 600)
        except subprocess.TimeoutExpired as exc:
            raise TransientError("validate-episode timed out after 600s") from exc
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
        with tempfile.TemporaryDirectory(prefix="render-", dir=self.tmp_dir,
                                         ignore_cleanup_errors=True) as work_name:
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
        if hook and hook.lstrip().startswith("-"):  # the studio parser takes `--hook <text>` only
            raise PermanentError("hook text must not start with '-'")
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
