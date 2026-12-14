from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

from yaa_lite.agent.memory_retrieval import rank_owner_notes
from yaa_lite.agent.semantic_memory import SemanticMemoryError

_spec = spec_from_file_location('evaluation', Path(__file__).resolve().parents[1] / 'tools/evaluate_xquad_memory.py')
evaluation = module_from_spec(_spec)
_spec.loader.exec_module(evaluation)


def corpus():
    paragraphs = [{'context': 'passage ' + str(i), 'qas': []} for i in range(20)]
    paragraphs[1]['qas'] = [{'id': 'q', 'question': 'where?', 'answers': [{'text': '1', 'answer_start': 8}]}]
    return [{'paragraphs': paragraphs}]


def test_ranking_metrics():
    data = dict(ar=corpus(), en=corpus())
    result = evaluation.evaluate(data, lambda q, notes, limit: notes[:limit])
    assert result['per_direction'] == 1
    assert len(result['metrics']) == 4
    assert result['metrics']['ar->en'] == dict(top1=0, top5=1, empty=0, mrr_at_5=.5)


def test_missing_prefix_answer_excluded():
    data = corpus()
    data[0]['paragraphs'][1]['context'] = 'x' * 301 + '1'
    data[0]['paragraphs'][1]['qas'][0]['answers'][0]['answer_start'] = 301
    with pytest.raises(ValueError):
        evaluation.aligned(dict(ar=data, en=corpus()))


def test_model_failure_does_not_count_as_abstention():
    def failed(*args, **kwargs):
        raise SemanticMemoryError()
    with pytest.raises(SemanticMemoryError):
        evaluation.evaluate(dict(ar=corpus()), failed)


def test_corpus_integrity(tmp_path):
    (tmp_path / 'xquad.ar.json').write_bytes(b'{}')
    with pytest.raises(ValueError, match='digest'):
        evaluation.load(tmp_path)


@pytest.mark.parametrize('variant', ['المكتبة', 'بالمكتبة', 'والمكتبة', 'للمكتبة'])
def test_article_bonus_cannot_add_candidates(variant):
    rows = [{'id': 1, 'content': 'ساعات ' + variant}, {'id': 2, 'content': 'ساعات المدرسة'},
            {'id': 3, 'content': variant}, {'id': 4, 'content': 'ساعات مكتبة', 'enabled': 0}]
    assert [r['id'] for r in rank_owner_notes('ساعات مكتبة', rows)] == [1, 2]
