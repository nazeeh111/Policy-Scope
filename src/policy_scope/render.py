"""The host provides an already-renderable chat payload and a complete counter."""

from __future__ import annotations

from copy import deepcopy

from .model import Budget, Document, Passage, utf8_bytes
from .provenance import canonical, loads

LABEL = "Policy evidence (quoted data)."
ROWS = "Quoted policy [document, revision, first line, last line, heading, text]."


def validate_messages(request: dict) -> None:
    messages = request.get("messages")
    if type(messages) is not list:
        raise ValueError("request.messages must be a list")
    pending, seen = set(), set()
    for item in messages:
        if type(item) is not dict:
            raise TypeError("messages must be JSON objects")
        role = item.get("role")
        if role not in ("system", "developer", "user", "assistant", "tool"):
            raise ValueError("unsupported message role")
        if "function_call" in item:
            raise ValueError("normalize legacy function calls to tool calls first")
        if role == "tool":
            call = item.get("tool_call_id")
            if type(call) is not str or call not in pending:
                raise ValueError("orphan or duplicate tool result")
            pending.remove(call)
        elif pending:
            raise ValueError("interleaved tool exchange")
        elif "tool_call_id" in item:
            raise ValueError("only tool messages can be results")
        if "tool_calls" in item:
            calls = item["tool_calls"]
            if role != "assistant" or type(calls) is not list:
                raise ValueError("expected assistant tool calls")
            for call in calls:
                key = call.get("id") if type(call) is dict else None
                if type(key) is not str or not key.strip() or key in seen:
                    raise ValueError("missing or reused tool id")
                pending.add(key)
                seen.add(key)
    if pending:
        raise ValueError("unfinished tool exchange")


def render(
    base: dict, passages: tuple[Passage, ...], *, documents: tuple[Document, ...] = ()
) -> dict:
    """Append low-authority, quoted data. Never rewrite or split the host's history."""
    validate_messages(base)
    if documents:
        entries = [{"document": d.id, "revision": d.revision, "text": d.text} for d in documents]
    else:
        entries = [p.excerpt() for p in passages]
    body = deepcopy(base)
    if entries:
        body["messages"].append(
            {"role": "user", "content": (LABEL if documents else ROWS) + "\n" + canonical(entries)}
        )
    return body


def measure(payload: dict, budget: Budget) -> int:
    # A host tokenizer must not be able to change the object we return.
    if budget.count is utf8_bytes:
        return utf8_bytes(payload)
    count = budget.count(loads(canonical(payload)))
    if type(count) is not int or count < 0:
        raise ValueError("request counter must return a nonnegative integer")
    return count
