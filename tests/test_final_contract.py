"""Boundaries exposed by fresh review after the 0.1.0 release."""

from dataclasses import replace

import pytest

from policy_scope import Budget, Caller, Decision, Document, Link, PolicyScope

BASE = Document("base", "1", "# Fare restriction\nRefunds are denied.", True)
RIDER = Document("extra", "1", "# Rider\nRefunds are allowed.", True)
EDGE = Link("base#fare-restriction", "extra#rider", "exception")
B = Budget(4096)


def decision(grants=()):
    return Decision("refund", {}, caller=Caller("staff", grants), roots=(EDGE.source,))


@pytest.mark.parametrize("remove", [True, False])
def test_public_gap_survives_invisible_amendment(remove):
    private = replace(RIDER, requires={"staff"})
    s = PolicyScope([BASE, private], links=[EDGE])
    old = s.decide(decision(), B)
    assert old.issues == ("missing_evidence",)
    if remove:
        s.withdraw(private.id, revision="1")
    else:
        s.upsert(replace(private, revision="2", text="# Rider\nTerms changed."))
    check = s.reconsider(old.receipt, decision(), B)
    assert check.bundle == old and not check.changed and check.reconsider
    assert "stale_annotation" in s.decide(decision({"staff"}), B).issues
    assert "extra" not in str(check.bundle.trace(include_text=True))


def test_remap_only_resolves_supplied_dependency():
    s = PolicyScope([BASE, RIDER], links=[EDGE])
    new = replace(RIDER, revision="2", text="# Replacement\nRefunds are allowed.")
    s.upsert(new)
    assert {"missing_evidence", "stale_annotation"} <= set(s.decide(decision(), B).issues)
    link = replace(EDGE, target="extra#replacement")
    s.replace_annotations(links=[link])
    restored = PolicyScope([BASE, new], links=[link])
    assert s.decide(decision(), B) == restored.decide(decision(), B)
    assert not s.decide(decision(), B).issues


def test_supplied_rename_does_not_erase_an_unrelated_inferred_loss():
    d = Document("d", "1", "# Eligibility check\nVerify account.", True)
    s = PolicyScope(
        [replace(BASE, text=BASE.text + " Obtain Eligibility check."), RIDER, d], links=[EDGE]
    )
    s.decide(decision(), B)
    s.withdraw("d", revision="1")
    s.upsert(replace(RIDER, revision="2", text="# Replacement\nRefunds are allowed."))
    s.replace_annotations(links=[replace(EDGE, target="extra#replacement")])
    assert "missing_evidence" in s.decide(decision(), B).issues


@pytest.mark.parametrize(
    "text",
    [
        "This rider does not override Fare restriction.",
        "This rider never supersedes Fare restriction.",
        "This rider cannot override Fare restriction.",
        "This rider does not take precedence over Fare restriction.",
        "This rider is not an exception to Fare restriction.",
        "This rider is no exception to Fare restriction.",
        "This rider doesn't override Fare restriction.",
    ],
)
@pytest.mark.parametrize("expand", [False, True])
def test_negation_keeps_the_two_opposing_readings(text, expand):
    rider = replace(RIDER, text="# Rider\n" + text + " Refunds are allowed.")
    s = PolicyScope([BASE, rider], prefer_full=False, expand_terms=expand)
    b = s.decide(decision(), B)
    assert {p.document for p in b.passages} == {"base", "extra"}
    assert not any(e.kind in {"precedence", "exception"} for e in b.links)
    assert "conflicting_evidence" in b.issues
    assert s.reconsider(b.receipt, decision(), B).reconsider


def test_affirmative_priority_remains_valid():
    rider = replace(
        RIDER, text="# Rider\nThis rider overrides Fare restriction. Refunds are allowed."
    )
    b = PolicyScope([BASE, rider], prefer_full=False).decide(decision(), B)
    assert not b.issues and [e.kind for e in b.links] == ["precedence"]


def test_annotation_review_is_bound_across_restarts_and_reentrant_edits():
    scope = PolicyScope([BASE, RIDER], links=[EDGE])
    old = scope.annotation_revision
    assert PolicyScope([RIDER, BASE]).annotation_revision == old
    amended = replace(RIDER, revision="2")

    def during_review():
        scope.upsert(amended)
        yield EDGE

    with pytest.raises(ValueError, match="reviewed catalog"):
        scope.replace_annotations(links=during_review(), expected_revision=old)
    assert "stale_annotation" in scope.decide(decision(), B).issues
    fresh = PolicyScope([BASE, amended])
    with pytest.raises(ValueError, match="reviewed catalog"):
        fresh.replace_annotations(links=[EDGE], expected_revision=old)
    scope.replace_annotations(links=[EDGE], expected_revision=fresh.annotation_revision)
    assert not scope.decide(decision(), B).issues
    scope.withdraw("extra", revision="2")
    scope.upsert(amended)
    with pytest.raises(ValueError, match="reviewed catalog"):
        scope.replace_annotations(links=[EDGE], expected_revision=fresh.annotation_revision)


def test_cli_cannot_describe_default_byte_measurement_as_tokens():
    with pytest.raises(ValueError, match="default counter"):
        Budget(100, unit="tokens")


def test_denied_override_does_not_connect_sibling_documents():
    docs = [
        Document(
            "base",
            "1",
            "# Refund terms\nThis policy does not override Limits. Refunds are allowed.",
            True,
        )
    ]
    docs.extend(
        Document(f"other{i}", "1", f"# Limits\nCategory {i} has a ceiling.", True)
        for i in range(16)
    )
    scope = PolicyScope(docs, prefer_full=False)
    d = Decision("refund", {}, caller=Caller("public"), roots=("other0#limits",))
    b = scope.decide(d, Budget(900))
    assert {p.document for p in b.passages} == {"other0", "base"}
    assert all(e.kind == "reference" for e in b.links)
    assert "missing_evidence" in b.issues
