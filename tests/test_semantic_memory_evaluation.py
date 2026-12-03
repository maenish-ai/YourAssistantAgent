from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from yaa_lite.agent.semantic_memory import SemanticMemoryError

_spec = spec_from_file_location('evaluate_semantic_memory', Path(__file__).resolve().parents[1] / 'tools' / 'evaluate_semantic_memory.py')
evaluation = module_from_spec(_spec)
_spec.loader.exec_module(evaluation)


def test_evaluation_checks_top_one_and_abstention_separately(monkeypatch):
    monkeypatch.setattr(evaluation, 'CASES', [('positive', 'q1', 1), ('wrong', 'q2', 2),
                                            ('negative', 'q3', None), ('false', 'q4', None),
                                            ('error', 'q5', 1)])
    def rank(query, notes, *, limit):
        assert limit == 3
        assert notes is evaluation.NOTES
        if query == 'q5':
            raise SemanticMemoryError('internal endpoint detail')
        return {'q1': [{'id': 1}], 'q2': [{'id': 1}, {'id': 2}],
                'q3': [], 'q4': [{'id': 3}]}[query]
    report = evaluation.evaluate(rank)
    assert (report['passes'], report['total']) == (2, 5)
    assert (report['top1_correct'], report['positive_total']) == (1, 3)
    assert (report['abstention_correct'], report['negative_total']) == (1, 2)
    assert [case['outcome'] for case in report['cases']] == ['passed', 'wrong_top_result', 'passed', 'false_positive', 'provider_error']
    assert 'internal endpoint detail' not in str(report)


def test_synthetic_dataset_has_valid_targets_and_disabled_negative():
    visible = {row['id'] for row in evaluation.NOTES if row.get('enabled', 1)}
    assert all(expected in visible or expected is None for _, _, expected in evaluation.CASES)
    assert any(not row.get('enabled', 1) for row in evaluation.NOTES)
    assert sum(expected is None for _, _, expected in evaluation.CASES) >= 2
