"""Train-only threshold selection for QRCD answerability evaluation."""

import math


_SPLITS = ('train', 'dev', 'test_gold')


def _validate(rows):
    if not isinstance(rows, list):
        raise ValueError('Expected a list of scored examples')
    positives = 0
    for row in rows:
        if not isinstance(row, (tuple, list)) or len(row) != 2:
            raise ValueError('Expected a score and an answerability label')
        score, answerable = row
        if type(score) not in (int, float) or not -1 <= score <= 1 or not math.isfinite(score):
            raise ValueError('Expected a finite score in [-1, 1]')
        if type(answerable) is not bool:
            raise ValueError('Expected a boolean answerability label')
        positives += answerable
    if positives == 0 or positives == len(rows):
        raise ValueError('Each split must contain both classes')


def _counts(rows, threshold):
    tp = tn = fp = fn = 0
    for score, answerable in rows:
        if score >= threshold:
            if answerable:
                tp += 1
            else:
                fp += 1
        elif answerable:
            fn += 1
        else:
            tn += 1
    return dict(tp=tp, tn=tn, fp=fp, fn=fn)


def summarize(splits):
    """Freeze the highest training-optimal threshold, then score every split."""
    if not isinstance(splits, dict) or set(splits) != set(_SPLITS):
        raise ValueError('Expected train, dev and test_gold splits')
    for name in _SPLITS:
        _validate(splits[name])

    train = splits['train']
    positives = sum(label for _, label in train)
    negatives = len(train) - positives

    def objective(threshold):
        counts = _counts(train, threshold)
        # Compare exact numerators. All denominators are 2 * positives * negatives.
        return counts['tp'] * negatives + counts['tn'] * positives, threshold

    threshold = max((i / 100 for i in range(101)), key=objective)
    return {
        'threshold': threshold,
        'splits': {
            name: {'chosen': _counts(splits[name], threshold), 'baseline': _counts(splits[name], .75)}
            for name in _SPLITS
        },
    }
