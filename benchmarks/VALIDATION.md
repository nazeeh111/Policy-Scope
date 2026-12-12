# Independent validation of the revised reader

The original six families are now development data. The first results remain
attached to commit 3c650791f1497736012a97ad12f7ee497e6220d6. It did poorly
on named criteria, the direction of precedence and the cost of repeated labels.
After correcting those problems, freeze the revised reader and request five
new fictional families from a separate fresh-context reviewer. Do not show the
reviewer this code, parser examples or first families.

Use three fact sets per family under both current and amended wording. Cases
must include an unknown deciding fact and both possible definite outcomes.
Use one headed paragraph per document and hash-sorted opaque IDs. The reader
sees the question, facts and returned text. Ordinary retrieval receives the
action, question, facts and complete approved document collection. Hold back
all gold supporting documents, annotated edges, designated entry point and
labels from ordinary retrieval. Keep revisions of a case together for all
paired statistics.

Apply the decision rule and cost conventions from [the first plan](PROTOCOL.md).
The comparison is exploratory. Use a smaller cap of 384 tokens including one
answer token and a large cap of 2,048. Also run an independent byte-based
retrieval check with 1,536 and 8,192 bytes including a 32-byte reserve.
Read the same exact Qwen3 0.6B prompts on CPU using float32 math on decoded
GGUF weights. Disable thinking. The original letters produced a strong
preference for one label in early trials. For this new test, rotate the three
answer positions by (family index + case index) modulo three. Keep the same
positions across amendments, budgets and arms. Never select a mapping from
a target value. Record logits and response mapping so each decision can be
regraded. A missing request counts as a technical deferral in every arm.

Keep the seven comparison methods and the automatic scope arm. For a separate
three-way link diagnostic, give the disconnected, inferred and supplied arms
the **same annotated root** to isolate errors in link expansion. These three
arms bypass ordinary entry-point discovery. They all use the same renderer,
budget, closure algorithm, one-pass reader and enforcement. Exclude all three
diagnostics from baseline selection. Score both typed and untyped links.
The supplied arm receives the annotated edges, including any errors in them.
Treat differences from the main run as diagnostic.

No documents or model weights from the banking benchmark enter this validation.
No prompt or metric optimization on the new cases. Report any grading
exceptions or incomplete runs with the affected denominators.
