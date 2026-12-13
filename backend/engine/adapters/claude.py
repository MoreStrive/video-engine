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


TRANSIENT_ERROR_TYPES = {"overloaded_error", "api_error", "rate_limit_error", "timeout_error"}


def _error_type(body: Any) -> str:
    """Error type from an API error body; SSE error events arrive on a 200 response."""
    if not isinstance(body, dict):
        return ""
    inner = body.get("error")
    if isinstance(inner, dict) and isinstance(inner.get("type"), str):
        return inner["type"]
    kind = body.get("type")
    return kind if isinstance(kind, str) and kind != "error" else ""


def map_status_error(exc: anthropic.APIStatusError) -> Exception:
    status = exc.status_code
    error_type = _error_type(getattr(exc, "body", None))
    message = f"claude: HTTP {status} {type(exc).__name__}"
    if error_type in TRANSIENT_ERROR_TYPES or status in (408, 429) or status >= 500:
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


def answer_text(message: Any) -> str:
    """The final answer of a search turn: all text after the last search result (else the last block)."""
    tail: list[str] = []
    seen_result = False
    for block in message.content:
        kind = getattr(block, "type", "")
        if kind == "web_search_tool_result":
            tail, seen_result = [], True
        elif kind == "text":
            tail.append(block.text)
    if seen_result:
        return "".join(tail)
    blocks = text_blocks(message)
    return blocks[-1] if blocks else ""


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
        if mode == "text":
            return "".join(text_blocks(message))
        return answer_text(message)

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
