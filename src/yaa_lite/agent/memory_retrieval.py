"""Local, bounded lexical and bilingual concept ranking for encrypted owner notes.

Ranking runs on decrypted notes in memory only. No plaintext search index or
embedding is persisted. A small fixed vocabulary supports cross-language
matches; it is not general semantic understanding or embedding retrieval.
"""
from __future__ import annotations

from collections import Counter
from itertools import islice
import math
import re

from .intent import normalized_command
from .memory_consent import note_is_enabled

_TOKEN = re.compile(r"[\w]+", re.UNICODE)
_MAX_NOTE_CHARS = 8000
# Fold digit scripts only during note matching. Keep leading zeros and original text.
_SEARCH_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_STOP = frozenset({
    # Arabic question framing and common Jordanian conversational fillers.
    "من", "في", "على", "عن", "الى", "إلى", "شو", "ما", "بدي", "اريد", "أريد",
    "وين", "وينه", "وينها", "ايمتى", "امتى", "متى", "اي", "أي", "يوم", "ايام", "أيام",
    "كيف", "مين", "هل", "حاطط", "حاط", "حطيت", "اللي", "رح", "ببلش", "ببدأ", "بتبدأ",
    "عندي", "عندنا", "انا", "احنا", "انت", "انتي", "هو", "هي", "هم", "الشغل",
    "مع", "بدون", "من دون",
    # English question framing and grammatical filler.
    "the", "a", "an", "and", "to", "of", "in", "on", "my", "me", "is", "are",
    "when", "where", "what", "who", "which", "why", "do", "does", "did", "i", "we",
    "you", "your", "our", "should", "put", "take", "see", "was", "were", "have",
    "has", "had", "for", "at", "this", "that", "it", "there", "tell", "find",
    "next", "starts", "start",
})


def _tokens(value):
    tokens = [token for token in _TOKEN.findall(normalized_command(value).translate(_SEARCH_DIGITS))
              if len(token) > 1 and token not in _STOP]
    # In "جواز السفر", السفر completes the passport phrase rather than adding
    # an independent travel constraint. Elsewhere it remains searchable.
    if any(token in {"جواز", "الجواز", "جوازات", "جوازنا"} for token in tokens):
        tokens = [token for token in tokens if token != "السفر"]
    return tokens


# Deliberately small, fixed bilingual concept vocabulary. No model calls,
# persistent index, inferred personal facts or changes to original note text.
_CONCEPT_GROUPS = (
    ("appointment", "appointments", "موعد", "الموعد", "مواعيد", "المواعيد",
     "dentist", "doctor", "طبيب", "الطبيب", "طبيبة", "الطبيبة", "اسنان", "الاسنان"),
    ("meeting", "meetings", "اجتماع", "الاجتماع", "اجتماعات", "الاجتماعات"),
    ("travel", "trip", "trips", "سفر", "رحلة", "الرحلة", "رحلات", "flight", "flights",
     "plane", "airplane", "السفر", "طيارة", "الطيارة", "طياره", "طائرة", "الطائرة", "طيارتنا", "نسافر"),
    ("birthday", "birthdays", "ميلاد", "الميلاد"),
    ("color", "colour", "colors", "colours", "لون", "اللون", "الوان", "الالوان"),
    ("blue", "ازرق", "الازرق", "زرقاء", "الزرقاء"),
    ("green", "اخضر", "الاخضر", "خضراء", "الخضراء"),
    ("red", "احمر", "الاحمر", "حمراء", "الحمراء"),
    ("school", "schools", "مدرسة", "المدرسة", "مدارس", "المدارس"),
    ("university", "universities", "جامعة", "الجامعة", "جامعات", "الجامعات"),
    ("passport", "passports", "جواز", "الجواز", "جوازات", "جوازنا"),
    ("coffee", "قهوة", "القهوة", "قهوه"),
    ("sugar", "سكر", "السكر"),
    ("tea", "شاي", "الشاي"),
    ("milk", "حليب", "الحليب"),
    ("key", "keys", "مفتاح", "المفتاح", "مفاتيح"),
    ("car", "cars", "سيارة", "السيارة", "سيارات"),
    ("spare", "احتياطي", "الاحتياطي", "احتياطية"),
    ("weekly", "week", "weekly", "اسبوعي", "الاسبوعي", "اسبوعية", "الاسبوعية"),
    ("desk", "table", "office", "مكتب", "المكتب", "طاولة", "الطاولة"),
    ("registration", "register", "registration", "enrollment", "enrolment",
     "تسجيل", "التسجيل", "تسجل", "يسجل"),
    ("amman", "عمان"),
    ("beirut", "بيروت"),
)
_CONCEPT_BY_TOKEN = {
    token: group_id
    for group_id, group in enumerate(_CONCEPT_GROUPS)
    for token in group
}


def _concept_forms(token):
    """Return at most three conservative Arabic clitic/article variants."""
    forms = {token}
    pending = [(token, 0)]
    while pending:
        value, depth = pending.pop()
        if depth >= 3:
            continue
        candidates = []
        if value.startswith("ال") and len(value) > 4:
            candidates.append(value[2:])
        if value.startswith(("و", "ف", "ب", "ك", "ل")) and len(value) > 4:
            candidates.append(value[1:])
        for candidate in candidates:
            if candidate not in forms:
                forms.add(candidate)
                pending.append((candidate, depth + 1))
    return forms


def _concepts(tokens):
    concepts = set()
    for token in tokens:
        for form in _concept_forms(token):
            group_id = _CONCEPT_BY_TOKEN.get(form)
            if group_id is not None:
                concepts.add(group_id)
    return concepts


def _article_form(token):
    """Conservative Arabic article variants for reranking existing matches only."""
    if len(token) >= 4 and re.fullmatch(r"[ء-ي]+", token):
        for prefix in ("وال", "بال", "كال", "فال", "لل", "ال"):
            if token.startswith(prefix) and len(token) >= len(prefix) + 4:
                return token[len(prefix):]
        return token
    return None


def rank_owner_notes(query, notes, *, limit=10):
    """Return visible active note rows ranked with BM25 and a lower-priority concept fallback."""
    if type(limit) is not int or not 1 <= limit <= 50:
        raise ValueError("limit must be between 1 and 50")
    if not isinstance(query, str):
        return []
    query = query.strip()[:300]
    query_tokens = _tokens(query)
    if not query_tokens:
        return []
    query_phrase = " ".join(query_tokens)
    unique_query = tuple(dict.fromkeys(query_tokens))
    query_concepts = _concepts(unique_query)
    arabic = {token: form for token in unique_query if (form := _article_form(token))}
    # Do not disclose an unrelated note based on a familiar word when the
    # query also specifies an unknown entity or other unrecognized constraint.
    allow_concept_only = bool(query_concepts) and all(
        _concepts((token,)) for token in unique_query
    )
    documents = []
    for note in islice(notes, 200):
        if not note_is_enabled(note):
            continue
        content = note.get("content")
        if not isinstance(content, str) or len(content) > _MAX_NOTE_CHARS:
            continue
        tokens = _tokens(content)
        if tokens:
            documents.append((note, content, " ".join(tokens), Counter(tokens), len(tokens)))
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
        if not matched and (not allow_concept_only or not query_concepts.issubset(_concepts(frequencies))):
            continue
        if matched and arabic:
            missing = {form for token, form in arabic.items() if token not in frequencies}
            if missing:
                variants = {_article_form(token) for token in frequencies if token not in unique_query}
                score += 1.0 * len(missing & variants)
        score += 1.5 * matched / len(unique_query)
        # Lexical evidence always outranks a vocabulary-only match.
        if not matched:
            score = 1.0
        updated = str(note.get("updated_at") or note.get("created_at") or "")
        identifier = int(note.get("id") or 0)
        ranked.append((bool(matched), score, phrase, updated, identifier, note))
    ranked.sort(key=lambda row: row[:5], reverse=True)
    return [row[5] for row in ranked[:limit]]
