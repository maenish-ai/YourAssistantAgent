import pytest

from yaa_lite.ai.profiles import QWEN
from yaa_lite.ai.runtime import LocalAIError, LocalAIRuntime


TOOLS = [{
    "type": "function",
    "function": {
        "name": "list_files",
        "parameters": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
            "additionalProperties": False,
        },
    },
}]


def call(name="list_files", arguments='{"path":"."}', identifier="call_1"):
    return {"id": identifier, "function": {"name": name, "arguments": arguments}}


@pytest.mark.parametrize("proposals", [
    [call(name="type_text")],
    [call(arguments="{}")],
    [call(arguments='{"path":".","overwrite":true}')],
    [call(), call()],
])
def test_rejects_out_of_contract_tool_proposals(monkeypatch, proposals):
    runtime = LocalAIRuntime(retry_count=0)
    monkeypatch.setattr(runtime, "_post", lambda *args, **kwargs: {
        "choices": [{"finish_reason": "tool_calls", "message": {"tool_calls": proposals}}],
    })
    with pytest.raises(LocalAIError, match="model") as error:
        runtime.native_turn(QWEN, [], TOOLS, 128, 10)
    assert error.value.code == "tool_call"


def test_accepts_proposal_with_advertised_tool_and_required_arguments(monkeypatch):
    runtime = LocalAIRuntime(retry_count=0)
    monkeypatch.setattr(runtime, "_post", lambda *args, **kwargs: {
        "choices": [{"finish_reason": "tool_calls", "message": {"tool_calls": [call()]}}],
    })
    result = runtime.native_turn(QWEN, [], TOOLS, 128, 10)
    assert result["tool_calls"][0]["arguments"] == {"path": "."}


def test_streaming_turn_rejects_unadvertised_tool(monkeypatch):
    from yaa_lite import fast_stream_v250 as stream

    class Response:
        ok = True

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def iter_lines(self):
            return iter(())

    monkeypatch.setenv("GROQ_API_KEY", "offline-test-key")
    monkeypatch.delenv("YAA_LOCAL_MODEL", raising=False)
    monkeypatch.setattr(stream, "_APPLIED", False)
    # Register the original method for teardown before applying the patch.
    monkeypatch.setattr(LocalAIRuntime, "native_turn", LocalAIRuntime.native_turn)
    stream.apply_stream_v250()
    monkeypatch.setattr(stream.requests, "post", lambda *a, **kw: Response())
    monkeypatch.setattr(stream, "assemble_stream", lambda *a, **kw: {
        "content": "",
        "tool_calls": [{"id": "call_1", "name": "type_text", "arguments": {}}],
    })
    with pytest.raises(LocalAIError) as error:
        LocalAIRuntime(retry_count=0).native_turn(QWEN, [], TOOLS, 128, 10, status=lambda _: None)
    assert error.value.code == "tool_call"


@pytest.mark.parametrize("value,schema", [
    (True, {"type": "integer"}),
    (81, {"type": "integer", "maximum": 80}),
    (-1, {"type": "integer", "minimum": 0}),
    ("unlisted", {"type": "string", "enum": ["focus", "close"]}),
    (["CTRL", 5], {"type": "array", "items": {"type": "string"}}),
])
def test_rejects_invalid_advertised_values(value, schema):
    from yaa_lite.ai.runtime import _validate_tool_contract

    tools = [{"type": "function", "function": {"name": "test", "parameters": {
        "properties": {"value": schema},
    }}}]
    with pytest.raises(LocalAIError, match="argument values"):
        _validate_tool_contract([{"id": "test", "name": "test", "arguments": {"value": value}}], tools)



@pytest.mark.parametrize("value,schema", [
    (
        {"path": "report.txt", "unexpected": True},
        {"type": "object", "properties": {"path": {"type": "string"}},
         "required": ["path"], "additionalProperties": False},
    ),
    (
        {"nested": {}},
        {"type": "object", "properties": {
            "nested": {"type": "object", "properties": {"mode": {"type": "string"}},
                       "required": ["mode"], "additionalProperties": False},
        }},
    ),
    (["CTRL", "CTRL"], {"type": "array", "items": {"type": "string"}, "uniqueItems": True}),
    (["one", "two"], {"type": "array", "items": {"type": "string"}, "maxItems": 1}),
    ("123", {"type": "string", "pattern": "^[a-z]+$"}),
    ("long", {"type": "string", "maxLength": 3}),
    (4, {"type": "integer", "exclusiveMinimum": 4}),
])
def test_rejects_nested_or_collection_values_outside_advertised_constraints(value, schema):
    from yaa_lite.ai.runtime import _validate_tool_contract

    tools = [{"type": "function", "function": {"name": "test", "parameters": {
        "properties": {"value": schema},
    }}}]
    with pytest.raises(LocalAIError, match="argument values"):
        _validate_tool_contract([{"id": "test", "name": "test", "arguments": {"value": value}}], tools)


def test_accepts_nested_arguments_that_satisfy_advertised_constraints():
    from yaa_lite.ai.runtime import _validate_tool_contract

    schema = {"type": "object", "properties": {
        "steps": {"type": "array", "minItems": 1, "maxItems": 2, "items": {
            "type": "object", "properties": {
                "id": {"type": "string", "pattern": "^[a-z]+$"},
                "arguments": {"type": "object", "properties": {}, "additionalProperties": False},
            }, "required": ["id", "arguments"], "additionalProperties": False,
        }},
    }, "required": ["steps"], "additionalProperties": False}
    tools = [{"type": "function", "function": {"name": "test", "parameters": schema}}]
    _validate_tool_contract([{"id": "test", "name": "test", "arguments": {
        "steps": [{"id": "inventory", "arguments": {}}],
    }}], tools)


@pytest.mark.parametrize("reason", [None, "stop", "content_filter"])
def test_native_turn_rejects_unfinished_tool_even_with_valid_arguments(monkeypatch, reason):
    runtime = LocalAIRuntime(retry_count=0)
    monkeypatch.setattr(runtime, "_post", lambda *args, **kwargs: {
        "choices": [{"finish_reason": reason, "message": {"tool_calls": [call()]}}],
    })
    with pytest.raises(LocalAIError, match="finish"):
        runtime.native_turn(QWEN, [], TOOLS, 128, 10)
