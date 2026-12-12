"""Read-only integration with the pinned τ-bench banking_knowledge environment.

No agent or simulator model is called. Only public counts are written out.
Use a separate clean Python environment with the upstream knowledge extra.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import traceback
from collections import Counter
from pathlib import Path

from policy_scope import Budget, Caller, Decision, Document, PolicyScope, utf8_bytes
from policy_scope.provenance import canonical

from .banking import LARGE, REVISION, load_data


def run(root: Path):
    root = root.resolve(strict=True)
    version = subprocess.check_output(["git", "-C", root, "rev-parse", "HEAD"], text=True).strip()
    if version != REVISION:
        raise ValueError("wrong upstream commit")
    os.environ.update(
        TAU2_DATA_DIR=str(root / "data"),
        PYTHON_DOTENV_DISABLED="1",
        LITELLM_LOCAL_MODEL_COST_MAP="True",
    )
    from tau2.domains.banking_knowledge.environment import get_environment, get_tasks

    original, tasks, digest = load_data(root / "data/tau2/domains/banking_knowledge")
    if digest != (Path(__file__).parent / "data" / "banking.sha256").read_text().strip():
        raise ValueError("changed input")
    live_tasks = get_tasks()
    if [t.id for t in live_tasks] != [task["id"] for task in tasks]:
        raise ValueError("different task order")
    bank = get_environment(retrieval_variant="bm25", retrieval_kwargs={"top_k": 10})
    schemas = [t.openai_schema for t in bank.get_tools()]
    if "KB_search" not in {s["function"]["name"] for s in schemas}:
        raise ValueError("banking search tool unavailable")
    before = bank.get_db_hash()
    instructions = bank.get_policy()
    if not instructions or not before:
        raise ValueError("missing upstream policy or database")
    documents = [
        Document(d["id"], REVISION, "# " + d["title"] + "\n\n" + d["content"], approved=True)
        for d in original
    ]
    ids = {d.id for d in documents}
    scope = PolicyScope(documents)
    counts = Counter()
    for live_task, task in zip(live_tasks, tasks, strict=True):
        query = task["user_scenario"]["instructions"]
        if live_task.user_scenario.instructions != query:
            raise ValueError("scenario conversion mismatch")
        arguments = {"query": query}
        response = bank.use_tool("KB_search", **arguments)
        retrieved = re.findall(r"^   ID: (.+)$", response, flags=re.M)
        if len(set(retrieved)) != 10 or not set(retrieved) <= ids:
            raise ValueError("unexpected retrieval response")
        counts["tool_exchanges"] += 1
        request = {
            "messages": [
                {"role": "system", "content": instructions},
                {"role": "user", "content": query},
                {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "lookup",
                            "type": "function",
                            "function": {"name": "KB_search", "arguments": canonical(arguments)},
                        }
                    ],
                },
                {"role": "tool", "tool_call_id": "lookup", "content": response},
            ],
            "tools": schemas,
        }
        decision = Decision(
            "banking_assistance", {}, query=query, caller=Caller("offline"), request=request
        )
        # The complete exchange, including upstream timing text, is never abbreviated.
        for cap in (16_384, 65_536, LARGE):
            bundle = scope.decide(decision, Budget(cap, 256))
            payload = bundle.request
            if payload is None:
                if "insufficient_space" not in bundle.issues or bundle.required <= cap:
                    raise ValueError("unexplained budget failure")
                counts[f"no_request_{cap}"] += 1
            else:
                if not utf8_bytes(payload) == bundle.used <= cap - 256:
                    raise ValueError("request too large")
                if payload["tools"] != schemas or payload["messages"][:4] != request["messages"]:
                    raise ValueError("schema, authority or tool pair changed")
                counts[f"rendered_{cap}"] += 1
            if cap == LARGE and bundle.mode != "full":
                raise ValueError("full policy did not fit")
        required = set(task["required_documents"])
        counts["all_required_in_tool_result"] += int(required <= set(retrieved))
    if bank.get_db_hash() != before:
        raise ValueError("read-only test changed the banking database")
    return {
        "upstream": REVISION,
        "domain": "banking_knowledge",
        "variant": "bm25",
        "schemas": len(schemas),
        "tasks": len(tasks),
        "database_unchanged": True,
        "counts": dict(sorted(counts.items())),
        "official_task_rewards": None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        summary = run(args.checkout)
    except Exception as exc:
        # Never leak the task text, chat or tool results to a shared log.
        frames = traceback.extract_tb(exc.__traceback__)
        where = [f"{Path(f.filename).name}:{f.lineno}" for f in frames[-6:]]
        print("HOST_CHECK_FAILED", type(exc).__name__, *where, file=sys.__stderr__)
        raise SystemExit(1) from None
    args.output.write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    main()
