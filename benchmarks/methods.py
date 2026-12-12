"""Comparison arms share the same caller, rendered envelope and measurement."""

from __future__ import annotations

import time
from collections import defaultdict
from dataclasses import dataclass

import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

from policy_scope import (
    Budget,
    Caller,
    Decision,
    Document,
    Link,
    PolicyScope,
    utf8_bytes,
)
from policy_scope.model import Passage
from policy_scope.prose import passages
from policy_scope.provenance import canonical
from policy_scope.render import measure, render
from policy_scope.search import Search

ARMS = (
    "native",
    "bm25",
    "hybrid",
    "parent",
    "graph",
    "packing",
    "full",
    "scope",
    "no_links",
    "inferred",
    "supplied",
)
CALLER = Caller("benchmark")


@dataclass
class Result:
    payload: dict | None
    used: int
    refs: tuple[str, ...]
    ids: tuple[str, ...]
    mode: str
    issues: tuple[str, ...] = ()
    links: tuple[Link, ...] = ()


def _result(payload, used, chunks, mode, issues=(), links=()):
    return Result(
        payload,
        used,
        tuple(c.ref for c in chunks),
        tuple(dict.fromkeys(c.document for c in chunks)),
        mode,
        issues,
        links,
    )


class Method:
    """One independent index per arm. Rebuild after each source update."""

    def __init__(
        self, name: str, docs: list[Document], annotations=(), entry=None, expand_terms=False
    ):
        start = time.perf_counter()
        self.name = name
        assert name in ARMS and all(CALLER.sees(d) for d in docs)
        self.docs = tuple(docs)
        self.roots = ()
        if entry is not None:
            if name not in {"no_links", "inferred", "supplied"}:
                raise ValueError("designated roots are diagnostic only")
            self.roots = (next(passages(d)[0].ref for d in docs if d.id == entry),)
        if name in {"scope", "no_links", "inferred", "supplied"}:
            edges = []
            if name == "supplied":
                refs = {d.id: passages(d)[0].ref for d in docs}
                edges = [Link(refs[src], refs[dst], kind) for src, dst, kind in annotations]
            self.scope = PolicyScope(
                docs,
                links=edges,
                prefer_full=(name == "scope"),
                infer_links=name in {"scope", "inferred"},
                **({"expand_terms": True} if expand_terms else {}),
            )
            # Include index materialization in the measured setup, even on a warm run.
            self.scope._view(CALLER)
        else:
            self.chunks = tuple(p for d in docs for p in passages(d))
            self.by_ref = {p.ref: p for p in self.chunks}
            self._escaped = {}
            if name not in {"native", "full"}:
                self.search = Search(self.by_ref)
            if name == "parent":
                self.sections = defaultdict(list)
                for p in self.chunks:
                    self.sections[(p.document, p.heading)].append(p.ref)
            if name in {"hybrid", "graph"}:
                self.vectorizer = TfidfVectorizer(
                    ngram_range=(1, 2), sublinear_tf=True, strip_accents="unicode"
                )
                matrix = self.vectorizer.fit_transform(
                    [p.heading + " " + p.text for p in self.chunks]
                )
                self.refs = list(self.by_ref)
                if name == "hybrid":
                    self.svd = TruncatedSVD(
                        n_components=min(64, max(2, len(self.chunks) // 2), matrix.shape[1] - 1),
                        random_state=7301,
                    )
                    self.vecs = normalize(self.svd.fit_transform(matrix))
                else:
                    self.neighbors = {}
                    sim = matrix @ matrix.T
                    for i, ref in enumerate(self.refs):
                        row = sim.getrow(i) if hasattr(sim, "getrow") else sim[i : i + 1]
                        valid = (row.data > 0) & (row.indices != i)
                        ids = row.indices[valid]
                        top = np.lexsort((ids, -row.data[valid]))[:3]
                        self.neighbors[ref] = [self.refs[ids[j]] for j in top]
        self.setup = time.perf_counter() - start

    def _rank(self, query):
        lexical = self.search.rank(query)
        if self.name == "hybrid":
            query_vec = normalize(self.svd.transform(self.vectorizer.transform([query])))
            sims = self.vecs @ query_vec[0]
            scores = defaultdict(float)
            for order in (
                [ref for ref, _ in lexical],
                [self.refs[i] for i in np.argsort(-sims, kind="stable")],
            ):
                for i, ref in enumerate(order, 1):
                    scores[ref] += 1 / (60 + i)
            return [(ref,) for ref in sorted(scores, key=lambda x: (-scores[x], x))]
        if self.name == "parent":
            return [
                tuple(self.sections[(self.by_ref[r].document, self.by_ref[r].heading)])
                for r, _ in lexical
            ]
        if self.name == "graph":
            return [(target,) for ref, _ in lexical for target in (ref, *self.neighbors[ref])]
        if self.name == "packing":
            # Deterministic greedy value density. Metadata overhead matters for short paragraphs.
            lexical = sorted(
                lexical, key=lambda x: (-x[1] / (len(self.by_ref[x[0]].text.encode()) + 80), x[0])
            )
        return [(r,) for r, _ in lexical]

    def select(self, action: str, query: str, facts: dict, request: dict, budget: Budget) -> Result:
        if self.name in {"scope", "no_links", "inferred", "supplied"}:
            inp = Decision(
                action,
                {},
                facts=facts,
                caller=CALLER,
                query=query,
                request=request,
                roots=self.roots,
            )
            b = self.scope.decide(inp, budget)
            return _result(b.request, b.used, b.passages, b.mode, b.issues, b.links)
        cap = budget.limit - budget.reserve
        if self.name in {"native", "full"}:
            full = render(request, (), documents=self.docs)
            size = measure(full, budget)
            if size <= cap:
                return _result(full, size, self.chunks, "full")
            if self.name == "full":
                return _result(None, 0, (), "none", ("insufficient_space",))
            groups = [(p.ref,) for p in self.chunks]
        else:
            groups = self._rank(action + " " + action + " " + query)
        chosen: list[Passage] = []
        seen = set()
        # Canonical UTF-8 has additive escaped JSON entries in the final message.
        # Charge the first complete envelope, then commas and escaped entries.
        # Provider templates may not be additive, so they always use a fresh count.
        additive = budget.count is utf8_bytes
        running_size = None
        for group in groups:
            add = [self.by_ref[r] for r in group if r not in seen]
            if not add:
                continue
            seen.update(group)
            if additive and running_size is not None:
                count = running_size
                for chunk in add:
                    if chunk.ref not in self._escaped:
                        text = canonical(canonical(chunk.excerpt()))
                        self._escaped[chunk.ref] = len(text.encode("utf-8")) - 2
                    count += 1 + self._escaped[chunk.ref]
            else:
                count = measure(render(request, tuple(chosen + add)), budget)
            if count <= cap:
                chosen.extend(add)
                running_size = count
                if count == cap:
                    break
            elif self.name == "native":
                break
        if not chosen:
            return _result(
                None, 0, (), "none", ("insufficient_space" if groups else "missing_evidence",)
            )
        result = render(request, tuple(chosen))
        actual = measure(result, budget)
        if actual != running_size or actual > cap:
            raise ValueError("complete envelope remeasurement failed")
        return _result(result, actual, chosen, "scoped")
