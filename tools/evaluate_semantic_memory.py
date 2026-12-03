"""Synthetic bilingual retrieval acceptance probe; no owner data or cloud calls.

Run against the explicitly configured trusted local embedding server:
  PYTHONPATH=src python tools/evaluate_semantic_memory.py
Exit 0 only when all positive and abstention cases pass, 1 otherwise.
"""
from __future__ import annotations

import json
import time

from yaa_lite.agent.semantic_memory import SemanticMemoryError, rank_semantic_notes

NOTES = (
    {'id': 1, 'content': 'موعد طبيب الأسنان الثلاثاء بعد الظهر'},
    {'id': 2, 'content': 'The passport is in the top desk drawer.'},
    {'id': 3, 'content': 'بحب القهوة من دون سكر'},
    {'id': 4, 'content': 'Our flight to Amman leaves on Friday morning.'},
    {'id': 5, 'content': 'مفتاح السيارة الاحتياطي في المطبخ'},
    {'id': 6, 'content': 'The weekly project meeting is on Monday.'},
    {'id': 7, 'content': 'لون المكتب أزرق'},
    {'id': 8, 'content': 'I prefer tea with no milk.'},
    {'id': 9, 'content': 'رحلة بيروت يوم السبت'},
    {'id': 10, 'content': 'University registration starts next week.'},
    {'id': 11, 'content': 'The bicycle repair shop opens on Wednesday.', 'enabled': 0},
)
# Include both cross-language directions, paraphrases, dialect, confusable
# distractors, and a disabled-note/no-match case. IDs are synthetic.
CASES = (
    ('ar_to_en_appointment', 'When do I see the dentist?', 1),
    ('en_to_ar_location', 'وين حاطط جواز السفر؟', 2),
    ('ar_to_en_preference', 'Do I take sugar in my coffee?', 3),
    ('en_to_ar_travel', 'ايمتى طيارتنا لعمان؟', 4),
    ('ar_to_en_location', 'Where is the spare car key?', 5),
    ('en_to_ar_meeting', 'متى اجتماع الشغل الأسبوعي؟', 6),
    ('arabic_paraphrase', 'شو لون طاولة الشغل؟', 7),
    ('english_paraphrase', 'Should I put milk in your tea?', 8),
    ('travel_distractor', 'أي يوم رح نسافر ع بيروت؟', 9),
    ('en_to_ar_education', 'امتى ببلش التسجيل بالجامعة؟', 10),
    ('disabled_note', 'When does the bicycle repair shop open?', None),
    ('unrelated_query', 'What is the boiling point of mercury?', None),
)


def evaluate(rank=rank_semantic_notes):
    cases = []
    for name, query, expected in CASES:
        start = time.monotonic()
        try:
            rows = rank(query, NOTES, limit=3)
            ids = [row['id'] for row in rows]
            if expected is None:
                outcome = 'passed' if not ids else 'false_positive'
            else:
                outcome = 'passed' if ids and ids[0] == expected else 'wrong_top_result'
        except SemanticMemoryError:
            ids, outcome = [], 'provider_error'
        cases.append({'case': name, 'expected_id': expected, 'returned_ids': ids,
                      'outcome': outcome, 'latency_ms': round((time.monotonic() - start) * 1000, 1)})
    positives = [case for case in cases if case['expected_id'] is not None]
    negatives = [case for case in cases if case['expected_id'] is None]
    return {'schema_version': 1, 'dataset': 'synthetic_bilingual_v1',
            'passes': sum(case['outcome'] == 'passed' for case in cases), 'total': len(cases),
            'top1_correct': sum(case['outcome'] == 'passed' for case in positives),
            'positive_total': len(positives),
            'abstention_correct': sum(case['outcome'] == 'passed' for case in negatives),
            'negative_total': len(negatives), 'cases': cases}


if __name__ == '__main__':
    report = evaluate()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(0 if report['passes'] == report['total'] else 1)
