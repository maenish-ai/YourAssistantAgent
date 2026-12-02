"""Explicit, opt-in local embedding retrieval. No vectors or text are persisted.

The operator is responsible for selecting a trusted local embedding server.
Loopback transport alone cannot prove that the server itself is offline.
"""
from __future__ import annotations

import json
import math
import os
import re
import time
from itertools import islice

import requests


class SemanticMemoryError(RuntimeError):
    pass


def _local_vectors(texts):
    model = os.environ.get('YAA_LOCAL_EMBEDDING_MODEL', '').strip()
    port = os.environ.get('YAA_LOCAL_EMBEDDING_PORT', '8080').strip()
    if not model or len(model) > 128 or not re.fullmatch(r'[0-9]{1,5}', port) or not 1 <= int(port) <= 65535:
        raise SemanticMemoryError('Local embedding provider is not configured')
    deadline = time.monotonic() + 20
    try:
        with requests.Session() as client:
            client.trust_env = False
            with client.post(f'http://127.0.0.1:{port}/v1/embeddings',
                             json={'model': model, 'input': texts}, timeout=(2, 15),
                             allow_redirects=False, stream=True) as response:
                if response.status_code != 200:
                    raise SemanticMemoryError('Local embedding request rejected')
                payload = bytearray()
                for chunk in response.iter_content(chunk_size=65536):
                    if time.monotonic() > deadline:
                        raise SemanticMemoryError('Embedding response timed out')
                    payload.extend(chunk)
                    if len(payload) > 4_000_000:
                        raise SemanticMemoryError('Embedding response too large')
                result = json.loads(payload)
    except (requests.RequestException, ValueError) as exc:
        raise SemanticMemoryError('Local embedding request failed') from exc
    if not isinstance(result, dict) or not isinstance(result.get('data'), list):
        raise SemanticMemoryError('Invalid embedding response')
    rows = result['data']
    if len(rows) != len(texts):
        raise SemanticMemoryError('Invalid embedding count')
    by_index = {}
    dimensions = None
    for row in rows:
        if not isinstance(row, dict):
            raise SemanticMemoryError('Invalid embedding row')
        index, vector = row.get('index'), row.get('embedding')
        if (type(index) is not int or not 0 <= index < len(texts) or index in by_index
                or not isinstance(vector, list) or not 1 <= len(vector) <= 4096):
            raise SemanticMemoryError('Invalid embedding shape')
        if dimensions is None:
            dimensions = len(vector)
        if len(vector) != dimensions:
            raise SemanticMemoryError('Inconsistent embedding dimensions')
        if any(type(v) not in (int, float) or abs(v) > 1e12 or not math.isfinite(v) for v in vector):
            raise SemanticMemoryError('Invalid embedding value')
        norm = math.hypot(*vector)
        if not norm:
            raise SemanticMemoryError('Zero embedding')
        by_index[index] = [v / norm for v in vector]
    return [by_index[i] for i in range(len(texts))]


def _note_is_enabled(row):
    """Fail closed unless the stored consent flag has a canonical enabled value."""
    value = row.get('enabled', 1)
    return value is True or (type(value) is int and value == 1)


def rank_semantic_notes(query, notes, *, limit=5):
    """Rank only active, caller-authorized notes; never fall back to cloud."""
    if type(limit) is not int or not 1 <= limit <= 20:
        raise ValueError('Invalid result limit')
    if not isinstance(query, str) or not 1 <= len(query.strip()) <= 300:
        return []
    rows = [row for row in islice(notes, 20) if isinstance(row, dict) and _note_is_enabled(row)
            and isinstance(row.get('content'), str) and 1 <= len(row['content']) <= 300]
    if not rows:
        return []
    query_vector, *vectors = _local_vectors([query.strip(), *(row['content'] for row in rows)])
    ranked = []
    for index, vector in enumerate(vectors):
        score = math.fsum(a * b for a, b in zip(query_vector, vector))
        # Conservative initial threshold; model-specific relevance is not yet calibrated.
        if score >= 0.75:
            ranked.append((score, index))
    ranked.sort(key=lambda result: (-result[0], result[1]))
    return [rows[index] for _, index in ranked[:limit]]
