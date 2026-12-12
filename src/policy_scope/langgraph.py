"""Optional LangGraph adapter. No policy text or raw inputs in its own channels."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict
from typing import TypedDict

from .model import Budget, Bundle, Decision, Receipt, Recheck
from .scope import PolicyScope

Resolve = Callable[[str], tuple[PolicyScope, Decision, Budget]]


class ReviewState(TypedDict, total=False):
    key: str
    reviewed: dict[str, str]
    latest: dict[str, str]
    changed: list[str]
    issues: list[str]
    reconsider: bool


def _key(state: ReviewState) -> str:
    key = state.get("key")
    if type(key) is not str or not key.strip():
        raise ValueError("review needs a host key")
    return key


class EvidenceNode:
    """Resolve trusted host state at each boundary, including after interrupt().

    The resolver takes an opaque host key, not a model-supplied access list.
    Use as a callable snapshot node or compile a human-review subgraph.
    """

    def __init__(self, resolve: Resolve):
        self.resolve = resolve

    def evidence(self, key: str) -> Bundle:
        scope, decision, budget = self.resolve(key)
        return scope.decide(decision, budget)

    def __call__(self, state: ReviewState) -> ReviewState:
        return self._snapshot(self.evidence(_key(state)))

    @staticmethod
    def _snapshot(bundle: Bundle) -> ReviewState:
        reviewed = asdict(bundle.receipt)
        return {
            "reviewed": reviewed,
            "latest": reviewed.copy(),
            "changed": [],
            "issues": list(bundle.issues),
            "reconsider": bool(bundle.issues),
        }

    def context_node(self, consume: Callable[[Bundle], dict]) -> Callable[[ReviewState], dict]:
        """Create a graph node that supplies the bundle directly to a host reader.

        Only the callback's explicit output and the review metadata are written
        into graph state. The callback must not execute the proposed action.
        """

        def supply(state: ReviewState) -> dict:
            bundle = self.evidence(_key(state))
            output = consume(bundle)
            if type(output) is not dict or output.keys() & ReviewState.__annotations__.keys():
                raise ValueError("reader output must be a separate state update")
            return {**output, **self._snapshot(bundle)}

        return supply

    def before_dispatch(self, key: str, reviewed: dict[str, str] | Receipt) -> Recheck:
        previous = Receipt(**reviewed) if isinstance(reviewed, dict) else reviewed
        scope, decision, budget = self.resolve(key)
        return scope.reconsider(previous, decision, budget)

    def resume(self, state: ReviewState) -> ReviewState:
        from langgraph.types import interrupt

        key = _key(state)
        reviewed = state.get("reviewed")
        previous_issues = state.get("issues")
        if type(reviewed) is not dict or type(previous_issues) is not list:
            raise ValueError("review needs a saved receipt and issues")
        previous = Receipt(**reviewed)
        digest = previous.digest
        reply = interrupt({"kind": "policy_review", "receipt": digest, "issues": previous_issues})
        # A resume value identifies what the host saw. It cannot grant permission
        # or substitute new facts, policy, account or tool arguments.
        result = self.before_dispatch(key, previous)
        issues = list(result.bundle.issues)
        if type(reply) is not str or reply != digest:
            issues.append("review_receipt_mismatch")
        return {
            "latest": asdict(result.bundle.receipt),
            "changed": list(result.changed),
            "issues": issues,
            "reconsider": bool(result.changed or issues),
        }

    def compile(self, checkpointer):
        from langgraph.graph import END, START, StateGraph

        graph = StateGraph(ReviewState)
        graph.add_node("snapshot", self)
        graph.add_node("review", self.resume)
        graph.add_edge(START, "snapshot")
        graph.add_edge("snapshot", "review")
        graph.add_edge("review", END)
        return graph.compile(checkpointer=checkpointer)
