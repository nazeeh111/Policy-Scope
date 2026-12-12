"""Capability checks for relations that are never named in a heading."""

import pytest

from policy_scope import Budget, Caller, Decision, Document, Link, PolicyScope


def gather(lines, *, order=0, grants=(), links=(), cap=4096):
    docs = [
        Document(str(i), "v1", text, True, {"restricted"} if i == 8 else ())
        for i, text in enumerate(lines)
    ]
    scope = PolicyScope(
        docs[order:] + docs[:order],
        links=links,
        prefer_full=False,
        expand_terms=True,
    )
    decision = Decision(
        "reserve_desk", {}, caller=Caller("editor", grants), roots=("0#reserve-desk",)
    )
    return scope, decision, scope.decide(decision, Budget(cap))


def directed(b):
    return {(e.source.split("#")[0], e.target.split("#")[0], e.kind) for e in b.links}


@pytest.mark.parametrize("order", [0, 1, 2])
def test_named_exemption_and_shared_term(order):
    lines = [
        "# Reserve desk\nThe sole exception to our limit is the visitor arrangement.",
        "# Short stays\nUnder the visitor arrangement, two reservations are permitted per visitor.",
        "# Visitor surveys\nThe visitor survey asks about waiting times.",
    ]
    s, d, b = gather(lines, order=order)
    assert directed(b) == {("0", "1", "exception")}
    assert b.links[0].origin == "inferred"
    s.withdraw("1", revision="v1")
    rechecked = s.reconsider(b.receipt, d, Budget(4096))
    assert rechecked.reconsider and "missing_evidence" in rechecked.bundle.issues


@pytest.mark.parametrize("order", [0, 1, 2])
def test_requirement_satisfaction_and_rarity(order):
    lines = [
        "# Reserve desk\nApplicants must meet the attendance requirement to book a desk.",
        "# Visiting days\nThree visits in a week satisfy the attendance requirement.",
        "# Notices\nThe attendance calendar appears in the lobby.",
    ]
    _, _, b = gather(lines, order=order)
    assert directed(b) == {("0", "1", "prerequisite")}


@pytest.mark.parametrize("order", [0, 1, 2])
def test_resolve_priority_by_both_parties(order):
    lines = [
        "# Reserve desk\nThe manager permits an extra desk. The council forbids one. Follow the governing decision.",
        "# Local authority\nOn weekdays the manager takes priority over the council. Otherwise the council prevails.",
        "# Parking\nThe council takes priority over the architect for floor markings.",
    ]
    _, _, b = gather(lines, order=order)
    assert directed(b) == {("0", "1", "precedence")}


@pytest.mark.parametrize("order", [0, 1, 2])
def test_article_and_defined_outcome(order):
    lines = [
        "# Reserve desk\nProcess reservations once the applicant passes a capacity check.",
        "# The capacity check\nPass only on presentation of a visitor voucher.",
        "# Reception\nAn orange wristband counts as a visitor voucher.",
    ]
    _, _, b = gather(lines, order=order)
    assert directed(b) == {("0", "1", "prerequisite"), ("1", "2", "definition")}
    _, _, small = gather(lines, order=order, cap=160)
    assert small.request is None and "insufficient_space" in small.issues


def test_overlapping_phrases_alone_do_not_trigger_or_disclose():
    lines = [
        "# Reserve desk\nA visitor may look at the yellow schedule and the morning bulletin.",
        "# Printing\nThe yellow schedule and the morning bulletin are printed on recycled paper.",
    ]
    _, _, b = gather(lines)
    assert not b.links
    lines[0] = "# Reserve desk\nA visitor must meet the yellow schedule requirement."
    lines += [f"# Copies {i}\nPrinted in black." for i in range(6)]
    lines.append("# Secret guidance\nTwo morning visits satisfy the yellow schedule requirement.")
    _, _, public = gather(lines)
    _, _, private = gather(lines, grants=("restricted",))
    assert "secret" not in repr(public).lower() and "8" not in {p.document for p in public.passages}
    assert ("0", "8", "prerequisite") in directed(private)
    supplied = Link("0#reserve-desk", "8#secret-guidance", "prerequisite")
    _, _, reviewed = gather(lines, grants=("restricted",), links=(supplied,))
    assert supplied in reviewed.links
