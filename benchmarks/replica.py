"""Summarize an independent CPU reproduction without publishing prompts or weights."""

from __future__ import annotations

import argparse
import json
import platform
from importlib.metadata import version
from pathlib import Path

from policy_scope.provenance import file_sha256, fingerprint, loads


def summarize(root):
    meta = loads((root / "model.json").read_bytes())
    records = root / "model.jsonl"
    if file_sha256(records) != meta["trials_sha256"] or meta["study"] != "prospective":
        raise ValueError("wrong trial data")
    rows = [loads(line) for line in records.read_bytes().splitlines()]
    if len(rows) != 1248:
        raise ValueError("incomplete prospective trial set")
    signatures = [
        [r[key] for key in ("family", "case", "stage", "limit", "arm", "prompt_hash", "used")]
        for r in rows
    ]
    return {
        "study": meta["study"],
        "model": meta["model"],
        "data_sha256": meta["data_sha256"],
        "protocol_sha256": meta["protocol_sha256"],
        "trials_sha256": meta["trials_sha256"],
        "requests_sha256": fingerprint(sorted(signatures)),
        "answers_sha256": fingerprint(
            sorted(s + [r["answer"]] for s, r in zip(signatures, rows, strict=True))
        ),
        "rows": len(rows),
        "platform": platform.system() + " " + platform.machine(),
        "python": platform.python_version(),
        "versions": {p: version(p) for p in ("numpy", "scipy", "scikit-learn")},
        "conversion_s": meta["conversion_s"],
        "load_s": meta["model_load_s"],
        "budgets": {
            cap: {
                "n": g["n"],
                "identical_to_native": g["same_as_native"],
                "comparison": {k: v for k, v in g["paired"].items() if k != "arm_ci95"},
                "methods": {
                    name: {
                        k: v[k]
                        for k in (
                            "complete_evidence",
                            "completions",
                            "violations",
                            "deferrals",
                            "supported_completions",
                            "no_request",
                            "input_units",
                            "warm_ms",
                            "cold_per_completion_s",
                            "warm_per_completion_s",
                            "setup_s",
                            "update_s",
                            "retrieval_s",
                            "inference_s",
                            "retry_s",
                        )
                    }
                    for name, v in g["arms"].items()
                },
            }
            for cap, g in meta["results"].items()
        },
    }


def emit(doc):
    # Short lines keep the aggregate audit trail readable in the workflow log.
    budgets = doc["budgets"]
    print("Replica manifest", json.dumps({k: v for k, v in doc.items() if k != "budgets"}))
    for cap, result in budgets.items():
        print(
            "Replica comparison",
            cap,
            json.dumps({k: v for k, v in result.items() if k != "methods"}),
        )
        for name, row in result["methods"].items():
            print("Replica method", cap, name, json.dumps(row))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("results", type=Path)
    emit(summarize(p.parse_args().results))
