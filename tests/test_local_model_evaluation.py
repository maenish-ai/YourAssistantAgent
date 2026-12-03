from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

from yaa_lite.ai.profiles import QWEN
from yaa_lite.ai.runtime import LocalAIError


_spec = spec_from_file_location(
    "evaluate_local_model", Path(__file__).resolve().parents[1] / "tools" / "evaluate_local_model.py"
)
evaluation = module_from_spec(_spec)
_spec.loader.exec_module(evaluation)


@pytest.mark.parametrize(("actual", "expected", "outcome"), [
    ({"offset": 12}, {"offset": 12}, "passed"),
    ({"offset": 13}, {"offset": 12}, "incorrect_arguments"),
    ({"offset": True}, {"offset": 1}, "incorrect_arguments"),
    ({"offset": 12, "extra": 2}, {"offset": 12}, "incorrect_arguments"),
    ({"offset": 12.0}, {"offset": 12}, "incorrect_arguments"),
])
def test_evaluation_matches_exact_argument_keys_values_and_types(actual, expected, outcome):
    turn = {"content": "", "tool_calls": [{"name": "list_windows", "arguments": actual}]}
    assert evaluation.assess_turn(turn, "list_windows", expected) == (["list_windows"], outcome)


def test_machine_readable_report_separates_errors_and_incorrect_proposals(monkeypatch):
    monkeypatch.setattr(evaluation, "CASES", [
        ("wrong_tool", "Synthetic open windows prompt", "list_windows", {}),
        ("provider_issue", "Synthetic open windows prompt", "list_windows", {}),
        ("answer_only", "Synthetic definition prompt", None, None),
    ])

    class Runtime:
        replies = iter([
            {"content": "", "tool_calls": [{"name": "list_applications", "arguments": {"query": "unreported"}}]},
            LocalAIError("unreported internal details", code="local_response"),
            {"content": "synthetic reply", "tool_calls": []},
        ])

        def native_turn(self, *_args, **_kwargs):
            reply = next(self.replies)
            if isinstance(reply, LocalAIError):
                raise reply
            return reply

    report = evaluation.evaluate(Runtime(), QWEN)
    assert report["schema_version"] == 2
    assert (report["passes"], report["total"]) == (1, 3)
    assert [case["outcome"] for case in report["cases"]] == [
        "incorrect_tool_selection", "provider_error", "passed",
    ]
    assert report["cases"][1]["error"] == "local_response"
    assert "unreported" not in str(report)


@pytest.mark.parametrize(("reply", "expected"), [
    ({"content": " TrainingDocument ", "tool_calls": []}, "passed"),
    ({"content": "DifferentWindow", "tool_calls": []}, "incorrect_evidence"),
    ({"content": "", "tool_calls": []}, "missing_text"),
    ({"content": "TrainingDocument", "tool_calls": [{"name": "list_applications"}]}, "unexpected_tool"),
])
def test_evidence_case_requires_observed_answer_without_followup_tool(monkeypatch, reply, expected):
    monkeypatch.setattr(evaluation, "CASES", [(evaluation._EVIDENCE_CASE, "Synthetic inventory question", None, None)])

    class Runtime:
        def native_turn(self, _profile, messages, _tools, **_kwargs):
            assert [message["role"] for message in messages] == ["system", "user", "assistant", "tool"]
            assert messages[2]["tool_calls"][0]["id"] == messages[3]["tool_call_id"]
            return reply

    case = evaluation.evaluate(Runtime(), QWEN)["cases"][0]
    assert case["outcome"] == expected
    assert case["expected_text"] == "TrainingDocument"
    assert "DifferentWindow" not in str(case)
