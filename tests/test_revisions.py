"""Counterexamples from the release review, including amendments that keep a heading."""

from dataclasses import replace

import pytest

from policy_scope import Budget, Caller, Decision, Document, Link, PolicyScope
from policy_scope import Test as FactTest
from policy_scope.airline import (
    AMENDED,
    STANDARD,
    cancellation,
    documents,
    host_reading,
)
from policy_scope.provenance import canonical

LIMIT = Budget(4096)


def read(scope, facts=None, grants=()):
    d = Decision("refund", {}, caller=Caller("staff", grants), facts=facts)
    return scope.decide(d, LIMIT)


def refund(text):
    return Document("terms", "a", "# Refund\n" + text, True)


def test_host_tests_expire_even_when_heading_survives():
    ref = "insurance#medical-waiver"
    scope = PolicyScope(
        documents(),
        conditions={ref: (FactTest("/insurance", "active"), FactTest("/reason", "illness"))},
    )
    old = scope.decide(cancellation(), STANDARD)
    assert host_reading(old, cancellation()) == "Medical waiver applies"
    scope.upsert(AMENDED)
    updated = scope.reconsider(old.receipt, cancellation(), STANDARD)
    assert updated.reconsider and "stale_annotation" in updated.bundle.issues
    assert host_reading(updated.bundle, cancellation()) != "Medical waiver applies"
    assert not any(s.origin == "supplied" for s in updated.bundle.interpretations)
    assert scope.reconsider(updated.bundle.receipt, cancellation(), STANDARD).reconsider
    scope.replace_annotations()
    assert (
        host_reading(scope.decide(cancellation(), STANDARD), cancellation())
        == "Fare restriction stands"
    )


def test_reclassified_documents_cannot_disclose_old_test_or_link():
    restricted = replace(refund("See Main desk."), requires={"review"})
    public = Document("help", "1", "# Main desk\nEscalate complex cases.", True)
    scope = PolicyScope(
        [restricted, public],
        conditions={"terms#refund": (FactTest("/internal_tier", "copper"),)},
        links=[Link("terms#refund", "help#main-desk", "definition", basis="internal_tier")],
    )
    assert "internal_tier" in canonical(read(scope, grants={"review"}).trace(include_text=True))
    scope.upsert(replace(refund("Refund prohibited."), revision="b"))
    result = read(scope)
    assert "internal_tier" not in repr(result)
    assert "copper" not in canonical(result.trace(include_text=True))
    assert result == read(
        PolicyScope([replace(refund("Refund prohibited."), revision="b"), public])
    )


def test_missing_named_endpoint_survives_unrelated_revision():
    d = refund("Obtain Passenger confirmation before issuing payment.")
    other = Document("desk", "a", "# Passenger confirmation\nRead the order aloud.", True)
    scope = PolicyScope([d, other], prefer_full=False)
    assert any(
        e.target == "desk#passenger-confirmation" and e.kind == "prerequisite"
        for e in read(scope).links
    )
    scope.withdraw("desk", revision="a")
    assert "missing_evidence" in read(scope).issues
    scope.upsert(Document("desk", "b", "# Parking\nUse the lot.", True))
    assert "missing_evidence" in read(scope).issues
    scope.upsert(replace(other, revision="c"))
    assert not read(scope).issues
    scope.upsert(Document("desk", "d", "# Parking\nNo vehicles.", True))
    assert "missing_evidence" in read(scope).issues
    scope.upsert(replace(refund("Refund prohibited."), revision="b"))
    assert not read(scope).issues


def test_dependent_supplied_edge_stays_unresolved_until_remapped():
    first = refund("Follow the stated limit.")
    second = Document("caps", "1", "# Special terms\nOnly two credits.", True)
    link = Link("terms#refund", "caps#special-terms", "prerequisite")
    scope = PolicyScope([first, second], links=[link], prefer_full=False)
    assert read(scope).links == (link,)
    scope.upsert(replace(second, text=second.text.replace("two", "three"), revision="2"))
    assert "stale_annotation" in read(scope).issues
    assert not read(scope).links
    scope.replace_annotations(links=[link])
    assert read(scope).links == (link,) and not read(scope).issues


@pytest.mark.parametrize(
    "clause",
    [
        "when tier is gold, and country is UK.",
        "when tier is gold\nand country is UK.",
        "when tier is gold or country is UK.",
        "when tier is gold, except on Sunday.",
        "when amount is 1.5.",
    ],
)
def test_never_evaluate_partial_condition(clause):
    s = PolicyScope([refund("Refund permitted " + clause)])
    b = read(s, {"tier": "gold", "country": "FR", "amount": 1})
    assert b.interpretations and b.interpretations[0].state != "applies"
    assert b.issues or b.interpretations[0].state == "excluded"


@pytest.mark.parametrize(
    "text",
    [
        "This rule is superseded by Fraud stop.",
        "This rule is overridden by Fraud stop.",
        "Fraud stop takes precedence over this permission.",
        "Fraud stop overrides this rule.",
    ],
)
def test_precedence_direction(text):
    d = Document("stop", "1", "# Fraud stop\nRefund prohibited.", True)
    b = read(PolicyScope([refund(text), d], prefer_full=False))
    assert len(b.passages) == 2
    assert any(
        e.source == "terms#refund" and e.target == "stop#fraud-stop" and e.kind == "precedence"
        for e in b.links
    )


def test_mutual_precedence_does_not_erase_a_conflict():
    a = refund("Refund permitted. Refund overrides Fraud stop.")
    b = Document("stop", "1", "# Fraud stop\nRefund prohibited. Fraud stop overrides Refund.", True)
    result = read(PolicyScope([a, b], prefer_full=False))
    assert len(result.passages) == 2
    assert "conflicting_evidence" in result.issues


def test_rider_revocation_prevents_reuse_across_scope_restart():
    initial = PolicyScope(documents()).decide(cancellation(), STANDARD)
    replacement = PolicyScope(documents(AMENDED))
    checked = replacement.reconsider(initial.receipt, cancellation(), STANDARD)
    assert checked.reconsider and "sources" in checked.changed
    without_rider = PolicyScope([d for d in documents() if d.id != "insurance"])
    assert without_rider.reconsider(initial.receipt, cancellation(), STANDARD).reconsider


def test_changing_a_confirmation_without_changing_facts():
    scope = PolicyScope(documents())
    old = scope.decide(cancellation(), STANDARD)
    update = scope.reconsider(old.receipt, cancellation(confirmed=False), STANDARD)
    assert "confirmations" in update.changed and "facts" not in update.changed
    assert (
        host_reading(update.bundle, cancellation(confirmed=False))
        == "Ask for passenger confirmation"
    )


def test_restore_same_revision_does_not_resurrect_prewithdrawal_receipt():
    doc = refund("Requires staff confirmation.")
    scope = PolicyScope([doc])
    initial = read(scope)
    scope.withdraw("terms", revision="a")
    scope.upsert(doc)
    fresh = read(scope)
    assert fresh.receipt.sources != initial.receipt.sources
    assert fresh.passages == initial.passages


def test_counter_sees_exact_returned_payload_and_must_be_stable():
    import json

    scope = PolicyScope([refund("Refund permitted.")])
    decision = Decision("refund", {}, caller=Caller("a"))

    def ordered(payload):
        # A template renderer can be sensitive to object insertion order.
        rendered = json.dumps(payload)
        return len(rendered) + (
            100 if rendered.index('"role"') < rendered.index('"content"') else 1
        )

    b = scope.decide(decision, Budget(5000, 0, ordered, "exact-test"))
    assert ordered(b.request) == b.used
    calls = iter([1, 2, 3])
    with pytest.raises(ValueError, match="unstable"):
        scope.decide(decision, Budget(5000, 0, lambda req: next(calls), "unstable-test"))
