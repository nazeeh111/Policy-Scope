"""Decision-time evidence collection and revision-sensitive reconsideration."""

from __future__ import annotations

import re
from collections import defaultdict, deque
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from threading import RLock

from .model import (
    Budget,
    BudgetPlan,
    Bundle,
    Caller,
    Decision,
    Document,
    Interpretation,
    Link,
    Receipt,
    Recheck,
    Test,
    packing_mode,
    utf8_bytes,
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
    minimum_full_bytes: int
    catalog_digest: str


_NEGATIVE = re.compile(
    r"\b(?:den(?:y|ied|ies)|prohibit(?:ed|s)?|forbid(?:den|s)?|must not|cannot|may not|"
    r"(?:not|never)\s+(?:permitted|allowed|eligible|authorized))\b",
    re.I,
)
_POSITIVE = re.compile(
    r"\b(?:allow(?:ed|s)?|permit(?:ted|s)|eligible|authorize[sd]|may proceed)\b",
    re.I,
)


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
                missing.update(
                    test.path for test, value in zip(tests, result, strict=True) if value is None
                )
            else:
                state = "applies"
            states.append(Interpretation(ref, state, tests, origin))
    if missing:
        issues.add("missing_facts")
    return tuple(states), tuple(sorted(missing)), issues


def _conflicting(index, refs, links, states):
    excluded = {i.ref for i in states if i.state == "excluded"}
    active = set(refs) - excluded
    # A cycle is unresolved. Dropping both ends would silently erase a conflict.
    winners = defaultdict(set)
    losing = defaultdict(set)
    for edge in links:
        if edge.kind in ("precedence", "exception") and {edge.source, edge.target} <= active:
            winners[edge.source].add(edge.target)
            losing[edge.target].add(edge.source)
    displaced = set(winners)
    queue = deque(active - displaced)
    while queue:
        winner = queue.popleft()
        for source in losing[winner]:
            winners[source].discard(winner)
            if not winners[source]:
                queue.append(source)
    if any(winners.values()):
        return True
    positive, negative = set(), set()
    for ref in active - displaced:
        text = index.passages[ref].text
        if _NEGATIVE.search(text):
            negative.add(ref)
        if _POSITIVE.search(_NEGATIVE.sub("", text)):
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
        expand_terms: bool = False,
    ):
        self._lock = RLock()
        self._docs = {}
        self._history = {}
        self._activations = {}
        self._views = {}
        self._losses = {}
        self._observed = {}
        self._stale = defaultdict(set)
        self._annotation_gaps = set()
        self._links = ()
        self._conditions = {}
        if type(prefer_full) is not bool or type(infer_links) is not bool:
            raise TypeError("expected boolean selection options")
        self._prefer_full = prefer_full
        if type(expand_terms) is not bool or expand_terms and not infer_links:
            raise ValueError("term expansion requires inference")
        self._expand_terms = expand_terms
        self._infer_links = infer_links
        for doc in documents:
            if doc.id in self._docs:
                raise ValueError("one current revision per document id")
            self.upsert(doc)
        self.replace_annotations(links=links, conditions=conditions)

    def _source_signature(self, docs) -> str:
        return fingerprint(
            [
                [
                    d.id,
                    d.revision,
                    d.digest,
                    sorted(d.requires),
                    self._activations[(d.id, d.revision)],
                ]
                for d in docs
            ]
        )

    def _view(self, caller: Caller) -> _View:
        # Filter before tokenization, ranking, graph expansion, budgeting and tracing.
        grants = caller.grants
        if grants not in self._views:
            docs = tuple(d for d in self._docs.values() if caller.sees(d))
            index = infer(
                docs, self._links, infer_links=self._infer_links, expand_terms=self._expand_terms
            )
            if len(self._views) >= 32:
                self._views.pop(next(iter(self._views)))
            self._views[grants] = _View(
                docs,
                index,
                Search(index.passages),
                sum(len(d.text) for d in docs),
                self._source_signature(docs),
            )
        return self._views[grants]

    @property
    def annotation_revision(self) -> str:
        """Host-only snapshot for comparing the complete catalog at review time.

        This digest covers other audiences too. Never expose it as a user receipt.
        """
        with self._lock:
            return fingerprint(
                [
                    [
                        d.id,
                        d.revision,
                        d.digest,
                        sorted(d.requires),
                        d.approved,
                        self._activations[(d.id, d.revision)],
                    ]
                    for d in sorted(self._docs.values(), key=lambda d: d.id)
                ]
            )

    def replace_annotations(
        self,
        *,
        links: Iterable[Link] = (),
        conditions: dict[str, tuple[Test, ...]] | None = None,
        expected_revision: str | None = None,
    ) -> None:
        """Atomically replace the host annotations for this exact catalog.

        A subsequent source change drops touching annotations. Call again only
        after the host has reviewed all metadata against the current sources.
        """
        with self._lock:
            edges = tuple(links)
            if any(not isinstance(e, Link) or e.origin != "supplied" for e in edges):
                raise ValueError("use supplied links for host input")
            groups = {ref: tuple(items) for ref, items in (conditions or {}).items()}
            if any(
                not group or any(not isinstance(t, Test) for t in group)
                for group in groups.values()
            ):
                raise ValueError("supply nonempty groups of fact tests")
            if edges or groups:
                from .prose import passages as split

                approved_refs = {
                    p.ref for doc in self._docs.values() if doc.approved for p in split(doc)
                }
                if not groups.keys() <= approved_refs:
                    raise ValueError("tests must name an approved passage")
                if any(edge.source not in approved_refs for edge in edges):
                    raise ValueError("links must start at an approved passage")
            # Check after materializing host iterables. They can reenter upsert
            # under this thread's RLock while the new mapping is being built.
            if expected_revision is not None and expected_revision != self.annotation_revision:
                raise ValueError("reviewed catalog changed")
            self._links, self._conditions = edges, groups
            self._stale.clear()
            self._annotation_gaps.clear()
            self._views.clear()

    def _remember_loss(self, doc: Document) -> None:
        # Retain only the dependency boundary. Never keep prior prose or tests.
        if not doc.approved:
            return
        all_docs = tuple(d for d in self._docs.values() if d.approved)
        index = infer(
            all_docs, self._links, infer_links=self._infer_links, expand_terms=self._expand_terms
        )
        refs = {p.ref for p in index.passages.values() if p.document == doc.id}
        for origin, edges in index.links.items():
            if origin in refs:
                continue
            for edge in edges:
                if edge.origin == "inferred" and edge.target in refs:
                    self._losses[(origin, edge.target, edge.kind)] = (
                        doc.requires | self._docs[index.passages[origin].document].requires
                    )

    def _invalidate(self, doc: Document) -> None:
        prefix = doc.id + "#"
        # An edit to the referring source may itself remove a requirement.
        self._losses = {
            edge: grants for edge, grants in self._losses.items() if not edge[0].startswith(prefix)
        }
        # A longer term visible only to another audience can shadow the exact
        # match used at review. Preserve previously returned edges across view
        # eviction. Keep just references, relation kinds and access requirements.
        for edge in tuple(self._observed):
            if edge[0].startswith(prefix):
                del self._observed[edge]
            elif edge[1].startswith(prefix):
                self._losses[edge] = self._observed.pop(edge)
        self._remember_loss(doc)
        for ref in tuple(self._conditions):
            if ref.startswith(prefix):
                del self._conditions[ref]
                self._stale[ref].add(doc.requires)
        valid = []
        for edge in self._links:
            if edge.source.startswith(prefix) or edge.target.startswith(prefix):
                self._stale[edge.source].add(doc.requires)
                if edge.target.startswith(prefix) and not edge.source.startswith(prefix):
                    # The visible referring rule already exposed a generic gap
                    # to callers without the old target. Keep the gap for them.
                    self._annotation_gaps.add(edge.source)
            else:
                valid.append(edge)
        self._links = tuple(valid)

    def upsert(self, document: Document, *, expected_revision: str | None = None) -> None:
        """Optionally compare the old revision atomically before replacing it."""
        with self._lock:
            key = (document.id, document.revision)
            if key in self._history and self._history[key] != document.digest:
                raise ValueError("a source revision cannot be reused for different text")
            previous = self._docs.get(document.id)
            if expected_revision is not None and (
                previous is None or previous.revision != expected_revision
            ):
                raise ValueError("source amendment is stale")
            if previous == document:
                return
            if previous:
                self._invalidate(previous)
            elif any(edge.target.startswith(document.id + "#") for edge in self._links):
                # Edges to an absent endpoint must not attach to an arbitrary later upload.
                self._invalidate(document)
            self._docs[document.id] = document
            self._history[key] = document.digest
            self._activations[key] = self._activations.get(key, 0) + 1
            self._views.clear()

    def withdraw(self, document_id: str, *, revision: str) -> None:
        """Compare and remove. Stale withdrawal cannot remove a newer amendment."""
        with self._lock:
            doc = self._docs[document_id]
            if doc.revision != revision:
                raise ValueError("withdrawal revision is stale")
            self._invalidate(doc)
            del self._docs[document_id]
            self._views.clear()

    def decide(self, decision: Decision, budget: Budget) -> Bundle:
        return self._decide(decision, budget, explain=False)[0]

    def plan_budget(self, decision: Decision, budget: Budget) -> tuple[Bundle, BudgetPlan]:
        """Measure both visible representations alongside the ordinary decision."""
        if budget.count is not utf8_bytes:
            raise ValueError("budget planning requires the default utf8_bytes counter")
        return self._decide(decision, budget, explain=True)

    def _decide(self, decision, budget, *, explain):
        with self._lock:
            view = self._view(decision.caller)
            present, reviewed = set(), set()
            if self._losses:
                for edges in view.index.links.values():
                    for edge in edges:
                        present.add((edge.source, edge.target, edge.kind))
                        if edge.origin == "supplied":
                            reviewed.add((edge.source, edge.target))
            withdrawn = {
                edge[0]
                for edge, grants in self._losses.items()
                if grants <= decision.caller.grants
                and edge not in present
                and edge[:2] not in reviewed
            }
            result, plan = self._collect(view, decision, budget, withdrawn, explain)
            # A custom counter can re-enter the catalog through this same thread.
            if self._views.get(decision.caller.grants) is not view:
                raise RuntimeError("policy changed during rendering, rebuild the decision")
            for edge in result.links:
                if edge.origin == "inferred":
                    a = view.index.passages[edge.source].document
                    b = view.index.passages[edge.target].document
                    self._observed[(edge.source, edge.target, edge.kind)] = (
                        self._docs[a].requires | self._docs[b].requires
                    )
            return result, plan

    def _collect(self, view, decision, budget, withdrawn, explain):
        data, index = decision.data(), view.index
        base = data["request"]
        validate_messages(base)
        roots = decision.roots or view.search.roots(decision.action, data["query"])
        if not decision.roots:
            roots = view.search.include_governing_rules(
                roots, index, decision.action, data["query"]
            )
        refs, links, gap = _closure(index, roots)
        states, missing, issues = _interpret(index, refs, data["facts"], self._conditions)
        if (
            not refs
            or gap
            or withdrawn.intersection(refs)
            or self._annotation_gaps.intersection(refs)
        ):
            issues.add("missing_evidence")
        if any(
            grants <= decision.caller.grants for ref in refs for grants in self._stale.get(ref, ())
        ):
            issues.add("stale_annotation")
        if _conflicting(index, refs, links, states):
            issues.add("conflicting_evidence")

        passages = tuple(index.passages[r] for r in refs)
        payload = render(base, passages)
        scoped = measure(payload, budget)
        scoped_required = scoped + budget.reserve
        prefer_full = self._prefer_full or not refs
        # Each quoted source character occupies at least one UTF-8 byte.
        # Only an explicit plan needs the other size when a decision is settled.
        impossible = (
            budget.count is utf8_bytes and view.minimum_full_bytes + budget.reserve > budget.limit
        )
        full = None
        if view.docs and (
            explain or scoped_required > budget.limit or (prefer_full and not impossible)
        ):
            whole = render(base, (), documents=view.docs)
            full = measure(whole, budget)
        full_required = None if full is None else full + budget.reserve
        mode = packing_mode(budget.limit, scoped_required, full_required, prefer_full)
        cost, required = scoped, scoped_required
        if mode == "full":
            payload, cost, required = whole, full, full_required
            passages = tuple(index.passages.values())
        elif mode == "none" and refs and full_required is not None:
            required = min(scoped_required, full_required)
        plan = None
        if explain:
            plan = BudgetPlan(
                budget.limit, budget.reserve, utf8_bytes(base), scoped, full, prefer_full
            )
        if required <= budget.limit and budget.count is not utf8_bytes:
            if measure(payload, budget) != cost:
                raise ValueError("unstable rendered request count")
        if required > budget.limit:
            issues.add("insufficient_space")
            mode, payload, passages, cost = "none", None, (), 0

        # Even a failed packing attempt depends on the exact evidence it tried to pack.
        # Automatic search depends on every visible candidate. A missed link
        # must not let a changed exception pass a clean recheck. With explicit
        # roots, a host can isolate a reviewed dependency chain instead.
        sources = view.catalog_digest
        if decision.roots and mode != "full":
            selected = {index.passages[r].document for r in refs}
            sources = self._source_signature(d for d in view.docs if d.id in selected)
        receipt = Receipt(
            **Receipt.inputs(decision),
            sources=sources,
            evidence=fingerprint(
                [
                    mode,
                    list(refs),
                    [asdict(x) for x in links],
                    [x.record() for x in states],
                    sorted(issues),
                    sha(canonical(payload)),
                    required,
                ]
            ),
            budget=fingerprint([budget.limit, budget.reserve, budget.unit]),
        )
        bundle = Bundle(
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
        return bundle, plan

    def reconsider(self, previous: Receipt, current: Decision, budget: Budget) -> Recheck:
        bundle = self.decide(current, budget)
        return Recheck(bundle, bundle.receipt.changes(previous))
