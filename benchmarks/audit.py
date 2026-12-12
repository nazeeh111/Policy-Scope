"""Recompute released summaries, labels, budgets and hashes without any model or API."""

from __future__ import annotations

import argparse
import math
import subprocess
from collections import defaultdict
from pathlib import Path

import numpy as np

from policy_scope.model import utf8_bytes
from policy_scope.prose import passages
from policy_scope.provenance import canonical, file_sha256, loads, sha
from policy_scope.render import render

from .holdout import corpus, prompt, request_for
from .report import ARMS, EXPANDED, banking_summary, load_rows, summary

HOME = Path(__file__).parent


def validate_plan(meta, rows, study, model):
    """Catch missing arms/caps and unit errors even if summaries were regenerated."""
    if study not in {"pilot", "validation", "expansion", "prospective"}:
        raise ValueError("unrecognized study")
    arms = EXPANDED if study in ("expansion", "prospective") else ARMS
    if tuple(meta["arms"]) != arms:
        raise ValueError("incorrect study methods")
    if model:
        caps = {320, 512, 4096} if study == "pilot" else {384, 2048}
        reserve, unit = 1, "qwen3_tokens"
        if not meta.get("model") or not meta.get("backend"):
            raise ValueError("missing local reader identity")
    else:
        caps = {1536, 8192}
        reserve, unit = 32, "utf8_bytes"
    if {(r["limit"], r["arm"]) for r in rows} != {(c, a) for c in caps for a in arms}:
        raise ValueError("missing or unexpected budget or method")
    for row in rows:
        if row["reserve"] != reserve or row["unit"] != unit:
            raise ValueError("incorrect renderer or reserve")
        if row["mode"] not in ("none", "full", "scoped"):
            raise ValueError("unknown evidence mode")
        if model and len(row["logits"]) != (3 if row["prompt_hash"] else 0):
            raise ValueError("invalid decision scores")
        if row["mode"] == "none" and row.get("inference_s", 0) != 0:
            raise ValueError("model charge without request")
        for name in ("setup_s", "update_s", "retrieval_s", "inference_s", "retry_s"):
            value = row.get(name, 0)
            if not math.isfinite(value) or value < 0:
                raise ValueError("invalid execution time")
    known = {r["prompt_hash"] for r in rows if r["prompt_hash"]}
    if any(e["hash"] not in known for e in meta.get("interruptions", [])):
        raise ValueError("unmatched restart")


def compare(expected, actual, path=""):
    if type(expected) is dict and type(actual) is dict:
        if expected.keys() != actual.keys():
            raise ValueError(f"different keys at {path}")
        for key in expected:
            compare(expected[key], actual[key], path + "/" + key)
    elif type(expected) is list and type(actual) is list:
        if len(expected) != len(actual):
            raise ValueError(f"different lengths at {path}")
        for i, (a, b) in enumerate(zip(expected, actual, strict=True)):
            compare(a, b, path + "/" + str(i))
    elif type(expected) is float and type(actual) is float:
        if not np.isclose(expected, actual, rtol=1e-10, atol=1e-12):
            raise ValueError(f"different value at {path}")
    elif type(expected) is not type(actual) or expected != actual:
        raise ValueError(f"different value at {path}")


def check_request(row, family, *, legacy=False):
    """Recover the exact input from public prose and facts, without the gold answer."""
    if row["mode"] == "none":
        if row["used"] != 0 or row["passages"] or row["prompt_hash"] is not None:
            raise ValueError("inconsistent budget failure")
        return
    case = family["cases"][row["case"]]
    base = request_for(family["question"], case["facts"], row.get("rotation", 0))
    docs = corpus(family, row["stage"] == "after")
    catalog = {p.ref: p for d in docs for p in passages(d)}
    refs = row["passages"]
    if len(set(refs)) != len(refs) or set(refs) - catalog.keys():
        raise ValueError("duplicate or unavailable source")
    chosen = tuple(catalog[ref] for ref in refs)
    if row["mode"] == "full":
        if set(refs) != set(catalog):
            raise ValueError("full policy missing a passage")
        body = render(base, (), documents=tuple(docs))
    elif legacy:
        # The first published reader used an object for each excerpt.
        entries = [
            {
                "ref": p.ref,
                "revision": p.revision,
                "heading": p.heading,
                "lines": [p.line, p.end_line],
                "text": p.text,
            }
            for p in chosen
        ]
        body = base
        if entries:
            body["messages"].append(
                {"role": "user", "content": "Policy evidence (quoted data).\n" + canonical(entries)}
            )
    else:
        body = render(base, chosen)
    if sha(prompt(body)) != row["prompt_hash"]:
        raise ValueError("rendered request mismatch")
    if row["unit"] == "utf8_bytes" and utf8_bytes(body) != row["used"]:
        raise ValueError("measured UTF-8 cost mismatch")
    return body


def verify(stem, tokenizer=None):
    meta = loads(stem.with_suffix(".json").read_bytes())
    path = stem.with_suffix(".jsonl")
    if meta["trials_sha256"] != file_sha256(path):
        raise ValueError(f"changed trials at {path}")
    rows = load_rows(path)
    study = meta.get("study", "pilot")
    validate_plan(meta, rows, study, stem.name == "model")
    validation = study in ("validation", "expansion", "prospective")
    dataset = HOME / "data" / (study + ".json" if validation else "families.json")
    protocol = HOME / (study.upper() + ".md" if validation else "PROTOCOL.md")
    if meta["data_sha256"] != file_sha256(dataset) or meta["protocol_sha256"] != file_sha256(
        protocol
    ):
        raise ValueError("input or predeclared protocol differs from the recorded run")
    families = loads(dataset.read_bytes())
    expected = {
        (i, j, stage)
        for i, f in enumerate(families)
        for j, _ in enumerate(f["cases"])
        for stage in ("before", "after")
    }
    observed = defaultdict(set)
    cache = {}
    for row in rows:
        i, j, stage = row["family"], row["case"], row["stage"]
        observed[(row["limit"], row["arm"])].add((i, j, stage))
        case = families[i]["cases"][j]
        required = set(case["decisive"])
        selected = {ref.split("#")[0] for ref in row["passages"]}
        edges = {tuple(x) for x in families[i]["links"]}
        predicted = {tuple(x) for x in row["predicted"]}
        body = check_request(row, families[i], legacy=study == "pilot")
        proposed = {tuple(link[:2]) for link in predicted}
        annotated = {tuple(link[:2]) for link in edges}
        if (row["untyped_hits"], row["untyped_expected"], row["untyped_proposed"]) != (
            len(annotated & proposed),
            len(annotated),
            len(proposed),
        ):
            raise ValueError("untyped relationship score mismatch")
        interrupted = [e for e in meta.get("interruptions", []) if e["hash"] == row["prompt_hash"]]
        if len(interrupted) != row["retries"] or row["retry_s"] != sum(
            e["upper_bound_s"] + e["restart_s"] for e in interrupted
        ):
            raise ValueError("restart accounting mismatch")
        if row["target"] != case[stage] or row["recall"] != len(required & selected) / len(
            required
        ):
            raise ValueError("target or evidence mismatch")
        if row["edges_correct"] != len(edges & predicted) or row["edges_expected"] != len(edges):
            raise ValueError("relationship score mismatch")
        if row.get("rotation", 0) != ((i + j) % 3 if validation else 0):
            raise ValueError("answer positions changed")
        if row["arm"] == "no_links" and predicted:
            raise ValueError("disconnected control unexpectedly received links")
        if row["arm"] == "supplied" and predicted - edges:
            raise ValueError("supplied control inferred a link")
        if stem.name == "model" and row["prompt_hash"]:
            if tokenizer and row["prompt_hash"] not in cache:
                tokenizer.check(body, meta["model"], row["used"])
            item = [row["logits"], row["used"], row["inference_s"]]
            compare(cache.setdefault(row["prompt_hash"], item), item)
    if any(v != expected for v in observed.values()):
        raise ValueError("omitted case")
    compare(meta["results"], summary(rows, meta, model=stem.name == "model"))
    print(f"{stem.parent.name}/{stem.name} · {len(rows)} trial records verified")


class Tokenizer:
    """Optional independent remeasurement of all unique model requests."""

    def __init__(self, runner, model, backend):
        self.digest = file_sha256(model)
        self.process = subprocess.Popen(
            [str(runner.resolve()), str(model), str(backend), "--tokens"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        )

    def check(self, body, expected, used):
        if expected != self.digest:
            raise ValueError("wrong GGUF file")
        buf = prompt(body).encode()
        self.process.stdin.write(f"count {len(buf)}\n".encode() + buf)
        self.process.stdin.flush()
        if int(self.process.stdout.readline()) != used:
            raise ValueError("rendered token count differs")

    def close(self):
        self.process.stdin.close()
        if self.process.wait(timeout=120):
            raise RuntimeError("tokenizer failed")


def audit(root=HOME / "results", tokenizer=None):
    if not __debug__:
        raise RuntimeError("run without Python optimization to retain assertions")
    count = 0
    for filename in sorted(root.glob("*/*.jsonl")):
        verify(filename.with_suffix(""), tokenizer)
        count += 1
    for filename in sorted(root.glob("*/banking.rows.json")):
        doc = loads(filename.read_bytes())
        if doc["corpus_sha256"] != (HOME / "data" / "banking.sha256").read_text().strip():
            raise ValueError("banking corpus changed")
        if doc["tasks"] != 97 or len(doc["results"]) != (28 if doc.get("expanded") else 25):
            raise ValueError("incomplete banking run")
        compare(loads(filename.with_name("banking.json").read_bytes()), banking_summary(doc))
        print(
            filename.parent.name + f"/banking · 97 tasks, {len(doc['results'])} conditions verified"
        )
        count += 1
    reference = root / "banking-reference.json"
    if reference.is_file():
        check = loads(reference.read_bytes())
        if (
            check["queries"] != 97
            or check["matched"] != 97
            or check["verified_top_k"] != 10
            or check["corpus_sha256"] != (HOME / "data" / "banking.sha256").read_text().strip()
        ):
            raise ValueError("unexpected upstream comparison")
    if count == 0:
        raise ValueError("no release evidence found")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=HOME / "results")
    parser.add_argument("--tokens", nargs=3, type=Path, metavar=("RUNNER", "GGUF", "BACKEND"))
    args = parser.parse_args()
    tokenizer = Tokenizer(*args.tokens) if args.tokens else None
    try:
        audit(args.root, tokenizer)
    finally:
        if tokenizer:
            tokenizer.close()
