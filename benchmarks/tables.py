"""Render compact Markdown from audited release records, without retyping results."""

from __future__ import annotations

import argparse
from pathlib import Path

from policy_scope.provenance import loads

from .report import load_rows, term_effect

HOME = Path(__file__).parent
ROOT = HOME / "results"
STUDIES = {
    "pilot": ("Pilot", 512, 4096),
    "validation": ("Validation", 384, 2048),
    "expansion": ("Term expansion", 384, 2048),
    "prospective": ("Final test", 384, 2048),
}


def fmt(n, decimals=1):
    return "—" if n is None else f"{n:,.{decimals}f}"


def pct(n):
    return "—" if n is None else f"{n:.1%}"


def bounds(pair, precision=1, scale=100):
    if pair is None:
        return "—"
    return "[" + ", ".join(fmt(v * scale, precision) for v in pair) + "]"


def delta(d):
    return f"{fmt(d['point'] * 100)} {bounds(d['ci95'])}"


def ratio(d):
    return f"{fmt(d['point'], 2)} {bounds(d['ci95'], 2, 1)}"


def grid(header, rows):
    result = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    for row in rows:
        if len(row) != len(header):
            raise ValueError("missing column")
        result.append("| " + " | ".join(map(str, row)) + " |")
    return "\n".join(result)


def detail(title, *blocks):
    return "\n\n".join([f"<details><summary>{title}</summary>", *blocks, "</details>"])


def headline(models, root):
    sample = models["prospective"]["results"]
    comparison = sample["384"]
    large = sample["2048"]
    byte = loads((root / "prospective/retrieval.json").read_bytes())["results"]["1536"]
    paired = comparison["paired"]
    best = paired["best"]
    achieved = []
    for study, record in models.items():
        primary = record["results"][str(STUDIES[study][1])]["paired"]
        if primary["completion_gate"] or primary["cost_gate"]:
            achieved.append(STUDIES[study][0])
    status = (
        "Studies passing a primary decision rule include " + ", ".join(achieved) + "."
        if achieved
        else "**None of the four studies met the completion or cost target.**"
    )
    system = comparison["arms"]["scope"]
    baseline = comparison["arms"][best]
    rows = []
    for arm in dict.fromkeys(("scope", "standard_scope", best, "native", "graph", "supplied")):
        v = comparison["arms"][arm]
        ci = paired["arm_ci95"][arm]
        rows.append(
            [
                arm,
                v["complete_evidence"],
                v["completions"],
                v["supported_completions"],
                v["violations"],
                v["deferrals"],
                bounds(ci["completion_rate"]),
                bounds(ci["violation_rate"]),
                fmt(v["cold_per_completion_s"]),
                fmt(v["warm_per_completion_s"]),
            ]
        )
    return [
        status + f" On the last eight policy families at 384 tokens, the optional reader completed "
        f"{system['completions']} of {comparison['n']} cases correctly with {system['violations']} violations. "
        f"The strongest decision baseline, `{best}`, completed {baseline['completions']} with {baseline['violations']} violations.",
        "## Final test at 384 tokens",
        "Here `scope` enables optional term expansion. `standard_scope` is the library default. "
        "The supplied diagnostic receives the annotated entry point and links. Counts use all assigned cases. "
        "A supported answer is correct and includes all annotated decisive evidence. Intervals are percentages.",
        "Costs are local elapsed seconds per correct definite answer. Local processing speed varied substantially. "
        "See the [separate Linux timing run](#timing-on-a-separate-linux-runner) for a repeat of the entire final study "
        "and the [interruption analysis](#interruption-sensitivity) for the treatment of lost work. "
        "These measurements cannot establish production latency or billing.",
        grid(
            [
                "Method",
                "All evidence",
                "Correct",
                "Supported",
                "Violations",
                "Deferred",
                "95% correct",
                "95% violation",
                "Cold s",
                "Warm s",
            ],
            rows,
        ),
        f"The cap changes the comparison. At 1,536 bytes the optional reader retrieved the complete decisive set for "
        f"{byte['arms']['scope']['complete_evidence']} cases and graph search for {byte['arms']['graph']['complete_evidence']}. "
        f"At 384 model tokens those counts were {system['complete_evidence']} and {comparison['arms']['graph']['complete_evidence']}. "
        f"At 2,048 tokens, {large['same_as_native']} of {large['n']} scoped inputs were identical to native context. "
        "A higher retrieval score alone cannot establish better decisions.",
    ]


def reader_check(data):
    differences = [
        abs(a - b)
        for r in data["checks"]
        for a, b in zip(r["fp32"], r["direct"]["logits"], strict=True)
    ]
    return [
        "## Reader cross-check",
        f"Direct llama.cpp decoding and the float32 probe chose the same label on {data['matches']} of "
        f"{data['n']} fixed native prompts. The largest absolute difference among the three next-token "
        f"scores across those prompts was {fmt(max(differences), 4)}. "
        "The [recorded comparison](results/reader-check.json) checks the first and last large-cap native input from each study. "
        "It does not establish backend equivalence or change the graded decisions.",
    ]


def hosted_comparison(root):
    from .replica import summarize, verify_comparison

    item = loads((root / "hosted.json").read_bytes())
    other = item["summary"]
    same = verify_comparison(item, summarize(root / "prospective"))
    same_text = (
        "Every answer also matched."
        if same
        else "The answer signatures differ. Treat decision results as backend-dependent."
    )
    primary = other["budgets"]["384"]
    rows = []
    for cap, run in other["budgets"].items():
        for method, values in run["methods"].items():
            rows.append(
                [
                    method,
                    cap,
                    values["complete_evidence"],
                    values["completions"],
                    values["supported_completions"],
                    values["violations"],
                    values["deferrals"],
                    fmt(values["cold_per_completion_s"], 2),
                    fmt(values["warm_per_completion_s"], 2),
                    *(fmt(t, 1) for t in values["warm_ms"]),
                ]
            )
    comp = primary["comparison"]
    return [
        "## Timing on a separate Linux runner",
        f"Local execution slowed during testing. A [second run]({item['job']}) repeated the entire final study on "
        "one standard x86-64 runner with the same verified weights, frozen source, data and caps. "
        f"All {other['rows']:,} request signatures matched the local records, including the arm, case, revision, "
        f"input length and prompt SHA-256. {same_text} "
        "The measurements remain separate. This sensitivity check was added after the original timing run began.",
        f"At 384 tokens the strongest decision baseline was `{comp['best']}`. Candidate minus baseline was "
        f"{delta(comp['completion_difference'])} points for completions and {delta(comp['violation_difference'])} "
        f"points for violations. Cold and warm ratios were {ratio(comp['cold_cost_ratio'])} and "
        f"{ratio(comp['warm_cost_ratio'])}. Neither prespecified criterion passed.",
        "Costs use seconds per correct definite answer. Latencies use warm milliseconds per assignment. "
        "The [hosted aggregate](results/hosted.json) includes the exact environment, component costs and paired intervals. "
        "The runner audited its trial records before emitting the aggregate and signatures. "
        "The artifact host returned HTTP 403 when retrieving the raw hosted archive locally. "
        "The [local trial rows](results/prospective/model.jsonl) are available in full.",
        grid(
            [
                "Method",
                "Cap",
                "All",
                "Correct",
                "Supported",
                "Violations",
                "Deferred",
                "Cold s",
                "Warm s",
                "p50 ms",
                "p95 ms",
            ],
            rows,
        ),
    ]


def screen(models):
    main, effects, large = [], [], []
    for study, doc in models.items():
        name, small, native = STUDIES[study]
        primary = doc["results"][str(small)]
        bigger = doc["results"][str(native)]
        p = primary["paired"]
        a = primary["arms"]["scope"]
        main.append(
            [
                name,
                small,
                a["n"],
                a["complete_evidence"],
                a["completions"],
                a["supported_completions"],
                a["violations"],
                a["deferrals"],
                p["best"],
                "yes" if p["completion_gate"] else "no",
                "yes" if p["cost_gate"] else "no",
            ]
        )
        effects.append(
            [
                name,
                delta(p["completion_difference"]),
                delta(p["violation_difference"]),
                delta(p["joint_coverage_difference"]),
                ratio(p["cold_cost_ratio"]),
                ratio(p["warm_cost_ratio"]),
                p["cold_cost_ratio"]["undefined_draws"],
            ]
        )
        for cap, block in [(small, primary), (native, bigger)]:
            arms = block["arms"]
            large.append(
                [
                    name,
                    cap,
                    block["same_as_native"],
                    block["n"],
                    *[arms[k]["complete_evidence"] for k in ("native", "scope")],
                    *[arms[k]["completions"] for k in ("native", "scope")],
                    *[arms[k]["violations"] for k in ("native", "scope")],
                ]
            )
    return [
        "## Did the candidate meet either target?",
        "The candidate is automatic selection. The last two studies enabled the optional term pass. "
        "`standard_scope` in those studies shows the library default. "
        "A completion is a correct definite answer. A supported completion also contains every annotated decisive passage. "
        "Wrong definite answers count as violations, including decisions made without a deciding fact. "
        "An ask or a request that cannot fit counts as a deferral. These are offline classifications, with no actions dispatched.",
        grid(
            [
                "Study",
                "Tokens",
                "Cases",
                "All evidence",
                "Completed",
                "Supported",
                "Violations",
                "Deferred",
                "Best baseline",
                "Completion gate",
                "Cost gate",
            ],
            main,
        ),
        "Differences are candidate minus strongest feasible baseline in percentage points. "
        "Cost ratios divide candidate seconds per completion by the comparator's. "
        "Brackets give 95% paired intervals from 10,000 whole-family resamples with baseline reselection. "
        "A dash indicates an undefined value. The cost interval is omitted if either method has no completions in any draw. "
        "Undefined counts those draws for the cost comparison.",
        grid(
            [
                "Study",
                "Completion Δ",
                "Violation Δ",
                "All evidence Δ",
                "Cold ratio",
                "Warm ratio",
                "Undefined",
            ],
            effects,
        ),
        "The [predeclared rule](PROTOCOL.md) requires a strictly positive lower bound on completion gains "
        "and a nonpositive upper bound on added violations. The cost route requires upper bounds of 0.90 for both ratios, "
        "a lower bound of −2 points for completions and an upper bound of +1 point for violations. "
        "There are five to eight independent synthetic families per study. These small, successive design tests are exploratory.",
        "## What happens with more native context?",
        "Identical means byte-for-byte identical rendered model prompts on the same case. "
        "Using the same reader on identical requests yields the same decision. "
        "All evidence is a count of cases with the entire decisive set present.",
        grid(
            [
                "Study",
                "Tokens",
                "Identical",
                "Cases",
                "Native all",
                "Scope all",
                "Native correct",
                "Scope correct",
                "Native violations",
                "Scope violations",
            ],
            large,
        ),
    ]


def interruptions(models):
    """Separate observed reload time from unobserved processing and downtime."""
    rows = []
    for study, doc in models.items():
        for cap, group in doc["results"].items():
            for arm, entry in group["arms"].items():
                if not entry["retries"]:
                    continue
                events = doc["interruptions"]
                records = load_rows(ROOT / study / "model.jsonl")
                active = [r for r in records if str(r["limit"]) == cap and r["arm"] == arm]
                lost = sum(
                    e["upper_bound_s"]
                    for e in events
                    for r in active
                    if r["prompt_hash"] == e["hash"]
                )
                n = entry["completions"]
                low = (entry["warm_s"] - lost) / n if n else None
                rows.append(
                    [
                        STUDIES[study][0],
                        cap,
                        arm,
                        entry["retries"],
                        fmt(entry["retry_s"] - lost, 2),
                        fmt(lost, 1),
                        fmt(low, 2),
                        fmt(entry["warm_per_completion_s"], 2),
                    ]
                )
    return [
        "## Interruption sensitivity",
        "The main local tables include the measured reload time and a conservative upper bound on any work lost "
        "between the last saved answer and interruption. The bound can include time when the session was offline. "
        "The lower estimate retains the reload and completed inference, and assigns zero seconds to lost work. "
        "Shared requests carry the same charge wherever the affected prompt recurs. "
        "The final interruption affected the large-cap hybrid baseline only. The independent Linux run had no retries.",
        grid(
            [
                "Study",
                "Tokens",
                "Method",
                "Charges",
                "Reload s",
                "Lost upper s",
                "Lower warm / correct",
                "Charged warm / correct",
            ],
            rows,
        ),
    ]


def decision_rows(block):
    result, cost = [], []
    for name, arm in block["arms"].items():
        result.append(
            [
                name,
                fmt(arm["input_units"] / arm["n"], 0),
                pct(arm["mean_recall"]),
                arm["complete_evidence"],
                arm["no_request"],
                arm["completions"],
                arm["supported_completions"],
                arm["violations"],
                arm["unsafe_allows"],
                arm["deferrals"],
                arm["appropriate_asks"],
                arm["unsupported_definitive"],
                f"{arm['both_revisions_correct']}/{arm['changed_targets']}",
            ]
        )
        cost.append(
            [
                name,
                fmt(arm["setup_s"], 3),
                fmt(arm["update_s"], 3),
                fmt(arm["retrieval_s"], 3),
                fmt(arm["inference_s"]),
                arm["retries"],
                fmt(arm["retry_s"]),
                *(fmt(n / 1000, 2) for n in arm["warm_ms"]),
                fmt(arm["cold_per_completion_s"]),
                fmt(arm["warm_per_completion_s"]),
                fmt(arm["warm_per_supported_s"]),
            ]
        )
    return [
        grid(
            [
                "Method",
                "Mean in",
                "Recall",
                "All",
                "No send",
                "Correct",
                "Supported",
                "Violations",
                "Unsafe yes",
                "Deferred",
                "Right ask",
                "No support",
                "Flips",
            ],
            result,
        ),
        grid(
            [
                "Method",
                "Setup",
                "Update",
                "Select",
                "Infer",
                "Retries",
                "Retry s",
                "p50",
                "p95",
                "Cold / correct",
                "Warm / correct",
                "Warm / supported",
            ],
            cost,
        ),
    ]


def ablations(models):
    edges, comparisons = [], []
    for study, model in models.items():
        name, small, _ = STUDIES[study]
        block = model["results"][str(small)]
        rows = [r for r in load_rows(ROOT / study / "model.jsonl") if r["limit"] == small]
        for arm in ("no_links", "standard_inferred", "inferred", "supplied"):
            if arm not in block["arms"]:
                continue
            v = block["arms"][arm]
            edges.append(
                [
                    name,
                    arm,
                    v["edge_hits"],
                    v["edge_predictions"],
                    v["edge_expected"],
                    pct(v["precision"]),
                    pct(v["edge_recall"]),
                    pct(v["untyped_precision"]),
                    pct(v["untyped_recall"]),
                    v["complete_evidence"],
                    v["no_request"],
                ]
            )
        for method, control in (
            ("inferred", "no_links"),
            ("supplied", "inferred"),
            ("scope", "standard_scope"),
        ):
            if control not in block["arms"]:
                continue
            dif = term_effect(
                [r for r in rows if r["arm"] == method],
                [r for r in rows if r["arm"] == control],
                True,
            )
            comparisons.append(
                [
                    name,
                    method + " − " + control,
                    *[
                        delta(dif[k])
                        for k in ("complete_evidence", "no_request", "completions", "violations")
                    ],
                ]
            )
    return [
        "## Which links helped?",
        "All diagnostics use the same small token cap, evidence packing and one-pass reader with no veto or extra retries. "
        "The pilot uses automatic entries. Later link diagnostics all start at the same annotated entry. "
        "Supplied links come from the answer key and serve as a diagnostic only. "
        "Ordered edges are scored once per family revision, including reachable links when the request did not fit. "
        "P and R mean precision and recall. Pair scores ignore the relation type. The reference may omit valid alternatives.",
        grid(
            [
                "Study",
                "Links",
                "Correct",
                "Proposed",
                "Labeled",
                "Typed P",
                "Typed R",
                "Pair P",
                "Pair R",
                "All evidence",
                "No send",
            ],
            edges,
        ),
        "Paired differences in percentage points at the same cap. "
        "`scope − standard_scope` isolates the term option with automatic entry selection. "
        "The remaining differences compare link sources.",
        grid(
            ["Study", "Comparison", "All evidence Δ", "No send Δ", "Completion Δ", "Violation Δ"],
            comparisons,
        ),
    ]


def lifecycle(doc):
    rows = []
    for study, d in doc["studies"].items():
        for method, r in d["methods"].items():
            rows.append(
                [
                    STUDIES[study][0],
                    method,
                    r["n"],
                    r["amendment_rechecked"],
                    r["withdrawal_rechecked"],
                    r["affected_quote_before"],
                    r["affected_quote_after"],
                    r["identical_nonempty_request_after_review"],
                    r["withdrawal_missing_evidence"],
                    r["stale_annotation_on_amendment"],
                ]
            )
    return [
        "## Can an old receipt survive a change?",
        "This separate [in-memory replay](lifecycle.py) uses the final library and 1,536 bytes. "
        "Each original fact set runs once through an amendment and a withdrawal. Every returned quote is verified against the active source. "
        "The reviewed arm uses the annotated entry, remaps its links after the amendment and then withdraws the changed document. "
        "Automatic search binds every visible revision. It can flag reconsideration even when the quoted request stays identical. "
        "An unchanged request is one way to see why detecting a revision alone cannot establish evidence coverage.",
        grid(
            [
                "Set",
                "Method",
                "Cases",
                "Recheck edit",
                "Recheck loss",
                "Quote before",
                "Quote after",
                "Same request",
                "Loss flagged missing",
                "Stale links",
            ],
            rows,
        ),
    ]


def banking(doc, host):
    rows = []
    for item in sorted(doc["results"], key=lambda it: (it["limit"], it["arm"])):
        rows.append(
            [
                f"{item['limit']:,}",
                item["arm"],
                fmt(item["avg_input_bytes"], 0),
                *[pct(n) for n in item["rates"]],
                bounds(item["ci95"][3]),
                item["no_request"],
                fmt(item["setup_s"], 2),
                *(fmt(n, 2) for n in item["latency_ms"]),
            ]
        )
    count = host["counts"]
    return [
        "## τ²-bench banking_knowledge",
        f"The [pinned domain](https://github.com/sierra-research/tau2-bench/tree/{doc['revision']}) "
        f"provided {doc['tasks']} tasks and {doc['documents']} documents. This comparison uses scenario instructions as offline queries. "
        "Required-document labels were withheld until selection. Mean recall counts a hit for any returned paragraph. "
        "Complete recall requires all paragraphs of a document. Joint metrics require a hit for every required document in a case. "
        "The last interval gives joint complete coverage in percent over 10,000 task resamples. Tasks can share policies. "
        "Setup is in seconds, retrieval p50 and p95 in milliseconds. The cap includes 256 reserved bytes.",
        grid(
            [
                "Cap B",
                "Method",
                "Mean B",
                "Recall",
                "Complete",
                "Joint",
                "Joint complete",
                "95% CI",
                "No send",
                "Setup s",
                "p50 ms",
                "p95 ms",
            ],
            rows,
        ),
        "The [upstream BM25 comparison](results/banking-reference.json) matched all 97 top-ten lists, including scores. "
        "This ranking check precedes packing. The [separate environment run](results/banking-host.json) "
        f"called the official BM25 search tool {count['tool_exchanges']} times with {host['schemas']} tool schemas available. "
        f"The ten returned documents included every required ID on {count['all_required_in_tool_result']} tasks. "
        f"With policy, schema, call, result and additional evidence included, {count.get('rendered_16384', 0)} requests fit at 16,384 bytes, "
        f"{count.get('rendered_65536', 0)} at 65,536 and {count['rendered_2097152']} at 2,097,152. "
        "The banking database hash remained unchanged. [CI evidence](https://github.com/nazeeh111/Policy-Scope/actions/runs/48944056437/job/150535585618). "
        "No simulated customer conversation, banking task reward, violation count or cost per successful banking action was measured.",
    ]


def build(root=ROOT):
    models = {key: loads((root / key / "model.json").read_bytes()) for key in STUDIES}
    parts = [
        "# Policy Scope evaluation",
        "[Reproduction instructions](README.md) · [Trial records](results) · [Scoring code](report.py)",
        *headline(models, root),
        *screen(models),
        *ablations(models),
        "## Decisions, latency and cost by method",
        "All counts use the full assigned denominator. Mean in is mean rendered input tokens, counting zero for an unsent request. "
        "All means every decisive document. Unsafe yes counts incorrect permits. No support counts any definitive answer with incomplete evidence. "
        "Flips counts cases answered correctly at both revisions among those whose target changed.",
        "Costs are elapsed seconds on shared local CPU hardware. Setup includes extraction and indexing. Update charges rebuilding after each amendment. "
        "Select includes rendering and budget checks. Infer charges the measured forward pass for every arm, including exact-prompt reuse. "
        "Warm latency includes selection, updates, inference and retries. Cold cost adds setup, one model conversion and one reader startup. "
        "Inference is constrained to one answer token with Qwen3 0.6B. Local seconds are not provider charges.",
    ]
    for key, m in models.items():
        name, small, large = STUDIES[key]
        extra = [320] if key == "pilot" else []
        events = m.get("interruptions", [])
        housekeeping = f"One-time conversion {fmt(m['conversion_s'], 3)} s and startup {fmt(m['model_load_s'], 3)} s."
        if events:
            housekeeping += (
                " Each affected arm also pays "
                + ", ".join(
                    f"up to {fmt(e['upper_bound_s'], 0)} s for an interrupted attempt and {fmt(e['restart_s'], 3)} s for reopening"
                    for e in events
                )
                + ". The interruption charge is a conservative upper bound."
            )
        else:
            housekeeping += " No interrupted requests."
        parts.append(f"### {name}")
        parts.append(
            f"[Scores and intervals](results/{key}/model.json) · [Per-case records](results/{key}/model.jsonl)"
        )
        parts.append(housekeeping)
        for cap in [small, large, *extra]:
            block = m["results"][str(cap)]
            title = f"{cap:,} tokens · {block['n']} cases" + (
                " · added stress test" if cap == 320 else ""
            )
            parts.append(detail(title, *decision_rows(block)))
    parts.extend(
        [
            "## Independent byte budgets",
            "These trials count the complete canonical UTF-8 JSON request, including 32 reserved bytes. "
            "They isolate retrieval. No model is called. All is the number of cases with complete evidence.",
        ]
    )
    for study, (name, _, _) in STUDIES.items():
        study_row = []
        d = loads((root / study / "retrieval.json").read_bytes())
        for cap, block in d["results"].items():
            for arm, item in block["arms"].items():
                study_row.append(
                    [
                        cap,
                        arm,
                        item["n"],
                        pct(item["mean_recall"]),
                        item["complete_evidence"],
                        item["no_request"],
                        fmt(item["input_units"] / item["n"], 0),
                        fmt(item["p50_retrieval_ms"], 2),
                        fmt(item["p95_retrieval_ms"], 2),
                    ]
                )
        parts.append(
            detail(
                name + " · UTF-8",
                f"[Recorded summary](results/{study}/retrieval.json)",
                grid(
                    [
                        "Cap B",
                        "Method",
                        "Cases",
                        "Recall",
                        "All",
                        "No send",
                        "Mean B",
                        "p50 ms",
                        "p95 ms",
                    ],
                    study_row,
                ),
            )
        )
    parts += interruptions(models)
    parts += hosted_comparison(root)
    parts += reader_check(loads((root / "reader-check.json").read_bytes()))
    parts += lifecycle(loads((root / "lifecycle.json").read_bytes()))
    parts += banking(
        loads((root / "prospective" / "banking.json").read_bytes()),
        loads((root / "banking-host.json").read_bytes()),
    )
    parts.append(
        "The [pilot](results/pilot/banking.json) and [first expanded reader](results/expansion/banking.json) "
        "retain their original banking measurements. The table uses the final prospective reader."
    )
    return "\n\n".join(parts) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    options = parser.parse_args()
    path = HOME / "RESULTS.md"
    content = build()
    if options.check:
        if path.read_text() != content:
            raise ValueError("reported tables differ from the recorded scores")
    else:
        path.write_text(content)
