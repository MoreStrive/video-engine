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
