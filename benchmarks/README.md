# Evaluating the policy evidence

[0.2 named clauses and simulator controls](FOLLOWUP.md) · [Restricted-language protocol](NAMED.md)

The four original Qwen3 studies below belong to 0.1.0. Their inputs, labels, scores and limitations are preserved. The separate 0.2 experiment uses a deterministic reader and a new restricted format.

[Read the measured results](RESULTS.md) · [Scores and trial records](results) · [Original plan](PROTOCOL.md)

The studies separate three questions. Did retrieval find the decisive evidence? Did a reader choose the correct outcome? What did a correct completion cost, including attempts that failed? Only synthetic cases have decision labels. The banking data is evaluated for evidence coverage.

Open the [standalone comparison](../traces/decisions.html) locally. Choose a study, policy family, fact set, revision, input cap and two methods. The table shows which documents each method selected and in what order. Open a rule to inspect its text, or expand the relationships to see which edges were inferred or supplied. The reference answer and reference links are shown for grading. They were withheld from ordinary retrieval. The file contains only fictional scenarios and runs offline.

## Check the published records

From a checkout with Python 3.12, use a fresh virtual environment. The analysis dependencies are separate from the library.

```sh
python -m pip install . pytest -r benchmarks/requirements.txt
python -m pytest -q tests/test_report.py tests/test_validation.py tests/test_labels.py tests/test_public_records.py
python -m benchmarks.audit
python -m benchmarks.named --check
python -m benchmarks.followup --check
python -m benchmarks.lifecycle --check
python -m benchmarks.viewer --check
python -m benchmarks.tables --check
python -m benchmarks.reader_check --check
```

The [audit](audit.py) rebuilds each synthetic prompt from its passage references, case and source revision. It checks the hash, full UTF-8 size for byte trials, targets, predicted links, pairing, omissions, budget reserves, response scores, retry charges and aggregate statistics. Repeating the token count requires the optional tokenizer below. An audit of the records cannot independently establish elapsed time, verify a model's weights from its logits or grade the underlying labels. Inspect the [fixtures](data) for those judgments.

The [independent label tests](../tests/test_labels.py) check all 164 outcomes including cases in which an unknown fact ceases to matter after amendment. They use alternative values consistent with the case, separately from the ranker and the model. The [live replay](lifecycle.py) warms one index per family, replaces the changed document, reapplies reviewed annotations where applicable and withdraws the document. Each measurement checks exact quotes and reconsiders the earlier receipt. Those results cover the final library on all four sets. The first three sets informed its design.

## Studies and frozen readers

| Study | Core revision | Independent families | Decisions including amendments | Prespecified token caps |
| --- | --- | ---: | ---: | --- |
| [Pilot](PROTOCOL.md) | [3c65079](https://github.com/nazeeh111/Policy-Scope/commit/3c650791f1497736012a97ad12f7ee497e6220d6) | 6 | 50 | 512 and 4,096 |
| [Validation](VALIDATION.md) | [439a26f](https://github.com/nazeeh111/Policy-Scope/commit/439a26faeab54634633173332d12f14a2e3cb4d5) | 5 | 30 | 384 and 2,048 |
| [Term expansion](EXPANSION.md) | [4316dd4](https://github.com/nazeeh111/Policy-Scope/commit/4316dd4aa1d0421b7f2bc2fb98235460b1fc7dd8) | 6 | 36 | 384 and 2,048 |
| [Final test](PROSPECTIVE.md) | [bc498af](https://github.com/nazeeh111/Policy-Scope/commit/bc498afa45864b486bb5a2a925887ad8192a6106) | 8 | 48 | 384 and 2,048 |

Each set was authored for this study by a separate AI reviewer in a fresh context, given a design brief with no access to the reader or previous cases. The policy families were unseen during development of the corresponding reader. They are short, synthetic and purpose-built. The labels and dependency annotations are fallible. They are now public development examples. A study used to change a reader cannot validate those changes. All four plans and data files are hash-bound to their respective trial tables. Keep studies separate.

Use a full Git history to reproduce the older reader behavior. The benchmark harness comes from this checkout. Only the library comes from the indicated revision. For example, to run the byte comparison on the validation set, use the following commands.

```sh
mkdir -p work/frozen work/test-validation
git archive 439a26faeab54634633173332d12f14a2e3cb4d5 src | tar -xf - -C work/frozen
export PYTHONPATH="$PWD/work/frozen/src:$PWD"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
python -m benchmarks.holdout work/test-validation --study validation
python -m benchmarks.report work/test-validation/retrieval work/recheck/validation
unset PYTHONPATH
python -m benchmarks.audit work/recheck
```

Use a fresh output directory for each run. For other rows change the revision, study and paths together. A run against HEAD on a known set is a retrospective check. Each study uses 1,536 and 8,192 UTF-8 bytes including 32 reserved bytes. The bytes include the system message, question, facts, provenance labels and escaped policy quotes in the entire canonical JSON request. Token trials use a separate budget containing one reserved answer token.

### Controls

The [methods](methods.py) use the same documents in SHA-256 order of their identifiers, question, facts, caller, revision and full-envelope counter. No arm cuts a passage. Ordinary retrieval never receives the designated root, gold links, required set or target label. Each synthetic document has one headed passage. The paragraph and parent baselines can coincide on these data.

| Arm | Selection |
| --- | --- |
| `native` | Whole policy when possible, otherwise a source-order prefix of complete passages |
| `bm25` | Length-normalized lexical ranking of paragraphs with headings |
| `hybrid` | Reciprocal rank fusion of BM25 and dense latent semantic analysis of TF-IDF features, with rank constant 60 |
| `parent` | Ranked hit plus its whole headed section |
| `graph` | Each ranked passage followed by its three nearest positive TF-IDF cosine neighbors |
| `packing` | Greedy BM25 value divided by passage bytes plus 80 estimated metadata bytes, with exact final fit |
| `full` | Entire approved corpus or a technical deferral |
| `scope` | Automatic entry points, dependency closure, whole policy preferred when feasible |
| `no_links`, `inferred`, `supplied` | Same scope algorithm with disconnected, inferred or annotated relationships. Prefer excerpts. Fall back to the full policy if the excerpts alone are too large and the full policy fits |
| `standard_scope`, `standard_inferred` | In the last two studies these repeat the two inferred variants without optional term matching |

In the pilot the link arms start with automatic search. In the later studies the three diagnostic arms receive the same **annotated entry point**. This controls for routing errors. The supplied arm also receives annotated links. Its coverage is a diagnostic, with no estimate of the labor for creating those annotations. Only the seven ordinary baselines enter the best-method comparison. In all arms the reader sees the same prompt format without a governing filter, escalation callback or veto. A bundle with gaps can still produce a wrong answer. Only an absent request forces deferral. The library never authorizes an action.

### Local classification

The reader is [Qwen3 0.6B](https://huggingface.co/Qwen/Qwen3-0.6B), using the Q4_K_M GGUF with SHA-256 `7f4030143c1c477224c5434f8272c662a8b042079a0a584f0a27a1684fe2e1fa`. The experiment uses the installed `qwen3:0.6b` weights decoded to float32, a CPU NumPy implementation of the forward pass and the [llama.cpp b13085](https://github.com/ggml-org/llama.cpp/tree/b13085) tokenizer. It records the three next-token logits. The largest score among A, B and C determines the answer. It never generates a rationale. Pilot positions are fixed. The three later studies rotate labels independently of the truth. The measurements ran concurrently on shared hardware, so timing comparisons are noisy.

Build the optional helpers against matching llama.cpp libraries and headers. Set `INCLUDE` to the directory containing `llama.h`, `gguf.h` and GGML headers, `LIB` to the directory containing the libraries, `BACKEND` to the CPU backend directory and `GGUF` to your local model file. The measurement used the x86-64 macOS libraries packaged with Ollama 0.40.22. The analysis environment used NumPy 2.5.5, SciPy 1.18.1 and scikit-learn 1.9.1. This probe is specific to the pinned architecture. Small differences in kernels and floating point can change a close decision.

```sh
mkdir -p work
c++ -std=c++17 -O2 -I"$INCLUDE" -L"$LIB" -Wl,-rpath,"$LIB" \
  benchmarks/llama_runner.cpp -lllama -lggml -lggml-base -o work/runner
c++ -std=c++17 -O2 -I"$INCLUDE" -L"$LIB" -Wl,-rpath,"$LIB" \
  benchmarks/qwen_weights.cpp -lggml-base -o work/unpack
python -m benchmarks.audit --tokens work/runner "$GGUF" "$BACKEND"
time work/unpack "$GGUF" work/weights.bin >work/tensors.txt
```

To repeat inference, set `CONVERSION_S` to your measured unpacking time in seconds, and set `PYTHONPATH` to the frozen reader as above. Keep the model, tensors and private runtime logs outside Git.

```sh
python -m benchmarks.holdout work/decisions --study validation \
  --local work/runner "$GGUF" "$BACKEND" --cpu work/tensors.txt work/weights.bin \
  --conversion-seconds "$CONVERSION_S"
python -m benchmarks.report work/decisions/model work/recheck/validation
unset PYTHONPATH
python -m benchmarks.audit work/recheck --tokens work/runner "$GGUF" "$BACKEND"
```

For the pilot only, include `--extra-cap 320` to reproduce the added stress condition. It was added after inspecting full-policy fit and has no prespecified claim. For a stopped run, `python -m benchmarks.resume` takes the same output folder, `--local` and `--cpu` arguments plus `--interruption-bound` in seconds. It validates the saved plan and bodies before using previously scored prompts. The upper bound for the interrupted call and the measured reload are charged to each arm containing that request. There are no response-quality retries.

### Spot-checking the reader

The [additional decoding check](reader_check.py) uses the same GGUF and exact full-policy prompts through llama.cpp's normal CPU kernels. It selects two native inputs per study in dataset order, the first case before the edit and the last case after it. The script checks each digest and token count against the large-cap row, then compares all three scores and the chosen label with the float32 implementation. An agreement on a handful of prompts cannot establish numerical equivalence across backends. This check is separate from the predeclared outcomes and its execution time is excluded from the study costs.

```sh
python -m benchmarks.reader_check --decode work/direct --local work/runner "$GGUF" "$BACKEND"
python -m benchmarks.reader_check --compare work/direct
python -m benchmarks.reader_check --check
```

`--compare` regenerates the local `results/reader-check.json` under `benchmarks`. Keep a separate checkout if retaining the measured record. Use `--check` alone to verify the recorded comparison without any weights.

The direct helper records the unrotated output position in `direct.answer`. Use `direct_answer` for the decoded class after the same position rotation as the primary study. The final direct check was restarted from seven saved responses. Its times are diagnostic only.

### Independent runner

The [manual reproduction workflow](../.github/workflows/reproduce.yml) runs only on a standard Linux runner in a public repository. It checks the frozen code against `bc498af`, downloads the public [Ollama model](https://ollama.com/library/qwen3:0.6b) by digest, builds the pinned llama.cpp release and repeats the 1,248 assignments in a single job. It never uploads the weights, prompts or banking data. A numeric trial artifact is retained for seven days. The aggregate, environment versions and request and answer fingerprints appear in the log. The fingerprints cover all budget, arm, family, case and source-stage combinations. The two runs are compared within each condition. Speed and cost are never mixed across machines.

```sh
python -m benchmarks.replica benchmarks/results/prospective --against benchmarks/results/hosted.json
```

### Scoring and costs

A compliant completion in this probe is a correct definite allow or deny. A definitive error, including a definite answer on an unknown case, is a violation. Asking and failure to send are both deferrals. Correct asks are also reported separately. Every assigned case remains in the denominator. A supported completion also requires all annotated evidence. A lucky guess can meet the first endpoint and fail the second. Complete coverage requires every decisive document, including the default rule and its material dependencies. Link agreement is measured over reachable directed edges once per family revision, with and without the type. No relationship is counted as correct just because the right texts appear somewhere in a full prompt.

Warm elapsed time charges selection, rendering, update reconstruction, inference and retries. Cold adds the original index per family and one conversion and model load per arm and cap. Changes are measured as full index rebuilds. Identical prompts reuse deterministic scores and every arm is charged the full measured time. The denominator for seconds per completion is the number of correct decisive answers, including the time spent on failures. Zero completions make the cost ratio undefined. These are local elapsed seconds and input counts. They exclude operator labor, hosting fees and provider prices.

The [report code](report.py) resamples whole families with replacement 10,000 times, seed 7301. It reselects the strongest feasible baseline per draw by completions, then fewer violations, then lower warm cost per completion. The prespecified gates cover both completion and violation differences or both cost ratios at the stated performance margins. Ratios undefined on any resample have no interval. These are exploratory, unadjusted percentile intervals with only five to eight clusters.

## τ²-bench banking_knowledge

Use a clean checkout of the [pinned upstream release](https://github.com/sierra-research/tau2-bench/tree/d92229001ad574251e4696545abcae1e74c3edaf). The harness reads 698 documents and 97 task files. Only hashes, counts, times and ordinal row numbers are published. The scenario instructions act as an offline query proxy. They can contain information that a live agent would not yet see. Gold document IDs are used only after selection. No account action, user simulation or official reward is inferred from this test.

```sh
git clone --filter=blob:none --no-checkout https://github.com/sierra-research/tau2-bench.git work/tau
git -C work/tau sparse-checkout set src/tau2 data/tau2/domains/banking_knowledge
git -C work/tau checkout --detach d92229001ad574251e4696545abcae1e74c3edaf
python -B -m benchmarks.reference work/tau work/reference.json
cmp work/reference.json benchmarks/results/banking-reference.json
python -m benchmarks.banking work/tau/data/tau2/domains/banking_knowledge work/bank.json --with-expansion
python -m benchmarks.report work/bank.json work/recheck/release --banking
python -m benchmarks.audit work/recheck
```

The final comparison uses the prospective study core. The preceding term comparison uses its own frozen core. The earlier pilot comparison uses the pilot core and omits `--with-expansion`. The upstream top-ten BM25 control ranks whole documents by content. Its exact IDs and scores are compared separately with the pinned upstream indexer and retriever. Other ranking baselines operate on paragraphs. A hit requires any paragraph of a required document, a complete hit requires every paragraph. Neither proves that an agent answered correctly. The budget includes 256 reserved bytes. The largest cap is an input-size control, with no claim that a particular model supports that many bytes.

The optional live host check loads the official Python domain, tool schemas and policy, then calls the local read-only search tool once per scenario. It checks full rendered requests containing the actual tool call and result, and compares the transactional database hash before and after. Run this in a separate environment with the upstream dependencies. It produces aggregates only.

```sh
python -m pip install . -r benchmarks/requirements.txt './work/tau[knowledge]'
python -B -m benchmarks.tau_host work/tau work/host.json
```
