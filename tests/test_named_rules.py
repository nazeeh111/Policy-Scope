"""Look for missing or contradictory evidence even when prose contains no links."""

from dataclasses import replace

import pytest

from policy_scope import Budget, Caller, Decision, Document, Link, PolicyScope


def read(scope, grants=()):
    return scope.decide(
        Decision("return_book", {}, caller=Caller("reader", grants), roots=("desk#return-book",)),
        Budget(4096, 128),
    )


def main(text):
    return Document("desk", "1", "# Return book\n" + text, approved=True)


@pytest.mark.parametrize("directive", ["See", "Consult the", "Refer to", "Subject to"])
def test_named_reference_gap_and_fresh_caller_visibility(directive):
    rule = main(directive + " Special Returns.")
    private = Document(
        "other", "2", "# Special Returns\nFollow next-day processing.", True, {"staff"}
    )
    empty = read(PolicyScope([rule]))
    scope = PolicyScope([rule, private])
    missing = read(scope)
    assert "missing_evidence" in empty.issues and missing == empty
    assert "missing_evidence" not in read(scope, {"staff"}).issues
    assert "other" not in repr(missing)


def test_a_requirement_within_a_waiver_is_not_another_waiver():
    s = PolicyScope(
        [
            main("The visitor waiver requires a library card check."),
            Document(
                "check", "3", "# Library card check\nMatch the photo before processing.", True
            ),
        ]
    )
    assert [e.kind for e in read(s).links] == ["prerequisite"]


def test_unresolved_disagreement_in_one_passage():
    b = read(PolicyScope([main("The manager permits a late return. The council forbids it.")]))
    assert "conflicting_evidence" in b.issues
    for sentence in ("A late return is not permitted.", "A late return is prohibited."):
        assert "conflicting_evidence" not in read(PolicyScope([main(sentence)])).issues


def test_loss_of_an_actual_dependency_despite_a_longer_restricted_term():
    public = Document("library", "1", "# Desk clearance\nShow a reader card.", True)
    internal = Document(
        "audit", "1", "# Desk clearance period\nTwo business days.", True, {"staff"}
    )
    s = PolicyScope(
        [main("Wait until the required desk clearance period ends."), public, internal],
        prefer_full=False,
    )
    before = read(s)
    assert any(e.target == "library#desk-clearance" for e in before.links)
    assert "audit" not in repr(before)
    # Force view eviction before the withdrawal.
    s.upsert(Document("note", "1", "# Labels\nUse blue ink.", True))
    s.withdraw("library", revision="1")
    after = read(s)
    assert "missing_evidence" in after.issues
    assert "reader card" not in repr(after)
    s.upsert(replace(public, revision="2"))
    assert "missing_evidence" not in read(s).issues


def test_newly_reviewed_kind_for_same_endpoint_supersedes_stale_metadata():
    other = Document("other", "1", "# Special processing\nAsk at the desk.", True)
    old = Link("desk#return-book", "other#special-processing", "prerequisite")
    scope = PolicyScope([main("Standard rule applies."), other], infer_links=False, links=(old,))
    prior = read(scope)
    scope.upsert(replace(other, revision="2", text="# Special processing\nInstead, waive the fee."))
    assert "stale_annotation" in read(scope).issues
    fresh = replace(old, kind="exception")
    scope.replace_annotations(links=(fresh,))
    now = read(scope)
    assert now.links == (fresh,) and now.receipt != prior.receipt
    assert not now.issues


def test_automatic_search_rechecks_the_visible_catalog_even_when_an_edge_was_missed():
    missing = Document("other", "1", "# Visitors\nReading room visitors get extra time.", True)
    hidden = Document("internal", "1", "# Closed\nStaff records.", True, {"staff"})
    scope = PolicyScope([main("Returns are due at noon."), missing, hidden], prefer_full=False)
    decision = Decision("return_book", {}, caller=Caller("desk"))
    budget = Budget(4096)
    before = scope.decide(decision, budget)
    assert [p.document for p in before.passages] == ["desk"]
    scope.upsert(replace(hidden, text="# Closed\nInternal use only.", revision="2"))
    assert not scope.reconsider(before.receipt, decision, budget).reconsider
    scope.upsert(replace(missing, text="# Visitors\nNo extra time.", revision="2"))
    after = scope.reconsider(before.receipt, decision, budget)
    assert after.bundle.request == before.request and after.changed == ("sources",)
    scope.withdraw(missing.id, revision="2")
    assert scope.reconsider(after.bundle.receipt, decision, budget).reconsider
