import pytest

from policy_scope import Budget, Caller, Decision, Document, PolicyScope


def statement(key, text, requires=()):
    return Document(key, "1", text, True, requires)


def collect(scope):
    return scope.decide(Decision("open_archive", {}, caller=Caller("reader")), Budget(4096))


def test_qualified_term_in_prose_and_visibility():
    base = statement(
        "main", "# Open archive\nOpen the archive only if the visitor has a current entry permit."
    )
    guide = statement(
        "guide",
        "# Reception desk\nThe member’s entry permit remains current for three days after a site visit.",
    )
    hidden = statement(
        "internal", "# Internal checks\nAn entry permit is valid for a restricted area.", {"secret"}
    )
    s = PolicyScope([base, guide, hidden], prefer_full=False, expand_terms=True)
    assert not collect(PolicyScope([base, guide, hidden], prefer_full=False)).links
    result = collect(s)
    assert any(
        e.kind == "prerequisite" and e.target == "guide#reception-desk" for e in result.links
    )
    assert all(e.origin == "inferred" for e in result.links)
    assert "internal" not in repr(result)
    s.withdraw("guide", revision="1")
    assert "missing_evidence" in collect(s).issues


def test_named_outcome_and_title_shortening():
    docs = [
        statement("main", "# Open archive\nThe reading rule takes precedence over this paragraph."),
        statement("list", "# Weekend reading rule\nEntry requires a study voucher."),
        statement(
            "credits",
            "# Signed slips\nA desk clerk can issue one study voucher to a visiting student.",
        ),
    ]
    s = PolicyScope(docs, prefer_full=False, expand_terms=True)
    assert {e.kind for e in collect(s).links} == {"precedence", "prerequisite"}
    with pytest.raises(ValueError):
        PolicyScope(docs, infer_links=False, expand_terms=True)
