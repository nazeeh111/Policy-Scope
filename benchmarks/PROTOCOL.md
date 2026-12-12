# Evaluation plan for 0.1

The primary endpoint is the share of assigned cases with a correct, decisive
answer. The denominator includes unknown cases and technical deferrals. A
definitive answer without a required fact, or the wrong definitive answer, is a
violation. Report all deferrals and appropriate requests for facts separately.
An agent cannot win by always asking. Use a single inference pass and no
automatic retries. Charge any actual retry to its original case.

## Decision rule

Use the smaller cap as primary. Compare paired differences by whole policy
family. Report 95% intervals using 10,000 percentile bootstrap resamples of
families with seed 7301. The primary comparator is the best feasible baseline
by observed compliant completion rate, with ties broken by lower violation
rate, then lower cost. Report all arms, including full-policy infeasibility.
Re-select the strongest baseline in each resample. Call an advantage only if
the lower completion difference bound exceeds zero and the upper violation
difference bound is at most zero. Alternatively require at least 10% lower
total cost per compliant completion, with a lower completion difference bound
of at least −2 percentage points and an upper violation difference bound of
at most +1 point. Check both cold and warm costs. Zero completions make a
ratio undefined. Six families are exploratory and correlated variants are
never independent replications. No claim of population superiority on this
sample alone.

## Scope and controls

Freeze inference before integrating independently written families. Each
operation has a named question, prose, an amendment, fixed facts and missing
facts. No family identifiers or gold labels go into the ranker. Score the
fraction and joint presence of decisive passages, then grade the independent
reader separately. Gold requirements are conservative document-level labels
where one headed passage fills each document. Keep original labels available
for audit. Report link precision and recall against annotated relations as
an incomplete reference. Never pass gold links into the system arm.

Use the same system instruction, tool-free chat format, facts, output choices,
access and output allowance for each arm. Compare native ordered context,
sparse BM25, BM25 plus dense LSA reciprocal rank fusion, parent-section
expansion, similarity graph expansion, deterministic value-per-byte packing,
all-or-nothing full policy and scoped retrieval. Change only the link source
in the link ablation. Share roots, packing order within priority groups, a
fixed cap, reader and enforcement. Include a supplied gold-link diagnostic
and a disconnected control. Keep inferred links distinct. Where the complete
policy fits, give full policy and the native baseline the whole corpus. Use
the full-policy preference for this large-context control. This is a direct
test of whether native context closes the gap. No partial passages.

For the reproducible retrieval comparison, use 1,536 and 8,192 canonical
UTF-8 bytes, including 32 reserved bytes. For local model classification use
512 and 4,096 model tokens including one answer token, measuring the exact
rendered Qwen3 non-thinking prompt. Record actual sizes. Use the installed
Qwen3 0.6B Q4 model, constrained to A (allowed), B (denied) or C (ask).
Inspect the three next-token logits without an enforcement filter. A missing
request counts as a technical deferral. Reuse identical rendered requests
only if deterministic, charging each arm the full measured inference cost.
Record execution failures explicitly. This is a local classification probe,
not an interactive customer-service benchmark.

Report median and p95 elapsed latency, including inference if executed, and
seconds per compliant completion on this machine. Cold starts charge initial
extraction/indexing and the amendment per family run. Warm starts reuse the
initial index, still charge updates, retrieval, rendering, inference and any
retries. Report one-time model load separately. Use measured time and token
counts, without invented provider prices. Details of implementation and
measured limitations belong with the results.

For τ-bench, pin the upstream revision. Use all available banking documents
and tasks locally. Report required-document recall and joint coverage for
retrieval from scenario text with no gold fields visible to the ranker.
Use the same complete request cap for all methods at each size and a separate
native context large enough for all documents. Label this analysis as an
offline retrieval proxy. Only an actual simulator run with the official
grader qualifies as a task reward. Do not redistribute upstream tasks,
documents or rendered prompts.
