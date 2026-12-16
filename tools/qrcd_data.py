"""Load the original QRCD 1.2 JSON Lines splits for offline evaluation."""
from hashlib import sha256
import json
from pathlib import Path


# Local filename, SHA-256 of the original bytes, number of question-passage pairs.
HASHES = {
    'train': '91adba931cc827bc2079a4c886a9b438ed9de443ebe531ee78bdd43ad4ca6e46',
    'dev': '8cecfdc7633b2fd7b8a8cff2fbd8af1bee732e19596d7e1c86d8e07fb5498da0',
    'test_gold': '215a6b742768770dd64aaa786e6b35edecf5c03bbae71838f08b77779ca832ad',
}
COUNTS = {'train': 992, 'dev': 163, 'test_gold': 407}


def load(root):
    """Return full text pairs and answer-presence labels in original file order."""
    splits = {}
    seen_questions = set()
    for name, expected in HASHES.items():
        with (Path(root) / name).open('rb') as stream:
            raw = stream.read(2_000_001)
        if sha256(raw).hexdigest() != expected:
            raise ValueError(f'Unexpected QRCD digest for {name}')
        lines = raw.splitlines()
        if len(lines) != COUNTS[name]:
            raise ValueError(f'Unexpected QRCD row count for {name}')
        pairs = []
        for line in lines:
            record = json.loads(line)
            question, passage, answers = record['question'], record['passage'], record['answers']
            if not (isinstance(question, str) and question.strip()
                    and isinstance(passage, str) and passage.strip() and isinstance(answers, list)):
                raise ValueError(f'Invalid QRCD pair in {name}')
            pairs.append((question, passage, bool(answers)))
        questions = {question for question, _, _ in pairs}
        if seen_questions.intersection(questions):
            raise ValueError(f'Overlapping QRCD questions in {name}')
        seen_questions.update(questions)
        splits[name] = pairs
    return splits
