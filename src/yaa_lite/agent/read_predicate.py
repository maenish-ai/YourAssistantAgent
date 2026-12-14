"""Closed S1 read predicates; pure validation only, not an execution gate.

The caller must authenticate and reconcile durable receipts before evaluation.
This module deliberately does not enable conditional workflows in the executor.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from itertools import product
import json
import re
from typing import Literal

_ID = re.compile(r"[a-z][a-z0-9_]{0,15}")
_OUTCOMES = ("returned", "rejected")


@dataclass(frozen=True)
class ReadPredicate:
    operator: Literal["step_outcome", "all", "any", "not"]
    step_id: str = ""
    equals: str = ""
    children: tuple[ReadPredicate, ...] = ()

    def as_data(self) -> dict:
        if self.operator == "step_outcome":
            return {self.operator: {"step_id": self.step_id, "equals": self.equals}}
        if self.operator == "not":
            return {self.operator: self.children[0].as_data()}
        return {self.operator: [child.as_data() for child in self.children]}

    @property
    def references(self) -> frozenset[str]:
        if self.operator == "step_outcome":
            return frozenset((self.step_id,))
        return frozenset().union(*(child.references for child in self.children))

    @property
    def sha256(self) -> str:
        data = json.dumps(self.as_data(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(data.encode("utf-8")).hexdigest()


def parse_read_predicate(raw: object, *, ancestors: frozenset[str]) -> ReadPredicate:
    """Validate closed JSON, at most three levels and eight leaves."""
    if (type(ancestors) is not frozenset or len(ancestors) > 4
            or any(type(key) is not str or not _ID.fullmatch(key) for key in ancestors)):
        raise ValueError("Invalid predicate ancestor set")
    leaves = 0

    def visit(value: object, depth: int) -> ReadPredicate:
        nonlocal leaves
        if depth > 3 or type(value) is not dict or len(value) != 1:
            raise ValueError("Invalid predicate shape or depth")
        operator, operand = next(iter(value.items()))
        if operator == "step_outcome":
            leaves += 1
            if leaves > 8 or type(operand) is not dict or set(operand) != {"step_id", "equals"}:
                raise ValueError("Invalid predicate leaf")
            key, equals = operand["step_id"], operand["equals"]
            if (type(key) is not str or key not in ancestors
                    or type(equals) is not str or equals not in _OUTCOMES):
                raise ValueError("Invalid predicate reference or outcome")
            return ReadPredicate(operator, key, equals)
        if operator == "not":
            return ReadPredicate(operator, children=(visit(operand, depth + 1),))
        if operator in ("all", "any") and type(operand) is list and 1 <= len(operand) <= 8:
            return ReadPredicate(operator, children=tuple(visit(item, depth + 1) for item in operand))
        raise ValueError("Unsupported predicate operator or operand")

    predicate = visit(raw, 1)
    if not any(_evaluate(predicate, assignment) for assignment in _assignments(predicate)):
        raise ValueError("Unsatisfiable predicate")
    return predicate


def _evaluate(predicate: ReadPredicate, outcomes: dict[str, str]) -> bool:
    if predicate.operator == "step_outcome":
        return outcomes[predicate.step_id] == predicate.equals
    values = tuple(_evaluate(child, outcomes) for child in predicate.children)
    if predicate.operator == "not":
        return not values[0]
    if predicate.operator == "all":
        return all(values)
    if predicate.operator == "any":
        return any(values)
    raise ValueError("Unsupported predicate operator")


def _assignments(predicate: ReadPredicate):
    keys = sorted(predicate.references)
    for values in product(_OUTCOMES, repeat=len(keys)):
        yield dict(zip(keys, values))


def evaluate_read_predicate(raw: object, *, ancestors: frozenset[str], outcomes: dict[str, str]) -> bool:
    """All references must have verified binary outcomes, even under NOT/OR."""
    predicate = parse_read_predicate(raw, ancestors=ancestors)
    if type(outcomes) is not dict or any(
        type(outcomes.get(key)) is not str or outcomes[key] not in _OUTCOMES
        for key in predicate.references
    ):
        raise ValueError("Missing or non-binary predicate receipt")
    return _evaluate(predicate, outcomes)


def predicate_requires_rejection(raw: object, *, ancestors: frozenset[str], step_id: str) -> bool:
    """True only if every satisfying assignment requires this step's rejection."""
    predicate = parse_read_predicate(raw, ancestors=ancestors)
    if type(step_id) is not str or step_id not in predicate.references:
        return False
    return all(
        assignment[step_id] == "rejected"
        for assignment in _assignments(predicate) if _evaluate(predicate, assignment)
    )
