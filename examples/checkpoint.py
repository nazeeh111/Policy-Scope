"""Pause a real SQLite-backed LangGraph and reload it against amended prose."""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from policy_scope import PolicyScope
from policy_scope.airline import (
    AMENDED,
    RIDER,
    STANDARD,
    cancellation,
    documents,
    host_reading,
)
from policy_scope.langgraph import EvidenceNode


def step(database: Path, *, resume: bool) -> dict:
    scope = PolicyScope(documents(AMENDED if resume else RIDER))

    def resolve(key):
        if key != "order-17":
            raise ValueError("unknown host key")
        return scope, cancellation(), STANDARD

    node = EvidenceNode(resolve)
    config: RunnableConfig = {"configurable": {"thread_id": "review-17"}}
    with sqlite3.connect(database, check_same_thread=False) as conn:
        graph = node.compile(SqliteSaver(conn))
        if not resume:
            if graph.get_state(config).values:
                raise ValueError("review already exists, use resume or a new database")
            paused = graph.invoke({"key": "order-17"}, config)
            event = paused["__interrupt__"][0].value
            evidence = node.evidence("order-17")
            assert event["receipt"] == evidence.receipt.digest
            return {"stage": "paused", "reading": host_reading(evidence, cancellation()), **event}
        checkpoint = graph.get_state(config)
        if not checkpoint.interrupts:
            raise ValueError("no paused review in database")
        event = checkpoint.interrupts[0].value
        state = graph.invoke(Command(resume=event["receipt"]), config)
        # Check the originally reviewed receipt again, even after the graph returns.
        result = node.before_dispatch("order-17", state["reviewed"])
        assert state["reconsider"] and result.reconsider and "sources" in result.changed
        return {
            "stage": "resumed",
            "reading": host_reading(result.bundle, cancellation()),
            "changed": list(result.changed),
            "reconsider": result.reconsider,
            "receipt": result.bundle.receipt.digest,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", nargs="?", choices=["pause", "resume"])
    parser.add_argument("--database", type=Path)
    args = parser.parse_args()
    if args.stage:
        if args.database is None:
            parser.error("--database is required for separate processes")
        print(json.dumps(step(args.database, resume=args.stage == "resume")))
    else:
        with TemporaryDirectory() as folder:
            database = Path(folder) / "review.sqlite"
            for resume in (False, True):
                print(json.dumps(step(database, resume=resume)))


if __name__ == "__main__":
    main()
