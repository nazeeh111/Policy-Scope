"""Small, auditable English patterns. The inferred graph is a retrieval aid."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass

from .model import Document, Link, Passage, Test

_WORD = re.compile(r"[^\W_]+", re.UNICODE)
_HEADER = re.compile(r"^[ \t]{0,3}#{1,6}[ \t]+(.+?)[ \t]*#*[ \t]*$")
_DEFINITION = re.compile(
    r'^(?:(?:an?|the)\s+)?["“]?([\w][\w \-]{0,70}?)["”]?\s+'
    r"(?:means?|refers to|is defined as|is a term for|shall mean|includes?)\b",
    re.I,
)
_EXCEPT = re.compile(
    r"\b(exception(?:s)?|except(?:ing)?|unless|waiv(?:e[ds]?|er)|"
    r"exempt(?:ion|ed)?|despite|notwithstanding|carve[- ]out|does not apply)\b",
    re.I,
)
_PRIORITY = re.compile(
    r"\b(overrides?|supersedes?|prevails? over|takes? (?:priority|precedence) over|"
    r"has precedence over|controls? over|replaces?|yields? to)\b",
    re.I,
)
_REQUIRES = re.compile(
    r"\b(must|requir(?:es?|ed|ing)|subject to|before|after|"
    r"only (?:if|after|once)|prerequisites?|prior to|depends? on|"
    r"conditional on|first|verify|obtain)\b",
    re.I,
)
_REFERENCE = re.compile(r"\b(see|consult|under|per|as set out in|according to|governed by)\b", re.I)
_TRIGGER = re.compile(r"\b(when|if|unless|provided that|whenever)\s+([^.;:\n,]+)", re.I)
_TERM = re.compile(
    r"(?:the\s+)?([a-z][a-z0-9_ -]{0,40}?)\s+(?:is|equals?|are|has value)\s+"
    r'(not\s+)?("[^"]+"|[a-z0-9_-]+)',
    re.I,
)
_GENERIC = {
    "terms",
    "definitions",
    "introduction",
    "conditions",
    "exceptions",
    "policy",
    "rules",
    "general",
    "overview",
    "procedures",
    "requirements",
    "scope",
}


def words(text: str) -> list[str]:
    return _WORD.findall(text.casefold())


def slug(text: str) -> str:
    return "-".join(words(text))


def passages(doc: Document) -> tuple[Passage, ...]:
    """Split on headings and blank lines, keeping exact code-point offsets."""
    out = []
    counts = Counter()
    heading = ""
    start = None
    digest = doc.digest
    pos = end = line = last = 0

    def flush():
        if start is None:
            return
        key = slug(heading) or "body"
        counts[key] += 1
        ref = f"{doc.id}#{key}" + (f":{counts[key]}" if counts[key] > 1 else "")
        out.append(
            Passage(
                ref,
                doc.id,
                doc.revision,
                digest,
                heading,
                start,
                end,
                line,
                last,
                doc.text[start:end],
            )
        )

    for number, row in enumerate(doc.text.splitlines(keepends=True), 1):
        text = row.rstrip("\r\n")
        match = _HEADER.match(text)
        if not text.strip() or match:
            flush()
            start = None
            if match:
                heading = match[1]
        else:
            if start is None:
                start, line = pos, number
            end, last = pos + len(text), number
        pos += len(row)
    flush()
    return tuple(out)


def markdown_links(text: str):
    # nstack/lib/closure.py, restricted here to the in-memory approved catalog.
    text = re.sub(r"(?ms)^\x60\x60\x60.*?^\x60\x60\x60[^\n]*", "", text)
    text = re.sub(r"\x60[^\x60\n]*\x60", "", text)
    for target in re.findall(r"\]\(([^\s)]+)", text):
        if target and ":" not in target and not target.startswith("/"):
            yield target


def conditions(text: str) -> tuple[tuple[Test, ...], bool]:
    """Parse a conservative conjunction. Unsupported logical forms stay open."""
    matches = list(_TRIGGER.finditer(text))
    if not matches:
        return (), False
    if len(matches) != 1:
        return (), True
    op, clause = matches[0].groups()
    parts = re.split(r"\s+and\s+", clause, flags=re.I)
    if op.lower() == "unless" and len(parts) > 1:
        return (), True
    tests = []
    for part in parts:
        term = _TERM.fullmatch(part.strip())
        if not term:
            return (), True
        key, negative, raw = term.groups()
        key = "_".join(words(key))
        value = raw.strip('"')
        if raw.lower() in ("true", "false"):
            value = raw.lower() == "true"
        elif re.fullmatch(r"-?(?:0|[1-9]\d*)", raw):
            value = int(raw)
        tests.append(Test("/" + key, value, bool(negative) != (op.lower() == "unless")))
    return tuple(tests), False


@dataclass(frozen=True)
class Index:
    passages: dict[str, Passage]
    links: dict[str, tuple[Link, ...]]
    gaps: frozenset[str]
    predicates: dict[str, tuple[tuple[Test, ...], bool]]


def _phrases(tokens, lexicon):
    # Index by first word. This avoids scanning every passage pair.
    for i, token in enumerate(tokens):
        for phrase, ref, kind in lexicon.get(token, ()):
            if tokens[i : i + len(phrase)] == phrase:
                yield ref, kind


def _forward(text: str) -> str:
    if _REQUIRES.search(text):
        return "prerequisite"
    if _EXCEPT.search(text):
        return "exception"
    return "reference"


def infer(
    documents: tuple[Document, ...], supplied: tuple[Link, ...] = (), *, infer_links: bool = True
) -> Index:
    by_ref = {}
    by_doc = {}
    lexicon = defaultdict(list)
    gaps = set()
    links = defaultdict(set)
    predicates = {}

    def add_term(term, ref, kind):
        tokens = words(term)
        if tokens and len(tokens) <= 16 and " ".join(tokens) not in _GENERIC:
            lexicon[tokens[0]].append((tokens, ref, kind))

    for doc in documents:
        sections = passages(doc)
        by_doc[doc.id] = sections
        for p in sections:
            by_ref[p.ref] = p
            predicates[p.ref] = conditions(p.text)
            if not infer_links:
                continue
            add_term(p.heading, p.ref, "heading")
            definition = _DEFINITION.match(p.text.strip())
            if definition:
                add_term(definition[1], p.ref, "definition")
            if len(sections) == 1 and len(words(doc.id)) > 1:
                add_term(doc.id.removesuffix(".md"), p.ref, "heading")

    for edge in supplied:
        if edge.origin != "supplied":
            raise ValueError("caller links must be marked supplied")
        if edge.source in by_ref:
            if edge.target in by_ref:
                links[edge.source].add(edge)
            else:
                gaps.add(edge.source)

    def connect(source, target, kind, basis):
        if source != target:
            links[source].add(Link(source, target, kind, "inferred", basis))

    if infer_links:
        for p in by_ref.values():
            for raw in markdown_links(p.text):
                path, sep, anchor = raw.partition("#")
                path = path.removeprefix("./") or p.document
                if path not in by_doc and path.endswith(".md"):
                    path = path[:-3]
                matches = [
                    q for q in by_doc.get(path, ()) if not sep or slug(q.heading) == slug(anchor)
                ]
                if not matches:
                    gaps.add(p.ref)
                for q in matches:
                    connect(p.ref, q.ref, _forward(p.text), "markdown reference")

            for sentence in re.split(r"(?<=[.?!;])\s+", p.text):
                mentioned = set(_phrases(words(sentence), lexicon))
                defined = {ref for ref, kind in mentioned if kind == "definition"}
                for ref, typ in mentioned:
                    if ref == p.ref:
                        continue
                    other = by_ref[ref]
                    if typ == "definition":
                        connect(p.ref, ref, "definition", "defined term")
                        continue
                    if ref in defined or (
                        other.heading == p.heading and p.document == other.document
                    ):
                        continue
                    priority = _PRIORITY.search(sentence)
                    exception = _EXCEPT.search(sentence)
                    prerequisite = _REQUIRES.search(sentence)
                    # Operative clauses can name the rule they qualify in another file.
                    if priority:
                        forward = bool(
                            re.search(
                                r"\b(?:overridden|superseded) by\b|\byields? to\b", sentence, re.I
                            )
                        )
                        a, b = (p.ref, ref) if forward else (ref, p.ref)
                        connect(a, b, "precedence", "priority language + named rule")
                    if exception:
                        reverse = bool(
                            re.search(
                                r"\b(?:exception(?:s)? (?:to|from)|notwithstanding|despite|"
                                r"exempt(?:ed)? from|waives?|does not apply|carve[- ]out (?:to|from))\b",
                                sentence,
                                re.I,
                            )
                        ) or bool(_EXCEPT.search(p.heading))
                        a, b = (ref, p.ref) if reverse else (p.ref, ref)
                        connect(a, b, "exception", "exception language + named rule")
                    if prerequisite and not (priority or exception):
                        reverse = bool(
                            re.search(
                                r"\b(before|prior to|prerequisite (?:to|for)|required (?:before|for))\b",
                                sentence,
                                re.I,
                            )
                        )
                        a, b = (ref, p.ref) if reverse else (p.ref, ref)
                        connect(a, b, "prerequisite", "requirement + named rule")
                    if not (priority or exception or prerequisite) and _REFERENCE.search(sentence):
                        connect(p.ref, ref, "reference", "cross-reference + heading")

    ordered = {
        k: tuple(sorted(v, key=lambda e: (e.target, e.kind, e.origin, e.basis)))
        for k, v in links.items()
    }
    return Index(by_ref, ordered, frozenset(gaps), predicates)
