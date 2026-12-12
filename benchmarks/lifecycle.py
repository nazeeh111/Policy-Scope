"""Replay each synthetic case in memory, across amendment, review and withdrawal."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from policy_scope import Budget, Caller, Decision, Link, PolicyScope
from policy_scope.prose import passages
from policy_scope.provenance import file_sha256, loads

from .holdout import DATA, corpus, request_for

OUTPUT = DATA.parents[1] / "results" / "lifecycle.json"
CAP = Budget(1536, 32)
METHODS = ("automatic", "expanded", "reviewed")


def annotations(documents, family):
    refs = {d.id: passages(d)[0].ref for d in documents}
    edges = tuple(Link(refs[a], refs[b], k) for a, b, k in family["links"])
    return refs[family["main"]], edges


def verify_quotes(bundle, documents):
    available = {d.id: d for d in documents}
    for p in bundle.passages:
        if p.document not in available or not p.verify(available[p.document]):
            raise ValueError("a returned quotation is stale or unavailable")
    if bundle.request is not None and not (
        CAP.count(bundle.request) == bundle.used <= CAP.limit - CAP.reserve
    ):
        raise ValueError("different rendered size on recheck")


def replay_one(family, method):
    """Use the same live scope and receipts for all phases of this operation."""
    initial = corpus(family, False)
    revised = corpus(family, True)
    target = family["changed"]
    rider = next(doc for doc in revised if doc.id == target)
    remaining = [d for d in revised if d.id != target]
    reviewed = method == "reviewed"
    root, links = annotations(initial, family) if reviewed else (None, ())
    scope = PolicyScope(
        initial,
        links=links,
        infer_links=not reviewed,
        expand_terms=method == "expanded",
        prefer_full=not reviewed,
    )
    decisions = [
        Decision(
            family["action"],
            {},
            caller=Caller("lifecycle"),
            facts=c["facts"],
            query=family["question"],
            request=request_for(family["question"], c["facts"]),
            roots=(root,) if root else (),
        )
        for c in family["cases"]
    ]
    before = [scope.decide(d, CAP) for d in decisions]
    scope.upsert(rider, expected_revision="1")
    changed = [scope.reconsider(b.receipt, d, CAP) for b, d in zip(before, decisions, strict=True)]
    if reviewed:
        # The host has checked the amendment against the same annotated relationship types.
        new_root, new_links = annotations(revised, family)
        if new_root != root:
            raise ValueError("changing a designated entry point requires a fresh decision")
        scope.replace_annotations(links=new_links)
    after = [scope.decide(d, CAP) for d in decisions]
    scope.withdraw(rider.id, revision=rider.revision)
    withdrawn = [scope.reconsider(b.receipt, d, CAP) for b, d in zip(after, decisions, strict=True)]
    metrics = Counter()
    for old, update, new, lost in zip(before, changed, after, withdrawn, strict=True):
        verify_quotes(old, initial)
        verify_quotes(update.bundle, revised)
        verify_quotes(new, revised)
        verify_quotes(lost.bundle, remaining)
        if not update.reconsider or not lost.reconsider:
            raise ValueError("unexpectedly clean reuse of an old review")
        if method != "reviewed" and not ("sources" in update.changed and "sources" in lost.changed):
            raise ValueError("a catalog update escaped automatic reconsideration")
        if new.receipt == old.receipt:
            raise ValueError("same receipt after a material revision")
        metrics.update(
            {
                "n": 1,
                "amendment_rechecked": int(update.reconsider),
                "withdrawal_rechecked": int(lost.reconsider),
                "affected_quote_before": int(any(p.document == target for p in old.passages)),
                "affected_quote_after": int(any(p.document == target for p in new.passages)),
                "identical_nonempty_request_after_review": int(
                    new.request is not None and old.request == new.request
                ),
                "stale_annotation_on_amendment": int("stale_annotation" in update.bundle.issues),
                "withdrawal_missing_evidence": int("missing_evidence" in lost.bundle.issues),
                "insufficient_after_review": int("insufficient_space" in new.issues),
            }
        )
    return metrics


def run(studies):
    results = {}
    for study in studies:
        path = DATA if study == "pilot" else DATA.with_name(study + ".json")
        records = loads(path.read_bytes())
        scores = {}
        for arm in METHODS:
            metrics = Counter()
            for family in records:
                metrics.update(replay_one(family, arm))
            scores[arm] = dict(metrics)
        results[study] = {"sha256": file_sha256(path), "methods": scores}
    return {"budget_bytes": CAP.limit, "reserve_bytes": CAP.reserve, "studies": results}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    p.add_argument("--output", type=Path, default=OUTPUT)
    p.add_argument(
        "--studies", nargs="+", default=["pilot", "validation", "expansion", "prospective"]
    )
    args = p.parse_args()
    results = run(args.studies)
    if args.check:
        if loads(args.output.read_bytes()) != results:
            raise ValueError("lifecycle results differ")
    else:
        args.output.write_text(json.dumps(results, sort_keys=True, indent=2) + "\n")
    print(
        "Verified amendments, withdrawals and quote locations for", len(results["studies"]), "sets."
    )


if __name__ == "__main__":
    main()
