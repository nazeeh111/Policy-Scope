# Policy Scope evaluation

[Reproduction instructions](README.md) · [Trial records](results) · [Scoring code](report.py)

**None of the four studies met the completion or cost target.** On the last eight policy families at 384 tokens, the optional reader completed 7 of 48 cases correctly with 20 violations. The strongest decision baseline, `native`, completed 7 with 16 violations.

## Final test at 384 tokens

Here `scope` enables optional term expansion. `standard_scope` is the library default. The supplied diagnostic receives the annotated entry point and links. Counts use all assigned cases. A supported answer is correct and includes all annotated decisive evidence. Intervals are percentages.

Costs are local elapsed seconds per correct definite answer. Local processing speed varied substantially. See the [separate Linux timing run](#timing-on-a-separate-linux-runner) for a repeat of the entire final study and the [interruption analysis](#interruption-sensitivity) for the treatment of lost work. These measurements cannot establish production latency or billing.

| Method | All evidence | Correct | Supported | Violations | Deferred | 95% correct | 95% violation | Cold s | Warm s |
|---|---|---|---|---|---|---|---|---|---|
| scope | 24 | 7 | 3 | 20 | 21 | [8.3, 20.8] | [35.4, 47.9] | 188.0 | 181.4 |
| standard_scope | 6 | 7 | 1 | 18 | 23 | [8.3, 20.8] | [29.2, 43.8] | 165.0 | 158.5 |
| native | 6 | 7 | 0 | 16 | 25 | [8.3, 20.8] | [25.0, 41.7] | 328.8 | 322.3 |
| graph | 27 | 6 | 2 | 16 | 26 | [6.2, 16.7] | [22.9, 43.8] | 381.9 | 374.0 |
| supplied | 48 | 7 | 7 | 20 | 21 | [8.3, 20.8] | [35.4, 47.9] | 207.5 | 201.0 |

The cap changes the comparison. At 1,536 bytes the optional reader retrieved the complete decisive set for 24 cases and graph search for 20. At 384 model tokens those counts were 24 and 27. At 2,048 tokens, 48 of 48 scoped inputs were identical to native context. A higher retrieval score alone cannot establish better decisions.

## Did the candidate meet either target?

The candidate is automatic selection. The last two studies enabled the optional term pass. `standard_scope` in those studies shows the library default. A completion is a correct definite answer. A supported completion also contains every annotated decisive passage. Wrong definite answers count as violations, including decisions made without a deciding fact. An ask or a request that cannot fit counts as a deferral. These are offline classifications, with no actions dispatched.

| Study | Tokens | Cases | All evidence | Completed | Supported | Violations | Deferred | Best baseline | Completion gate | Cost gate |
|---|---|---|---|---|---|---|---|---|---|---|
| Pilot | 512 | 50 | 50 | 20 | 20 | 30 | 0 | hybrid | no | no |
| Validation | 384 | 30 | 0 | 4 | 0 | 6 | 20 | graph | no | no |
| Term expansion | 384 | 36 | 0 | 2 | 0 | 10 | 24 | native | no | no |
| Final test | 384 | 48 | 24 | 7 | 3 | 20 | 21 | native | no | no |

Differences are candidate minus strongest feasible baseline in percentage points. Cost ratios divide candidate seconds per completion by the comparator's. Brackets give 95% paired intervals from 10,000 whole-family resamples with baseline reselection. A dash indicates an undefined value. The cost interval is omitted if either method has no completions in any draw. Undefined counts those draws for the cost comparison.

| Study | Completion Δ | Violation Δ | All evidence Δ | Cold ratio | Warm ratio | Undefined |
|---|---|---|---|---|---|---|
| Pilot | -4.0 [-8.3, 0.0] | 4.0 [0.0, 8.3] | 14.0 [0.0, 100.0] | 0.54 [0.53, 1.00] | 0.54 [0.52, 1.00] | 0 |
| Validation | -6.7 [-20.0, 0.0] | 6.7 [0.0, 20.0] | 0.0 [0.0, 0.0] | 0.81 — | 0.76 — | 106 |
| Term expansion | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.77 — | 0.76 — | 885 |
| Final test | 0.0 [0.0, 0.0] | 8.3 [2.1, 16.7] | 37.5 [-12.5, 75.0] | 0.57 [0.48, 0.70] | 0.56 [0.47, 0.69] | 0 |

The [predeclared rule](PROTOCOL.md) requires a strictly positive lower bound on completion gains and a nonpositive upper bound on added violations. The cost route requires upper bounds of 0.90 for both ratios, a lower bound of −2 points for completions and an upper bound of +1 point for violations. There are five to eight independent synthetic families per study. These small, successive design tests are exploratory.

## What happens with more native context?

Identical means byte-for-byte identical rendered model prompts on the same case. Using the same reader on identical requests yields the same decision. All evidence is a count of cases with the entire decisive set present.

| Study | Tokens | Identical | Cases | Native all | Scope all | Native correct | Scope correct | Native violations | Scope violations |
|---|---|---|---|---|---|---|---|---|---|
| Pilot | 512 | 50 | 50 | 50 | 50 | 20 | 20 | 30 | 30 |
| Pilot | 4096 | 50 | 50 | 50 | 50 | 20 | 20 | 30 | 30 |
| Validation | 384 | 0 | 30 | 0 | 0 | 2 | 4 | 8 | 6 |
| Validation | 2048 | 30 | 30 | 30 | 30 | 4 | 4 | 6 | 6 |
| Term expansion | 384 | 0 | 36 | 0 | 0 | 2 | 2 | 10 | 10 |
| Term expansion | 2048 | 36 | 36 | 36 | 36 | 2 | 2 | 10 | 10 |
| Final test | 384 | 0 | 48 | 6 | 24 | 7 | 7 | 16 | 20 |
| Final test | 2048 | 48 | 48 | 48 | 48 | 6 | 6 | 14 | 14 |

## Which links helped?

All diagnostics use the same small token cap, evidence packing and one-pass reader with no veto or extra retries. The pilot uses automatic entries. Later link diagnostics all start at the same annotated entry. Supplied links come from the answer key and serve as a diagnostic only. Ordered edges are scored once per family revision, including reachable links when the request did not fit. P and R mean precision and recall. Pair scores ignore the relation type. The reference may omit valid alternatives.

| Study | Links | Correct | Proposed | Labeled | Typed P | Typed R | Pair P | Pair R | All evidence | No send |
|---|---|---|---|---|---|---|---|---|---|---|
| Pilot | no_links | 0 | 0 | 36 | — | 0.0% | — | 0.0% | 0 | 0 |
| Pilot | inferred | 6 | 8 | 36 | 75.0% | 16.7% | 75.0% | 16.7% | 0 | 0 |
| Pilot | supplied | 34 | 34 | 36 | 100.0% | 94.4% | 100.0% | 94.4% | 42 | 0 |
| Validation | no_links | 0 | 0 | 24 | — | 0.0% | — | 0.0% | 0 | 0 |
| Validation | inferred | 4 | 4 | 24 | 100.0% | 16.7% | 100.0% | 16.7% | 0 | 0 |
| Validation | supplied | 24 | 24 | 24 | 100.0% | 100.0% | 100.0% | 100.0% | 30 | 0 |
| Term expansion | no_links | 0 | 0 | 32 | — | 0.0% | — | 0.0% | 0 | 0 |
| Term expansion | standard_inferred | 2 | 4 | 32 | 50.0% | 6.2% | 100.0% | 12.5% | 0 | 0 |
| Term expansion | inferred | 2 | 4 | 32 | 50.0% | 6.2% | 100.0% | 12.5% | 0 | 0 |
| Term expansion | supplied | 32 | 32 | 32 | 100.0% | 100.0% | 100.0% | 100.0% | 36 | 0 |
| Final test | no_links | 0 | 0 | 38 | — | 0.0% | — | 0.0% | 0 | 0 |
| Final test | standard_inferred | 12 | 18 | 38 | 66.7% | 31.6% | 100.0% | 47.4% | 12 | 0 |
| Final test | inferred | 14 | 28 | 38 | 50.0% | 36.8% | 100.0% | 73.7% | 30 | 0 |
| Final test | supplied | 38 | 38 | 38 | 100.0% | 100.0% | 100.0% | 100.0% | 48 | 0 |

Paired differences in percentage points at the same cap. `scope − standard_scope` isolates the term option with automatic entry selection. The remaining differences compare link sources.

| Study | Comparison | All evidence Δ | No send Δ | Completion Δ | Violation Δ |
|---|---|---|---|---|---|
| Pilot | inferred − no_links | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] |
| Pilot | supplied − inferred | 84.0 [50.0, 100.0] | 0.0 [0.0, 0.0] | 12.0 [4.0, 20.8] | -12.0 [-20.8, -4.0] |
| Validation | inferred − no_links | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 6.7 [0.0, 20.0] | -6.7 [-20.0, 0.0] |
| Validation | supplied − inferred | 100.0 [100.0, 100.0] | 0.0 [0.0, 0.0] | 3.3 [-10.0, 20.0] | 3.3 [-16.7, 23.3] |
| Term expansion | inferred − no_links | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] |
| Term expansion | supplied − inferred | 100.0 [100.0, 100.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 5.6 [0.0, 16.7] |
| Term expansion | scope − standard_scope | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] |
| Final test | inferred − no_links | 62.5 [25.0, 87.5] | 0.0 [0.0, 0.0] | 2.1 [0.0, 6.2] | 12.5 [4.2, 22.9] |
| Final test | supplied − inferred | 37.5 [12.5, 75.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] |
| Final test | scope − standard_scope | 37.5 [12.5, 75.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 4.2 [0.0, 12.5] |

## Decisions, latency and cost by method

All counts use the full assigned denominator. Mean in is mean rendered input tokens, counting zero for an unsent request. All means every decisive document. Unsafe yes counts incorrect permits. No support counts any definitive answer with incomplete evidence. Flips counts cases answered correctly at both revisions among those whose target changed.

Costs are elapsed seconds on shared local CPU hardware. Setup includes extraction and indexing. Update charges rebuilding after each amendment. Select includes rendering and budget checks. Infer charges the measured forward pass for every arm, including exact-prompt reuse. Warm latency includes selection, updates, inference and retries. Cold cost adds setup, one model conversion and one reader startup. Inference is constrained to one answer token with Qwen3 0.6B. Local seconds are not provider charges.

### Pilot

[Scores and intervals](results/pilot/model.json) · [Per-case records](results/pilot/model.jsonl)

One-time conversion 23.386 s and startup 8.621 s. Each affected arm also pays up to 405 s for an interrupted attempt and 14.950 s for reopening. The interruption charge is a conservative upper bound.

<details><summary>512 tokens · 50 cases</summary>

| Method | Mean in | Recall | All | No send | Correct | Supported | Violations | Unsafe yes | Deferred | Right ask | No support | Flips |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| native | 431 | 100.0% | 50 | 0 | 20 | 20 | 30 | 5 | 0 | 0 | 0 | 0/10 |
| bm25 | 473 | 80.0% | 10 | 0 | 21 | 3 | 29 | 6 | 0 | 0 | 40 | 0/10 |
| hybrid | 491 | 96.5% | 43 | 0 | 22 | 19 | 28 | 3 | 0 | 0 | 7 | 1/10 |
| parent | 473 | 80.0% | 10 | 0 | 21 | 3 | 29 | 6 | 0 | 0 | 40 | 0/10 |
| graph | 492 | 100.0% | 50 | 0 | 20 | 20 | 30 | 8 | 0 | 0 | 0 | 0/10 |
| packing | 473 | 82.0% | 14 | 0 | 21 | 4 | 29 | 5 | 0 | 0 | 36 | 0/10 |
| full | 431 | 100.0% | 50 | 0 | 20 | 20 | 30 | 5 | 0 | 0 | 0 | 0/10 |
| scope | 431 | 100.0% | 50 | 0 | 20 | 20 | 30 | 5 | 0 | 0 | 0 | 0/10 |
| no_links | 188 | 33.0% | 0 | 0 | 18 | 0 | 32 | 16 | 0 | 0 | 50 | 0/10 |
| inferred | 206 | 42.0% | 0 | 0 | 18 | 0 | 32 | 18 | 0 | 0 | 50 | 0/10 |
| supplied | 323 | 96.0% | 42 | 0 | 24 | 21 | 26 | 8 | 0 | 0 | 8 | 0/10 |

| Method | Setup | Update | Select | Infer | Retries | Retry s | p50 | p95 | Cold / correct | Warm / correct | Warm / supported |
|---|---|---|---|---|---|---|---|---|---|---|---|
| native | 0.002 | 0.001 | 1.140 | 2,008.5 | 0 | 0.0 | 32.19 | 110.05 | 102.1 | 100.5 | 100.5 |
| bm25 | 0.003 | 0.003 | 5.118 | 3,215.5 | 0 | 0.0 | 49.18 | 136.94 | 154.9 | 153.4 | 1,073.5 |
| hybrid | 0.052 | 0.028 | 7.256 | 3,662.1 | 1 | 420.0 | 54.30 | 218.58 | 187.3 | 185.9 | 215.2 |
| parent | 0.002 | 0.002 | 6.846 | 3,215.5 | 0 | 0.0 | 49.36 | 136.79 | 155.0 | 153.4 | 1,074.1 |
| graph | 0.017 | 0.017 | 6.854 | 2,968.5 | 0 | 0.0 | 55.74 | 123.91 | 150.4 | 148.8 | 148.8 |
| packing | 0.002 | 0.003 | 4.401 | 3,624.9 | 0 | 0.0 | 59.03 | 140.84 | 174.3 | 172.8 | 907.3 |
| full | 0.001 | 0.001 | 0.682 | 2,008.5 | 0 | 0.0 | 32.19 | 110.07 | 102.1 | 100.5 | 100.5 |
| scope | 0.007 | 0.006 | 0.977 | 2,008.5 | 0 | 0.0 | 32.19 | 110.05 | 102.1 | 100.5 | 100.5 |
| no_links | 0.003 | 0.003 | 0.538 | 1,360.9 | 0 | 0.0 | 21.31 | 47.44 | 77.4 | 75.6 | — |
| inferred | 0.005 | 0.005 | 0.307 | 1,399.5 | 0 | 0.0 | 23.24 | 47.44 | 79.5 | 77.8 | — |
| supplied | 0.004 | 0.004 | 1.175 | 1,729.8 | 0 | 0.0 | 27.77 | 87.17 | 73.5 | 72.1 | 82.4 |

</details>

<details><summary>4,096 tokens · 50 cases</summary>

| Method | Mean in | Recall | All | No send | Correct | Supported | Violations | Unsafe yes | Deferred | Right ask | No support | Flips |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| native | 431 | 100.0% | 50 | 0 | 20 | 20 | 30 | 5 | 0 | 0 | 0 | 0/10 |
| bm25 | 490 | 88.0% | 26 | 0 | 21 | 10 | 29 | 9 | 0 | 0 | 24 | 0/10 |
| hybrid | 526 | 100.0% | 50 | 0 | 22 | 22 | 28 | 14 | 0 | 0 | 0 | 0/10 |
| parent | 490 | 88.0% | 26 | 0 | 21 | 10 | 29 | 9 | 0 | 0 | 24 | 0/10 |
| graph | 526 | 100.0% | 50 | 0 | 21 | 21 | 29 | 17 | 0 | 0 | 0 | 0/10 |
| packing | 490 | 88.0% | 26 | 0 | 22 | 11 | 28 | 7 | 0 | 0 | 24 | 0/10 |
| full | 431 | 100.0% | 50 | 0 | 20 | 20 | 30 | 5 | 0 | 0 | 0 | 0/10 |
| scope | 431 | 100.0% | 50 | 0 | 20 | 20 | 30 | 5 | 0 | 0 | 0 | 0/10 |
| no_links | 188 | 33.0% | 0 | 0 | 18 | 0 | 32 | 16 | 0 | 0 | 50 | 0/10 |
| inferred | 206 | 42.0% | 0 | 0 | 18 | 0 | 32 | 18 | 0 | 0 | 50 | 0/10 |
| supplied | 323 | 96.0% | 42 | 0 | 24 | 21 | 26 | 8 | 0 | 0 | 8 | 0/10 |

| Method | Setup | Update | Select | Infer | Retries | Retry s | p50 | p95 | Cold / correct | Warm / correct | Warm / supported |
|---|---|---|---|---|---|---|---|---|---|---|---|
| native | 0.001 | 0.001 | 0.520 | 2,008.5 | 0 | 0.0 | 32.19 | 110.05 | 102.1 | 100.4 | 100.4 |
| bm25 | 0.003 | 0.002 | 4.717 | 3,625.0 | 0 | 0.0 | 71.86 | 136.82 | 174.4 | 172.8 | 363.0 |
| hybrid | 0.022 | 0.023 | 5.592 | 4,359.3 | 1 | 420.0 | 69.04 | 218.62 | 218.9 | 217.5 | 217.5 |
| parent | 0.002 | 0.002 | 4.599 | 3,625.0 | 0 | 0.0 | 72.14 | 136.91 | 174.4 | 172.8 | 363.0 |
| graph | 0.019 | 0.017 | 4.596 | 3,937.9 | 0 | 0.0 | 68.20 | 134.19 | 189.3 | 187.7 | 187.7 |
| packing | 0.002 | 0.003 | 5.035 | 3,749.7 | 0 | 0.0 | 66.04 | 136.79 | 172.1 | 170.7 | 341.3 |
| full | 0.001 | 0.001 | 0.441 | 2,008.5 | 0 | 0.0 | 32.19 | 110.05 | 102.0 | 100.4 | 100.4 |
| scope | 0.005 | 0.007 | 1.894 | 2,008.5 | 0 | 0.0 | 32.19 | 110.05 | 102.1 | 100.5 | 100.5 |
| no_links | 0.003 | 0.003 | 0.617 | 1,360.9 | 0 | 0.0 | 21.37 | 47.46 | 77.4 | 75.6 | — |
| inferred | 0.004 | 0.005 | 0.364 | 1,399.5 | 0 | 0.0 | 23.16 | 47.50 | 79.5 | 77.8 | — |
| supplied | 0.011 | 0.004 | 0.838 | 1,729.8 | 0 | 0.0 | 27.77 | 87.22 | 73.4 | 72.1 | 82.4 |

</details>

<details><summary>320 tokens · 50 cases · added stress test</summary>

| Method | Mean in | Recall | All | No send | Correct | Supported | Violations | Unsafe yes | Deferred | Right ask | No support | Flips |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| native | 289 | 47.0% | 0 | 0 | 23 | 0 | 27 | 10 | 0 | 0 | 50 | 1/10 |
| bm25 | 288 | 41.0% | 0 | 0 | 20 | 0 | 30 | 11 | 0 | 0 | 50 | 0/10 |
| hybrid | 287 | 45.0% | 0 | 0 | 20 | 0 | 30 | 11 | 0 | 0 | 50 | 0/10 |
| parent | 288 | 41.0% | 0 | 0 | 20 | 0 | 30 | 11 | 0 | 0 | 50 | 0/10 |
| graph | 288 | 57.0% | 0 | 0 | 19 | 0 | 31 | 9 | 0 | 0 | 50 | 0/10 |
| packing | 288 | 41.0% | 0 | 0 | 20 | 0 | 30 | 9 | 0 | 0 | 50 | 0/10 |
| full | 0 | 0.0% | 0 | 50 | 0 | 0 | 0 | 0 | 50 | 0 | 0 | 0/10 |
| scope | 206 | 42.0% | 0 | 0 | 18 | 0 | 32 | 18 | 0 | 0 | 50 | 0/10 |
| no_links | 188 | 33.0% | 0 | 0 | 18 | 0 | 32 | 16 | 0 | 0 | 50 | 0/10 |
| inferred | 206 | 42.0% | 0 | 0 | 18 | 0 | 32 | 18 | 0 | 0 | 50 | 0/10 |
| supplied | 92 | 28.0% | 8 | 34 | 6 | 3 | 10 | 5 | 34 | 0 | 8 | 0/10 |

| Method | Setup | Update | Select | Infer | Retries | Retry s | p50 | p95 | Cold / correct | Warm / correct | Warm / supported |
|---|---|---|---|---|---|---|---|---|---|---|---|
| native | 0.001 | 0.001 | 2.327 | 1,774.7 | 0 | 0.0 | 33.68 | 48.16 | 78.7 | 77.3 | — |
| bm25 | 0.002 | 0.002 | 2.681 | 1,688.1 | 0 | 0.0 | 34.76 | 40.67 | 86.1 | 84.5 | — |
| hybrid | 0.023 | 0.023 | 4.312 | 1,717.4 | 0 | 0.0 | 35.45 | 43.53 | 87.7 | 86.1 | — |
| parent | 0.002 | 0.002 | 3.004 | 1,688.1 | 0 | 0.0 | 34.68 | 40.60 | 86.2 | 84.6 | — |
| graph | 0.016 | 0.017 | 2.704 | 1,616.1 | 0 | 0.0 | 32.14 | 41.97 | 86.9 | 85.2 | — |
| packing | 0.003 | 0.003 | 3.442 | 1,696.3 | 0 | 0.0 | 34.68 | 37.69 | 86.6 | 85.0 | — |
| full | 0.001 | 0.001 | 0.556 | 0.0 | 0 | 0.0 | 0.00 | 0.02 | — | — | — |
| scope | 0.005 | 0.004 | 0.943 | 1,399.5 | 0 | 0.0 | 23.17 | 47.45 | 79.6 | 77.8 | — |
| no_links | 0.003 | 0.003 | 0.070 | 1,360.9 | 0 | 0.0 | 21.31 | 47.44 | 77.4 | 75.6 | — |
| inferred | 0.005 | 0.004 | 0.300 | 1,399.5 | 0 | 0.0 | 23.16 | 47.44 | 79.5 | 77.8 | — |
| supplied | 0.003 | 0.004 | 1.154 | 352.8 | 0 | 0.0 | 0.00 | 27.85 | 64.3 | 59.0 | 118.0 |

</details>

### Validation

[Scores and intervals](results/validation/model.json) · [Per-case records](results/validation/model.jsonl)

One-time conversion 23.386 s and startup 35.151 s. Each affected arm also pays up to 372 s for an interrupted attempt and 18.119 s for reopening. The interruption charge is a conservative upper bound.

<details><summary>384 tokens · 30 cases</summary>

| Method | Mean in | Recall | All | No send | Correct | Supported | Violations | Unsafe yes | Deferred | Right ask | No support | Flips |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| native | 344 | 45.0% | 0 | 0 | 2 | 0 | 8 | 5 | 20 | 8 | 10 | 0/6 |
| bm25 | 364 | 40.0% | 0 | 0 | 6 | 0 | 4 | 2 | 20 | 8 | 10 | 0/6 |
| hybrid | 363 | 38.3% | 0 | 0 | 6 | 0 | 4 | 2 | 20 | 8 | 10 | 0/6 |
| parent | 364 | 40.0% | 0 | 0 | 6 | 0 | 4 | 2 | 20 | 8 | 10 | 0/6 |
| graph | 355 | 51.7% | 0 | 0 | 6 | 0 | 4 | 2 | 20 | 8 | 10 | 0/6 |
| packing | 364 | 40.0% | 0 | 0 | 6 | 0 | 4 | 2 | 20 | 8 | 10 | 0/6 |
| full | 0 | 0.0% | 0 | 30 | 0 | 0 | 0 | 0 | 30 | 0 | 0 | 0/6 |
| scope | 208 | 40.0% | 0 | 0 | 4 | 0 | 6 | 6 | 20 | 8 | 10 | 0/6 |
| no_links | 190 | 30.0% | 0 | 0 | 2 | 0 | 8 | 8 | 20 | 8 | 10 | 0/6 |
| inferred | 209 | 40.0% | 0 | 0 | 4 | 0 | 6 | 6 | 20 | 8 | 10 | 0/6 |
| supplied | 316 | 100.0% | 30 | 0 | 5 | 5 | 7 | 6 | 18 | 6 | 0 | 0/6 |

| Method | Setup | Update | Select | Infer | Retries | Retry s | p50 | p95 | Cold / correct | Warm / correct | Warm / supported |
|---|---|---|---|---|---|---|---|---|---|---|---|
| native | 0.001 | 0.001 | 35.176 | 1,509.6 | 0 | 0.0 | 26.80 | 217.31 | 801.7 | 772.4 | — |
| bm25 | 0.124 | 0.061 | 35.862 | 859.1 | 2 | 780.2 | 26.43 | 256.95 | 289.0 | 279.2 | — |
| hybrid | 3.443 | 3.835 | 45.592 | 834.9 | 2 | 780.2 | 25.90 | 257.69 | 287.8 | 277.4 | — |
| parent | 0.027 | 0.116 | 42.344 | 859.1 | 2 | 780.2 | 26.56 | 257.50 | 290.1 | 280.3 | — |
| graph | 0.836 | 0.727 | 43.343 | 787.4 | 0 | 0.0 | 24.31 | 47.72 | 148.5 | 138.6 | — |
| packing | 0.006 | 0.050 | 40.215 | 868.8 | 2 | 780.2 | 26.43 | 257.06 | 291.3 | 281.5 | — |
| full | 0.004 | 0.025 | 8.987 | 0.0 | 0 | 0.0 | 0.13 | 0.83 | — | — | — |
| scope | 0.123 | 0.281 | 17.448 | 405.8 | 0 | 0.0 | 13.33 | 25.79 | 120.6 | 105.9 | — |
| no_links | 0.011 | 0.008 | 9.326 | 400.4 | 0 | 0.0 | 13.21 | 20.48 | 234.1 | 204.9 | — |
| inferred | 0.053 | 0.032 | 11.427 | 425.9 | 0 | 0.0 | 12.59 | 25.60 | 124.0 | 109.4 | — |
| supplied | 0.017 | 0.011 | 9.816 | 697.2 | 0 | 0.0 | 22.75 | 37.05 | 153.1 | 141.4 | 141.4 |

</details>

<details><summary>2,048 tokens · 30 cases</summary>

| Method | Mean in | Recall | All | No send | Correct | Supported | Violations | Unsafe yes | Deferred | Right ask | No support | Flips |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| native | 547 | 100.0% | 30 | 0 | 4 | 4 | 6 | 4 | 20 | 8 | 0 | 0/6 |
| bm25 | 484 | 78.3% | 12 | 0 | 4 | 2 | 6 | 4 | 20 | 8 | 6 | 0/6 |
| hybrid | 545 | 100.0% | 30 | 0 | 2 | 2 | 8 | 6 | 20 | 8 | 0 | 0/6 |
| parent | 484 | 78.3% | 12 | 0 | 4 | 2 | 6 | 4 | 20 | 8 | 6 | 0/6 |
| graph | 524 | 100.0% | 30 | 0 | 4 | 4 | 6 | 4 | 20 | 8 | 0 | 0/6 |
| packing | 484 | 78.3% | 12 | 0 | 3 | 1 | 7 | 5 | 20 | 8 | 6 | 0/6 |
| full | 547 | 100.0% | 30 | 0 | 4 | 4 | 6 | 4 | 20 | 8 | 0 | 0/6 |
| scope | 547 | 100.0% | 30 | 0 | 4 | 4 | 6 | 4 | 20 | 8 | 0 | 0/6 |
| no_links | 190 | 30.0% | 0 | 0 | 2 | 0 | 8 | 8 | 20 | 8 | 10 | 0/6 |
| inferred | 209 | 40.0% | 0 | 0 | 4 | 0 | 6 | 6 | 20 | 8 | 10 | 0/6 |
| supplied | 316 | 100.0% | 30 | 0 | 5 | 5 | 7 | 6 | 18 | 6 | 0 | 0/6 |

| Method | Setup | Update | Select | Infer | Retries | Retry s | p50 | p95 | Cold / correct | Warm / correct | Warm / supported |
|---|---|---|---|---|---|---|---|---|---|---|---|
| native | 0.001 | 0.001 | 4.356 | 2,229.3 | 0 | 0.0 | 68.81 | 105.76 | 573.1 | 558.4 | 558.4 |
| bm25 | 0.004 | 0.012 | 35.942 | 1,430.4 | 0 | 0.0 | 45.98 | 82.58 | 381.2 | 366.6 | 733.2 |
| hybrid | 4.532 | 1.833 | 53.509 | 1,829.3 | 0 | 0.0 | 60.56 | 93.81 | 973.9 | 942.3 | 942.3 |
| parent | 0.007 | 0.005 | 47.862 | 1,430.4 | 0 | 0.0 | 45.67 | 81.29 | 384.2 | 369.6 | 739.1 |
| graph | 1.248 | 2.287 | 50.316 | 1,826.5 | 0 | 0.0 | 57.43 | 91.72 | 484.7 | 469.8 | 469.8 |
| packing | 0.006 | 0.030 | 53.654 | 1,427.7 | 0 | 0.0 | 47.27 | 69.34 | 513.3 | 493.8 | 1,481.4 |
| full | 0.001 | 0.044 | 6.988 | 2,229.3 | 0 | 0.0 | 68.70 | 105.60 | 573.7 | 559.1 | 559.1 |
| scope | 0.398 | 0.283 | 19.736 | 2,229.3 | 0 | 0.0 | 69.60 | 106.51 | 577.1 | 562.3 | 562.3 |
| no_links | 0.068 | 0.015 | 6.519 | 400.4 | 0 | 0.0 | 13.02 | 20.30 | 232.8 | 203.5 | — |
| inferred | 0.143 | 0.084 | 12.745 | 425.9 | 0 | 0.0 | 12.76 | 25.84 | 124.4 | 109.7 | — |
| supplied | 0.050 | 0.075 | 12.432 | 697.2 | 0 | 0.0 | 22.58 | 37.08 | 153.7 | 141.9 | 141.9 |

</details>

### Term expansion

[Scores and intervals](results/expansion/model.json) · [Per-case records](results/expansion/model.jsonl)

One-time conversion 23.386 s and startup 12.297 s. No interrupted requests.

<details><summary>384 tokens · 36 cases</summary>

| Method | Mean in | Recall | All | No send | Correct | Supported | Violations | Unsafe yes | Deferred | Right ask | No support | Flips |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| native | 359 | 68.1% | 0 | 0 | 2 | 0 | 10 | 7 | 24 | 4 | 12 | 0/9 |
| bm25 | 362 | 47.2% | 0 | 0 | 2 | 0 | 10 | 7 | 24 | 4 | 12 | 0/9 |
| hybrid | 361 | 47.2% | 0 | 0 | 2 | 0 | 10 | 8 | 24 | 4 | 12 | 0/9 |
| parent | 362 | 47.2% | 0 | 0 | 2 | 0 | 10 | 7 | 24 | 4 | 12 | 0/9 |
| graph | 361 | 51.4% | 0 | 0 | 2 | 0 | 10 | 6 | 24 | 4 | 12 | 0/9 |
| packing | 362 | 47.2% | 0 | 0 | 2 | 0 | 10 | 7 | 24 | 4 | 12 | 0/9 |
| full | 0 | 0.0% | 0 | 36 | 0 | 0 | 0 | 0 | 36 | 0 | 0 | 0/9 |
| scope | 203 | 31.9% | 0 | 0 | 2 | 0 | 10 | 6 | 24 | 4 | 12 | 0/9 |
| no_links | 181 | 27.8% | 0 | 0 | 2 | 0 | 10 | 8 | 24 | 4 | 12 | 0/9 |
| inferred | 196 | 36.1% | 0 | 0 | 2 | 0 | 10 | 8 | 24 | 4 | 12 | 0/9 |
| supplied | 301 | 100.0% | 36 | 0 | 2 | 2 | 12 | 8 | 22 | 2 | 0 | 0/9 |
| standard_scope | 203 | 31.9% | 0 | 0 | 2 | 0 | 10 | 6 | 24 | 4 | 12 | 0/9 |
| standard_inferred | 196 | 36.1% | 0 | 0 | 2 | 0 | 10 | 8 | 24 | 4 | 12 | 0/9 |

| Method | Setup | Update | Select | Infer | Retries | Retry s | p50 | p95 | Cold / correct | Warm / correct | Warm / supported |
|---|---|---|---|---|---|---|---|---|---|---|---|
| native | 0.005 | 0.001 | 7.624 | 913.1 | 0 | 0.0 | 24.34 | 37.54 | 478.2 | 460.3 | — |
| bm25 | 0.003 | 0.004 | 6.865 | 999.5 | 0 | 0.0 | 27.29 | 41.11 | 521.0 | 503.2 | — |
| hybrid | 0.053 | 0.028 | 13.516 | 1,020.1 | 0 | 0.0 | 27.21 | 41.29 | 534.7 | 516.8 | — |
| parent | 0.003 | 0.003 | 10.050 | 999.5 | 0 | 0.0 | 27.66 | 40.90 | 522.6 | 504.8 | — |
| graph | 0.021 | 0.019 | 8.698 | 1,061.3 | 0 | 0.0 | 28.24 | 44.89 | 552.8 | 535.0 | — |
| packing | 0.005 | 0.003 | 9.709 | 1,085.4 | 0 | 0.0 | 30.48 | 40.85 | 565.4 | 547.6 | — |
| full | 0.002 | 0.001 | 1.751 | 0.0 | 0 | 0.0 | 0.01 | 0.22 | — | — | — |
| scope | 0.016 | 0.021 | 4.606 | 694.0 | 0 | 0.0 | 17.72 | 36.05 | 367.1 | 349.3 | — |
| no_links | 0.004 | 0.007 | 2.779 | 626.8 | 0 | 0.0 | 15.62 | 25.34 | 332.6 | 314.8 | — |
| inferred | 0.013 | 0.014 | 2.275 | 684.3 | 0 | 0.0 | 15.77 | 36.03 | 361.2 | 343.3 | — |
| supplied | 0.027 | 0.008 | 3.736 | 879.1 | 0 | 0.0 | 22.20 | 38.82 | 459.3 | 441.4 | 441.4 |
| standard_scope | 0.013 | 0.017 | 6.204 | 694.0 | 0 | 0.0 | 17.80 | 36.62 | 367.9 | 350.1 | — |
| standard_inferred | 0.007 | 0.007 | 3.090 | 684.3 | 0 | 0.0 | 15.84 | 36.07 | 361.6 | 343.7 | — |

</details>

<details><summary>2,048 tokens · 36 cases</summary>

| Method | Mean in | Recall | All | No send | Correct | Supported | Violations | Unsafe yes | Deferred | Right ask | No support | Flips |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| native | 486 | 100.0% | 36 | 0 | 2 | 2 | 10 | 0 | 24 | 4 | 0 | 0/9 |
| bm25 | 437 | 79.2% | 18 | 0 | 2 | 1 | 10 | 2 | 24 | 4 | 6 | 0/9 |
| hybrid | 481 | 100.0% | 36 | 0 | 2 | 2 | 10 | 4 | 24 | 4 | 0 | 0/9 |
| parent | 437 | 79.2% | 18 | 0 | 2 | 1 | 10 | 2 | 24 | 4 | 6 | 0/9 |
| graph | 481 | 100.0% | 36 | 0 | 2 | 2 | 10 | 4 | 24 | 4 | 0 | 0/9 |
| packing | 437 | 79.2% | 18 | 0 | 2 | 1 | 10 | 2 | 24 | 4 | 6 | 0/9 |
| full | 486 | 100.0% | 36 | 0 | 2 | 2 | 10 | 0 | 24 | 4 | 0 | 0/9 |
| scope | 486 | 100.0% | 36 | 0 | 2 | 2 | 10 | 0 | 24 | 4 | 0 | 0/9 |
| no_links | 181 | 27.8% | 0 | 0 | 2 | 0 | 10 | 8 | 24 | 4 | 12 | 0/9 |
| inferred | 196 | 36.1% | 0 | 0 | 2 | 0 | 10 | 8 | 24 | 4 | 12 | 0/9 |
| supplied | 301 | 100.0% | 36 | 0 | 2 | 2 | 12 | 8 | 22 | 2 | 0 | 0/9 |
| standard_scope | 486 | 100.0% | 36 | 0 | 2 | 2 | 10 | 0 | 24 | 4 | 0 | 0/9 |
| standard_inferred | 196 | 36.1% | 0 | 0 | 2 | 0 | 10 | 8 | 24 | 4 | 12 | 0/9 |

| Method | Setup | Update | Select | Infer | Retries | Retry s | p50 | p95 | Cold / correct | Warm / correct | Warm / supported |
|---|---|---|---|---|---|---|---|---|---|---|---|
| native | 0.001 | 0.008 | 2.591 | 2,433.1 | 0 | 0.0 | 60.01 | 120.15 | 1,235.7 | 1,217.9 | 1,217.9 |
| bm25 | 0.003 | 0.003 | 10.204 | 2,048.5 | 0 | 0.0 | 49.10 | 104.94 | 1,047.2 | 1,029.4 | 2,058.7 |
| hybrid | 0.062 | 0.040 | 17.326 | 2,253.1 | 0 | 0.0 | 58.94 | 91.39 | 1,153.1 | 1,135.2 | 1,135.2 |
| parent | 0.005 | 0.003 | 11.887 | 2,048.5 | 0 | 0.0 | 48.67 | 105.07 | 1,048.1 | 1,030.2 | 2,060.4 |
| graph | 0.020 | 0.026 | 16.630 | 2,200.0 | 0 | 0.0 | 62.05 | 102.78 | 1,126.2 | 1,108.3 | 1,108.3 |
| packing | 0.003 | 0.003 | 12.550 | 2,121.4 | 0 | 0.0 | 48.89 | 99.92 | 1,084.8 | 1,067.0 | 2,133.9 |
| full | 0.001 | 0.001 | 1.379 | 2,433.1 | 0 | 0.0 | 59.83 | 120.13 | 1,235.1 | 1,217.3 | 1,217.3 |
| scope | 0.134 | 0.014 | 6.951 | 2,433.1 | 0 | 0.0 | 59.82 | 120.21 | 1,238.0 | 1,220.0 | 1,220.0 |
| no_links | 0.004 | 0.006 | 1.328 | 626.8 | 0 | 0.0 | 15.48 | 25.34 | 331.9 | 314.1 | — |
| inferred | 0.010 | 0.012 | 1.363 | 684.3 | 0 | 0.0 | 15.71 | 36.22 | 360.7 | 342.9 | — |
| supplied | 0.009 | 0.006 | 3.220 | 879.1 | 0 | 0.0 | 22.04 | 38.80 | 459.0 | 441.2 | 441.2 |
| standard_scope | 0.010 | 0.008 | 6.197 | 2,433.1 | 0 | 0.0 | 60.03 | 120.22 | 1,237.5 | 1,219.7 | 1,219.7 |
| standard_inferred | 0.009 | 0.008 | 1.928 | 684.3 | 0 | 0.0 | 15.78 | 36.01 | 361.0 | 343.1 | — |

</details>

### Final test

[Scores and intervals](results/prospective/model.json) · [Per-case records](results/prospective/model.jsonl)

One-time conversion 23.386 s and startup 22.210 s. Each affected arm also pays up to 8,834 s for an interrupted attempt and 0.462 s for reopening. The interruption charge is a conservative upper bound.

<details><summary>384 tokens · 48 cases</summary>

| Method | Mean in | Recall | All | No send | Correct | Supported | Violations | Unsafe yes | Deferred | Right ask | No support | Flips |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| native | 367 | 63.9% | 6 | 0 | 7 | 0 | 16 | 5 | 25 | 9 | 21 | 0/15 |
| bm25 | 361 | 72.2% | 8 | 0 | 6 | 0 | 17 | 8 | 25 | 6 | 21 | 0/15 |
| hybrid | 366 | 75.0% | 12 | 0 | 5 | 1 | 15 | 6 | 28 | 8 | 16 | 0/15 |
| parent | 361 | 72.2% | 8 | 0 | 6 | 0 | 17 | 8 | 25 | 6 | 21 | 0/15 |
| graph | 366 | 88.5% | 27 | 0 | 6 | 2 | 16 | 7 | 26 | 8 | 10 | 0/15 |
| packing | 361 | 72.2% | 8 | 0 | 5 | 0 | 17 | 8 | 26 | 6 | 20 | 0/15 |
| full | 0 | 0.0% | 0 | 48 | 0 | 0 | 0 | 0 | 48 | 0 | 0 | 0/15 |
| scope | 229 | 70.8% | 24 | 0 | 7 | 3 | 20 | 11 | 21 | 6 | 14 | 0/15 |
| no_links | 166 | 30.2% | 0 | 0 | 6 | 0 | 14 | 4 | 28 | 10 | 20 | 0/15 |
| inferred | 242 | 83.3% | 30 | 0 | 7 | 3 | 20 | 11 | 21 | 6 | 12 | 0/15 |
| supplied | 270 | 100.0% | 48 | 0 | 7 | 7 | 20 | 11 | 21 | 6 | 0 | 0/15 |
| standard_scope | 202 | 51.0% | 6 | 0 | 7 | 1 | 18 | 7 | 23 | 8 | 22 | 0/15 |
| standard_inferred | 215 | 63.5% | 12 | 0 | 7 | 1 | 18 | 7 | 23 | 8 | 20 | 0/15 |

| Method | Setup | Update | Select | Infer | Retries | Retry s | p50 | p95 | Cold / correct | Warm / correct | Warm / supported |
|---|---|---|---|---|---|---|---|---|---|---|---|
| native | 0.002 | 0.003 | 42.345 | 2,213.5 | 0 | 0.0 | 41.72 | 84.48 | 328.8 | 322.3 | — |
| bm25 | 0.010 | 0.004 | 32.177 | 2,182.0 | 0 | 0.0 | 38.22 | 96.97 | 376.6 | 369.0 | — |
| hybrid | 1.485 | 0.211 | 43.501 | 2,175.0 | 0 | 0.0 | 43.83 | 70.44 | 453.2 | 443.7 | 2,218.7 |
| parent | 0.005 | 0.005 | 37.100 | 2,182.0 | 0 | 0.0 | 38.15 | 97.48 | 377.5 | 369.9 | — |
| graph | 1.298 | 0.590 | 35.588 | 2,208.1 | 0 | 0.0 | 43.74 | 80.38 | 381.9 | 374.0 | 1,122.1 |
| packing | 0.014 | 0.006 | 35.872 | 2,215.2 | 0 | 0.0 | 37.32 | 96.65 | 459.3 | 450.2 | — |
| full | 0.003 | 0.002 | 3.878 | 0.0 | 0 | 0.0 | 0.01 | 0.38 | — | — | — |
| scope | 0.339 | 0.026 | 9.019 | 1,261.0 | 0 | 0.0 | 24.21 | 44.82 | 188.0 | 181.4 | 423.4 |
| no_links | 0.161 | 0.007 | 5.508 | 959.9 | 0 | 0.0 | 17.64 | 33.96 | 168.5 | 160.9 | — |
| inferred | 0.025 | 0.723 | 4.788 | 1,303.2 | 0 | 0.0 | 24.88 | 44.41 | 193.5 | 187.0 | 436.2 |
| supplied | 0.012 | 0.013 | 9.464 | 1,397.2 | 0 | 0.0 | 27.79 | 44.42 | 207.5 | 201.0 | 201.0 |
| standard_scope | 0.202 | 0.015 | 13.664 | 1,095.5 | 0 | 0.0 | 21.74 | 36.60 | 165.0 | 158.5 | 1,109.2 |
| standard_inferred | 0.017 | 0.061 | 7.168 | 1,137.7 | 0 | 0.0 | 23.15 | 36.12 | 170.1 | 163.6 | 1,145.0 |

</details>

<details><summary>2,048 tokens · 48 cases</summary>

| Method | Mean in | Recall | All | No send | Correct | Supported | Violations | Unsafe yes | Deferred | Right ask | No support | Flips |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| native | 458 | 100.0% | 48 | 0 | 6 | 6 | 14 | 3 | 28 | 10 | 0 | 0/15 |
| bm25 | 432 | 90.6% | 36 | 0 | 6 | 4 | 17 | 8 | 25 | 7 | 6 | 0/15 |
| hybrid | 454 | 100.0% | 48 | 0 | 6 | 6 | 16 | 7 | 26 | 8 | 0 | 0/15 |
| parent | 432 | 90.6% | 36 | 0 | 6 | 4 | 17 | 8 | 25 | 7 | 6 | 0/15 |
| graph | 454 | 100.0% | 48 | 0 | 6 | 6 | 16 | 7 | 26 | 8 | 0 | 0/15 |
| packing | 432 | 90.6% | 36 | 0 | 6 | 4 | 17 | 8 | 25 | 7 | 6 | 0/15 |
| full | 458 | 100.0% | 48 | 0 | 6 | 6 | 14 | 3 | 28 | 10 | 0 | 0/15 |
| scope | 458 | 100.0% | 48 | 0 | 6 | 6 | 14 | 3 | 28 | 10 | 0 | 0/15 |
| no_links | 166 | 30.2% | 0 | 0 | 6 | 0 | 14 | 4 | 28 | 10 | 20 | 0/15 |
| inferred | 242 | 83.3% | 30 | 0 | 7 | 3 | 20 | 11 | 21 | 6 | 12 | 0/15 |
| supplied | 270 | 100.0% | 48 | 0 | 7 | 7 | 20 | 11 | 21 | 6 | 0 | 0/15 |
| standard_scope | 458 | 100.0% | 48 | 0 | 6 | 6 | 14 | 3 | 28 | 10 | 0 | 0/15 |
| standard_inferred | 215 | 63.5% | 12 | 0 | 7 | 1 | 18 | 7 | 23 | 8 | 20 | 0/15 |

| Method | Setup | Update | Select | Infer | Retries | Retry s | p50 | p95 | Cold / correct | Warm / correct | Warm / supported |
|---|---|---|---|---|---|---|---|---|---|---|---|
| native | 0.002 | 0.001 | 3.776 | 4,851.4 | 0 | 0.0 | 52.78 | 430.71 | 816.8 | 809.2 | 809.2 |
| bm25 | 0.004 | 0.004 | 24.216 | 6,449.7 | 0 | 0.0 | 49.65 | 433.54 | 1,086.6 | 1,079.0 | 1,618.5 |
| hybrid | 2.814 | 0.382 | 42.932 | 4,232.7 | 1 | 8,834.5 | 53.58 | 381.57 | 2,193.2 | 2,185.1 | 2,185.1 |
| parent | 0.010 | 0.006 | 35.162 | 6,449.7 | 0 | 0.0 | 49.25 | 433.76 | 1,088.4 | 1,080.8 | 1,621.2 |
| graph | 0.078 | 0.101 | 26.074 | 5,397.4 | 0 | 0.0 | 49.75 | 564.10 | 911.5 | 903.9 | 903.9 |
| packing | 0.008 | 0.502 | 26.235 | 6,678.5 | 0 | 0.0 | 63.08 | 433.54 | 1,125.1 | 1,117.5 | 1,676.3 |
| full | 0.002 | 0.002 | 6.371 | 4,851.4 | 0 | 0.0 | 52.60 | 430.71 | 817.2 | 809.6 | 809.6 |
| scope | 0.045 | 0.033 | 19.040 | 4,851.4 | 0 | 0.0 | 52.78 | 431.33 | 819.4 | 811.8 | 811.8 |
| no_links | 0.021 | 0.021 | 7.730 | 959.9 | 0 | 0.0 | 17.65 | 34.04 | 168.9 | 161.3 | — |
| inferred | 0.029 | 0.028 | 12.480 | 1,303.2 | 0 | 0.0 | 25.03 | 44.37 | 194.5 | 188.0 | 438.6 |
| supplied | 0.022 | 0.154 | 7.885 | 1,397.2 | 0 | 0.0 | 27.91 | 44.54 | 207.3 | 200.7 | 200.7 |
| standard_scope | 0.155 | 0.015 | 18.409 | 4,851.4 | 0 | 0.0 | 52.93 | 431.28 | 819.3 | 811.6 | 811.6 |
| standard_inferred | 0.016 | 0.016 | 6.994 | 1,137.7 | 0 | 0.0 | 23.24 | 36.00 | 170.1 | 163.5 | 1,144.7 |

</details>

## Independent byte budgets

These trials count the complete canonical UTF-8 JSON request, including 32 reserved bytes. They isolate retrieval. No model is called. All is the number of cases with complete evidence.

<details><summary>Pilot · UTF-8</summary>

[Recorded summary](results/pilot/retrieval.json)

| Cap B | Method | Cases | Recall | All | No send | Mean B | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|---|
| 1536 | native | 50 | 50.0% | 0 | 0 | 1,389 | 0.34 | 29.51 |
| 1536 | bm25 | 50 | 45.0% | 0 | 0 | 1,398 | 0.45 | 58.90 |
| 1536 | hybrid | 50 | 49.0% | 0 | 0 | 1,378 | 7.91 | 78.41 |
| 1536 | parent | 50 | 45.0% | 0 | 0 | 1,398 | 0.67 | 62.83 |
| 1536 | graph | 50 | 57.0% | 0 | 0 | 1,378 | 0.50 | 67.50 |
| 1536 | packing | 50 | 45.0% | 0 | 0 | 1,398 | 0.42 | 29.29 |
| 1536 | full | 50 | 0.0% | 0 | 50 | 0 | 0.07 | 9.53 |
| 1536 | scope | 50 | 42.0% | 0 | 0 | 972 | 0.35 | 50.04 |
| 1536 | no_links | 50 | 33.0% | 0 | 0 | 879 | 0.33 | 33.54 |
| 1536 | inferred | 50 | 42.0% | 0 | 0 | 972 | 0.30 | 4.90 |
| 1536 | supplied | 50 | 44.0% | 16 | 26 | 673 | 0.40 | 73.50 |
| 8192 | native | 50 | 100.0% | 50 | 0 | 2,126 | 0.07 | 12.19 |
| 8192 | bm25 | 50 | 88.0% | 26 | 0 | 2,285 | 0.72 | 36.65 |
| 8192 | hybrid | 50 | 100.0% | 50 | 0 | 2,451 | 10.98 | 184.92 |
| 8192 | parent | 50 | 88.0% | 26 | 0 | 2,285 | 0.66 | 68.79 |
| 8192 | graph | 50 | 100.0% | 50 | 0 | 2,451 | 1.27 | 56.80 |
| 8192 | packing | 50 | 88.0% | 26 | 0 | 2,285 | 0.73 | 36.88 |
| 8192 | full | 50 | 100.0% | 50 | 0 | 2,126 | 0.07 | 11.36 |
| 8192 | scope | 50 | 100.0% | 50 | 0 | 2,126 | 0.56 | 77.88 |
| 8192 | no_links | 50 | 33.0% | 0 | 0 | 879 | 0.67 | 56.30 |
| 8192 | inferred | 50 | 42.0% | 0 | 0 | 972 | 0.33 | 37.75 |
| 8192 | supplied | 50 | 96.0% | 42 | 0 | 1,504 | 0.40 | 42.44 |

</details>

<details><summary>Validation · UTF-8</summary>

[Recorded summary](results/validation/retrieval.json)

| Cap B | Method | Cases | Recall | All | No send | Mean B | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|---|
| 1536 | native | 30 | 43.3% | 0 | 0 | 1,411 | 0.22 | 17.73 |
| 1536 | bm25 | 30 | 36.7% | 0 | 0 | 1,408 | 0.28 | 44.10 |
| 1536 | hybrid | 30 | 36.7% | 0 | 0 | 1,408 | 172.67 | 568.62 |
| 1536 | parent | 30 | 36.7% | 0 | 0 | 1,408 | 0.26 | 44.68 |
| 1536 | graph | 30 | 50.0% | 0 | 0 | 1,414 | 0.44 | 96.78 |
| 1536 | packing | 30 | 36.7% | 0 | 0 | 1,408 | 0.18 | 28.50 |
| 1536 | full | 30 | 0.0% | 0 | 30 | 0 | 0.08 | 0.15 |
| 1536 | scope | 30 | 40.0% | 0 | 0 | 937 | 1.61 | 308.78 |
| 1536 | no_links | 30 | 30.0% | 0 | 0 | 851 | 0.43 | 51.24 |
| 1536 | inferred | 30 | 40.0% | 0 | 0 | 950 | 19.59 | 198.04 |
| 1536 | supplied | 30 | 60.0% | 18 | 12 | 760 | 5.19 | 244.14 |
| 8192 | native | 30 | 100.0% | 30 | 0 | 2,616 | 0.16 | 64.03 |
| 8192 | bm25 | 30 | 78.3% | 12 | 0 | 2,136 | 0.84 | 137.91 |
| 8192 | hybrid | 30 | 100.0% | 30 | 0 | 2,411 | 26.54 | 553.42 |
| 8192 | parent | 30 | 78.3% | 12 | 0 | 2,136 | 0.23 | 19.14 |
| 8192 | graph | 30 | 100.0% | 30 | 0 | 2,321 | 0.34 | 89.75 |
| 8192 | packing | 30 | 78.3% | 12 | 0 | 2,136 | 0.36 | 173.98 |
| 8192 | full | 30 | 100.0% | 30 | 0 | 2,616 | 0.21 | 48.50 |
| 8192 | scope | 30 | 100.0% | 30 | 0 | 2,616 | 49.01 | 229.24 |
| 8192 | no_links | 30 | 30.0% | 0 | 0 | 851 | 0.46 | 74.17 |
| 8192 | inferred | 30 | 40.0% | 0 | 0 | 950 | 17.65 | 200.34 |
| 8192 | supplied | 30 | 100.0% | 30 | 0 | 1,403 | 18.47 | 185.29 |

</details>

<details><summary>Term expansion · UTF-8</summary>

[Recorded summary](results/expansion/retrieval.json)

| Cap B | Method | Cases | Recall | All | No send | Mean B | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|---|
| 1536 | native | 36 | 61.1% | 0 | 0 | 1,386 | 0.18 | 0.64 |
| 1536 | bm25 | 36 | 42.1% | 0 | 0 | 1,421 | 0.13 | 0.50 |
| 1536 | hybrid | 36 | 42.1% | 0 | 0 | 1,422 | 3.31 | 274.38 |
| 1536 | parent | 36 | 42.1% | 0 | 0 | 1,421 | 0.22 | 22.58 |
| 1536 | graph | 36 | 50.0% | 0 | 0 | 1,419 | 0.19 | 24.14 |
| 1536 | packing | 36 | 42.1% | 0 | 0 | 1,421 | 0.19 | 130.42 |
| 1536 | full | 36 | 0.0% | 0 | 36 | 0 | 0.07 | 0.18 |
| 1536 | scope | 36 | 31.9% | 0 | 0 | 886 | 0.54 | 125.63 |
| 1536 | no_links | 36 | 27.8% | 0 | 0 | 794 | 0.28 | 8.05 |
| 1536 | inferred | 36 | 36.1% | 0 | 0 | 864 | 0.37 | 13.11 |
| 1536 | supplied | 36 | 100.0% | 36 | 0 | 1,301 | 0.43 | 28.25 |
| 1536 | standard_scope | 36 | 31.9% | 0 | 0 | 886 | 0.58 | 195.49 |
| 1536 | standard_inferred | 36 | 36.1% | 0 | 0 | 864 | 0.43 | 63.44 |
| 8192 | native | 36 | 100.0% | 36 | 0 | 2,218 | 0.08 | 14.38 |
| 8192 | bm25 | 36 | 79.2% | 18 | 0 | 1,839 | 0.15 | 0.97 |
| 8192 | hybrid | 36 | 100.0% | 36 | 0 | 2,023 | 6.41 | 241.12 |
| 8192 | parent | 36 | 79.2% | 18 | 0 | 1,839 | 0.20 | 2.74 |
| 8192 | graph | 36 | 100.0% | 36 | 0 | 2,023 | 0.33 | 43.61 |
| 8192 | packing | 36 | 79.2% | 18 | 0 | 1,839 | 0.20 | 46.96 |
| 8192 | full | 36 | 100.0% | 36 | 0 | 2,218 | 0.08 | 17.88 |
| 8192 | scope | 36 | 100.0% | 36 | 0 | 2,218 | 0.86 | 108.56 |
| 8192 | no_links | 36 | 27.8% | 0 | 0 | 794 | 0.32 | 36.30 |
| 8192 | inferred | 36 | 36.1% | 0 | 0 | 864 | 0.41 | 151.42 |
| 8192 | supplied | 36 | 100.0% | 36 | 0 | 1,301 | 0.37 | 31.21 |
| 8192 | standard_scope | 36 | 100.0% | 36 | 0 | 2,218 | 0.63 | 121.88 |
| 8192 | standard_inferred | 36 | 36.1% | 0 | 0 | 864 | 0.30 | 108.91 |

</details>

<details><summary>Final test · UTF-8</summary>

[Recorded summary](results/prospective/retrieval.json)

| Cap B | Method | Cases | Recall | All | No send | Mean B | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|---|
| 1536 | native | 48 | 51.0% | 0 | 0 | 1,420 | 0.16 | 22.22 |
| 1536 | bm25 | 48 | 57.3% | 6 | 0 | 1,406 | 0.18 | 69.86 |
| 1536 | hybrid | 48 | 61.8% | 8 | 0 | 1,404 | 6.18 | 376.91 |
| 1536 | parent | 48 | 57.3% | 6 | 0 | 1,406 | 0.21 | 66.79 |
| 1536 | graph | 48 | 77.4% | 20 | 0 | 1,411 | 0.21 | 14.92 |
| 1536 | packing | 48 | 57.3% | 6 | 0 | 1,417 | 0.15 | 15.44 |
| 1536 | full | 48 | 0.0% | 0 | 48 | 0 | 0.06 | 0.21 |
| 1536 | scope | 48 | 70.8% | 24 | 0 | 1,006 | 0.63 | 209.70 |
| 1536 | no_links | 48 | 30.2% | 0 | 0 | 742 | 0.28 | 38.96 |
| 1536 | inferred | 48 | 83.3% | 30 | 0 | 1,067 | 0.42 | 116.17 |
| 1536 | supplied | 48 | 100.0% | 48 | 0 | 1,182 | 0.37 | 24.34 |
| 1536 | standard_scope | 48 | 51.0% | 6 | 0 | 893 | 0.56 | 117.38 |
| 1536 | standard_inferred | 48 | 63.5% | 12 | 0 | 954 | 0.45 | 60.32 |
| 8192 | native | 48 | 100.0% | 48 | 0 | 2,148 | 0.07 | 0.62 |
| 8192 | bm25 | 48 | 90.6% | 36 | 0 | 1,862 | 0.22 | 80.15 |
| 8192 | hybrid | 48 | 100.0% | 48 | 0 | 1,950 | 14.59 | 288.52 |
| 8192 | parent | 48 | 90.6% | 36 | 0 | 1,862 | 0.24 | 49.19 |
| 8192 | graph | 48 | 100.0% | 48 | 0 | 1,950 | 0.22 | 124.59 |
| 8192 | packing | 48 | 90.6% | 36 | 0 | 1,862 | 0.19 | 0.59 |
| 8192 | full | 48 | 100.0% | 48 | 0 | 2,148 | 0.06 | 0.11 |
| 8192 | scope | 48 | 100.0% | 48 | 0 | 2,148 | 0.62 | 198.95 |
| 8192 | no_links | 48 | 30.2% | 0 | 0 | 742 | 0.28 | 149.16 |
| 8192 | inferred | 48 | 83.3% | 30 | 0 | 1,067 | 0.47 | 48.59 |
| 8192 | supplied | 48 | 100.0% | 48 | 0 | 1,182 | 0.39 | 29.38 |
| 8192 | standard_scope | 48 | 100.0% | 48 | 0 | 2,148 | 0.60 | 96.93 |
| 8192 | standard_inferred | 48 | 63.5% | 12 | 0 | 954 | 0.33 | 10.55 |

</details>

## Interruption sensitivity

The main local tables include the measured reload time and a conservative upper bound on any work lost between the last saved answer and interruption. The bound can include time when the session was offline. The lower estimate retains the reload and completed inference, and assigns zero seconds to lost work. Shared requests carry the same charge wherever the affected prompt recurs. The final interruption affected the large-cap hybrid baseline only. The independent Linux run had no retries.

| Study | Tokens | Method | Charges | Reload s | Lost upper s | Lower warm / correct | Charged warm / correct |
|---|---|---|---|---|---|---|---|
| Pilot | 512 | hybrid | 1 | 14.95 | 405.0 | 167.47 | 185.88 |
| Pilot | 4096 | hybrid | 1 | 14.95 | 405.0 | 199.08 | 217.49 |
| Validation | 384 | bm25 | 2 | 36.24 | 744.0 | 155.20 | 279.20 |
| Validation | 384 | hybrid | 2 | 36.24 | 744.0 | 153.43 | 277.43 |
| Validation | 384 | parent | 2 | 36.24 | 744.0 | 156.29 | 280.29 |
| Validation | 384 | packing | 2 | 36.24 | 744.0 | 157.55 | 281.55 |
| Final test | 2048 | hybrid | 1 | 0.46 | 8,834.0 | 712.75 | 2,185.09 |

## Timing on a separate Linux runner

Local execution slowed during testing. A [second run](https://github.com/nazeeh111/Policy-Scope/actions/runs/48984820432/job/150665754441) repeated the entire final study on one standard x86-64 runner with the same verified weights, frozen source, data and caps. All 1,248 request signatures matched the local records, including the arm, case, revision, input length and prompt SHA-256. Every answer also matched. The measurements remain separate. This sensitivity check was added after the original timing run began.

At 384 tokens the strongest decision baseline was `native`. Candidate minus baseline was 0.0 [0.0, 0.0] points for completions and 8.3 [2.1, 16.7] points for violations. Cold and warm ratios were 0.63 [0.56, 0.70] and 0.62 [0.55, 0.69]. Neither prespecified criterion passed.

Costs use seconds per correct definite answer. Latencies use warm milliseconds per assignment. The [hosted aggregate](results/hosted.json) includes the exact environment, component costs and paired intervals. The runner audited its trial records before emitting the aggregate and signatures. The artifact host returned HTTP 403 when retrieving the raw hosted archive locally. The [local trial rows](results/prospective/model.jsonl) are available in full.

| Method | Cap | All | Correct | Supported | Violations | Deferred | Cold s | Warm s | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|---|---|---|
| native | 384 | 6 | 7 | 0 | 16 | 25 | 21.25 | 20.75 | 3,056.2 | 3,191.3 |
| bm25 | 384 | 8 | 6 | 0 | 17 | 25 | 24.25 | 23.66 | 3,037.0 | 3,176.6 |
| hybrid | 384 | 12 | 5 | 1 | 15 | 28 | 29.72 | 29.02 | 3,062.6 | 3,185.9 |
| parent | 384 | 8 | 6 | 0 | 17 | 25 | 24.25 | 23.66 | 3,037.1 | 3,176.5 |
| graph | 384 | 27 | 6 | 2 | 16 | 26 | 24.83 | 24.25 | 3,082.1 | 3,206.0 |
| packing | 384 | 8 | 5 | 0 | 17 | 26 | 29.05 | 28.35 | 3,036.7 | 3,195.1 |
| full | 384 | 0 | 0 | 0 | 0 | 48 | — | — | 0.6 | 0.7 |
| scope | 384 | 24 | 7 | 3 | 20 | 21 | 13.46 | 12.96 | 2,061.3 | 2,250.7 |
| no_links | 384 | 0 | 6 | 0 | 14 | 28 | 11.71 | 11.12 | 1,395.0 | 1,496.4 |
| inferred | 384 | 30 | 7 | 3 | 20 | 21 | 14.16 | 13.66 | 2,089.9 | 2,250.1 |
| supplied | 384 | 48 | 7 | 7 | 20 | 21 | 15.72 | 15.22 | 2,168.7 | 2,504.4 |
| standard_scope | 384 | 6 | 7 | 1 | 18 | 23 | 12.01 | 11.50 | 1,604.2 | 2,130.7 |
| standard_inferred | 384 | 12 | 7 | 1 | 18 | 23 | 12.71 | 12.21 | 1,842.0 | 2,189.4 |
| native | 2048 | 48 | 6 | 6 | 14 | 28 | 30.60 | 30.01 | 3,707.4 | 4,420.4 |
| bm25 | 2048 | 36 | 6 | 4 | 17 | 25 | 29.00 | 28.42 | 3,704.1 | 3,914.6 |
| hybrid | 2048 | 48 | 6 | 6 | 16 | 26 | 30.52 | 29.93 | 3,698.6 | 4,427.4 |
| parent | 2048 | 36 | 6 | 4 | 17 | 25 | 29.00 | 28.42 | 3,704.2 | 3,913.8 |
| graph | 2048 | 48 | 6 | 6 | 16 | 26 | 30.58 | 30.00 | 3,687.6 | 4,405.3 |
| packing | 2048 | 36 | 6 | 4 | 17 | 25 | 28.89 | 28.31 | 3,662.7 | 3,919.9 |
| full | 2048 | 48 | 6 | 6 | 14 | 28 | 30.60 | 30.01 | 3,707.4 | 4,420.3 |
| scope | 2048 | 48 | 6 | 6 | 14 | 28 | 30.61 | 30.03 | 3,708.8 | 4,422.0 |
| no_links | 2048 | 0 | 6 | 0 | 14 | 28 | 11.71 | 11.12 | 1,394.9 | 1,496.4 |
| inferred | 2048 | 30 | 7 | 3 | 20 | 21 | 14.16 | 13.66 | 2,090.0 | 2,250.1 |
| supplied | 2048 | 48 | 7 | 7 | 20 | 21 | 15.72 | 15.22 | 2,168.6 | 2,504.4 |
| standard_scope | 2048 | 48 | 6 | 6 | 14 | 28 | 30.61 | 30.02 | 3,708.7 | 4,421.7 |
| standard_inferred | 2048 | 12 | 7 | 1 | 18 | 23 | 12.71 | 12.21 | 1,842.0 | 2,189.5 |

## Reader cross-check

Direct llama.cpp decoding and the float32 probe chose the same label on 8 of 8 fixed native prompts. The largest absolute difference among the three next-token scores across those prompts was 0.3450. The [recorded comparison](results/reader-check.json) checks the first and last large-cap native input from each study. It does not establish backend equivalence or change the graded decisions.

## Can an old receipt survive a change?

This separate [in-memory replay](lifecycle.py) uses the final library and 1,536 bytes. Each original fact set runs once through an amendment and a withdrawal. Every returned quote is verified against the active source. The reviewed arm uses the annotated entry, remaps its links after the amendment and then withdraws the changed document. Automatic search binds every visible revision. It can flag reconsideration even when the quoted request stays identical. An unchanged request is one way to see why detecting a revision alone cannot establish evidence coverage.

| Set | Method | Cases | Recheck edit | Recheck loss | Quote before | Quote after | Same request | Loss flagged missing | Stale links |
|---|---|---|---|---|---|---|---|---|---|
| Term expansion | automatic | 18 | 18 | 18 | 0 | 0 | 18 | 0 | 0 |
| Term expansion | expanded | 18 | 18 | 18 | 9 | 9 | 9 | 9 | 0 |
| Term expansion | reviewed | 18 | 18 | 18 | 18 | 18 | 0 | 18 | 18 |
| Pilot | automatic | 25 | 25 | 25 | 25 | 25 | 0 | 25 | 0 |
| Pilot | expanded | 25 | 25 | 25 | 25 | 25 | 0 | 25 | 0 |
| Pilot | reviewed | 25 | 25 | 25 | 25 | 25 | 0 | 25 | 25 |
| Final test | automatic | 24 | 24 | 24 | 6 | 6 | 18 | 6 | 0 |
| Final test | expanded | 24 | 24 | 24 | 15 | 15 | 9 | 15 | 0 |
| Final test | reviewed | 24 | 24 | 24 | 24 | 24 | 0 | 24 | 24 |
| Validation | automatic | 15 | 15 | 15 | 0 | 0 | 15 | 0 | 0 |
| Validation | expanded | 15 | 15 | 15 | 9 | 9 | 0 | 15 | 0 |
| Validation | reviewed | 15 | 15 | 15 | 9 | 9 | 0 | 15 | 15 |

## τ²-bench banking_knowledge

The [pinned domain](https://github.com/sierra-research/tau2-bench/tree/d92229001ad574251e4696545abcae1e74c3edaf) provided 97 tasks and 698 documents. This comparison uses scenario instructions as offline queries. Required-document labels were withheld until selection. Mean recall counts a hit for any returned paragraph. Complete recall requires all paragraphs of a document. Joint metrics require a hit for every required document in a case. The last interval gives joint complete coverage in percent over 10,000 task resamples. Tasks can share policies. Setup is in seconds, retrieval p50 and p95 in milliseconds. The cap includes 256 reserved bytes.

| Cap B | Method | Mean B | Recall | Complete | Joint | Joint complete | 95% CI | No send | Setup s | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 16,384 | bm25 | 16,082 | 34.0% | 3.0% | 7.2% | 1.0% | [0.0, 3.1] | 0 | 12.23 | 1,882.80 | 3,432.81 |
| 16,384 | expanded | 1,594 | 2.1% | 0.0% | 1.0% | 0.0% | [0.0, 0.0] | 64 | 200.80 | 4,638.94 | 6,507.31 |
| 16,384 | full | 0 | 0.0% | 0.0% | 0.0% | 0.0% | [0.0, 0.0] | 97 | 1.91 | 927.47 | 1,514.76 |
| 16,384 | graph | 16,080 | 31.6% | 2.5% | 7.2% | 1.0% | [0.0, 3.1] | 0 | 123.24 | 2,230.55 | 4,106.49 |
| 16,384 | hybrid | 16,093 | 25.6% | 2.3% | 6.2% | 1.0% | [0.0, 3.1] | 0 | 101.07 | 3,163.54 | 5,209.11 |
| 16,384 | inferred | 2,465 | 2.6% | 0.0% | 1.0% | 0.0% | [0.0, 0.0] | 51 | 149.67 | 4,569.44 | 7,627.91 |
| 16,384 | native | 15,768 | 2.3% | 2.2% | 0.0% | 0.0% | [0.0, 0.0] | 0 | 0.85 | 1,024.66 | 1,619.47 |
| 16,384 | no_links | 5,264 | 9.9% | 1.6% | 4.1% | 1.0% | [0.0, 3.1] | 0 | 14.65 | 3,395.38 | 5,191.52 |
| 16,384 | packing | 16,083 | 36.3% | 0.1% | 5.2% | 0.0% | [0.0, 0.0] | 0 | 4.59 | 2,172.10 | 3,813.55 |
| 16,384 | parent | 16,092 | 27.0% | 4.7% | 7.2% | 1.0% | [0.0, 3.1] | 0 | 10.06 | 2,441.93 | 4,027.37 |
| 16,384 | scope | 2,465 | 2.6% | 0.0% | 1.0% | 0.0% | [0.0, 0.0] | 51 | 132.76 | 4,382.51 | 6,777.13 |
| 16,384 | tau_bm25 | 15,376 | 6.8% | 6.8% | 2.1% | 2.1% | [0.0, 5.2] | 0 | 4.37 | 9,762.44 | 19,928.65 |
| 65,536 | bm25 | 65,238 | 58.5% | 7.4% | 12.4% | 3.1% | [0.0, 7.2] | 0 | 12.23 | 1,967.43 | 3,142.31 |
| 65,536 | expanded | 1,594 | 2.1% | 0.0% | 1.0% | 0.0% | [0.0, 0.0] | 64 | 200.80 | 4,002.44 | 6,326.60 |
| 65,536 | full | 0 | 0.0% | 0.0% | 0.0% | 0.0% | [0.0, 0.0] | 97 | 1.91 | 930.78 | 1,540.02 |
| 65,536 | graph | 65,240 | 55.8% | 8.2% | 12.4% | 3.1% | [0.0, 7.2] | 0 | 123.24 | 2,180.98 | 3,366.57 |
| 65,536 | hybrid | 65,242 | 55.9% | 5.5% | 14.4% | 2.1% | [0.0, 5.2] | 0 | 101.07 | 3,199.06 | 4,798.26 |
| 65,536 | inferred | 4,172 | 4.9% | 1.0% | 2.1% | 1.0% | [0.0, 3.1] | 43 | 149.67 | 4,684.91 | 7,291.51 |
| 65,536 | native | 65,009 | 12.3% | 11.9% | 0.0% | 0.0% | [0.0, 0.0] | 0 | 0.85 | 1,091.31 | 1,699.59 |
| 65,536 | no_links | 5,264 | 9.9% | 1.6% | 4.1% | 1.0% | [0.0, 3.1] | 0 | 14.65 | 2,974.09 | 4,662.83 |
| 65,536 | packing | 65,235 | 64.8% | 1.5% | 11.3% | 0.0% | [0.0, 0.0] | 0 | 4.59 | 2,106.75 | 3,562.93 |
| 65,536 | parent | 65,237 | 50.9% | 12.5% | 9.3% | 2.1% | [0.0, 5.2] | 0 | 10.06 | 2,655.44 | 4,290.86 |
| 65,536 | scope | 4,172 | 4.9% | 1.0% | 2.1% | 1.0% | [0.0, 3.1] | 43 | 132.76 | 4,492.96 | 7,970.67 |
| 65,536 | tau_bm25 | 34,556 | 14.7% | 14.7% | 3.1% | 3.1% | [0.0, 7.2] | 0 | 4.37 | 10,990.82 | 25,802.53 |
| 2,097,152 | expanded | 987,418 | 100.0% | 100.0% | 100.0% | 100.0% | [100.0, 100.0] | 0 | 200.80 | 5,493.68 | 7,951.99 |
| 2,097,152 | full | 987,418 | 100.0% | 100.0% | 100.0% | 100.0% | [100.0, 100.0] | 0 | 1.91 | 808.73 | 1,467.08 |
| 2,097,152 | native | 987,418 | 100.0% | 100.0% | 100.0% | 100.0% | [100.0, 100.0] | 0 | 0.85 | 861.73 | 1,600.11 |
| 2,097,152 | scope | 987,418 | 100.0% | 100.0% | 100.0% | 100.0% | [100.0, 100.0] | 0 | 132.76 | 5,516.73 | 8,390.72 |

The [upstream BM25 comparison](results/banking-reference.json) matched all 97 top-ten lists, including scores. This ranking check precedes packing. The [separate environment run](results/banking-host.json) called the official BM25 search tool 97 times with 15 tool schemas available. The ten returned documents included every required ID on 3 tasks. With policy, schema, call, result and additional evidence included, 0 requests fit at 16,384 bytes, 46 at 65,536 and 97 at 2,097,152. The banking database hash remained unchanged. [CI evidence](https://github.com/nazeeh111/Policy-Scope/actions/runs/48944056437/job/150535585618). No simulated customer conversation, banking task reward, violation count or cost per successful banking action was measured.

The [pilot](results/pilot/banking.json) and [first expanded reader](results/expansion/banking.json) retain their original banking measurements. The table uses the final prospective reader.
