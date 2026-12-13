from __future__ import annotations

from engine.cli import main
from engine.core.db import open_db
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
        "--root", str(root), "dry-run", "--fake-workers",
        "--channel", "test-channel", "--storage", str(tmp_path / "storage"),
    ])
    out = capsys.readouterr().out
    assert code == 0
    assert "IDEA_PROPOSED -> SCRIPT_DRAFTING" in out
    assert "FINAL_REVIEW -> UPLOADING" in out
    assert "Final state: UPLOADED_PRIVATE" in out
    assert (tmp_path / "storage" / "app.sqlite3").exists()


def test_dry_run_recovers_jobs_left_running(tmp_path, capsys):
    root = make_config_tree(tmp_path / "cfg")
    argv = ["--root", str(root), "dry-run", "--fake-workers", "--channel", "test-channel",
            "--storage", str(tmp_path / "storage")]
    assert main(argv) == 0
    conn = open_db(tmp_path / "storage" / "app.sqlite3")
    episode_id = conn.execute("SELECT id FROM episodes").fetchone()[0]
    with conn:
        for n, resource in enumerate(("claude", "claude", "gpu", "render", "net")):
            conn.execute(
                "INSERT INTO jobs (id, episode_id, stage, worker, resource, status, next_run_at, "
                "created_at, updated_at) VALUES (?, ?, 'IDEA_PROPOSED', 'x', ?, 'RUNNING', 't', 't', 't')",
                (f"stuck{n}", episode_id, resource),
            )
    conn.close()
    capsys.readouterr()
    assert main(argv) == 0
    assert "Final state: UPLOADED_PRIVATE" in capsys.readouterr().out


def test_dry_run_unknown_channel(tmp_path, capsys):
    root = make_config_tree(tmp_path / "cfg")
    code = main(["--root", str(root), "dry-run", "--fake-workers", "--channel", "nope", "--storage", str(tmp_path / "s")])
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


def test_run_episode_waits_out_a_transient_error(tmp_path, capsys):
    import argparse

    from engine.cli import _run_episode
    from engine.config.loader import load_config
    from engine.workers.fakes import fake_workers
    from tests.factories import MutableClock

    root = make_config_tree(tmp_path / "cfg")
    settings = load_settings(root, tmp_path / "storage")
    workers = fake_workers()
    workers["script"].fail_times = 1
    clock = MutableClock()
    sleeps: list[float] = []

    def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)
        clock.advance(seconds)

    args = argparse.Namespace(channel="test-channel", title="T")
    code = _run_episode(root, load_config(root), args, settings, workers, None, True, "test",
                        sleep=fake_sleep, clock=clock)
    assert code == 0
    assert len(sleeps) == 1 and 0 < sleeps[0] <= 900
    assert "Final state: UPLOADED_PRIVATE" in capsys.readouterr().out


def test_smoke_without_a_cost_line_does_not_crash(tmp_path, monkeypatch, capsys):
    import engine.cli as cli

    class Silent:
        def text(self, cc, *args, **kwargs):
            return "ok"

    monkeypatch.setattr(cli, "_claude", lambda settings: Silent())
    root = make_config_tree(tmp_path / "cfg")
    assert main(["--root", str(root), "smoke", "claude"]) == 0
    assert "Reply: ok" in capsys.readouterr().out
