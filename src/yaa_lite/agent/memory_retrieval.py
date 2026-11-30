"""Local, bounded lexical ranking for encrypted owner notes.

Ranking runs on decrypted notes in memory only. No plaintext search index or
embedding is persisted, and this is relevance ranking rather than semantic
understanding.
"""
from __future__ import annotations

from collections import Counter
import math
import re

from .intent import normalized_command

_TOKEN = re.compile(r"[\w]+", re.UNICODE)
_STOP = frozenset({
    "من", "في", "على", "عن", "الى", "إلى", "شو", "ما", "بدي", "اريد", "أريد",
    "the", "a", "an", "and", "to", "of", "in", "on", "my", "is", "are",
})


def _tokens(value):
    return [token for token in _TOKEN.findall(normalized_command(value))
            if len(token) > 1 and token not in _STOP]


def rank_owner_notes(query, notes, *, limit=10):
    """Return visible active note rows ranked with a small in-memory BM25 score."""
    if type(limit) is not int or not 1 <= limit <= 50:
        raise ValueError("limit must be between 1 and 50")
    if not isinstance(query, str):
        return []
    query = query.strip()[:300]
    query_tokens = _tokens(query)
    if not query_tokens:
        return []
    query_phrase = " ".join(_tokens(query))
    unique_query = tuple(dict.fromkeys(query_tokens))
    documents = []
    for note in list(notes)[:200]:
        if not isinstance(note, dict) or not bool(note.get("enabled", 1)):
            continue
        content = note.get("content")
        if not isinstance(content, str):
            continue
        tokens = _tokens(content)
        if tokens:
            documents.append((note, content, " ".join(_tokens(content)), Counter(tokens), len(tokens)))
    if not documents:
        return []
    count = len(documents)
    average_length = max(1.0, sum(row[4] for row in documents) / count)
    document_frequency = Counter()
    for _, _, _, frequencies, _ in documents:
        document_frequency.update(frequencies.keys())

    ranked = []
    for note, content, normalized, frequencies, length in documents:
        score = 0.0
        phrase = bool(query_phrase and f" {query_phrase} " in f" {normalized} ")
        if phrase:
            score += 6.0
        matched = 0
        for token in unique_query:
            frequency = frequencies.get(token, 0)
            if not frequency:
                continue
            matched += 1
            df = document_frequency[token]
            inverse_frequency = math.log(1.0 + (count - df + 0.5) / (df + 0.5))
            length_norm = 1.2 * (0.25 + 0.75 * length / average_length)
            score += inverse_frequency * (frequency * 2.2) / (frequency + length_norm)
        if not matched:
            continue
        score += 1.5 * matched / len(unique_query)
        updated = str(note.get("updated_at") or note.get("created_at") or "")
        identifier = int(note.get("id") or 0)
        ranked.append((score, phrase, updated, identifier, note))
    ranked.sort(key=lambda row: (row[0], row[1], row[2], row[3]), reverse=True)
    return [row[4] for row in ranked[:limit]]
