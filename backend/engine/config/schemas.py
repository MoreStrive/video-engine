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


class Ideas(Strict):
    per_run: int = Field(default=5, ge=1, le=20)
    outlier_ratio: float = Field(default=3.0, gt=1)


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
    ideas: Ideas = Field(default_factory=Ideas)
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
    prompts_from: str | None = None
    chapters: int | None = Field(default=None, ge=1, le=12)
    web_search_max_uses: int = Field(default=20, ge=1, le=50)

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
