"""Optional second pass for terminology introduced in prose rather than headings.

Only surfaces found in approved text enter the index. The rules below identify
candidates for review, not proof of equivalence or permission.
"""

from __future__ import annotations

import re
from collections import defaultdict

from .model import Link, Passage
from .prose import _form, negated_relation, words

_BOUNDARY = re.compile(r"(?<=[.?!;])\s+")
_CONTENT = re.compile(r"[\w’'-]+")
_QUALIFIER = re.compile(
    r"\b(?:counts? as|classified as|qualif(?:y|ies) as|"
    r"recognized as|known as|treated as|marks?|called|"
    r"constitutes?|considered|regarded as|designates?)\s+"
    r"(?:(?:a|an|the|one)\s+)?",
    re.I,
)
_AWARD = re.compile(
    r"\b(?:grant[s]?|issue[sd]?|award[s]?|confer[s]?|earn[s]?|assign[s]?)"
    r"\s+(?:(?:a|an|the|one|each|two)\s+)?",
    re.I,
)
_CONDITION = re.compile(
    r"\b(?:if|when|without|before|provided|must|requires?|"
    r"qualif(?:y|ies)|requires?|with|eligible|needs?|unless|valid|"
    r"only|subject to|whose|shall|once|passes?|upon|present(?:ation)?|"
    r"award|complete[sd]?|fulfil(?:l|s|ls)?)\b",
    re.I,
)
_PRIORITY = re.compile(
    r"\b(?:preva(?:il|ils)|controls?|governs?|"
    r"takes? (?:precedence|priority)|has priority|"
    r"overrides?|supersedes?|conflicts? with)\b",
    re.I,
)
_DEFINES = re.compile(
    r"\b(?:means?|consists? of|is (?:any|the|an?)|"
    r"are (?:any|the|those)|refers? to|only (?:the|those)|"
    r"is (?:current|valid|effective)|expires?|includes?)\b",
    re.I,
)
_ROLE = re.compile(
    r"\b(?:permission|approval|clearance|requirement|credit|endorsement|"
    r"certificate|license|licence|waiver|consent|authorization|check|"
    r"verification|permit|assessment|pass|accreditation)\b",
    re.I,
)
_SATISFIES = re.compile(
    r"\b(?:meets?|satisf(?:y|ies)|fulfills?|fulfils?|completes?)\s+"
    r"(?:(?:a|an|the|this|that)\s+)?",
    re.I,
)
_INTRO = re.compile(r"^(?:under|pursuant to|in accordance with)\s+(?:the\s+)?", re.I)
_DEPARTURE = re.compile(
    r"\b(?:exception|unless|waiver|departure|exempt(?:ion)?|carve[- ]out|despite)\b",
    re.I,
)
_RIVALS = re.compile(
    r"\b(?:governing|governs|dispute|competing|conflict|prevails?|takes? precedence|"
    r"priority|disagree|which(?:ever)? (?:decision|rule|position))\b",
    re.I,
)
_PRIORITY_PAIR = re.compile(
    r"\b(?:overrides?|supersedes?|prevails? over|controls? over|yields? to|"
    r"(?:takes?|has|have) (?:precedence|priority|the last word|the final say) over)\b",
    re.I,
)
_SUFFIXES = {
    "status",
    "classification",
    "eligibility",
    "criteria",
    "criterion",
    "meaning",
    "membership",
    "designation",
    "definition",
    "conditions",
}
_TYPICAL = set(
    "a an the and or be for from by in into of on to at as it was only then "
    "have has been must may can if when whose which without before through "
    "each any another exactly under with new this those no not one that their "
    "is are will shall do does must after during within per more against "
    "using than at least subject provided until counts count s".split()
)
_GENERIC = set(
    "other general policy rule procedure term requirement condition form "
    "instruction example item process document case standard".split()
)


def _clean(text: str) -> tuple[str, ...]:
    return tuple(_form(w) for w in words(text))


def _term_after(tail: str):
    selected = []
    for m in _CONTENT.finditer(tail):
        w = m.group().lower()
        if w in _TYPICAL or len(selected) == 4 or w.isdigit():
            break
        selected.append(_form(w))
        if re.match(r"[\s]*[.,;:?!]", tail[m.end() :]):
            break
    if len(selected) >= 2:
        yield tuple(selected)


def _aliases(passage: Passage):
    heading = _clean(passage.heading)
    if 3 <= len(heading) <= 10 and heading[-1] in _SUFFIXES:
        yield heading[:-1], "definition", "heading qualifier"
    if (
        3 <= len(heading) <= 10
        and heading[-2] not in _GENERIC
        and heading[-1] in {"rule", "schedule", "standard", "agreement", "exception", "requirement"}
    ):
        yield heading[-2:], "reference", "short title"
    if 2 <= len(heading) <= 8:
        # Literal title references can occur without an explicit directive.
        yield heading, "reference", "title mention"
        if len(heading) > 2 and heading[0] in {"a", "an", "the"}:
            yield heading[1:], "reference", "heading without article"
    for sentence in _BOUNDARY.split(passage.text):
        introduction = _INTRO.match(sentence)
        if introduction:
            for term in _term_after(sentence[introduction.end() :]):
                yield term, "exception", "named departure"
        for match in _SATISFIES.finditer(sentence):
            # In "must meet X", this paragraph depends on X. It does not define X.
            if _CONDITION.search(sentence[: match.start()]):
                continue
            for term in _term_after(sentence[match.end() :]):
                if _ROLE.search(" ".join(term)):
                    yield term, "prerequisite", "fulfilment criterion"
        for pattern, kind in ((_QUALIFIER, "definition"), (_AWARD, "prerequisite")):
            for match in pattern.finditer(sentence):
                for term in _term_after(sentence[match.end() :]):
                    yield term, kind, "named outcome"
        subject = re.search(
            r"\b(?:the|a|an)\s+([\w-]+)\s+(?:qualifies as|is considered|"
            r"counts as|is deemed)\s+([\w-]+)\b",
            sentence,
            re.I,
        )
        if subject:
            yield _clean(subject[2] + " " + subject[1]), "definition", "adjective and subject"
        duration = re.search(
            r"\b([\w-]+ [\w-]+)\s+(?:is|remains)\s+"
            r"(current|valid|effective)\s+(?:for|through|until|during)\b",
            sentence,
            re.I,
        )
        if duration:
            yield _clean(duration[1]), "prerequisite", "requirement duration"
            yield _clean(duration[2] + " " + duration[1]), "prerequisite", "qualified requirement"


def _classify(sentence, target, term, default):
    priority = _PRIORITY.search(sentence)
    departure = _DEPARTURE.search(sentence)
    if any(m and negated_relation(sentence, m.start()) for m in (priority, departure)):
        return "reference"
    if priority:
        return "precedence"
    if default in {"definition", "prerequisite"} and "exception" not in term:
        return default
    if "exception" in term or _DEPARTURE.search(sentence):
        return "exception"
    if default != "reference":
        return default
    if _QUALIFIER.search(target.text) or _DEFINES.search(target.text):
        return "definition"
    if _CONDITION.search(sentence) or _ROLE.search(target.heading):
        return "prerequisite"
    return "reference"


def _priority_pairs(by_ref, links, pairs):
    """A governing order may name the two parties but omit the rule's title."""
    exclusions = (
        _TYPICAL
        | _GENERIC
        | {
            "decision",
            "ruling",
            "party",
            "view",
            "position",
            "opinion",
            "claim",
        }
    )

    def terms(text):
        return [word for word in _clean(text) if word not in exclusions and len(word) > 2]

    consumers = defaultdict(set)
    for ref, p in by_ref.items():
        if _RIVALS.search(p.text):
            for word in terms(p.text):
                consumers[word].add(ref)
    for target, p in by_ref.items():
        for sentence in _BOUNDARY.split(p.text):
            match = _PRIORITY_PAIR.search(sentence)
            if match is None or negated_relation(sentence, match.start()):
                continue
            before = terms(sentence[: match.start()])
            after = terms(sentence[match.end() :])
            if not before or not after or before[-1] == after[0]:
                continue
            left, right = before[-1], after[0]
            candidates = consumers.get(left, set()) & consumers.get(right, set())
            if len(candidates) > 8:
                continue
            for source in sorted(candidates):
                if source == target or (source, target) in pairs or (target, source) in pairs:
                    continue
                if by_ref[source].document == p.document:
                    continue
                basis = f"competing parties · {left} / {right}"
                links[source].add(Link(source, target, "precedence", "inferred", basis))
                pairs.add((source, target))


def expand(by_ref: dict[str, Passage], links: dict[str, set[Link]]) -> None:
    """Extend a scoped graph. Never call with the underlying unfiltered corpus."""
    lookup: defaultdict[str, set[tuple[tuple[str, ...], str, str, str]]] = defaultdict(set)
    for ref, p in by_ref.items():
        for term, kind, basis in _aliases(p):
            if len(term) < 2 or not any(w not in _TYPICAL | _GENERIC for w in term):
                continue
            lookup[term[0]].add((term, ref, kind, basis))
    pairs = {(e.source, e.target) for edges in links.values() for e in edges}
    _priority_pairs(by_ref, links, pairs)
    for ref, p in by_ref.items():
        for sentence in _BOUNDARY.split(p.text):
            tokens = _clean(sentence)
            for i, token in enumerate(tokens):
                for term, other, kind, basis in sorted(
                    lookup.get(token, set()), key=lambda x: (-len(x[0]), x)
                ):
                    if other == ref or tokens[i : i + len(term)] != term:
                        continue
                    # Do not reinterpret a relationship already assigned in the first pass.
                    if (ref, other) in pairs or (other, ref) in pairs:
                        continue
                    target = by_ref[other]
                    if p.document == target.document and p.heading == target.heading:
                        continue
                    if basis == "named departure" and not _DEPARTURE.search(sentence):
                        continue
                    if basis in {"title mention", "heading without article"} and not (
                        _CONDITION.search(sentence)
                        or _PRIORITY.search(sentence)
                        or _DEPARTURE.search(sentence)
                        or _DEFINES.search(target.text)
                        or _QUALIFIER.search(target.text)
                    ):
                        continue
                    if not (
                        _CONDITION.search(sentence)
                        or _PRIORITY.search(sentence)
                        or _DEPARTURE.search(sentence)
                        or basis in {"title mention", "short title", "heading qualifier"}
                    ):
                        continue
                    edge_type = _classify(sentence, target, term, kind)
                    links[ref].add(
                        Link(ref, other, edge_type, "inferred", basis + " · " + " ".join(term))
                    )
                    pairs.add((ref, other))
