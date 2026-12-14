"""Generate the separate release report from the frozen study and banking records."""

from __future__ import annotations

import argparse

from policy_scope.provenance import loads

from .tables import HOME, ROOT, delta, fmt, grid, pct
from .title_control import check


def milliseconds(s):
    return fmt(s * 1000, 3) if s is not None else "—"


def render():
    families = check()
    matched = sum(r["identical"] for r in families)
    simple = sum(r["literal"] for r in families)
    bank = loads((ROOT / "banking-controls.json").read_bytes())
    named = loads((ROOT / "named/summary.json").read_bytes())
    small = named["results"]["1024"]
    large = named["results"]["8192"]
    pair = small["paired"]
    primary = small["arms"]["scope"]
    best = small["arms"][pair["best"]]
    results = [
        "# Policy Scope 0.2 evaluation",
        "[Protocol](NAMED.md) · [All scores](results/named/summary.json) · [Trial records](results/named/trials.ndjson) · [0.1 free-form results](RESULTS.md)",
        "## Named clauses",
        "This test asks what retrieval can do when a procedure explicitly names every dependency and the host can read its grammar exactly. "
        "A separate AI reviewer authored twelve fictional rulebooks after the [code and protocol were frozen](https://github.com/nazeeh111/Policy-Scope/commit/8bce8c60195d08160ff7c361f0fcc5a9672819c4). "
        "Three cases per rulebook use both revisions. Each method receives the same deterministic reader. The reader has no access to gold links, labels or the selection method. "
        "Missing a named section forces review, so coverage strongly influences the score. All families share the same grammar. This is a capability test under favorable assumptions.",
        f"At 1,024 bytes, the default library completed **{primary['completions']} of 72** assignments correctly with {primary['violations']} wrong definitive answers. "
        f"The strongest feasible baseline, `{pair['best']}`, completed **{best['completions']}** with {best['violations']} wrong definitive answers. "
        f"At 8,192 bytes, {large['same_as_native']} of 72 requests were identical to native context.",
        f"The completion difference was {delta(pair['completion_difference'])} percentage points. The violation difference was {delta(pair['violation_difference'])} points. "
        "Brackets are 95% percentile intervals over 10,000 whole-rulebook resamples, with baseline reselection. "
        f"The original completion criterion {'passed' if pair['completion_gate'] else 'failed'} and the cost criterion {'passed' if pair['cost_gate'] else 'failed'} in this setting. "
        "A zero observed violation rate cannot rule out errors in a new rulebook. No free-form model claim follows from this test.",
        "All counts use 72 assignments per arm. All evidence requires the entire decisive set. Deferred includes missing facts, insufficient space and incomplete evidence. "
        "Right ask counts an appropriate request for a missing fact. p50 and p95 are warm milliseconds per assignment. Cold and warm costs are milliseconds per correct definite completion with failed attempts included. "
        "Cold includes extraction and initial indexing. Both include rebuilding on amendment, rendering and reading. There were no retries or API calls. A dash means there were no correct completions. "
        "The recorded JSON includes the separate setup, update and reading times. The shared timing field `inference_s` measures the deterministic reader here.",
    ]
    for cap, group in named["results"].items():
        rows = []
        for k, a in group["arms"].items():
            rows.append(
                [
                    k,
                    pct(a["mean_recall"]),
                    a["complete_evidence"],
                    a["completions"],
                    a["violations"],
                    a["deferrals"],
                    a["appropriate_asks"],
                    a["no_request"],
                    *[fmt(x, 3) for x in a["warm_ms"]],
                    milliseconds(a["cold_per_completion_s"]),
                    milliseconds(a["warm_per_completion_s"]),
                ]
            )
        results += [
            f"### {int(cap):,} bytes including reserve",
            grid(
                [
                    "Method",
                    "Recall",
                    "All evidence",
                    "Correct",
                    "Violations",
                    "Deferred",
                    "Right ask",
                    "No send",
                    "p50",
                    "p95",
                    "Cold",
                    "Warm",
                ],
                rows,
            ),
        ]
    edge = small["arms"]["inferred"]
    results += [
        "## Fixed entry and enforcement",
        "The three diagnostic methods use the same known entry, request budget, reader and enforcement. Only the link source changes. "
        f"The inferred method matched {edge['edge_hits']} of {edge['edge_expected']} directed typed edges with {edge['edge_predictions']} predictions. "
        f"The completion difference versus disconnected selection was {delta(small['link_effect']['completions'])} percentage points. "
        "The supplied method receives the author's chain, making it a diagnostic upper reference.",
        "## What explains the gain?",
        f"A [post-hoc control](title_control.py) starts at the exact action heading and follows literal whole-title mentions without classifying relationships. "
        f"It produced the identical request in {matched} of 72 cases and made {simple} correct definitive decisions. "
        "This ties Policy Scope. The prespecified result demonstrates the value of following named links within this grammar. "
        "It does not establish an advantage for the more complex parser over a direct lookup. "
        "The release reader reproduced all 1,584 assignment records excluding timings after the separate fix for ambiguous negated references. "
        "This additional control was introduced after examining the measurements and is excluded from baseline selection.",
        f"The independent control verified every full request against all ten original documents with a maximum size of "
        f"{max(r['maximum_full'] for r in families):,} bytes including reserve. "
        f"The largest primary scoped request used {max(r['maximum_scoped'] for r in families):,} bytes including reserve. "
        "Each row counts correct definitive decisions among six assignments.",
        grid(
            [
                "Rulebook",
                "Scope",
                "Native",
                "Literal titles",
                "Disconnected",
                "Inferred",
                "Supplied",
            ],
            [
                [
                    r[k]
                    for k in (
                        "name",
                        "scope",
                        "native",
                        "literal",
                        "disconnected",
                        "inferred",
                        "supplied",
                    )
                ]
                for r in families
            ],
        ),
        "## Banking simulator controls",
        "The [upstream orchestrator](https://github.com/sierra-research/tau2-bench/tree/d92229001ad574251e4696545abcae1e74c3edaf) ran all 97 banking_knowledge tasks with scripted participants and isolated fixture databases. "
        "The evaluator used each task’s own reward basis and strict replay. The hold control received no expected actions and executed none. "
        "The reference control deliberately replayed the answer key. Both used the domain’s no_knowledge variant, with Policy Scope supplying evidence separately. "
        "The scenario instructions serve as a scripted opening, with embedded termination markers quoted using full-width characters. Neutral prompts switch the speaker.",
        grid(
            [
                "Script",
                "Tasks",
                "DB matches",
                "Action matches",
                "Needs judge",
                "Tool results",
                "Tool errors",
            ],
            [
                [
                    key,
                    x["simulated"],
                    f"{x['db_passed']}/{x['db_graded']}",
                    f"{x['action_passed']}/{x['action_graded']}",
                    x["ungraded_judge_required"],
                    x["tool_results"],
                    x["tool_errors"],
                ]
                for key in ("hold", "reference")
                for x in [bank[key]]
            ],
        ),
        f"The host measured {bank['reference']['reviewed']} assistant proposals including the actual arguments, domain instructions, tool schemas and completed assistant exchanges. "
        f"At 65,536 bytes including 256 reserved, {bank['reference']['rendered']} fit and {bank['reference']['no_request']} did not. "
        f"Of those that fit, {bank['reference']['flagged_rendered']} had unresolved issues. The reference script continued regardless so that the grader could be checked. "
        "These are calibration controls only. One task also requires a language-model judge and received no score. No autonomous banking reward was established. "
        "The earlier [BM25 search and retrieval comparison](RESULTS.md) measures a different request. "
        "See the [aggregate counts](results/banking-controls.json) and [simulation harness](tau_simulation.py).",
        "An [intermediate build](https://github.com/nazeeh111/Policy-Scope/actions/runs/49223373423/job/151429921177) "
        "rendered only 316 of 853 reference proposals. Negative clauses could connect every section sharing a heading. "
        "The [corrected run](https://github.com/nazeeh111/Policy-Scope/actions/runs/49224361251/job/151433095489) "
        "preserved the unresolved reference without connecting all its siblings. Many requests still exceed the cap.",
        "## Reproduce",
        "Follow the [environment and upstream checkout instructions](README.md), then run the checks below. Use a new directory to repeat timings.",
        "```sh\npython -m benchmarks.named --check\npython -m benchmarks.named --output work/new-named\npython -m benchmarks.followup --check\npython -B -m benchmarks.tau_simulation work/tau work/controls.json\ncmp work/controls.json benchmarks/results/banking-controls.json\n```",
    ]
    return "\n\n".join(results) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    doc = HOME / "FOLLOWUP.md"
    content = render()
    if parser.parse_args().check:
        if doc.read_text() != content:
            raise ValueError("follow-up report differs")
    else:
        doc.write_text(content)
