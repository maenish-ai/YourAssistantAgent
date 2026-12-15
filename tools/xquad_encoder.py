"""Offline CPU encoder for Xenova/paraphrase-multilingual-MiniLM-L12-v2."""
from itertools import islice
from pathlib import Path


def _pool(hidden, attention):
    import numpy as np

    if hidden.shape != (*attention.shape, 384):
        raise ValueError('Expected 384-dimensional token embeddings')
    counts = attention.sum(axis=1, keepdims=True)
    if not counts.all():
        raise ValueError('Empty attention mask')
    pooled = (hidden * attention[..., None]).sum(axis=1) / counts
    lengths = np.linalg.norm(pooled, axis=1, keepdims=True)
    if not np.isfinite(lengths).all() or (lengths <= 0).any():
        raise ValueError('Invalid sentence embedding')
    return (pooled / lengths).tolist()


def encode(directory, texts):
    """Return one normalized 384-vector per text, preserving input order."""
    directory = Path(directory)
    tokenizer_file = directory / 'tokenizer.json'
    model = directory / 'model_quantized.onnx'
    if not model.is_file():
        model = directory / 'onnx' / model.name
    if not tokenizer_file.is_file() or not model.is_file():
        raise FileNotFoundError('Expected local tokenizer.json and model_quantized.onnx')

    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer

    tokenizer = Tokenizer.from_file(str(tokenizer_file))
    tokenizer.enable_truncation(max_length=128)
    tokenizer.no_padding()
    pad_id = tokenizer.token_to_id('<pad>')
    if pad_id is None:
        raise ValueError('Missing multilingual MiniLM padding token')
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    session = ort.InferenceSession(str(model), sess_options=options, providers=['CPUExecutionProvider'])
    names = {item.name for item in session.get_inputs()}
    if names not in ({'input_ids', 'attention_mask'}, {'input_ids', 'attention_mask', 'token_type_ids'}):
        raise ValueError('Unexpected multilingual MiniLM inputs')

    vectors = []
    source = iter(texts)
    while batch := list(islice(source, 16)):
        # Serial tokenization avoids a separate parallel worker pool.
        rows = [tokenizer.encode(text) for text in batch]
        width = max(len(row.ids) for row in rows)
        for row in rows:
            row.pad(width, pad_id=pad_id, pad_token='<pad>')
        feeds = {
            'input_ids': np.asarray([row.ids for row in rows], dtype=np.int64),
            'attention_mask': np.asarray([row.attention_mask for row in rows], dtype=np.int64),
        }
        if 'token_type_ids' in names:
            feeds['token_type_ids'] = np.asarray([row.type_ids for row in rows], dtype=np.int64)
        hidden = session.run(['last_hidden_state'], feeds)[0]
        vectors.extend(_pool(hidden, feeds['attention_mask']))
    return vectors
