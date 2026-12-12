"""τ-bench retrieval proxy. Read a pinned local copy, emit counts and hashes only."""

from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path

from rank_bm25 import BM25Okapi

from policy_scope import Budget, Document
from policy_scope.prose import passages
from policy_scope.provenance import file_sha256, fingerprint, loads
from policy_scope.render import measure, render

from .methods import Method, Result

REVISION = "d92229001ad574251e4696545abcae1e74c3edaf"
ARMS = (
    "tau_bm25",
    "native",
    "bm25",
    "hybrid",
    "parent",
    "graph",
    "packing",
    "full",
    "scope",
    "no_links",
    "inferred",
)
LARGE = 2097152


def load_data(root):
    manifest = {}

    def read(folder):
        data = []
        for f in sorted((root / folder).glob("*.json")):
            manifest[f.relative_to(root).as_posix()] = file_sha256(f)
            data.append(loads(f.read_bytes()))
        return data

    docs = read("documents")
    tasks = read("tasks")
    ids = {d["id"] for d in docs}
    if (
        len(docs) != 698
        or len(ids) != 698
        or len(tasks) != 97
        or len({t["id"] for t in tasks}) != 97
    ):
        raise ValueError("expected 698 unique documents and 97 unique tasks")
    if not all(t["required_documents"] and set(t["required_documents"]) <= ids for t in tasks):
        raise ValueError("a required document is missing")
    return docs, tasks, fingerprint(manifest)


class TauBM25:
    """One query using the upstream default top-10 BM25Okapi settings."""

    def __init__(self, docs, original):
        start = time.perf_counter()
        self.docs = docs
        self.index = BM25Okapi([d["content"].lower().split() for d in original])
        self.setup = time.perf_counter() - start

    def select(self, action, query, facts, request, budget):
        scores = self.index.get_scores(query.lower().split())
        order = sorted(range(len(scores)), key=scores.__getitem__, reverse=True)[:10]
        chosen = []
        for i in order:
            trial = chosen + [self.docs[i]]
            if (
                measure(render(request, (), documents=trial), budget) + budget.reserve
                <= budget.limit
            ):
                chosen = trial
        if not chosen:
            return Result(None, 0, (), (), "none", ("insufficient_space",))
        payload = render(request, (), documents=chosen)
        return Result(
            payload,
            measure(payload, budget),
            tuple(p.ref for d in chosen for p in passages(d)),
            tuple(d.id for d in chosen),
            "documents",
        )


def run(root, out, *, smoke=False, resume=False, with_expansion=False):
    original, tasks, digest = load_data(root)
    if smoke:
        tasks = tasks[:2]
    docs = [
        Document(d["id"], REVISION, "# " + d["title"] + "\n\n" + d["content"], True)
        for d in original
    ]
    refsets = {d.id: {p.ref for p in passages(d)} for d in docs}
    if not all(refsets.values()):
        raise ValueError("expected a body for each banking document")
    report = {
        "kind": "offline_scenario_retrieval",
        "revision": REVISION,
        "corpus_sha256": digest,
        "tasks": len(tasks),
        "documents": len(docs),
        "official_rewards": None,
        "results": [],
    }
    expected = Path(__file__).with_name("data") / "banking.sha256"
    if expected.is_file() and expected.read_text().strip() != digest:
        raise ValueError("local data differs from the recorded upstream corpus")
    if with_expansion:
        report["expanded"] = True
    if resume:
        saved = loads(out.read_bytes())
        if {k: v for k, v in saved.items() if k != "results"} != {
            k: v for k, v in report.items() if k != "results"
        }:
            raise ValueError("different benchmark input")
        report = saved
    done = {(item["arm"], item["limit"]) for item in report["results"]}
    if len(done) != len(report["results"]) or any(
        len(row["rows"]) != len(tasks) for row in report["results"]
    ):
        raise ValueError("duplicate or incomplete checkpoint")
    for arm in (*ARMS, "expanded") if with_expansion else ARMS:
        caps = [
            cap
            for cap in (16384, 65536, LARGE)
            if (arm, cap) not in done
            and (cap != LARGE or arm in {"native", "full", "scope", "expanded"})
        ]
        if not caps:
            continue
        if arm == "tau_bm25":
            method = TauBM25(docs, original)
        elif arm == "expanded":
            method = Method("scope", docs, expand_terms=True)
        else:
            method = Method(arm, docs)
        for cap in caps:
            budget = Budget(cap, 256)
            observations = []
            for task in tasks:
                start = time.perf_counter()
                query = task["user_scenario"]["instructions"]
                request = {
                    "messages": [
                        {"role": "system", "content": "Find banking policy evidence."},
                        {"role": "user", "content": query},
                    ]
                }
                result = method.select("banking_assistance", query, {}, request, budget)
                duration = time.perf_counter() - start
                if result.payload is not None:
                    assert measure(result.payload, budget) == result.used <= cap - 256
                required = set(task["required_documents"])
                present = set(result.ids)
                refs = set(result.refs)
                complete = sum(refsets[d] <= refs for d in required)
                observations.append(
                    {
                        "task": task["id"],
                        "n_required": len(required),
                        "hits": len(required & present),
                        "complete": complete,
                        "joint": required <= present,
                        "joint_complete": complete == len(required),
                        "deferred": result.payload is None,
                        "used": result.used,
                        "seconds": duration,
                        "issues": list(result.issues),
                    }
                )
            record = {
                "arm": arm,
                "limit": cap,
                "reserve": 256,
                "setup_s": method.setup,
                "rows": observations,
            }
            report["results"].append(record)
            checkpoint = out.with_suffix(".partial")
            checkpoint.write_text(json.dumps(report, indent=2) + "\n")
            checkpoint.replace(out)
            print(
                arm,
                cap,
                len(observations),
                round(
                    statistics.mean(row["complete"] / row["n_required"] for row in observations), 3
                ),
                flush=True,
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--with-expansion", action="store_true")
    args = parser.parse_args()
    run(
        args.data,
        args.output,
        smoke=args.smoke,
        resume=args.resume,
        with_expansion=args.with_expansion,
    )
