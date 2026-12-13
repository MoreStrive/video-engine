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
    for fmt in cfg.formats.values():
        if fmt.prompts_from is not None and fmt.prompts_from not in cfg.formats:
            raise ConfigError(f"format '{fmt.id}': prompts_from '{fmt.prompts_from}' is not a known format")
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
