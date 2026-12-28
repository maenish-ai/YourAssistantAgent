from unittest.mock import Mock, patch

import pytest

from tools.evaluate_xquad_memory import evaluate
from tools.xquad_cached import evaluate_cached
from yaa_lite.agent import semantic_memory


def corpus():
    paragraphs = [{'context': 'other', 'qas': []} for _ in range(40)]
    paragraphs[0]['context'] = 'unused'
    paragraphs[23] = {'context': ' target ', 'qas': [
        {'id': 'a', 'question': '  أين؟ ', 'answers': [{'answer_start': 1, 'text': 'target'}]},
        {'id': 'b', 'question': 'where?', 'answers': [{'answer_start': 1, 'text': 'target'}]},
    ]}
    return {'ar': [{'paragraphs': paragraphs}], 'en': [{'paragraphs': paragraphs}]}


def test_cached_matches_production_including_threshold_and_whitespace():
    mapping = {'other': [0, 1], ' target ': [1, 0], 'أين؟': [1, 0], 'where?': [-1, 0]}

    def vectors(texts):
        return [mapping[text] for text in texts]

    original = semantic_memory._local_vectors
    with patch.object(semantic_memory, '_local_vectors', vectors):
        expected = evaluate(corpus(), semantic_memory.rank_semantic_notes)
    encode = Mock(side_effect=vectors)
    result = evaluate_cached(corpus(), encode)
    assert result == expected
    assert result['metrics']['ar->en'] == dict(top1=1, top5=1, empty=1, mrr_at_5=.5)
    encode.assert_called_once()
    texts, = encode.call_args.args
    assert len(texts) == len(mapping) and set(texts) == set(mapping)
    assert semantic_memory._local_vectors is original


@pytest.mark.parametrize('bad', [None, [], [1] * 4097, [1], [0, 0], [.8, .8], [True, 0],
                                 [float('nan'), 0], [float('inf'), 0], ['1', 0]])
def test_reject_invalid_vectors(bad):
    with pytest.raises(ValueError):
        evaluate_cached(corpus(), lambda texts: [[1, 0]] * (len(texts) - 1) + [bad])


@pytest.mark.parametrize('result', [None, [], [[1, 0]] * 5])
def test_reject_incorrect_count(result):
    with pytest.raises(ValueError, match='count'):
        evaluate_cached(corpus(), lambda texts: result)


def test_restores_provider_after_evaluation_error(monkeypatch):
    original = semantic_memory._local_vectors
    monkeypatch.setattr(semantic_memory, 'rank_semantic_notes', Mock(side_effect=RuntimeError('failed')))
    with pytest.raises(RuntimeError, match='failed'):
        evaluate_cached(corpus(), lambda texts: [[1, 0]] * len(texts))
    assert semantic_memory._local_vectors is original


def test_threshold_diagnostics_keep_unfiltered_rank_and_source_removed_hits_distinct():
    mapping = {'other': [0, 1, 0], ' target ': [1, 0, 0],
               'أين؟': [.6, 0, .8], 'where?': [0, 1, 0]}
    result = evaluate_cached(corpus(), lambda texts: [mapping[t] for t in texts], diagnostics=True)
    for metrics in result['metrics'].values():
        assert metrics['top1'] == 0
        assert metrics['empty'] == 1
        assert metrics['raw_top1'] == 1
        assert metrics['hits_without_source'] == 1


def test_threshold_sweep_tracks_exact_boundary_ties_and_source_removal():
    mapping = {'other': [.6, .8], ' target ': [1, 0],
               'أين؟': [1, 0], 'where?': [.6, .8]}
    result = evaluate_cached(corpus(), lambda texts: [mapping[t] for t in texts], diagnostics=True)
    for metrics in result['metrics'].values():
        sweep = metrics['thresholds']
        assert sweep['0.55'] == dict(top1=1, top5=1, empty=0, hits_without_source=2)
        assert sweep['0.65'] == dict(top1=1, top5=1, empty=0, hits_without_source=1)
        assert sweep['0.75'] == {key: metrics[key] for key in sweep['0.75']}

    # All candidates tie at exactly 0.55. The source is fourth in input order.
    mapping.update({'other': [1, 0], 'أين؟': [.55, (1 - .55**2)**.5],
                    'where?': [.55, (1 - .55**2)**.5]})
    report = evaluate_cached(corpus(), lambda texts: [mapping[t] for t in texts], diagnostics=True)
    sweep = report['metrics']['ar->en']['thresholds']
    assert sweep['0.55'] == dict(top1=0, top5=2, empty=0, hits_without_source=2)
    assert sweep['0.65'] == dict(top1=0, top5=0, empty=2, hits_without_source=0)


def test_sweep_rejects_drift_from_production_ranker(monkeypatch):
    monkeypatch.setattr(semantic_memory, 'rank_semantic_notes', lambda *args, **kwargs: [])
    with pytest.raises(ValueError, match='diverged'):
        evaluate_cached(corpus(), lambda texts: [[1, 0] for _ in texts], diagnostics=True)
