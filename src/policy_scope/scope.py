"""Decision-time evidence collection and revision-sensitive reconsideration."""

from __future__ import annotations

import re
from collections import deque
from dataclasses import asdict, dataclass
from threading import RLock
from typing import Iterable

from .model import (
    Budget,
    Bundle,
    Caller,
    Decision,
    Document,
    Interpretation,
    Link,
    Receipt,
    Recheck,
    Test,
)
from .prose import Index, infer
from .provenance import canonical, fingerprint, sha
from .render import measure, render, validate_messages
from .search import Search


@dataclass
class _View:
    docs: tuple[Document, ...]
    index: Index
    search: Search


def _closure(index: Index, roots):
    seen, queue, ordered, links = set(), deque(roots), [], []
    missing = False
    while queue:
        ref = queue.popleft()
        if ref in seen:
            continue
        seen.add(ref)
        if ref not in index.passages:
            missing = True
            continue
        ordered.append(ref)
        if ref in index.gaps:
            missing = True
        for edge in index.links.get(ref, ()):
            links.append(edge)
            queue.append(edge.target)
    return ordered, tuple(links), missing


def _interpret(index: Index, refs, facts, supplied):
    states, missing, issues = [], set(), set()
    for ref in refs:
        tests, unparsed = index.predicates[ref]
        origin = "inferred"
        if ref in supplied:
            origin, tests, unparsed = "supplied", supplied[ref], False
        if unparsed:
            issues.add("unparsed_condition")
            states.append(Interpretation(ref, "unparsed", (), origin))
        elif tests:
            result = [test.evaluate(facts) for test in tests]
            if False in result:
                state = "excluded"
            elif None in result:
                state = "possible"
                missing.update(test.path for test, value in zip(tests, result) if value is None)
            else:
                state = "applies"
            states.append(Interpretation(ref, state, tests, origin))
    if missing:
        issues.add("missing_facts")
    return tuple(states), tuple(sorted(missing)), issues


def _conflicting(index, refs, links, states):
    excluded = {i.ref for i in states if i.state == "excluded"}
    active = set(refs) - excluded
    displaced = {
        e.source for e in links if e.kind in ("precedence", "exception") and e.target in active
    }
    positive, negative = set(), set()
    for ref in active - displaced:
        text = index.passages[ref].text
        if re.search(
            r"\b(den(?:y|ied)|prohibited|forbidden|must not|cannot|may not|not permitted)\b",
            text,
            re.I,
        ):
            negative.add(ref)
        elif re.search(r"\b(allow(?:ed)?|permitted|eligible|authorized|may proceed)\b", text, re.I):
            positive.add(ref)
    return bool(positive and negative)


class PolicyScope:
    """Own one approved corpus per tenant. Supply trusted access on every call.

    A scope holds no authority to execute or authorize an action. Hosts must
    serialize final checks with their own policy, fact and dispatch transactions.
    """

    def __init__(
        self,
        documents: Iterable[Document],
        *,
        links: Iterable[Link] = (),
        conditions: dict[str, tuple[Test, ...]] | None = None,
        prefer_full: bool = True,
        infer_links: bool = True,
    ):
        self._lock = RLock()
        self._docs = {}
        self._history = {}
        self._views = {}
        self._withdrawn = {}
        self._links = tuple(links)
        if any(e.origin != "supplied" for e in self._links):
            raise ValueError("use supplied links for host input")
        self._conditions = {ref: tuple(items) for ref, items in (conditions or {}).items()}
        if any(
            not group or any(not isinstance(t, Test) for t in group)
            for group in self._conditions.values()
        ):
            raise ValueError("supply nonempty groups of fact tests")
        self._prefer_full = prefer_full
        self._infer_links = infer_links
        for doc in documents:
            if doc.id in self._docs:
                raise ValueError("one current revision per document id")
            self.upsert(doc)

    def _view(self, caller: Caller) -> _View:
        # Filter before tokenization, ranking, graph expansion, budgeting and tracing.
        grants = caller.grants
        if grants not in self._views:
            docs = tuple(d for d in self._docs.values() if caller.sees(d))
            index = infer(docs, self._links, infer_links=self._infer_links)
            if len(self._views) >= 32:
                self._views.pop(next(iter(self._views)))
            self._views[grants] = _View(docs, index, Search(index.passages))
        return self._views[grants]

    def _remember_loss(self, doc: Document) -> None:
        # Retain only the old dependency boundary, never withdrawn text.
        if not doc.approved:
            return
        all_docs = tuple(d for d in self._docs.values() if d.approved)
        index = infer(all_docs, self._links, infer_links=self._infer_links)
        refs = {p.ref for p in index.passages.values() if p.document == doc.id}
        self._withdrawn[doc.id] = (
            doc.requires,
            frozenset(
                origin
                for origin, edges in index.links.items()
                if origin not in refs and any(e.target in refs for e in edges)
            ),
        )

    def upsert(self, document: Document) -> None:
        with self._lock:
            key = (document.id, document.revision)
            if key in self._history and self._history[key] != document.digest:
                raise ValueError("a source revision cannot be reused for different text")
            previous = self._docs.get(document.id)
            if previous == document:
                return
            if previous and not document.approved:
                self._remember_loss(previous)
            elif document.approved:
                self._withdrawn.pop(document.id, None)
            self._docs[document.id] = document
            self._history[key] = document.digest
            self._views.clear()

    def withdraw(self, document_id: str, *, revision: str) -> None:
        """Compare and remove. Stale withdrawal cannot remove a newer amendment."""
        with self._lock:
            doc = self._docs[document_id]
            if doc.revision != revision:
                raise ValueError("withdrawal revision is stale")
            self._remember_loss(doc)
            del self._docs[document_id]
            self._views.clear()

    def decide(self, decision: Decision, budget: Budget) -> Bundle:
        with self._lock:
            view = self._view(decision.caller)
            withdrawn = frozenset(
                ref
                for grants, refs in self._withdrawn.values()
                if grants <= decision.caller.grants
                for ref in refs
            )
            result = self._collect(view, decision, budget, withdrawn)
            # A custom counter can re-enter the catalog through this same thread.
            if self._views.get(decision.caller.grants) is not view:
                raise RuntimeError("policy changed during rendering, rebuild the decision")
            return result

    def _collect(self, view, decision, budget, withdrawn):
        data, index = decision.data(), view.index
        base = data["request"]
        validate_messages(base)
        roots = decision.roots or view.search.roots(decision.action, data["query"])
        refs, links, gap = _closure(index, roots)
        states, missing, issues = _interpret(index, refs, data["facts"], self._conditions)
        if not refs or gap or withdrawn.intersection(refs):
            issues.add("missing_evidence")
        if _conflicting(index, refs, links, states):
            issues.add("conflicting_evidence")

        passages = tuple(index.passages[r] for r in refs)
        mode = "scoped"
        payload = render(base, passages)
        cost = measure(payload, budget)
        if view.docs and (self._prefer_full or not refs or cost + budget.reserve > budget.limit):
            whole = render(base, (), documents=view.docs)
            full_cost = measure(whole, budget)
            if full_cost + budget.reserve <= budget.limit:
                payload, cost, mode = whole, full_cost, "full"
                passages = tuple(index.passages.values())
        required = cost + budget.reserve
        if required > budget.limit:
            issues.add("insufficient_space")
            mode, payload, passages, cost = "none", None, (), 0

        # Even a failed packing attempt depends on the exact evidence it tried to pack.
        sources = {index.passages[r].document for r in refs}
        revisions = [
            [d.id, d.revision, d.digest, sorted(d.requires)]
            for d in view.docs
            if d.id in sources or mode == "full"
        ]
        receipt = Receipt(
            action=fingerprint(decision.action),
            arguments=fingerprint(data["arguments"]),
            confirmations=fingerprint(data["confirmations"]),
            facts=fingerprint(data["facts"]),
            caller=fingerprint([decision.caller.subject, sorted(decision.caller.grants)]),
            sources=fingerprint(revisions),
            request=fingerprint([base, data["query"], list(decision.roots)]),
            evidence=fingerprint(
                [
                    mode,
                    list(refs),
                    [asdict(x) for x in links],
                    [x.record() for x in states],
                    sorted(issues),
                    sha(canonical(payload)),
                ]
            ),
            budget=fingerprint([budget.limit, budget.reserve, budget.unit, required]),
        )
        return Bundle(
            mode,
            passages,
            links,
            states,
            tuple(sorted(issues)),
            missing,
            cost,
            budget.limit,
            budget.reserve,
            budget.unit,
            receipt,
            canonical(payload) if payload is not None else None,
            required,
        )

    def reconsider(self, previous: Receipt, current: Decision, budget: Budget) -> Recheck:
        bundle = self.decide(current, budget)
        return Recheck(bundle, bundle.receipt.changes(previous))
