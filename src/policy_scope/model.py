"""Immutable values at the host boundary."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Literal

from .provenance import canonical, fingerprint, loads, pointer, sha


def _name(value: str) -> str:
    if type(value) is not str or not value.strip():
        raise ValueError("expected a nonempty string")
    return value


def _grants(values) -> frozenset[str]:
    if not isinstance(values, (set, frozenset, tuple, list)):
        raise TypeError("grants must be an explicit collection of strings")
    return frozenset(_name(item) for item in values)


@dataclass(frozen=True, slots=True)
class Document:
    id: str
    revision: str
    text: str
    approved: bool = False
    requires: frozenset[str] = frozenset()

    def __post_init__(self):
        _name(self.id)
        if "#" in self.id or "\n" in self.id:
            raise ValueError("document ids cannot contain # or newline")
        _name(self.revision)
        _name(self.text)
        if type(self.approved) is not bool:
            raise TypeError("approval must be boolean")
        object.__setattr__(self, "requires", _grants(self.requires))

    @property
    def digest(self) -> str:
        return sha(self.text)


@dataclass(frozen=True, slots=True)
class Caller:
    subject: str
    grants: frozenset[str] = frozenset()

    def __post_init__(self):
        _name(self.subject)
        object.__setattr__(self, "grants", _grants(self.grants))

    def sees(self, document: Document) -> bool:
        return document.approved and document.requires <= self.grants


@dataclass(frozen=True, slots=True)
class Passage:
    ref: str
    document: str
    revision: str
    source_sha256: str
    heading: str
    start: int
    end: int
    line: int
    end_line: int
    text: str

    def verify(self, source: Document) -> bool:
        """Verify all citation fields, including reference, heading, lines and text."""
        from .prose import passages

        if self.document != source.id or self.revision != source.revision:
            return False
        return self in passages(source)

    def excerpt(self) -> list:
        """Compact wire representation. The Bundle retains the full citation."""
        return [self.document, self.revision, self.line, self.end_line, self.heading, self.text]


Kind = Literal["definition", "prerequisite", "precedence", "exception", "reference"]
KINDS = frozenset({"definition", "prerequisite", "precedence", "exception", "reference"})


@dataclass(frozen=True, slots=True)
class Link:
    """Direction is from a passage to evidence needed to interpret it."""

    source: str
    target: str
    kind: Kind
    origin: Literal["supplied", "inferred"] = "supplied"
    basis: str = "host"

    def __post_init__(self):
        _name(self.source)
        _name(self.target)
        if self.kind not in KINDS or self.origin not in ("supplied", "inferred"):
            raise ValueError("unknown relation or origin")
        _name(self.basis)


@dataclass(frozen=True, slots=True)
class Test:
    """One transparent condition over a host fact. Comparisons are JSON typed."""

    __test__ = False

    path: str
    value: str | int | float | bool
    negate: bool = False

    def __post_init__(self):
        if not _name(self.path).startswith("/") or re.search(r"~(?![01])", self.path):
            raise ValueError("fact conditions need a valid JSON Pointer")
        if type(self.value) not in (str, bool, int, float) or type(self.negate) is not bool:
            raise TypeError("expected a non-null JSON scalar and a boolean negate flag")
        canonical(self.value)

    def evaluate(self, facts: dict) -> bool | None:
        try:
            actual = pointer(facts, self.path)
        except (KeyError, IndexError, ValueError):
            return None
        if type(actual) is str and actual.strip().casefold() in {"", "unknown", "unspecified"}:
            if actual != self.value:
                return None
        if type(actual) is not type(self.value):
            return None
        return (actual == self.value) != self.negate


@dataclass(frozen=True, slots=True)
class Interpretation:
    ref: str
    state: Literal["possible", "applies", "excluded", "unparsed"]
    tests: tuple[Test, ...]
    origin: str

    def record(self) -> dict:
        return {**asdict(self), "tests": [asdict(test) for test in self.tests]}


@dataclass(frozen=True, slots=True, init=False)
class Decision:
    """A private snapshot of a call, never a mutable alias of its arguments."""

    action: str
    caller: Caller
    roots: tuple[str, ...]
    _raw: str = field(repr=False)

    def __init__(
        self,
        action: str,
        arguments: dict,
        *,
        caller: Caller,
        facts: dict | None = None,
        confirmations: list | None = None,
        roots: tuple[str, ...] = (),
        query: str = "",
        request: dict | None = None,
    ):
        if type(arguments) is not dict or type(facts) not in (dict, type(None)):
            raise TypeError("arguments and facts must be JSON objects")
        if confirmations is not None and type(confirmations) is not list:
            raise TypeError("confirmations must be a JSON list")
        if not isinstance(caller, Caller) or type(query) is not str:
            raise TypeError("expected a Caller and string query")
        if not isinstance(roots, (tuple, list)):
            raise TypeError("roots must be a sequence of references")
        if request is None:
            request = {"messages": []}
        if type(request) is not dict:
            raise TypeError("request must be a JSON object")
        object.__setattr__(self, "action", _name(action))
        object.__setattr__(self, "caller", caller)
        object.__setattr__(self, "roots", tuple(_name(x) for x in roots))
        object.__setattr__(
            self,
            "_raw",
            canonical(
                dict(
                    arguments=arguments,
                    facts=facts or {},
                    confirmations=confirmations or [],
                    request=request,
                    query=query,
                )
            ),
        )

    def data(self) -> dict:
        return loads(self._raw)


def utf8_bytes(request: dict) -> int:
    """Exact size of the canonical UTF-8 JSON body, not a model token estimate."""
    return len(canonical(request).encode())


@dataclass(frozen=True, slots=True)
class Budget:
    limit: int
    reserve: int = 0
    count: Callable[[dict], int] = field(default=utf8_bytes, repr=False)
    unit: str = "utf8_bytes"

    def __post_init__(self):
        if any(type(i) is not int or i < 0 for i in (self.limit, self.reserve)):
            raise ValueError("limit and reserve must be nonnegative integers")
        if not callable(self.count):
            raise TypeError("count must be a complete rendered request counter")
        _name(self.unit)
        if self.count is utf8_bytes and self.unit != "utf8_bytes":
            raise ValueError("the default counter measures utf8_bytes only")
        if self.count is not utf8_bytes and self.unit == "utf8_bytes":
            raise ValueError("name the unit and renderer for a custom counter")


def packing_mode(limit, scoped, full, prefer_full):
    """Choose between complete requests. All sizes include reserve."""
    if full is not None and full <= limit and (prefer_full or scoped > limit):
        return "full"
    return "scoped" if scoped <= limit else "none"


@dataclass(frozen=True, slots=True)
class BudgetPlan:
    """Byte costs for one decision snapshot. No policy or request contents."""

    limit: int
    reserve: int
    host_bytes: int
    scoped_bytes: int
    full_bytes: int | None
    prefer_full: bool

    def mode_at(self, limit: int) -> str:
        """Predict the representation only, with the same reserve and all other inputs fixed."""
        if type(limit) is not int or limit < 0:
            raise ValueError("limit must be a nonnegative integer")
        return packing_mode(
            limit,
            self.scoped_bytes + self.reserve,
            None if self.full_bytes is None else self.full_bytes + self.reserve,
            self.prefer_full,
        )

    def trace(self) -> dict:
        def cost(size):
            required = size + self.reserve
            return {
                "request_bytes": size,
                "policy_bytes": size - self.host_bytes,
                "required": required,
                "shortfall": max(0, required - self.limit),
            }

        thresholds = {0, self.scoped_bytes + self.reserve}
        if self.full_bytes is not None:
            thresholds.add(self.full_bytes + self.reserve)
        transitions = []
        for limit in sorted(thresholds):
            mode = self.mode_at(limit)
            if not transitions or mode != transitions[-1]["mode"]:
                transitions.append({"from_limit": limit, "mode": mode})
        return {
            "unit": "utf8_bytes",
            "limit": self.limit,
            "reserve": self.reserve,
            "host_bytes": self.host_bytes,
            "scoped": cost(self.scoped_bytes),
            "full": None if self.full_bytes is None else cost(self.full_bytes),
            "transitions": transitions,
        }


@dataclass(frozen=True, slots=True)
class Receipt:
    action: str
    arguments: str
    confirmations: str
    facts: str
    caller: str
    sources: str
    request: str
    evidence: str
    budget: str

    def __post_init__(self):
        if any(
            type(v) is not str or not re.fullmatch(r"[a-f0-9]{64}", v)
            for v in asdict(self).values()
        ):
            raise ValueError("receipt fields must be SHA-256 digests")

    @staticmethod
    def inputs(decision: Decision) -> dict[str, str]:
        """Digest only trusted decision inputs, without needing access to the catalog."""
        data = decision.data()
        return {
            "action": fingerprint(decision.action),
            "arguments": fingerprint(data["arguments"]),
            "confirmations": fingerprint(data["confirmations"]),
            "facts": fingerprint(data["facts"]),
            "caller": fingerprint([decision.caller.subject, sorted(decision.caller.grants)]),
            "request": fingerprint([data["request"], data["query"], list(decision.roots)]),
        }

    def matches_inputs(self, decision: Decision) -> bool:
        """Check the call alone. Current sources still require scope.reconsider()."""
        return all(getattr(self, key) == digest for key, digest in self.inputs(decision).items())

    @property
    def digest(self) -> str:
        return fingerprint(asdict(self))

    def changes(self, old: Receipt) -> tuple[str, ...]:
        return tuple(k for k, v in asdict(self).items() if v != getattr(old, k))


@dataclass(frozen=True, slots=True)
class Bundle:
    mode: str
    passages: tuple[Passage, ...]
    links: tuple[Link, ...]
    interpretations: tuple[Interpretation, ...]
    issues: tuple[str, ...]
    missing_facts: tuple[str, ...]
    used: int
    limit: int
    reserve: int
    unit: str
    receipt: Receipt
    _rendered: str | None = field(repr=False)
    required: int

    @property
    def request(self) -> dict | None:
        """A fresh copy, absent when a safe envelope does not fit."""
        return loads(self._rendered) if self._rendered is not None else None

    def trace(self, *, include_text: bool = False) -> dict:
        result = {
            "mode": self.mode,
            "issues": list(self.issues),
            "used": self.used,
            "limit": self.limit,
            "reserve": self.reserve,
            "unit": self.unit,
            "required": self.required,
            "passage_count": len(self.passages),
            "receipt": self.receipt.digest,
        }
        if include_text:
            result.update(
                passages=[asdict(p) for p in self.passages],
                links=[asdict(x) for x in self.links],
                interpretations=[x.record() for x in self.interpretations],
                missing_facts=list(self.missing_facts),
                binding=asdict(self.receipt),
            )
        return result


@dataclass(frozen=True, slots=True)
class Recheck:
    bundle: Bundle
    changed: tuple[str, ...]

    @property
    def reconsider(self) -> bool:
        return bool(self.changed or self.bundle.issues)
