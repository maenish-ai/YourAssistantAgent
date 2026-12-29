import pytest

from yaa_lite.agent.memory_retrieval import rank_owner_notes


def test_exact_arabic_phrase_ranks_above_partial_overlap():
    notes = [
        {"id": 1, "content": "المدرسة تفتح يوم الأحد"},
        {"id": 2, "content": "تقارير المدرسة الشهرية"},
    ]
    ranked = rank_owner_notes("تقارير المدرسة", notes)
    assert [row["id"] for row in ranked] == [2, 1]


def test_arabic_hamza_and_diacritics_match_without_persisted_index():
    notes = [{"id": 7, "content": "أُفضّل اللون الأزرق"}]
    assert rank_owner_notes("الازرق", notes)[0]["id"] == 7


def test_disabled_or_unreadable_notes_are_not_returned():
    notes = [
        {"id": 1, "content": "اللون الأزرق", "enabled": 0},
        {"id": 2, "content": None, "enabled": 1},
        {"id": 3, "content": "اللون الأزرق", "enabled": 1},
    ]
    assert [row["id"] for row in rank_owner_notes("الأزرق", notes)] == [3]


def test_empty_queries_and_invalid_limits_are_bounded():
    assert rank_owner_notes("   ", [{"id": 1, "content": "hello"}]) == []
    assert rank_owner_notes("x", [{"id": 1, "content": "x"}]) == []
    with pytest.raises(ValueError):
        rank_owner_notes("hello", [], limit=0)
    with pytest.raises(ValueError):
        rank_owner_notes("hello", [], limit=True)


def test_results_are_stable_and_limited():
    notes = [{"id": index, "content": "تفضيل اللون الأزرق", "updated_at": f"2026-01-{index:02d}"}
             for index in range(1, 10)]
    ranked = rank_owner_notes("اللون الأزرق", notes, limit=3)
    assert [row["id"] for row in ranked] == [9, 8, 7]


def test_bilingual_concept_fallback_in_both_directions():
    notes = [{"id": 1, "content": "موعد الجامعة يوم الأحد"},
             {"id": 2, "content": "Blue is my favorite colour"}]
    assert [row["id"] for row in rank_owner_notes("university appointment", notes)] == [1]
    assert [row["id"] for row in rank_owner_notes("اللون الازرق", notes)] == [2]


def test_lexical_matches_precede_concept_only_matches():
    notes = [{"id": 1, "content": "Blue"},
             {"id": 2, "content": "ازرق زرقاء", "updated_at": "2026-12-01"}]
    assert [row["id"] for row in rank_owner_notes("blue", notes)] == [1, 2]


def test_concepts_require_whole_tokens_and_all_recognized_query_concepts():
    notes = [{"id": 1, "content": "blueberry"},
             {"id": 2, "content": "اللون الازرق"},
             {"id": 3, "content": "الجامعة"},
             {"id": 4, "content": "الجامعة الازرق", "enabled": 0}]
    assert rank_owner_notes("blue university", notes) == []
    assert [row["id"] for row in rank_owner_notes("blue", notes)] == [2]


def test_note_iterable_is_not_consumed_beyond_search_bound():
    def notes():
        for index in range(200):
            yield {"id": index, "content": "unrelated"}
        raise AssertionError("retrieval consumed more than 200 notes")
    assert rank_owner_notes("blue", notes()) == []


def test_concept_fallback_does_not_ignore_unknown_entity_or_constraint():
    notes = [{"id": 1, "content": "موعد الجامعة"},
             {"id": 2, "content": "اجتماع خاص"}]
    assert rank_owner_notes("university appointment Alice", notes) == []
    assert rank_owner_notes("meeting confidential", notes) == []
    assert [row["id"] for row in rank_owner_notes("university appointment", notes)] == [1]



@pytest.mark.parametrize('enabled', ['0', 'false', 0.0, 2, None, [], {}])
def test_noncanonical_consent_flags_are_not_returned(enabled):
    notes = [{'id': 99, 'content': 'blue appointment', 'enabled': enabled}]
    assert rank_owner_notes('blue appointment', notes) == []


def test_boolean_true_is_a_canonical_enabled_note_flag():
    notes = [{'id': 100, 'content': 'blue appointment', 'enabled': True}]
    assert [row['id'] for row in rank_owner_notes('blue appointment', notes)] == [100]


def test_jordanian_prefixes_and_articles_match_cross_language_concepts():
    notes = [
        {"id": 1, "content": "موعد طبيب الأسنان الثلاثاء"},
        {"id": 2, "content": "University registration starts next week."},
    ]
    assert [row["id"] for row in rank_owner_notes("للطبيب موعد", notes)] == [1]
    assert [row["id"] for row in rank_owner_notes("امتى ببلش التسجيل بالجامعة؟", notes)] == [2]


def test_unrelated_known_concepts_do_not_match_a_single_note():
    notes = [
        {"id": 1, "content": "The passport is in the drawer."},
        {"id": 2, "content": "The spare car key is in the kitchen."},
    ]
    assert rank_owner_notes("جواز سيارة مفتاح", notes) == []


def test_definite_article_travel_word_remains_searchable_outside_passport_phrase():
    notes = [
        {"id": 1, "content": "Our flight to Amman leaves on Friday."},
        {"id": 2, "content": "رحلة بيروت يوم السبت"},
    ]
    assert {row["id"] for row in rank_owner_notes("السفر", notes)} == {1, 2}
    assert [row["id"] for row in rank_owner_notes("جواز السفر", [
        {"id": 3, "content": "The passport is in the top drawer."},
        {"id": 4, "content": "Our flight leaves on Friday."},
    ])] == [3]


def test_arabic_concept_expansion_is_bounded_for_adversarial_tokens():
    from yaa_lite.agent.memory_retrieval import _concept_forms

    assert len(_concept_forms("و" * 8000 + "جامعة")) <= 15


def test_oversized_notes_are_skipped_before_lexical_scoring():
    notes = [
        {"id": 1, "content": "blue " + ("x" * 8001)},
        {"id": 2, "content": "blue"},
    ]
    assert [row["id"] for row in rank_owner_notes("blue", notes)] == [2]


@pytest.mark.parametrize(('stored', 'typed'), [
    ('٢٠٣٥', '2035'), ('2035', '٢٠٣٥'), ('۲۰۳۵', '٢٠٣٥'), ('2۰٣5', '2035'),
])
def test_digit_scripts_match_without_changing_owner_text(stored, typed):
    note = {'id': 1, 'content': f'مرجع الحجز A{stored}'}
    other = {'id': 2, 'content': 'مرجع الحجز A2036'}
    hidden = {'id': 3, 'content': f'A{typed}', 'enabled': 0}
    assert rank_owner_notes(f'A{typed}', [hidden, other, note]) == [note]
    assert note['content'] == f'مرجع الحجز A{stored}'


def test_digit_normalization_preserves_leading_zeroes_and_phrase_priority():
    notes = [{'id': 1, 'content': 'بوابة ٠١٢'}, {'id': 2, 'content': 'بوابة 12'}]
    assert rank_owner_notes('012', notes) == [notes[0]]
    assert rank_owner_notes('بوابة ۰۱۲', notes, limit=1) == [notes[0]]
    assert rank_owner_notes('٢', notes) == []
