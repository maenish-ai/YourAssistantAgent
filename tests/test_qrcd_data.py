from hashlib import sha256
import json

import pytest

from tools import qrcd_data


@pytest.fixture
def corpus(tmp_path, monkeypatch):
    def write(name, question):
        pairs = [{'question': question, 'passage': ' مثال ' * 200, 'answers': [{'text': 'مثال'}]},
                 {'question': question, 'passage': 'بلا إجابة', 'answers': []}]
        raw = ''.join(json.dumps(pair, ensure_ascii=False) + '\n' for pair in pairs).encode()
        (tmp_path / name).write_bytes(raw)
        monkeypatch.setitem(qrcd_data.HASHES, name, sha256(raw).hexdigest())
        monkeypatch.setitem(qrcd_data.COUNTS, name, 2)

    for name in qrcd_data.HASHES:
        write(name, 'سؤال ' + name)
    return write


def test_full_text_order_and_binary_labels(tmp_path, corpus):
    rows = qrcd_data.load(tmp_path)
    assert list(rows) == ['train', 'dev', 'test_gold']
    for name, pairs in rows.items():
        assert pairs == [('سؤال ' + name, ' مثال ' * 200, True), ('سؤال ' + name, 'بلا إجابة', False)]


@pytest.mark.parametrize('name', ['train', 'dev', 'test_gold'])
def test_digest_precedes_json_parsing(tmp_path, corpus, name):
    (tmp_path / name).write_bytes(b'not JSON')
    with pytest.raises(ValueError, match='digest for ' + name):
        qrcd_data.load(tmp_path)


def test_unexpected_pair_count(tmp_path, corpus, monkeypatch):
    monkeypatch.setitem(qrcd_data.COUNTS, 'dev', 3)
    with pytest.raises(ValueError, match='row count for dev'):
        qrcd_data.load(tmp_path)


def test_repeated_question_within_split_allowed_but_cross_split_rejected(tmp_path, corpus):
    corpus('test_gold', 'سؤال train')
    with pytest.raises(ValueError, match='Overlapping QRCD questions in test_gold'):
        qrcd_data.load(tmp_path)
