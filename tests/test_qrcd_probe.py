import pytest

from tools.qrcd_probe import score_pairs


def test_pairs_preserve_text_labels_order_and_direction():
    rows = [(' سؤال ', 'أ', True), (' سؤال ', 'ب', False), ('أ', 'ب', True)]

    def encoder(texts):
        assert texts == [' سؤال ', 'أ', 'ب']
        return [[1.] + [0.] * 383, [.6, .8] + [0.] * 382, [-1.] + [0.] * 383]

    assert score_pairs(rows, encoder) == [(.6, True), (-1., False), (-.6, True)]


@pytest.mark.parametrize('vector', [[1.], [0.] * 384, [float('nan')] * 384])
def test_bad_embedding_fails(vector):
    with pytest.raises(ValueError):
        score_pairs([('q', 'p', True)], lambda _: [vector, vector])
