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
