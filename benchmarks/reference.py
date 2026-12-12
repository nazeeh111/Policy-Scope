"""Check the offline bank baseline against the pinned upstream indexer and retriever.

Run as a standalone process. Import only the retrieval modules so this check
does not require a configured chat service or execute the simulator entrypoint.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType

from policy_scope import Document
from policy_scope.provenance import fingerprint

from .banking import REVISION, TauBM25, load_data


def official(checkout: Path):
    """Use the reference implementations without importing the optional API adapters."""
    base = checkout.resolve(strict=True)
    rev = subprocess.check_output(["git", "-C", str(base), "rev-parse", "HEAD"], text=True).strip()
    if rev != REVISION:
        raise ValueError("unexpected reference revision")
    root = base / "src" / "tau2" / "knowledge"
    sources = [
        "registry.py",
        "document_preprocessors/base.py",
        "document_preprocessors/bm25_indexer.py",
        "retrievers/base.py",
        "retrievers/bm25_retriever.py",
    ]
    for name in sources:
        path = root / name
        blob = subprocess.check_output(
            ["git", "-C", str(base), "show", rev + ":" + path.relative_to(base).as_posix()]
        )
        if path.read_bytes() != blob:
            raise ValueError("modified reference source")
    if "tau2" in sys.modules:
        raise RuntimeError("use a fresh process for this check")
    # Namespace paths point to the read-only upstream source, with no replacements
    # for the underlying lexical tokenizer, ranking function or indexer.
    for name, folder in (
        ("tau2", root.parent),
        ("tau2.knowledge", root),
        ("tau2.knowledge.retrievers", root / "retrievers"),
        ("tau2.knowledge.document_preprocessors", root / "document_preprocessors"),
    ):
        pkg = ModuleType(name)
        pkg.__path__ = [str(folder)]
        sys.modules[name] = pkg
    from tau2.knowledge.document_preprocessors.bm25_indexer import BM25Indexer
    from tau2.knowledge.retrievers.bm25_retriever import BM25Retriever

    return BM25Indexer(), BM25Retriever(top_k=10)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("checkout", type=Path)
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    index, retriever = official(args.checkout)
    items, tasks, digest = load_data(args.checkout / "data/tau2/domains/banking_knowledge")
    if digest != (Path(__file__).parent / "data" / "banking.sha256").read_text().strip():
        raise ValueError("unexpected reference corpus")
    state = {}
    index.process(
        [{"id": d["id"], "title": d["title"], "text": d["content"]} for d in items], state
    )
    docs = [
        Document(d["id"], REVISION, "# " + d["title"] + "\n\n" + d["content"], True) for d in items
    ]
    candidate = TauBM25(docs, items)
    signatures = []
    for i, t in enumerate(tasks):
        q = t["user_scenario"]["instructions"]
        scored = retriever.retrieve({"query": q}, state)
        raw = candidate.index.get_scores(q.lower().split())
        top = sorted(range(len(raw)), key=raw.__getitem__, reverse=True)[:10]
        observed = [(docs[j].id, float(raw[j])) for j in top]
        if scored != observed:
            raise ValueError(f"top ten IDs or scores differ at ordinal {i}")
        signatures.append(fingerprint([[key, score] for key, score in scored]))
        if (i + 1) % 10 == 0:
            print(i + 1, "rankings verified", flush=True)
    record = {
        "revision": REVISION,
        "corpus_sha256": digest,
        "documents": len(items),
        "queries": len(tasks),
        "verified_top_k": 10,
        "matched": len(signatures),
        "ordered_rankings_sha256": fingerprint(signatures),
        "modules": ["BM25Indexer", "BM25Retriever"],
        "official_task_rewards": None,
    }
    args.output.write_text(json.dumps(record, indent=2) + "\n")
    print("All rankings matched.")


if __name__ == "__main__":
    main()
