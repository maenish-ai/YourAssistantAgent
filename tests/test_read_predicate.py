import pytest

from yaa_lite.agent.read_predicate import (
    evaluate_read_predicate, parse_read_predicate, predicate_requires_rejection,
)

ANCESTORS = frozenset({"check", "other"})


def leaf(key="check", outcome="returned"):
    return {"step_outcome": {"step_id": key, "equals": outcome}}


def parse(raw):
    return parse_read_predicate(raw, ancestors=ANCESTORS)


def evaluate(raw, outcomes):
    return evaluate_read_predicate(raw, ancestors=ANCESTORS, outcomes=outcomes)


@pytest.mark.parametrize("raw", [None, [], {}, {"eval": "x"}, {"all": []}, {"any": {}},
    {"not": [leaf()]}, {"all": [leaf()] * 9}, {"not": {"not": {"not": leaf()}}},
    {"step_outcome": {"step_id": "check", "equals": "returned", "extra": 1}},
    leaf("later"), leaf("Check"), leaf("check", "pending"), leaf("check", True),
    {"all": [leaf(), leaf(outcome="rejected")]},
    {"step_outcome": {"step_id": [], "equals": "returned"}},
    {"all": [leaf()], "not": leaf()},
    {"all": [{"all": [leaf()] * 4}, {"all": [leaf()] * 5}]},
])
def test_rejects_invalid_predicates(raw):
    with pytest.raises(ValueError):
        parse(raw)


def test_canonical_digest_and_references():
    raw = {"all": [leaf(), {"not": leaf("other", "rejected")} ]}
    parsed = parse(raw)
    assert parsed.as_data() == raw
    assert parsed.references == ANCESTORS
    assert len(parsed.sha256) == 64
    assert parse(parsed.as_data()).sha256 == parsed.sha256
    assert parse({"step_outcome": {"equals": "returned", "step_id": "check"}}).sha256 == parse(leaf()).sha256
    assert parse(leaf()).sha256 != parse(leaf(outcome="rejected")).sha256
    assert evaluate(raw, {"check": "returned", "other": "returned"})
    assert not evaluate(raw, {"check": "returned", "other": "rejected"})


@pytest.mark.parametrize("outcome", ["pending", "unknown", "skipped", "skipped_condition",
    "blocked_dependency", "planned", None, True, []])
def test_missing_or_nonbinary_receipt_never_becomes_true_under_not_or(outcome):
    raw = {"any": [leaf(), {"not": leaf("other")} ]}
    with pytest.raises(ValueError):
        evaluate(raw, {"check": "returned", "other": outcome})
    with pytest.raises(ValueError):
        evaluate(raw, {"check": "returned"})


def test_rejection_routes_must_entail_rejection_not_merely_mention_it():
    rejected = leaf(outcome="rejected")
    def requires(raw):
        return predicate_requires_rejection(raw, ancestors=ANCESTORS, step_id="check")
    assert requires(rejected)
    assert requires({"not": leaf()})
    assert requires({"all": [rejected, leaf("other")]})
    assert not requires({"any": [rejected, leaf("other")]})
    assert not requires(leaf("other"))
    assert not requires({"any": [rejected, leaf()]})


def test_branch_outcomes_are_exclusive():
    for outcome in ("returned", "rejected"):
        observed = {"check": outcome}
        assert evaluate(leaf(), observed) is (outcome == "returned")
        assert evaluate(leaf(outcome="rejected"), observed) is (outcome == "rejected")


def test_invalid_ancestor_budget_and_types():
    for ancestors in ({"check"}, frozenset({"bad-id"}), frozenset("abcde")):
        with pytest.raises(ValueError):
            parse_read_predicate(leaf(), ancestors=ancestors)
