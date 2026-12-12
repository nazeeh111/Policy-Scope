"""Compare the float32 probe with direct llama.cpp decoding on eight prompts.

This diagnostic never changes a primary decision. Cases are fixed at the first
and last native full-policy input of each study, regardless of the answers.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from policy_scope.provenance import loads, sha
from policy_scope.render import render

from .holdout import DATA, LABELS, LocalModel, corpus, prompt, request_for
from .report import load_rows

ROOT = DATA.parents[1] / "results"
FILE = ROOT / "reader-check.json"
PIN = "7f4030143c1c477224c5434f8272c662a8b042079a0a584f0a27a1684fe2e1fa"


def examples():
    for key in ("pilot", "validation", "expansion", "prospective"):
        path = DATA if key == "pilot" else DATA.with_name(key + ".json")
        families = loads(path.read_bytes())
        for i, j, stage in [
            (0, 0, "before"),
            (len(families) - 1, len(families[-1]["cases"]) - 1, "after"),
        ]:
            f = families[i]
            rotation = 0 if key == "pilot" else (i + j) % 3
            base = request_for(f["question"], f["cases"][j]["facts"], rotation)
            body = render(base, (), documents=tuple(corpus(f, stage == "after")))
            yield key, i, j, stage, body


def decode(directory, local):
    directory.mkdir(exist_ok=True, parents=True)
    reader = LocalModel(*local, directory)
    try:
        if reader.identity != PIN:
            raise ValueError("different GGUF")
        for key, i, j, stage, body in examples():
            item = reader.score(body)
            print(key, i, j, stage, item["tokens"], round(item["elapsed_s"], 2), flush=True)
    finally:
        reader.close()


def report(direct):
    if len(direct) != 8:
        raise ValueError("expected eight unique direct decodes")
    checks = []
    for key, i, j, stage, body in examples():
        cap = 4096 if key == "pilot" else 2048
        meta = loads((ROOT / key / "model.json").read_bytes())
        if meta["model"] != PIN or meta["backend"] != "qwen3-fp32":
            raise ValueError("wrong reference reader")
        (row,) = [
            r
            for r in load_rows(ROOT / key / "model.jsonl")
            if (
                r["arm"] == "native"
                and r["limit"] == cap
                and r["stage"] == stage
                and r["family"] == i
                and r["case"] == j
            )
        ]
        digest = sha(prompt(body))
        if row["mode"] != "full" or row["prompt_hash"] != digest:
            raise ValueError("different prompt")
        observed = direct[digest]
        if (
            observed["backend"] != "llama.cpp"
            or observed["model"] != PIN
            or observed["tokens"] != row["used"]
            or len(observed["logits"]) != 3
        ):
            raise ValueError("different tokenizer or model")
        scores = observed["logits"]
        decoded = LABELS[(scores.index(max(scores)) + row.get("rotation", 0)) % 3]
        checks.append(
            dict(
                study=key,
                family=i,
                case=j,
                stage=stage,
                fp32=row["logits"],
                probe_answer=row["answer"],
                direct_answer=decoded,
                same_decision=row["answer"] == decoded,
                direct=observed,
            )
        )
    return {"matches": sum(r["same_decision"] for r in checks), "n": len(checks), "checks": checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--decode", type=Path)
    group.add_argument("--compare", type=Path)
    group.add_argument("--check", action="store_true")
    parser.add_argument("--local", nargs=3, type=Path, metavar=("RUNNER", "GGUF", "BACKEND"))
    args = parser.parse_args()
    if args.decode:
        if not args.local:
            parser.error("provide --local for direct decoding")
        decode(args.decode, args.local)
    elif args.compare:
        records = load_rows(args.compare / "inference.jsonl")
        results = report({item["hash"]: item for item in records})
        FILE.write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")
    else:
        results = loads(FILE.read_bytes())
        if results != report({r["direct"]["hash"]: r["direct"] for r in results["checks"]}):
            raise ValueError("reader check differs")
        print(results["matches"], "of", results["n"], "decisions matched.")


if __name__ == "__main__":
    main()
