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


@pytest.mark.parametrize("error_type, kind", [
    ("overloaded_error", TransientError),
    ("api_error", TransientError),
    ("rate_limit_error", TransientError),
    ("invalid_request_error", PermanentError),
])
def test_mid_stream_error_events_are_classified_by_error_type(error_type, kind):
    body = {"type": "error", "error": {"type": error_type, "message": "x"}}
    error = anthropic.APIStatusError("boom", response=httpx.Response(200, request=REQ), body=body)
    claude, _ = client(error)
    with pytest.raises(kind):
        claude.text(CallContext(), "script.write", "S", "P")


def test_research_joins_text_blocks_after_the_last_search_result():
    message = SimpleNamespace(
        content=[
            SimpleNamespace(type="text", text="Let me search."),
            SimpleNamespace(type="web_search_tool_result", content=[]),
            SimpleNamespace(type="text", text='{"word": "src", '),
            SimpleNamespace(type="text", text='"count": 3}'),
        ],
        stop_reason="end_turn", stop_details=None, usage=_usage(),
    )
    claude, _ = client(message)
    assert claude.research(CallContext(), "script.research", "S", "P", Answer).count == 3
