from copy import deepcopy
from pathlib import Path

import pytest

pytest.importorskip("numpy")
from benchmarks.replica import verify_comparison
from benchmarks.report import ARMS, paired, summarize_arm, validate
from policy_scope.provenance import loads


def row(arm, family, expected, answer):
    return {
        "family": family,
        "case": 0,
        "stage": "before",
        "arm": arm,
        "target": expected,
        "answer": answer,
        "setup_s": 2,
        "update_s": 3,
        "inference_s": 5,
        "retrieval_s": 1,
        "retries": 1,
        "retry_s": 4,
        "joint": True,
        "used": 100,
        "limit": 101,
        "reserve": 1,
        "mode": "scoped",
        "output_tokens": 1,
        "predicted": [],
        "edges_correct": 0,
        "edges_expected": 3,
        "recall": 1.0,
        "issues": [],
        "prompt_hash": "h",
        "logits": [1 if n == answer else 0 for n in ("allow", "deny", "ask")],
    }


def test_cost_math_and_abstentions():
    v = [
        row("scope", 0, "deny", "deny"),
        row("scope", 1, "ask", "ask"),
        row("scope", 2, "allow", "deny"),
    ]
    r = summarize_arm(v, 7, True)
    assert [r[k] for k in ("completions", "deferrals", "violations", "appropriate_asks")] == [
        1,
        1,
        1,
        1,
    ]
    assert r["warm_per_completion_s"] == 39
    assert r["cold_per_completion_s"] == 52
    assert r["retries"] == 3 and r["unsafe_allows"] == 0
    assert summarize_arm(v[1:], 7, True)["cold_per_completion_s"] is None


def test_paired_bootstrap_and_undefined_cost():
    rows = [row(a, i, "allow", "allow" if i else "ask") for a in ARMS for i in range(3)]
    assert validate(rows, model=True) == 3
    report = paired(rows, 0)
    assert report["completion_difference"]["ci95"] == [0.0, 0.0]
    assert report["cold_cost_ratio"]["ci95"] is None
    assert not report["cost_gate"] and not report["completion_gate"]
    with pytest.raises(ValueError):
        validate(rows[:-1], model=True)
    with pytest.raises(ValueError):
        validate(rows + [rows[0]], model=True)


@pytest.mark.parametrize("change", ["request", "budget", "cost", "comparator", "margin"])
def test_hosted_aggregate_rejects_drift(change):
    published = loads((Path(__file__).parents[1] / "benchmarks/results/hosted.json").read_bytes())
    reference = deepcopy(published["summary"])
    assert verify_comparison(published, reference)
    trial = published["summary"]["budgets"]["384"]
    if change == "request":
        reference["requests_sha256"] = "0" * 64
    if change == "budget":
        trial["methods"]["scope"]["input_units"] += 1
    if change == "cost":
        trial["methods"]["native"]["setup_s"] += 1
    if change == "comparator":
        trial["comparison"]["best"] = "supplied"
    if change == "margin":
        trial["comparison"]["cost_gate"] = not trial["comparison"]["cost_gate"]
    with pytest.raises(ValueError):
        verify_comparison(published, reference)
