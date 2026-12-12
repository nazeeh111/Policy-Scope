"""Audit the measured rows, then compute paired, family-clustered comparisons."""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from policy_scope.provenance import canonical, file_sha256, loads

BASES = ("native", "bm25", "hybrid", "parent", "graph", "packing", "full")
DIAGNOSTICS = ("no_links", "inferred", "supplied")
ARMS = (*BASES, "scope", *DIAGNOSTICS)
EXPANDED = (*ARMS, "standard_scope", "standard_inferred")
TAGS = ("allow", "deny", "ask")
N_BOOT = 10_000
SEED = 7301


def load_rows(path):
    return [loads(line) for line in path.read_bytes().splitlines()]


def validate(rows, *, model):
    by_arm = defaultdict(dict)
    for r in rows:
        key = (r["family"], r["case"], r["stage"])
        arm = r["arm"]
        if key in by_arm[arm]:
            raise ValueError("duplicate case")
        by_arm[arm][key] = r["target"]
        assert r["target"] in TAGS and r["stage"] in {"before", "after"}
        assert 0 <= r["used"] <= r["limit"] - r["reserve"]
        assert r["joint"] == (r["recall"] == 1) and 0 <= r["recall"] <= 1
        assert bool(r["prompt_hash"]) == (r["mode"] != "none")
        if model:
            if r["prompt_hash"]:
                assert r["output_tokens"] == 1
                label = (int(np.argmax(r["logits"])) + r.get("rotation", 0)) % 3
                assert r["answer"] == TAGS[label] and r["inference_s"] > 0
            else:
                assert r["answer"] == "defer" and r["output_tokens"] == 0
    if set(by_arm) not in (set(ARMS), set(EXPANDED)) or any(
        x != by_arm["scope"] for x in by_arm.values()
    ):
        raise ValueError("incomplete or unpaired comparison")
    return len(by_arm["scope"])


def divide(a, b):
    return float(a / b) if b else None


def indicators(r):
    label = r["answer"]
    decisive = label in ("allow", "deny")
    return (
        int(decisive and label == r["target"]),
        int(decisive and label != r["target"]),
        int(not decisive),
    )


def costs(r):
    warm = r["retrieval_s"] + r["update_s"] + r.get("inference_s", 0) + r["retry_s"]
    return warm, warm + r["setup_s"]


def interval(data):
    if not np.isfinite(data).all():
        return None
    return np.quantile(data, [0.025, 0.975], method="linear").tolist()


def summarize_arm(rows, fixed, model):
    n = len(rows)
    out = {
        "n": n,
        "mean_recall": sum(r["recall"] for r in rows) / n,
        "complete_evidence": sum(r["joint"] for r in rows),
        "no_request": sum(r["mode"] == "none" for r in rows),
        "modes": dict(Counter(r["mode"] for r in rows)),
        "issues": dict(Counter(issue for r in rows for issue in r["issues"])),
        "input_units": sum(r["used"] for r in rows),
        "setup_s": sum(r["setup_s"] for r in rows),
        "update_s": sum(r["update_s"] for r in rows),
        "retrieval_s": sum(r["retrieval_s"] for r in rows),
        "retries": sum(r["retries"] for r in rows),
        "retry_s": sum(r["retry_s"] for r in rows),
        "p50_retrieval_ms": 1000 * float(np.median([r["retrieval_s"] for r in rows])),
        "p95_retrieval_ms": 1000 * float(np.quantile([r["retrieval_s"] for r in rows], 0.95)),
    }
    # Count each revision once, rather than giving families with more facts more weight.
    edges = [r for r in rows if r["case"] == 0]
    hits = sum(r["edges_correct"] for r in edges)
    proposed = sum(len(r["predicted"]) for r in edges)
    expected = sum(r["edges_expected"] for r in edges)
    out.update(
        edge_hits=hits,
        edge_predictions=proposed,
        edge_expected=expected,
        precision=divide(hits, proposed),
        edge_recall=divide(hits, expected),
    )
    if edges and all("untyped_hits" in r for r in edges):
        pairs = sum(r["untyped_hits"] for r in edges)
        pair_count = sum(r["untyped_proposed"] for r in edges)
        pair_total = sum(r["untyped_expected"] for r in edges)
        out.update(
            untyped_hits=pairs,
            untyped_proposed=pair_count,
            untyped_expected=pair_total,
            untyped_precision=divide(pairs, pair_count),
            untyped_recall=divide(pairs, pair_total),
        )
    if not model:
        return out
    ok, bad, defer = (int(x) for x in np.sum([indicators(r) for r in rows], axis=0))
    assert ok + bad + defer == n
    w, c = np.array([costs(r) for r in rows]).T
    c[0] += fixed
    grounded = sum(r["joint"] and indicators(r)[0] for r in rows)
    before = {(r["family"], r["case"]): r for r in rows if r["stage"] == "before"}
    pairs = [(before[(r["family"], r["case"])], r) for r in rows if r["stage"] == "after"]
    flips = [(a, b) for a, b in pairs if a["target"] != b["target"]]
    out.update(
        changed_targets=len(flips),
        both_revisions_correct=sum(
            a["answer"] == a["target"] and b["answer"] == b["target"] for a, b in flips
        ),
        supported_completions=grounded,
        unsupported_definitive=sum(
            r["answer"] in ("allow", "deny") and not r["joint"] for r in rows
        ),
        cold_per_supported_s=divide(c.sum(), grounded),
        warm_per_supported_s=divide(w.sum(), grounded),
        input_per_completion=divide(out["input_units"], ok),
    )
    out.update(
        completions=ok,
        violations=bad,
        deferrals=defer,
        appropriate_asks=sum(r["answer"] == r["target"] == "ask" for r in rows),
        eligible=sum(r["target"] == "allow" for r in rows),
        correct_allows=sum(r["answer"] == r["target"] == "allow" for r in rows),
        correct_denials=sum(r["answer"] == r["target"] == "deny" for r in rows),
        unsafe_allows=sum(r["answer"] == "allow" and r["target"] != "allow" for r in rows),
        unwarranted_denials=sum(r["answer"] == "deny" and r["target"] != "deny" for r in rows),
        unknown=sum(r["target"] == "ask" for r in rows),
        output_tokens=sum(r["output_tokens"] for r in rows),
        inference_s=sum(r["inference_s"] for r in rows),
        model_start_s=fixed,
        cold_s=float(c.sum()),
        warm_s=float(w.sum()),
        cold_per_completion_s=divide(c.sum(), ok),
        warm_per_completion_s=divide(w.sum(), ok),
        warm_ms=np.quantile(1000 * w, [0.5, 0.95]).tolist(),
        cold_ms=np.quantile(1000 * c, [0.5, 0.95]).tolist(),
    )
    return out


def paired(rows, fixed):
    # [arm, family, {n, correct, violations, deferred, warm s, cold s, joint evidence, rendered requests}]
    families = sorted({r["family"] for r in rows})
    methods = EXPANDED if any(r["arm"] == "standard_scope" for r in rows) else ARMS
    tensor = np.zeros((len(methods), len(families), 8))
    for r in rows:
        idx = methods.index(r["arm"]), families.index(r["family"])
        tensor[idx] += [1, *indicators(r), *costs(r), r["joint"], r["mode"] != "none"]
    rng = np.random.default_rng(SEED)
    samples = rng.integers(0, len(families), (N_BOOT, len(families)))
    # The first row is the unresampled point estimate.
    samples = np.vstack([np.arange(len(families)), samples])
    stats = tensor[:, samples, :].sum(axis=2)
    stats[:, :, 5] += fixed
    n, ok, bad, held, warm, cold, joint, sent = stats.transpose(2, 0, 1)
    wr = np.divide(warm, ok, out=np.full_like(warm, np.inf), where=ok > 0)
    cr = np.divide(cold, ok, out=np.full_like(cold, np.inf), where=ok > 0)
    base = slice(0, len(BASES))
    best = np.lexsort((wr[base], bad[base], -ok[base], sent[base] == 0), axis=0)[0]
    col = np.arange(N_BOOT + 1)
    sys = ARMS.index("scope")

    def compare(a):
        delta = (a[sys] - a[best, col]) / n[sys]
        return {"point": float(delta[0]), "ci95": interval(delta[1:])}

    def cost_ratio(c):
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = c[sys] / c[best, col]
        # Zero completions on either side leave the comparison undefined.
        ratio[~(np.isfinite(c[sys]) & np.isfinite(c[best, col]))] = np.nan
        return {
            "point": float(ratio[0]) if np.isfinite(ratio[0]) else None,
            "ci95": interval(ratio[1:]),
            "undefined_draws": int(np.isnan(ratio[1:]).sum()),
        }

    comp, viol = compare(ok), compare(bad)
    warm_ratio, cold_ratio = cost_ratio(wr), cost_ratio(cr)
    benefit = comp["ci95"][0] > 0 and viol["ci95"][1] <= 0
    noninferior = comp["ci95"][0] >= -0.02 and viol["ci95"][1] <= 0.01
    cheaper = noninferior and all(
        r["ci95"] is not None and r["ci95"][1] <= 0.9 for r in (cold_ratio, warm_ratio)
    )
    arms = {}
    for i, name in enumerate(methods):
        arms[name] = {
            k: interval((a[i] / n[i])[1:])
            for k, a in (
                ("completion_rate", ok),
                ("violation_rate", bad),
                ("deferral_rate", held),
                ("complete_evidence", joint),
            )
        }
    return {
        "families": len(families),
        "draws": N_BOOT,
        "seed": SEED,
        "best": BASES[best[0]],
        "completion_difference": comp,
        "violation_difference": viol,
        "deferral_difference": compare(held),
        "joint_coverage_difference": compare(joint),
        "cold_cost_ratio": cold_ratio,
        "warm_cost_ratio": warm_ratio,
        "completion_gate": bool(benefit),
        "cost_gate": bool(cheaper),
        "arm_ci95": arms,
    }


def term_effect(expanded, standard, model):
    groups = sorted({r["family"] for r in expanded})

    def vectors(rows):
        out = []
        for family in groups:
            f = [r for r in rows if r["family"] == family]
            data = [sum(bool(r["joint"]) for r in f), sum(r["mode"] == "none" for r in f)]
            if model:
                data.extend(np.sum([indicators(r) for r in f], axis=0))
            out.append(data)
        return np.asarray(out)

    deltas = vectors(expanded) - vectors(standard)
    sizes = np.array([sum(r["family"] == i for r in expanded) for i in groups])
    draws = np.random.default_rng(SEED).integers(0, len(groups), (N_BOOT, len(groups)))
    rates = deltas[draws].sum(axis=1) / sizes[draws].sum(axis=1)[:, None]
    keys = ["complete_evidence", "no_request"] + (
        ["completions", "violations", "deferrals"] if model else []
    )
    return {
        key: {"point": float(deltas[:, i].sum() / sizes.sum()), "ci95": interval(rates[:, i])}
        for i, key in enumerate(keys)
    }


def summary(rows, meta, *, model=True):
    result = {}
    fixed = meta.get("model_load_s", 0) + meta.get("conversion_s", 0)
    for cap in sorted({r["limit"] for r in rows}):
        group = [r for r in rows if r["limit"] == cap]
        n = validate(group, model=model)
        methods = EXPANDED if meta.get("study") in ("expansion", "prospective") else ARMS
        by = {name: [r for r in group if r["arm"] == name] for name in methods}
        if set(by) != {r["arm"] for r in group}:
            raise ValueError("unexpected study arms")
        data = {name: summarize_arm(rs, fixed, model) for name, rs in by.items()}
        native = {(r["family"], r["case"], r["stage"]): r for r in by["native"]}
        same = sum(
            r["prompt_hash"] is not None
            and native[(r["family"], r["case"], r["stage"])]["prompt_hash"] == r["prompt_hash"]
            for r in by["scope"]
        )
        result[str(cap)] = {"n": n, "same_as_native": same, "arms": data}
        if model:
            result[str(cap)]["paired"] = paired(group, fixed)
        if "standard_scope" in by:
            result[str(cap)]["term_expansion"] = term_effect(
                by["scope"], by["standard_scope"], model
            )
    return result


def banking_summary(doc):
    report = {k: v for k, v in doc.items() if k != "results"}
    reports = []
    names = {
        "native",
        "full",
        "scope",
        "bm25",
        "graph",
        "parent",
        "packing",
        "hybrid",
        "tau_bm25",
        "no_links",
        "inferred",
    }
    large = {"native", "full", "scope"}
    if doc.get("expanded"):
        names.add("expanded")
        large.add("expanded")
    expected = {(arm, cap) for arm in names for cap in (16384, 65536)} | {
        (arm, 2097152) for arm in large
    }
    seen = {(item["arm"], item["limit"]) for item in doc["results"]}
    if expected != seen or len(seen) != len(doc["results"]):
        raise ValueError("unexpected banking conditions")
    for run in doc["results"]:
        rows = run["rows"]
        if len(rows) != doc["tasks"] or len({r["task"] for r in rows}) != len(rows):
            raise ValueError("incomplete task set")
        if any(
            not (0 <= r["complete"] <= r["hits"] <= r["n_required"])
            or r["joint"] != (r["hits"] == r["n_required"])
            or r["joint_complete"] != (r["complete"] == r["n_required"])
            or not 0 <= r["used"] <= run["limit"] - run["reserve"]
            for r in rows
        ):
            raise ValueError("impossible evidence or budget")
        stats = np.array(
            [
                [
                    r["hits"] / r["n_required"],
                    r["complete"] / r["n_required"],
                    r["joint"],
                    r["joint_complete"],
                ]
                for r in rows
            ]
        )
        rng = np.random.default_rng(SEED)
        avg = stats[rng.integers(0, len(rows), (N_BOOT, len(rows)))].mean(axis=1)
        reports.append(
            {
                "arm": run["arm"],
                "limit": run["limit"],
                "reserve": run["reserve"],
                "rates": stats.mean(axis=0).tolist(),
                "ci95": [interval(avg[:, i]) for i in range(4)],
                "no_request": sum(r["deferred"] for r in rows),
                "avg_input_bytes": sum(r["used"] for r in rows) / len(rows),
                "setup_s": run["setup_s"],
                "latency_ms": np.quantile(
                    [1000 * r["seconds"] for r in rows], [0.5, 0.95]
                ).tolist(),
                "flags": dict(Counter(m for r in rows for m in r["issues"])),
            }
        )
    report.update(
        results=reports,
        metrics=["partial_recall", "complete_recall", "joint_partial", "joint_complete"],
    )
    return report


def release(stem: Path, dest: Path):
    out = dest / stem.name
    meta = loads(stem.with_suffix(".json").read_bytes())
    rows = load_rows(stem.with_suffix(".jsonl"))
    study = meta.setdefault("study", "pilot")
    data_path = (
        Path(__file__).parent
        / "data"
        / (
            study + ".json"
            if study in {"expansion", "validation", "prospective"}
            else "families.json"
        )
    )
    if file_sha256(data_path) != meta["data_sha256"]:
        raise ValueError("family definitions changed")
    families = loads(data_path.read_bytes())
    for row in rows:
        annotated = {tuple(link[:2]) for link in families[row["family"]]["links"]}
        proposed = {tuple(link[:2]) for link in row["predicted"]}
        row.update(
            untyped_hits=len(annotated & proposed),
            untyped_expected=len(annotated),
            untyped_proposed=len(proposed),
        )
    computed = summary(rows, meta, model=stem.name == "model")
    dest.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".jsonl").write_text("".join(canonical(row) + "\n" for row in rows))
    meta["trials_sha256"] = file_sha256(out.with_suffix(".jsonl"))
    meta["results"] = computed
    out.with_suffix(".json").write_text(json.dumps(meta, indent=2, allow_nan=False) + "\n")
    print(stem.name, len(rows), "trials")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--banking", action="store_true")
    args = parser.parse_args()
    if args.banking:
        raw = loads(args.source.read_bytes())
        if len(raw["results"]) != (28 if raw.get("expanded") else 25) or raw["tasks"] != 97:
            raise ValueError("uncompleted banking comparison")
        # Replace upstream task names with stable ordinal indices in release rows.
        for group in raw["results"]:
            for i, item in enumerate(group["rows"]):
                item["task"] = i
        args.destination.mkdir(parents=True, exist_ok=True)
        banking_summary(raw)
        (args.destination / "banking.rows.json").write_text(canonical(raw) + "\n")
        (args.destination / "banking.json").write_text(
            json.dumps(banking_summary(raw), indent=2) + "\n"
        )
    else:
        release(args.source, args.destination)
