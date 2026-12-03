from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

_spec = spec_from_file_location(
    "evaluate_lexical_memory",
    Path(__file__).resolve().parents[1] / "tools" / "evaluate_lexical_memory.py",
)
evaluation = module_from_spec(_spec)
_spec.loader.exec_module(evaluation)


def test_synthetic_bilingual_lexical_memory_acceptance():
    report = evaluation.evaluate()
    assert (report["passes"], report["total"]) == (12, 12)
    assert (report["top1_correct"], report["positive_total"]) == (10, 10)
    assert (report["abstention_correct"], report["negative_total"]) == (2, 2)
    assert all(case["outcome"] == "passed" for case in report["cases"])


def test_synthetic_evaluation_contains_disabled_and_unrelated_negative_cases():
    assert any(row.get("enabled") == 0 for row in evaluation.NOTES)
    assert sum(expected is None for _, _, expected in evaluation.CASES) == 2
