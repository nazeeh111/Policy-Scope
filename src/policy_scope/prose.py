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
    r"(?:means?|refers to|is defined as|is a term for|shall mean|includes?|is understood to mean)\b",
    re.I,
)
_EXCEPT = re.compile(
    r"\b(exception(?:s)?|except(?:ing)?|unless|waiv(?:e[ds]?|er)|"
    r"exempt(?:ion|ed)?|despite|notwithstanding|carve[- ]out|does not apply)\b",
    re.I,
)
_PRIORITY = re.compile(
    r"\b(overrides?|supersedes?|prevails? over|takes? (?:priority|precedence) over|"
    r"has precedence over|controls? over|replaces?|yields? to|overridden by|superseded by|replaced by)\b",
    re.I,
)
_REQUIRES = re.compile(
    r"\b(must|requir(?:es?|ed|ing)|subject to|before|after|"
    r"only (?:if|after|once)|prerequisites?|prior to|depends? on|"
    r"conditional on|first|verify|obtain|provided|pass(?:es)?|in accordance with|needs?|upon)\b",
    re.I,
)
_REFERENCE = re.compile(
    r"\b(see|consult|refer to|under|per|as set out in|according to|governed by)\b", re.I
)
_NAMED_REFERENCE = re.compile(
    r'(?i:\b(?:see|consult|refer to|subject to|as set out in)\s+(?:the\s+)?)["“]?'
    r"(?P<title>[A-Z][\w-]+(?:\s+[A-Z][\w-]+){1,7})"
)
_TERM = re.compile(
    r"(?:the\s+)?([a-z][a-z0-9_ -]{0,40}?)\s+(?:is|equals?|are|has value)\s+"
    r'(not\s+)?("[^"]+"|-?(?:0|[1-9]\d*)\.\d+|[a-z0-9_-]+)',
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
        text = row.rstrip("\r\n\v\f\x1c\x1d\x1e\x85\u2028\u2029")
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
    """Recognize only complete single-branch expressions. Never accept a prefix."""
    triggers = list(re.finditer(r"\b(when|if|unless|provided(?: that)?|whenever)\b", text, re.I))
    if not triggers:
        return (), False
    if len(triggers) != 1:
        return (), True
    op = triggers[0]
    clause = text[op.end() :].strip()
    # Split on sentence boundaries, not on decimal points or wrapped lines.
    sentences = re.split(r"(?<=[.!?])\s+", clause)
    if len(sentences) > 1 and re.match(
        r"(?:and|or|but|except|only|subject to|provided)\b", sentences[1], re.I
    ):
        return (), True
    clause = re.sub(r"\s+", " ", sentences[0]).rstrip(".!?").strip()
    clause = re.sub(r",\s+and\s+", " and ", clause, flags=re.I)
    if "," in clause:
        # An initial conditional with an explicit consequent may use a comma.
        before, after = clause.split(",", 1)
        if (
            text[: op.start()].strip()
            or not after.strip()
            or re.match(r"\s*(?:and|or|but|except)\b", after, re.I)
            or not re.search(
                r"\b(?:permit(?:ted)?|allow(?:ed)?|den(?:y|ied)|"
                r"must|may|prohibit(?:ed)?|require[ds]?)\b",
                after,
                re.I,
            )
        ):
            return (), True
        clause = before
    parts = re.split(r"\s+and\s+", clause, flags=re.I)
    unless = op.group().lower() == "unless"
    if unless and len(parts) > 1:
        return (), True
    tests = []
    for part in parts:
        term = _TERM.fullmatch(part.strip())
        if not term:
            return (), True
        key, negative, raw = term.groups()
        if re.search(r"\b(?:or|if|and|is|not|except|unless|either|neither)\b", key, re.I):
            return (), True
        key = "_".join(words(key))
        value = raw.strip('"')
        if raw.lower() in ("true", "false"):
            value = raw.lower() == "true"
        elif re.fullmatch(r"-?(?:0|[1-9]\d*)", raw):
            value = int(raw)
        elif re.fullmatch(r"-?(?:0|[1-9]\d*)\.\d+", raw):
            value = float(raw)
        elif raw.lower() in ("null", "none", "unknown", "not"):
            return (), True
        tests.append(Test("/" + key, value, bool(negative) != unless))
    return tuple(tests), False


@dataclass(frozen=True)
class Index:
    passages: dict[str, Passage]
    links: dict[str, tuple[Link, ...]]
    gaps: frozenset[str]
    predicates: dict[str, tuple[tuple[Test, ...], bool]]


def _form(word):
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("s") and not word.endswith(("ss", "us", "is")) and len(word) > 3:
        return word[:-1]
    return word


def _phrases(sentence, lexicon):
    """Return character positions to distinguish a subject from its object."""
    offsets = list(_WORD.finditer(sentence))
    tokens = [_form(m.group().casefold()) for m in offsets]
    for i, token in enumerate(tokens):
        matches = [
            (phrase, ref, kind)
            for phrase, ref, kind in lexicon.get(token, ())
            if tokens[i : i + len(phrase)] == phrase
        ]
        if matches:
            longest = max(len(phrase) for phrase, _, _ in matches)
            for phrase, ref, kind in matches:
                if len(phrase) == longest:
                    yield ref, kind, offsets[i].start()


def _definition_terms(p):
    text = p.text.strip()
    match = _DEFINITION.match(text)
    if match:
        yield match[1]
    # Also handle a named criterion defined in running prose, e.g. the
    # filing day for a request, or an adjective defined after the noun.
    name = re.match(
        r"^(?:an?|the)\s+([\w-]+(?:\s+[\w-]+){0,4}?)"
        r"(?:\s+for\s+[^.,;]{1,48})?\s+(?:is|are)\s+"
        r"(?!not\b|prohibited\b|permitted\b|denied\b|allowed\b|required\b)"
        r"([\w-]+)(?:\s+|[.])",
        text,
        re.I,
    )
    if name and len(words(name[1])) >= 2:
        yield name[1]
        if re.search(r"\b(through|until|during|within|only while|as long as)\b", text, re.I):
            yield name[2] + " " + name[1]


def _exception_at(sentence, pos):
    """A waiver can depend on an ordinary requirement in the very same sentence."""
    marker = _EXCEPT.search(sentence)
    if marker is None:
        return False
    if marker.end() <= pos and re.search(
        r"\b(?:requires?|needs?|obtain|verify|with|holding|must have|subject to)\b",
        sentence[marker.end() : pos],
        re.I,
    ):
        return False
    return True


def negated_relation(sentence, start):
    """Keep a denied priority or exception as context, without ranking it."""
    return bool(
        re.search(
            r"\b(?:not|no|never|cannot|\w+n['’]t|no longer)\s+"
            r"(?:(?:a|an|the|ever|itself|automatically|necessarily|directly|take|have|be)\s+){0,3}$",
            sentence[:start],
            re.I,
        )
    )


def _relation(sentence, pos, target):
    """Classify the local clause. A true direction means named rule → this clause."""
    previous = sentence[:pos]
    # Scope priority to the operative clause. A topic in an introductory
    # phrase is not the subject that overrides the main rule.
    priority = _PRIORITY.search(sentence)
    if priority and pos < priority.start() and "," in sentence[pos : priority.start()]:
        priority = None
    if priority:
        passive = bool(re.search(r"\b(?:by|yields? to|subject to)\b", priority.group(), re.I))
        # "The rider overrides this rule" and "this rule is overridden by
        # the rider" both make the named rider evidence for the current rule.
        reverse = (pos >= priority.end()) != passive
        if negated_relation(sentence, priority.start()):
            return "reference", reverse, "negated priority"
        return "precedence", reverse, "priority language + named rule"
    if _exception_at(sentence, pos):
        reverse = bool(
            re.search(
                r"\b(?:exception(?:s)? (?:to|from)|notwithstanding|despite|exempt(?:ed)? from|"
                r"waives?|carve[- ]out (?:to|from))\s+(?:the\s+)?$",
                previous,
                re.I,
            )
        )
        if re.search(r"\bdoes not apply\b", sentence[pos:], re.I):
            reverse = True
        marker = _EXCEPT.search(sentence)
        if marker and negated_relation(sentence, marker.start()):
            return "reference", reverse, "negated exception"
        return "exception", reverse, "exception language + named rule"
    if re.search(
        r"\b(?:before|prior to|prerequisite (?:to|for)|required (?:before|for))"
        r"\s+(?:the\s+)?$",
        previous,
        re.I,
    ):
        return "prerequisite", True, "prior requirement + named rule"
    if (
        re.search(r"\b(?:defined|means|counts? as|constitutes?|belongs? to)\b", target.text, re.I)
        or re.match(r"(?:qualifying|accepted|eligible|valid)\b", target.heading, re.I)
        and not _REQUIRES.search(target.text)
    ):
        return "definition", False, "named criterion"
    if _REQUIRES.search(sentence) or re.search(
        r"\b(?:prerequisite|requirement|verification|"
        r"clearance|check)\b",
        target.heading,
        re.I,
    ):
        return "prerequisite", False, "requirement + named rule"
    if _REFERENCE.search(sentence):
        return "reference", False, "cross-reference + heading"
    if 2 <= len(words(target.heading)) <= 8 and re.search(
        r"\b(?:counts?|covers?|qualif(?:y|ies)|accepts?|classified|"
        r"is the|are the|defined|called|is an?|agreement|consists?|includes?)\b",
        target.text,
        re.I,
    ):
        return "definition", False, "named term + matching heading"
    return None


def _forward(text: str) -> str:
    if _REQUIRES.search(text):
        return "prerequisite"
    if _EXCEPT.search(text):
        return "exception"
    return "reference"


def infer(
    documents: tuple[Document, ...],
    supplied: tuple[Link, ...] = (),
    *,
    infer_links: bool = True,
    expand_terms: bool = False,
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
            normalized = [_form(token) for token in tokens]
            lexicon[normalized[0]].append((normalized, ref, kind))

    for doc in documents:
        sections = passages(doc)
        by_doc[doc.id] = sections
        for p in sections:
            by_ref[p.ref] = p
            predicates[p.ref] = conditions(p.text)
            if not infer_links:
                continue
            add_term(p.heading, p.ref, "heading")
            for term in _definition_terms(p):
                add_term(term, p.ref, "definition")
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
                mentioned = sorted(set(_phrases(sentence, lexicon)))
                at_position = defaultdict(set)
                for ref, _, pos in mentioned:
                    at_position[pos].add(ref)
                for named in _NAMED_REFERENCE.finditer(sentence):
                    if not any(
                        named.start("title") <= pos < named.end("title") for _, _, pos in mentioned
                    ):
                        gaps.add(p.ref)
                definitions = {r for r, k, _ in mentioned if k == "definition"}
                for ref, typ, pos in mentioned:
                    if ref == p.ref:
                        continue
                    other = by_ref[ref]
                    if typ == "definition":
                        connect(p.ref, ref, "definition", "defined term")
                        continue
                    if ref in definitions or (
                        other.document == p.document and other.heading == p.heading
                    ):
                        continue
                    relation = _relation(sentence, pos, other)
                    if relation:
                        kind, reverse, basis = relation
                        a, b = (ref, p.ref) if reverse else (p.ref, ref)
                        connect(a, b, kind, basis)
                        if basis.startswith("negated "):
                            # A denied override does not make all sections with
                            # the same title depend on one another. Keep the
                            # original direction and surface the ambiguous name.
                            if len(at_position[pos]) == 1:
                                connect(b, a, "reference", basis)
                            else:
                                gaps.add(p.ref)
                        exception = _EXCEPT.search(sentence)
                        if (
                            kind == "precedence"
                            and exception
                            and not negated_relation(sentence, exception.start())
                        ):
                            connect(a, b, "exception", "exception language + named rule")

    if infer_links and expand_terms:
        from .concepts import expand

        expand(by_ref, links)

    ordered = {
        k: tuple(sorted(v, key=lambda e: (e.target, e.kind, e.origin, e.basis)))
        for k, v in links.items()
    }
    return Index(by_ref, ordered, frozenset(gaps), predicates)
