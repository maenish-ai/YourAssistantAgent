"""Run the public XQuAD probe in a disposable process, without a model server."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import tempfile

import requests

from tools.evaluate_xquad_memory import HASHES, REVISION, evaluate as evaluate_lexical, load
from yaa_lite.agent.memory_retrieval import rank_owner_notes
from tools.xquad_cached import evaluate_cached
from tools.xquad_encoder import encode

MODEL = 'Xenova/paraphrase-multilingual-MiniLM-L12-v2'
VERSION = '2c4055b12046f11709e9df2c122e59ffbdc2f900'
FILES = {
    'tokenizer.json': (17082913, 'b60b6b43406a48bf3638526314f3d232d97058bc93472ff2de930d43686fa441'),
    'onnx/model_quantized.onnx': (118308126, '66fc00f5f29afcaff34092e1bdd20008ca3918265a82fb9695a551e510cc4ebc'),
}


def download(url, target, maximum):
    with requests.get(url, stream=True, timeout=(10, 60)) as response:
        response.raise_for_status()
        with target.open('xb') as output:
            for chunk in response.iter_content(1024 * 256):
                if output.tell() + len(chunk) > maximum:
                    raise ValueError('Unexpected public input size')
                output.write(chunk)


def verify_model(root):
    for name, (size, expected) in FILES.items():
        path = root / Path(name).name
        if path.stat().st_size != size or sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f'Invalid model file: {name}')


def run(root, with_qrcd=False):
    datasets = load(root)
    verify_model(root)
    report = evaluate_cached(datasets, lambda texts: encode(root, texts), diagnostics=True)
    if report['per_direction'] != 536 or len(report['metrics']) != 9:
        raise ValueError('Incomplete XQuAD evaluation')
    report['lexical'] = evaluate_lexical(datasets, rank_owner_notes)['metrics']
    if with_qrcd:
        from tools.qrcd_probe import evaluate
        report['qrcd'] = evaluate(root)
    return dict(report, model=MODEL, revision_model=VERSION, threshold=0.75)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument('--directory', type=Path)
    inputs.add_argument('--download-public', action='store_true')
    parser.add_argument('--with-qrcd', action='store_true',
                        help='Additional noncommercial QRCD research probe (CC BY-NC-ND 4.0)')
    args = parser.parse_args()
    if args.directory:
        result = run(args.directory, args.with_qrcd)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for lang in HASHES:
                name = f'xquad.{lang}.json'
                download(f'https://raw.githubusercontent.com/google-deepmind/xquad/{REVISION}/{name}',
                         root / name, 2_000_000)
            for name, (size, _) in FILES.items():
                download(f'https://huggingface.co/{MODEL}/resolve/{VERSION}/{name}',
                         root / Path(name).name, size)
            if args.with_qrcd:
                from tools.qrcd_probe import fetch
                fetch(root, download)
            result = run(root, args.with_qrcd)
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
