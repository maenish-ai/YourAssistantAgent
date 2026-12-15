import pytest

from tools.qrcd_metrics import summarize


def examples():
    return {
        'train': [(.597, True), (.58, False), (.60, False), (.60, False), (.10, False)],
        'dev': [(.59, True), (.75, False), (.74, False), (.50, True)],
        'test_gold': [(.90, True), (.85, False)],
    }


def test_balanced_accuracy_frozen_before_holdout_scoring():
    data = examples()
    result = summarize(data)
    assert result == {
        'threshold': .59,
        'splits': {
            'train': {'chosen': dict(tp=1, tn=2, fp=2, fn=0), 'baseline': dict(tp=0, tn=4, fp=0, fn=1)},
            'dev': {'chosen': dict(tp=1, tn=0, fp=2, fn=1), 'baseline': dict(tp=0, tn=1, fp=1, fn=2)},
            'test_gold': {'chosen': dict(tp=1, tn=0, fp=1, fn=0), 'baseline': dict(tp=1, tn=0, fp=1, fn=0)},
        },
    }
    data['dev'] = data['test_gold'] = [(.2, True), (.1, False)] * 100
    assert summarize(data)['threshold'] == .59


@pytest.mark.parametrize('positive, negative, threshold', [
    (.80, .20, .80), (1, 0, 1), (.5, .5, 1), (0, 1, 0), (0, -1, 0),
])
def test_grid_endpoints_and_highest_tie(positive, negative, threshold):
    data = examples()
    data['train'] = [(positive, True), (negative, False)]
    assert summarize(data)['threshold'] == threshold


@pytest.mark.parametrize('split', ['train', 'dev', 'test_gold'])
@pytest.mark.parametrize('invalid', [
    (float('nan'), True), (float('inf'), False), (-1.01, False), (1.01, True),
    (True, False), ('0.8', True), (.1, 1), (.1, 'yes'), None, (.2,),
])
def test_invalid_rows(split, invalid):
    data = examples()
    data[split].append(invalid)
    with pytest.raises(ValueError):
        summarize(data)


@pytest.mark.parametrize('split', ['train', 'dev', 'test_gold'])
@pytest.mark.parametrize('rows', [[], [(1., True)], [(0., False)], None])
def test_requires_both_classes(split, rows):
    data = examples()
    data[split] = rows
    with pytest.raises(ValueError):
        summarize(data)


def test_exact_split_names():
    data = examples()
    data['test'] = data.pop('test_gold')
    with pytest.raises(ValueError):
        summarize(data)
