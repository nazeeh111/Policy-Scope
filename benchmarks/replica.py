"""Summarize an independent CPU reproduction without publishing prompts or weights."""

from __future__ import annotations

import argparse
import json
import math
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


def verify_comparison(record, reference):
    """Compare full trial ledgers by canonical signatures, keeping timing separate."""
    from .report import BASES

    hosted = record["summary"]
    for field in ("data_sha256", "protocol_sha256", "model", "requests_sha256", "rows", "study"):
        if hosted[field] != reference[field]:
            raise ValueError(f"replica mismatch in {field}")
    same = hosted["answers_sha256"] == reference["answers_sha256"]
    if set(hosted["budgets"]) != set(reference["budgets"]):
        raise ValueError("different replica budgets")
    for cap, run in hosted["budgets"].items():
        other = reference["budgets"][cap]
        if set(run["methods"]) != set(other["methods"]) or run["n"] != other["n"]:
            raise ValueError("different replica arms")
        if run["identical_to_native"] != other["identical_to_native"]:
            raise ValueError("different native prompt matches")
        for name, r in run["methods"].items():
            matches = ["complete_evidence", "input_units", "no_request"]
            if same:
                matches.extend(["violations", "completions", "supported_completions", "deferrals"])
            if any(r[k] != other["methods"][name][k] for k in matches):
                raise ValueError("inconsistent replica measures")
            if r["completions"] + r["violations"] + r["deferrals"] != run["n"]:
                raise ValueError("missing replica outcomes")
            if not 0 <= r["supported_completions"] <= min(r["completions"], r["complete_evidence"]):
                raise ValueError("impossible supported outcome count")
            if any(
                not math.isfinite(r[k]) or r[k] < 0
                for k in ("setup_s", "retrieval_s", "update_s", "inference_s", "retry_s")
            ):
                raise ValueError("invalid run time")
            warm = sum(r[k] for k in ("retrieval_s", "update_s", "inference_s", "retry_s"))
            cold = warm + r["setup_s"] + hosted["conversion_s"] + hosted["load_s"]
            for cost, key in ((warm, "warm_per_completion_s"), (cold, "cold_per_completion_s")):
                if r["completions"]:
                    if abs(cost / r["completions"] - r[key]) > 1e-7:
                        raise ValueError("incorrect replica cost accounting")
                elif r[key] is not None:
                    raise ValueError("cost defined without a completion")

        # Recheck the published decision rule directly from the runner's own
        # outcomes, component timings and intervals, never from the host's costs.
        def rank(name, group=run):
            arm = group["methods"][name]
            return (
                arm["no_request"] == group["n"],
                -arm["completions"],
                arm["violations"],
                arm["warm_per_completion_s"] if arm["completions"] else math.inf,
            )

        best = min(BASES, key=rank)
        comp = run["comparison"]
        if best != comp["best"]:
            raise ValueError("different best baseline")
        selected = run["methods"]["scope"]
        base = run["methods"][best]
        for key, metric in (
            ("completion_difference", "completions"),
            ("violation_difference", "violations"),
            ("deferral_difference", "deferrals"),
            ("joint_coverage_difference", "complete_evidence"),
        ):
            expected = (selected[metric] - base[metric]) / run["n"]
            if not math.isclose(expected, comp[key]["point"], abs_tol=1e-12):
                raise ValueError("inconsistent comparison difference")
        cheaper = True
        for start in ("warm", "cold"):
            key = start + "_per_completion_s"
            info = comp[start + "_cost_ratio"]
            if selected[key] is None or base[key] is None:
                if info["point"] is not None:
                    raise ValueError("undefined comparison ratio")
            elif not math.isclose(selected[key] / base[key], info["point"], abs_tol=1e-12):
                raise ValueError("inconsistent comparison ratio")
            cheaper = cheaper and info["ci95"] is not None and info["ci95"][1] <= 0.90
        lower = comp["completion_difference"]["ci95"][0]
        upper = comp["violation_difference"]["ci95"][1]
        if comp["cost_gate"] != (cheaper and lower >= -0.02 and upper <= 0.01) or (
            comp["completion_gate"] != (lower > 0 and upper <= 0)
        ):
            raise ValueError("inconsistent decision rule")
    return same


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("results", type=Path)
    p.add_argument("--against", type=Path, help="Compare with a recorded aggregate.")
    a = p.parse_args()
    local = summarize(a.results)
    if a.against:
        match = verify_comparison(loads(a.against.read_bytes()), local)
        print("All request signatures match. Equal answer signatures:", match)
    else:
        emit(local)
