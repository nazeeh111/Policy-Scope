"""Resume an interrupted local classification run from its frozen plan and content hashes."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from policy_scope.prose import passages
from policy_scope.provenance import canonical, file_sha256, loads, sha
from policy_scope.render import render

from .holdout import DATA, LABELS, corpus, prompt, request_for
from .qwen_cpu import CpuModel


def reconstruct(row, family):
    """Rebuild the exact payload from the already selected passage IDs."""
    if row["mode"] == "none":
        if row["prompt_hash"] is not None or row["used"]:
            raise ValueError("invalid empty plan")
        return None
    case = family["cases"][row["case"]]
    base = request_for(family["question"], case["facts"], row.get("rotation", 0))
    docs = corpus(family, row["stage"] == "after")
    parts = {p.ref: p for d in docs for p in passages(d)}
    selected = tuple(parts[key] for key in row["passages"])
    payload = render(base, selected, documents=tuple(docs) if row["mode"] == "full" else ())
    if sha(prompt(payload)) != row["prompt_hash"]:
        raise ValueError("rendered body changed. Use the core version from the study.")
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument(
        "--local", nargs=3, required=True, type=Path, metavar=("TOKENIZER", "GGUF", "BACKEND")
    )
    parser.add_argument("--cpu", nargs=2, required=True, type=Path, metavar=("MANIFEST", "WEIGHTS"))
    parser.add_argument("--interruption-bound", type=float, required=True)
    a = parser.parse_args()
    out = a.out
    meta = loads((out / "model.json").read_bytes())
    study = meta.get("study", "pilot")
    path = (
        DATA.with_name(study + ".json")
        if study in ("validation", "expansion", "prospective")
        else DATA
    )
    if file_sha256(path) != meta["data_sha256"]:
        raise ValueError("changed families")
    families = loads(path.read_bytes())
    plan = [loads(line) for line in (out / "model.plan").read_bytes().splitlines()]
    requests = {}
    sizes = {}
    for row in plan:
        key = row["prompt_hash"]
        payload = reconstruct(row, families[row["family"]])
        if payload is not None:
            if (
                row["used"] + row["reserve"] > row["limit"]
                or sizes.setdefault(key, row["used"]) != row["used"]
            ):
                raise ValueError("invalid budget or conflicting input measurement")
            requests[key] = payload
    model = CpuModel(*a.local, out, *a.cpu)
    try:
        if model.identity != meta["model"] or meta["backend"] != model.backend:
            raise ValueError("wrong reader")
        if not model.cache.keys() <= requests.keys():
            raise ValueError("unrelated inference records")
        order = list(requests)
        remaining = [key for key in order if key not in model.cache]
        print(
            "Validated",
            len(plan),
            "trials and",
            len(order),
            "bodies. Resuming",
            len(remaining),
            flush=True,
        )
        if remaining:
            event = {
                "hash": remaining[0],
                "previous_count": len(model.cache),
                "upper_bound_s": a.interruption_bound,
                "restart_s": model.load,
            }
            with (out / "restarts.jsonl").open("a", encoding="utf-8") as log:
                log.write(canonical(event) + "\n")
                log.flush()
                os.fsync(log.fileno())
        for i, key in enumerate(order):
            existing = key in model.cache
            item = model.score(requests[key])
            if sizes[key] != item["tokens"] or item["hash"] != key:
                raise ValueError("changed input size or hash")
            if not existing:
                print(i + 1, len(order), key[:12], item["tokens"], item["elapsed_s"], flush=True)
        events = [loads(line) for line in (out / "restarts.jsonl").read_bytes().splitlines()]
        meta["interruptions"] = events
        meta["study"] = meta.get("study", "pilot")
        (out / "model.json").write_text(canonical(meta) + "\n")
        with (out / "model.jsonl").open("w", encoding="utf-8") as stream:
            for row in plan:
                key = row["prompt_hash"]
                item = model.cache[key] if key else None
                row["answer"] = (
                    LABELS[(LABELS.index(item["answer"]) + row.get("rotation", 0)) % 3]
                    if item
                    else "defer"
                )
                row["inference_s"] = item["elapsed_s"] if item else 0.0
                row["logits"] = item["logits"] if item else []
                row["output_tokens"] = int(bool(item))
                affected = [e for e in events if e["hash"] == key]
                row["retries"] = len(affected)
                row["retry_s"] = sum(e["upper_bound_s"] + e["restart_s"] for e in affected)
                stream.write(canonical(row) + "\n")
    finally:
        model.close()


if __name__ == "__main__":
    main()
