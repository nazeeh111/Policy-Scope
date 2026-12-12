"""Length-normalized lexical search with stable ordering."""

from __future__ import annotations

import math
from collections import Counter, defaultdict

from .prose import words

_STOP = frozenset(
    (
        "a an the in on at by for of and if when from to as or with are is was be has "
        "can only must that this how i it my do could please want about would what "
        "which may should user agent policy"
    ).split()
)


def terms(text):
    for token in words(text):
        if token in _STOP:
            continue
        if token.endswith("ies") and len(token) > 4:
            token = token[:-3] + "y"
        elif token.endswith("s") and not token.endswith("ss") and len(token) > 4:
            token = token[:-1]
        if token.endswith("lation") and len(token) >= 9:
            token = token[:-6]
        elif token.endswith("ing") and len(token) > 6:
            token = token[:-3]
        yield token


class Search:
    """BM25 over visible passages. No global statistics about denied documents."""

    def __init__(self, passages):
        self.postings = defaultdict(list)
        lengths = {}
        self.headings = {}
        for ref, p in passages.items():
            heading = list(terms(p.heading))
            counts = Counter(heading + list(terms(p.text)))
            lengths[ref] = sum(counts.values())
            self.headings[ref] = frozenset(heading)
            for token, tf in counts.items():
                self.postings[token].append((ref, tf))
        n = len(lengths)
        mean = sum(lengths.values()) / max(1, n) or 1
        self.norm = {ref: 1.2 * (0.25 + 0.75 * length / mean) for ref, length in lengths.items()}
        self.idf = {
            token: math.log1p((n - len(ids) + 0.5) / (len(ids) + 0.5))
            for token, ids in self.postings.items()
        }

    def rank(self, query: str) -> list[tuple[str, float]]:
        scores = Counter()
        for token, n in sorted(Counter(terms(query)).items()):
            for ref, tf in self.postings.get(token, ()):
                scores[ref] += (
                    self.idf[token] * (1 + math.log(n)) * 2.2 * tf / (tf + self.norm[ref])
                )
        return sorted(scores.items(), key=lambda x: (-x[1], x[0]))

    def roots(self, action: str, query: str) -> tuple[str, ...]:
        keys = set(terms(action))
        # A matching named section is a stronger signal than a passing body mention.
        exact = [ref for ref, heading in self.headings.items() if heading and heading == keys]
        if exact:
            return tuple(exact)
        ranking = self.rank(action + " " + action + " " + query)
        if not ranking:
            return ()
        return tuple(ref for ref, score in ranking if score >= ranking[0][1] * 0.93)

    def include_governing_rules(self, roots, index, action, query):
        """A high-ranking exception without its governing rule is incomplete.

        Expand only strongly relevant parents, not an entire glossary's readers.
        Explicit roots deliberately bypass this heuristic.
        """
        result = list(roots)
        if not roots:
            return ()
        scores = dict(self.rank(action + " " + action + " " + query))
        peak = max((scores.get(ref, 0) for ref in roots), default=0)
        for source, edges in index.links.items():
            if source in roots or scores.get(source, 0) < max(peak * 0.30, 1e-9):
                continue
            if any(
                e.target in roots and e.kind in ("exception", "precedence", "prerequisite")
                for e in edges
            ):
                result.append(source)
        return tuple(result)
