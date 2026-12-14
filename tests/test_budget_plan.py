"""A budget plan must explain the existing decision without changing its inputs."""

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from policy_scope import Budget, BudgetPlan, Caller, Decision, Document, PolicyScope
from policy_scope.airline import cancellation, documents
from policy_scope.cli import main
from policy_scope.render import render


def size(body):
    return len(json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def test_sample_shortfall_and_reinspection(tmp_path, capsys):
    sample = Path(__file__).parents[1] / "examples" / "cancellation.json"
    payload = json.loads(sample.read_bytes())
    payload["budget"]["limit"] = 1024
    path = tmp_path / "input.json"
    path.write_text(json.dumps(payload))
    assert main(["inspect", str(path), "--budget-plan"]) == 0
    trace = json.loads(capsys.readouterr().out)
    assert "request" not in trace
    assert trace["mode"] == "none" and trace["used"] == trace["passage_count"] == 0
    plan = trace["budget_plan"]
    assert plan["host_bytes"] == size(payload["decision"]["request"]) == 199
    assert plan["scoped"] == {
        "request_bytes": 921,
        "policy_bytes": 722,
        "required": 1049,
        "shortfall": 25,
    }
    assert plan["full"]["shortfall"] == 106
    assert plan["transitions"] == [
        {"from_limit": 0, "mode": "none"},
        {"from_limit": 1049, "mode": "scoped"},
    ]
    previous = tmp_path / "review.json"
    previous.write_text(json.dumps(trace))
    payload["budget"]["limit"] = plan["scoped"]["required"]
    path.write_text(json.dumps(payload))
    assert main(["inspect", str(path), "--previous", str(previous)]) == 0
    fresh = json.loads(capsys.readouterr().out)
    assert "budget_plan" not in fresh and "request" not in fresh
    assert fresh["mode"] == "scoped" and fresh["reconsider"] and "budget" in fresh["changed"]


@pytest.mark.parametrize("prefer_full", [True, False])
@pytest.mark.parametrize("many_labels", [True, False])
def test_complete_requests_and_exact_switches(prefer_full, many_labels):
    clauses = [f"# Clause {i}\nTerm {i} • 雪" for i in range(18)]
    doc = Document("rules", "2", "\n\n".join(clauses), approved=True)
    roots = [f"rules#clause-{i}" for i in range(18 if many_labels else 1)]
    request = {"messages": [{"role": "user", "content": '📌 "quoted"\nnext'}], "tools": []}
    decision = Decision("read", {}, caller=Caller("desk"), roots=roots, request=request)
    scope = PolicyScope([doc], prefer_full=prefer_full)
    bundle, plan = scope.plan_budget(decision, Budget(1, reserve=73))
    assert bundle.request is None and "insufficient_space" in bundle.issues
    assert plan.host_bytes == size(request)
    assert (plan.scoped_bytes > plan.full_bytes) == many_labels
    assert "quoted" not in str(plan.trace()) and "Term" not in str(plan.trace())
    sizes = {"scoped": plan.scoped_bytes, "full": plan.full_bytes}
    limits = {0, 10_000}
    for mode, length in sizes.items():
        chosen = PolicyScope([doc], prefer_full=mode == "full").decide(decision, Budget(10_000))
        assert chosen.mode == mode and size(chosen.request) == length
        limits.update(length + plan.reserve + delta for delta in (-1, 0, 1))
    for limit in sorted(limits):
        budget = Budget(limit, reserve=plan.reserve)
        actual = scope.decide(decision, budget)
        planned, current = scope.plan_budget(decision, budget)
        assert actual == planned
        assert actual.mode == plan.mode_at(limit)
        assert actual.required == sizes.get(actual.mode, min(sizes.values())) + plan.reserve
        assert current.trace()["transitions"] == plan.trace()["transitions"]


def test_equal_thresholds_empty_policy_and_unresolved_facts():
    plan = BudgetPlan(99, 10, 20, 90, 90, True)
    assert plan.mode_at(99) == "none" and plan.mode_at(100) == "full"
    assert len(plan.trace()["transitions"]) == 2
    for value in (-1, True, 1.5):
        with pytest.raises(ValueError):
            plan.mode_at(value)
    bare, empty = PolicyScope([]).plan_budget(cancellation(), Budget(5000))
    assert empty.trace()["full"] is None and empty.trace()["scoped"]["policy_bytes"] == 0
    assert empty.mode_at(5000) == bare.mode and "missing_evidence" in bare.issues
    result, _ = PolicyScope(documents()).plan_budget(cancellation(insurance=None), Budget(8192))
    assert result.request and "missing_facts" in result.issues


def test_extra_render_is_opt_in_and_no_provider_counter_is_called():
    scope = PolicyScope(documents(), prefer_full=False)
    decision = cancellation()
    with patch("policy_scope.scope.render", wraps=render) as rendered:
        normal = scope.decide(decision, Budget(8192))
        assert rendered.call_count == 1
        rendered.reset_mock()
        planned, _ = scope.plan_budget(decision, Budget(8192))
        assert planned == normal and rendered.call_count == 2
    budget = Budget(20, count=lambda _: pytest.fail("counter called"), unit="custom")
    with pytest.raises(ValueError, match="utf8_bytes"):
        scope.plan_budget(decision, budget)
