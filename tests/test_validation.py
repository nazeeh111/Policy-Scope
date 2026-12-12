"""Exercise evaluation boundaries without loading a model or restricted data."""

from dataclasses import replace

import pytest

pytest.importorskip("sklearn")
from benchmarks.holdout import DATA, LABELS, corpus, prompt, request_for, trials
from benchmarks.methods import ARMS, Method
from policy_scope import Budget, Document
from policy_scope.provenance import loads


def test_rotation_count_and_retriever_boundaries():
    f = loads(DATA.read_bytes())[0]
    example = f["cases"][0]
    assert all(len(set(LABELS[x:] + LABELS[:x])) == 3 for x in range(3))
    assert len({prompt(request_for(f["question"], example["facts"], r)) for r in range(3)}) == 3
    with pytest.raises(ValueError):
        Method("scope", corpus(f, False), entry=f["main"])
    d = {"main": "NEVER_SEND_THIS", "links": [["fake", "fake", "definition"]]}
    a = list(trials([f], Budget(1536, 32), arms=("scope",)))
    b = list(trials([f | d], Budget(1536, 32), arms=("scope",)))
    assert [request for _, request in a] == [request for _, request in b]
    assert all("NEVER_SEND_THIS" not in str(req) for _, req in b)


def test_ablation_seeds_and_budget():
    family = loads(DATA.read_bytes())[1]
    arms = ("no_links", "inferred", "supplied")
    items = list(trials([family], Budget(8192, 32), arms=arms, validation=True))
    assert {row["arm"] for row, _ in items} == set(arms)
    for row, payload in items:
        assert row["passages"][0].split("#")[0] == family["main"]
        assert payload and row["used"] + row["reserve"] <= row["limit"]
        if row["arm"] == "no_links":
            assert not row["predicted"]


def test_exact_additive_measuring_matches_full_counter():
    from policy_scope import utf8_bytes

    f = loads(DATA.read_bytes())[2]
    docs = corpus(f, False)
    docs.append(Document("é", "⚙", '# Chocolate\nTest "quotes", backslashes \\ and Unicode.', True))
    base = request_for('é "test"\\', {"/": "X"})
    for name in ARMS:
        engine = Method(name, docs, f["links"] if name == "supplied" else ())
        a = Budget(1350, 32)
        b = replace(a, count=lambda request: utf8_bytes(request), unit="exact-template")
        assert engine.select("test", f["question"], {}, base, a) == engine.select(
            "test", f["question"], {}, base, b
        )
