from types import SimpleNamespace

import pytest

from tools.xquad_encoder import _pool, encode


def test_missing_local_files_fail_before_importing_optional_packages(tmp_path):
    with pytest.raises(FileNotFoundError, match='tokenizer.json'):
        encode(tmp_path, ['مرحبا'])


def test_masked_pooling_and_invalid_outputs():
    np = pytest.importorskip('numpy')
    mask = np.array([[1, 1, 0]])
    hidden = np.zeros((1, 3, 384), dtype=np.float32)
    hidden[0, 0, 0] = 3
    hidden[0, 1, 1] = 4
    hidden[0, 2] = 99
    vector, = _pool(hidden, mask)
    assert vector == pytest.approx([0.6, 0.8] + [0.] * 382)
    with pytest.raises(ValueError, match='384'):
        _pool(hidden[:, :, :-1], mask)
    with pytest.raises(ValueError, match='mask'):
        _pool(hidden, np.zeros_like(mask))
    for value in (0, np.nan):
        with pytest.raises(ValueError, match='Invalid'):
            _pool(np.full_like(hidden, value), mask)


@pytest.mark.parametrize('nested', [False, True])
def test_tokenization_and_batch_limits(tmp_path, monkeypatch, nested):
    np = pytest.importorskip('numpy')
    ort = pytest.importorskip('onnxruntime')
    tokenizers = pytest.importorskip('tokenizers')
    vocab = {'<unk>': 0, '<pad>': 1, 'مرحبا': 2, 'hello': 3}
    tokenizer = tokenizers.Tokenizer(tokenizers.models.WordLevel(vocab, unk_token='<unk>'))
    tokenizer.pre_tokenizer = tokenizers.pre_tokenizers.Whitespace()
    tokenizer.save(str(tmp_path / 'tokenizer.json'))
    model = (tmp_path / 'onnx' if nested else tmp_path) / 'model_quantized.onnx'
    model.parent.mkdir(exist_ok=True)
    model.touch()
    sizes = []

    class Session:
        def __init__(self, path, sess_options, providers):
            assert path == str(model)
            assert providers == ['CPUExecutionProvider']
            assert sess_options.intra_op_num_threads == 2
            assert sess_options.inter_op_num_threads == 1
            assert sess_options.execution_mode == ort.ExecutionMode.ORT_SEQUENTIAL

        def get_inputs(self):
            names = ['input_ids', 'attention_mask']
            if nested:
                names.append('token_type_ids')
            return [SimpleNamespace(name=name) for name in names]

        def run(self, outputs, feeds):
            assert outputs == ['last_hidden_state']
            assert set(feeds) == {item.name for item in self.get_inputs()}
            assert all(arr.dtype == np.int64 for arr in feeds.values())
            ids = feeds['input_ids']
            sizes.append(ids.shape)
            assert np.array_equal(feeds['attention_mask'], ids != 1)
            return [np.eye(384, dtype=np.float32)[ids]]

    monkeypatch.setattr(ort, 'InferenceSession', Session)
    texts = ['مرحبا ' * 150] + ['hello'] * 15 + ['مرحبا hello']
    vectors = encode(tmp_path, iter(texts))
    assert sizes == [(16, 128), (1, 2)]
    assert len(vectors) == 17 and all(len(row) == 384 for row in vectors)
    assert vectors[0][2] == 1 and vectors[1][3] == 1
    assert vectors[-1][2:4] == pytest.approx([2 ** -0.5] * 2)
    assert encode(tmp_path, []) == []


def test_reject_wrong_weight_length_and_digest(tmp_path, monkeypatch):
    from tools import evaluate_minilm
    from hashlib import sha256

    monkeypatch.setattr(evaluate_minilm, 'FILES', {
        'onnx/example': (3, sha256(b'abc').hexdigest()),
    })
    path = tmp_path / 'example'
    for content in (b'bad', b'abcd'):
        path.write_bytes(content)
        with pytest.raises(ValueError, match='Invalid model file'):
            evaluate_minilm.verify_model(tmp_path)
    path.write_bytes(b'abc')
    evaluate_minilm.verify_model(tmp_path)
