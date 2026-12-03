"""Regression checks for ambiguous model proposals before tool dispatch."""
import json

import pytest

from yaa_lite.ai.runtime import LocalAIError, _normalize_tool_calls
from yaa_lite.fast_stream_v250 import assemble_stream


def proposal(arguments, index=0):
    return {"index": index, "id": "call_1",
            "function": {"name": "list_files", "arguments": arguments}}


def event(*choices):
    return "data: " + json.dumps({"choices": list(choices)})


@pytest.mark.parametrize("arguments", [
    '{"path":"first","path":"second"}',
    '{"value":{"nested":1,"nested":2}}',
    '{"value":NaN}', '{"value":Infinity}', '{"value":-Infinity}',
    '{"value":1e999}', {"value": [float("nan")]},
])
def test_tool_arguments_reject_ambiguous_or_nonfinite_values(arguments):
    with pytest.raises(LocalAIError) as error:
        _normalize_tool_calls([proposal(arguments)])
    assert error.value.code == "tool_call"


def test_normalization_preserves_valid_nested_arguments():
    args = {"path": "مجلد", "values": [{"a": 1}, {"a": 2}], "rate": 0.5}
    call = _normalize_tool_calls([proposal(json.dumps(args))])[0]
    assert call["arguments"] == args
    assert json.loads(call["function"]["arguments"]) == args


def test_stream_rejects_duplicate_keys_after_fragment_assembly():
    lines = [
        event({"index": 0, "delta": {"tool_calls": [proposal('{"path":"a",')]}}),
        event({"index": 0, "delta": {"tool_calls": [
            {"index": 0, "function": {"arguments": '"path":"b"}'}},
        ]}, "finish_reason": "tool_calls"}),
    ]
    with pytest.raises(LocalAIError) as error:
        assemble_stream(lines)
    assert error.value.code == "tool_call"


def test_stream_rejects_tool_calls_without_a_final_tool_calls_status():
    lines = [
        event({"index": 0, "delta": {"tool_calls": [proposal('{"path":"report.txt"}')]}}),
    ]
    with pytest.raises(LocalAIError) as error:
        assemble_stream(lines)
    assert error.value.code == "tool_call"


def test_stream_rejects_fragments_from_a_different_choice():
    lines = [
        event({"index": 0, "delta": {"tool_calls": [proposal('{"path":')]}}),
        event({"index": 1, "delta": {"tool_calls": [
            {"index": 0, "function": {"arguments": '"other"}'}},
        ]}, "finish_reason": "tool_calls"}),
    ]
    with pytest.raises(LocalAIError) as error:
        assemble_stream(lines)
    assert error.value.code == "invalid_response"


def test_stream_rejects_two_choices_in_one_event():
    lines = [event(
        {"index": 0, "delta": {"tool_calls": [proposal("{}")]}, "finish_reason": "tool_calls"},
        {"index": 1, "delta": {"content": "other"}},
    )]
    with pytest.raises(LocalAIError) as error:
        assemble_stream(lines)
    assert error.value.code == "invalid_response"


@pytest.mark.parametrize("index", [-1, True, 0.5, "0"])
def test_stream_rejects_invalid_tool_indices(index):
    with pytest.raises(LocalAIError) as error:
        assemble_stream([event({"delta": {"tool_calls": [proposal("{}", index)]},
                                "finish_reason": "tool_calls"})])
    assert error.value.code == "tool_call"


def test_stream_assembles_valid_single_choice_with_multiple_fragments():
    lines = [
        event({"index": 0, "delta": {"tool_calls": [proposal('{"path":')]}}),
        event({"index": 0, "delta": {"tool_calls": [
            {"index": 0, "function": {"arguments": '"مجلد"}'}},
        ]}, "finish_reason": "tool_calls"}),
        event(),
        "data: [DONE]",
    ]
    assert assemble_stream(lines)["tool_calls"][0]["arguments"] == {"path": "مجلد"}
