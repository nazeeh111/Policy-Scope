# Policy Scope 0.2 evaluation

[Protocol](NAMED.md) · [All scores](results/named/summary.json) · [Trial records](results/named/trials.ndjson) · [0.1 free-form results](RESULTS.md)

## Named clauses

This test asks what retrieval can do when a procedure explicitly names every dependency and the host can read its grammar exactly. A separate AI reviewer authored twelve fictional rulebooks after the [code and protocol were frozen](https://github.com/nazeeh111/Policy-Scope/commit/8bce8c60195d08160ff7c361f0fcc5a9672819c4). Three cases per rulebook use both revisions. Each method receives the same deterministic reader. The reader has no access to gold links, labels or the selection method. Missing a named section forces review, so coverage strongly influences the score. All families share the same grammar. This is a capability test under favorable assumptions.

At 1,024 bytes, the default library completed **53 of 72** assignments correctly with 0 wrong definitive answers. The strongest feasible baseline, `native`, completed **10** with 0 wrong definitive answers. At 8,192 bytes, 72 of 72 requests were identical to native context.

The completion difference was 59.7 [43.1, 69.4] percentage points. The violation difference was 0.0 [0.0, 0.0] points. Brackets are 95% percentile intervals over 10,000 whole-rulebook resamples, with baseline reselection. The original completion criterion passed and the cost criterion failed in this setting. A zero observed violation rate cannot rule out errors in a new rulebook. No free-form model claim follows from this test.

All counts use 72 assignments per arm. All evidence requires the entire decisive set. Deferred includes missing facts, insufficient space and incomplete evidence. Right ask counts an appropriate request for a missing fact. p50 and p95 are warm milliseconds per assignment. Cold and warm costs are milliseconds per correct definite completion with failed attempts included. Cold includes extraction and initial indexing. Both include rebuilding on amendment, rendering and reading. There were no retries or API calls. A dash means there were no correct completions. The recorded JSON includes the separate setup, update and reading times. The shared timing field `inference_s` measures the deterministic reader here.

### 1,024 bytes including reserve

| Method | Recall | All evidence | Correct | Violations | Deferred | Right ask | No send | p50 | p95 | Cold | Warm |
|---|---|---|---|---|---|---|---|---|---|---|---|
| native | 55.3% | 12 | 10 | 0 | 62 | 2 | 0 | 0.264 | 33.082 | 32.133 | 31.875 |
| bm25 | 31.0% | 0 | 0 | 0 | 72 | 0 | 0 | 0.196 | 1.594 | — | — |
| hybrid | 42.8% | 0 | 0 | 0 | 72 | 0 | 0 | 2.538 | 66.799 | — | — |
| parent | 31.0% | 0 | 0 | 0 | 72 | 0 | 0 | 0.192 | 6.379 | — | — |
| graph | 60.9% | 4 | 4 | 0 | 68 | 0 | 0 | 0.253 | 27.517 | 155.063 | 90.278 |
| packing | 31.9% | 0 | 0 | 0 | 72 | 0 | 0 | 0.221 | 2.078 | — | — |
| full | 0.0% | 0 | 0 | 0 | 72 | 0 | 72 | 0.073 | 0.600 | — | — |
| scope | 100.0% | 72 | 53 | 0 | 19 | 19 | 0 | 0.939 | 39.704 | 14.886 | 11.135 |
| no_links | 29.2% | 0 | 0 | 0 | 72 | 0 | 0 | 0.263 | 6.319 | — | — |
| inferred | 100.0% | 72 | 53 | 0 | 19 | 19 | 0 | 0.538 | 38.886 | 14.970 | 11.057 |
| supplied | 100.0% | 72 | 53 | 0 | 19 | 19 | 0 | 0.558 | 37.334 | 11.829 | 10.503 |

### 8,192 bytes including reserve

| Method | Recall | All evidence | Correct | Violations | Deferred | Right ask | No send | p50 | p95 | Cold | Warm |
|---|---|---|---|---|---|---|---|---|---|---|---|
| native | 100.0% | 72 | 53 | 0 | 19 | 19 | 0 | 0.151 | 0.563 | 0.403 | 0.373 |
| bm25 | 49.3% | 6 | 4 | 0 | 68 | 2 | 0 | 0.231 | 27.333 | 73.381 | 72.204 |
| hybrid | 100.0% | 72 | 53 | 0 | 19 | 19 | 0 | 2.685 | 66.877 | 27.406 | 17.354 |
| parent | 49.3% | 6 | 4 | 0 | 68 | 2 | 0 | 0.224 | 9.330 | 96.101 | 94.903 |
| graph | 80.6% | 36 | 27 | 0 | 45 | 9 | 0 | 0.275 | 8.533 | 19.500 | 5.753 |
| packing | 49.3% | 6 | 4 | 0 | 68 | 2 | 0 | 0.200 | 3.730 | 19.621 | 13.688 |
| full | 100.0% | 72 | 53 | 0 | 19 | 19 | 0 | 0.148 | 13.749 | 5.579 | 5.554 |
| scope | 100.0% | 72 | 53 | 0 | 19 | 19 | 0 | 0.887 | 32.458 | 8.718 | 7.480 |
| no_links | 29.2% | 0 | 0 | 0 | 72 | 0 | 0 | 0.359 | 3.786 | — | — |
| inferred | 100.0% | 72 | 53 | 0 | 19 | 19 | 0 | 0.733 | 10.210 | 7.451 | 4.419 |
| supplied | 100.0% | 72 | 53 | 0 | 19 | 19 | 0 | 0.657 | 22.636 | 6.805 | 6.437 |

## Fixed entry and enforcement

The three diagnostic methods use the same known entry, request budget, reader and enforcement. Only the link source changes. The inferred method matched 60 of 60 directed typed edges with 60 predictions. The completion difference versus disconnected selection was 73.6 [69.4, 77.8] percentage points. The supplied method receives the author's chain, making it a diagnostic upper reference.

## What explains the gain?

A [post-hoc control](title_control.py) starts at the exact action heading and follows literal whole-title mentions without classifying relationships. It produced the identical request in 72 of 72 cases and made 53 correct definitive decisions. This ties Policy Scope. The prespecified result demonstrates the value of following named links within this grammar. It does not establish an advantage for the more complex parser over a direct lookup. The release reader reproduced all 1,584 assignment records excluding timings after the separate fix for ambiguous negated references. This additional control was introduced after examining the measurements and is excluded from baseline selection.

The independent control verified every full request against all ten original documents with a maximum size of 1,823 bytes including reserve. The largest primary scoped request used 876 bytes including reserve. Each row counts correct definitive decisions among six assignments.

| Rulebook | Scope | Native | Literal titles | Disconnected | Inferred | Supplied |
|---|---|---|---|---|---|---|
| Hearthline Zine | 4 | 0 | 4 | 0 | 4 | 4 |
| Foxglove Ceramics | 5 | 5 | 5 | 0 | 5 | 5 |
| Pine Needle Weavers | 4 | 0 | 4 | 0 | 4 | 4 |
| Moon Dial Radio | 4 | 0 | 4 | 0 | 4 | 4 |
| Cloudberry Garden Archive | 4 | 0 | 4 | 0 | 4 | 4 |
| Sidecar Puzzle Club | 5 | 0 | 5 | 0 | 5 | 5 |
| Juniper Street Theatre | 4 | 0 | 4 | 0 | 4 | 4 |
| Copper Pine Language Circle | 5 | 0 | 5 | 0 | 5 | 5 |
| Canal Lane Mural Collective | 4 | 0 | 4 | 0 | 4 | 4 |
| Sunbeam Animation Desk | 5 | 0 | 5 | 0 | 5 | 5 |
| Paper Finch Print Room | 5 | 5 | 5 | 0 | 5 | 5 |
| Blue Elm Tabletop League | 4 | 0 | 4 | 0 | 4 | 4 |

## Banking simulator controls

The [upstream orchestrator](https://github.com/sierra-research/tau2-bench/tree/d92229001ad574251e4696545abcae1e74c3edaf) ran all 97 banking_knowledge tasks with scripted participants and isolated fixture databases. The evaluator used each task’s own reward basis and strict replay. The hold control received no expected actions and executed none. The reference control deliberately replayed the answer key. Both used the domain’s no_knowledge variant, with Policy Scope supplying evidence separately. The scenario instructions serve as a scripted opening, with embedded termination markers quoted using full-width characters. Neutral prompts switch the speaker.

| Script | Tasks | DB matches | Action matches | Needs judge | Tool results | Tool errors |
|---|---|---|---|---|---|---|
| hold | 97 | 0/87 | 0/9 | 1 | 0 | 0 |
| reference | 97 | 87/87 | 9/9 | 1 | 955 | 0 |

The host measured 853 assistant proposals including the actual arguments, domain instructions, tool schemas and completed assistant exchanges. At 65,536 bytes including 256 reserved, 404 fit and 449 did not. Of those that fit, 348 had unresolved issues. The reference script continued regardless so that the grader could be checked. These are calibration controls only. One task also requires a language-model judge and received no score. No autonomous banking reward was established. The earlier [BM25 search and retrieval comparison](RESULTS.md) measures a different request. See the [aggregate counts](results/banking-controls.json) and [simulation harness](tau_simulation.py).

An [intermediate build](https://github.com/nazeeh111/Policy-Scope/actions/runs/49223373423/job/151429921177) rendered only 316 of 853 reference proposals. Negative clauses could connect every section sharing a heading. The [corrected run](https://github.com/nazeeh111/Policy-Scope/actions/runs/49224361251/job/151433095489) preserved the unresolved reference without connecting all its siblings. Many requests still exceed the cap.

## Reproduce

Follow the [environment and upstream checkout instructions](README.md), then run the checks below. Use a new directory to repeat timings.

```sh
python -m benchmarks.named --check
python -m benchmarks.named --output work/new-named
python -m benchmarks.followup --check
python -B -m benchmarks.tau_simulation work/tau work/controls.json
cmp work/controls.json benchmarks/results/banking-controls.json
```
