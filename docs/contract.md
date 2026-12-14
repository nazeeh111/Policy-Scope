# Evidence contract

## What the host supplies

Create a separate `PolicyScope` for each tenant. Provide one current revision per document. A document is invisible until explicitly approved. All the labels in its `requires` set must appear in the trusted caller's grants. Only approved visible documents participate in search, graph construction, packing and output. The host must also filter the original chat, facts and tool payloads. Never accept model-generated grants, revisions or approvals.

A `Decision` snapshots strict JSON arguments, typed facts, confirmations, the caller, optional roots and query, and the complete original chat request. Use a stable user or service subject. Include the identity and revision of each external fact and confirmation in those JSON values if they matter. Treat duplicate keys, non-finite values and coerced keys as errors. New inputs require a new decision.

`Document("guide", "7", "# Returns\n…", approved=True)` yields a `guide#returns` reference. Blank lines and headings separate paragraphs. Repeated headings or additional paragraphs get suffixes such as `:2`. Locations are one-based inclusive lines and zero-based half-open Python string offsets. `Passage.verify(document)` checks the quote and source digest. Use explicit `roots=("guide#returns",)` to route a known operation. Otherwise the library matches action words against headings and falls back to lexical search.

## Relationships and open questions

Links point from a rule to the evidence needed to interpret it. The prose reader recognizes defined terms, named sections in requirements, precedence and exception language, and local Markdown cross-references. It treats link targets as catalog identifiers, never as paths to open. Each inferred link carries a basis. Host-provided `Link(source, target, kind)` records are labeled `supplied` even if inference finds the same edge. A missing endpoint that a visible rule references raises a generic evidence gap. The absence of a private, unreferenced rule cannot be discovered by an unprivileged reader.

Simple English clauses such as “when insurance is active and reason is illness” produce typed fact tests. Exact JSON types matter. Missing, null or incompatible values leave a test open. An unsatisfied conjunction excludes only that reading. Alternatives and their source text remain inspectable. Complex clauses may require human interpretation. For explicit mappings use `conditions={"guide#returns": (Test("/account/verified", True),)}`. These host tests replace parsing for that passage and are tagged separately. Editing, withdrawing or reclassifying a source drops its tests and touching supplied links. A stale annotation blocks a clean recheck. After reviewing the new texts, use `scope.replace_annotations(links=..., conditions=...)` to atomically replace the full annotation set. Omitted groups are cleared. An applicability label describes a condition. It grants no permission.

`upsert(document)` replaces the current revision and drops materialized indexes. Within one scope a revision cannot be reused for different text. To withdraw, include the expected current revision. The in-memory scope remembers lost dependencies and omits withdrawn text. Re-instantiation needs the host's authoritative latest catalog. Persist reviewed receipts, supplied links and amendment or withdrawal history in the host if reviews span processes. A fresh catalog alone cannot infer deleted text. A changed receipt still detects the lost revision.

Automatic search binds all approved revisions visible to this caller, including candidates that did not make it into the request. This makes a changed or withdrawn exception a reason to review even if the parser never discovered the link. It can also cause reviews for unrelated visible edits. With explicit roots and a scoped request, only the dependency chain and resulting evidence are bound. This is suitable when the host maintains a reviewed mapping. A complete request binds every visible revision. Visibility is applied before hashing. Changes to inaccessible material alone should leave a caller's receipt unchanged.

Use `expand_terms=True` to try additional English patterns for named outcomes, qualification periods, requirements satisfied by a criterion, and authority shared across two clauses. These are inferred links, including when a shared phrase appears in both passages. A title alone does not settle a conflict. The pass is optional and requires `infer_links=True`. The default pass also flags some missing named references, for example “Consult Special Returns.” An implicit exception with no detectable reference can be missed entirely. A clean set of issues cannot establish policy completeness.

### Reviewing a known dependency

When a host reviews a mapping outside its write transaction, capture `scope.annotation_revision` alongside the exact documents used for that review. Pass this value to `scope.replace_annotations(expected_revision=revision, links=..., conditions=...)`. A mismatch raises `ValueError` before installing the proposed annotations. An unrelated edit also invalidates this whole-catalog check. Keep this digest in trusted host storage since it includes restricted and draft sources. It is independent of the caller-visible decision receipt. Across process restarts, the host must retain distinct revision identities or a durable version counter if the same text and revision can be reactivated.

A supplied reference whose destination becomes unavailable keeps a generic gap for callers who could never read that destination. A reviewed replacement may point to a renamed section. Unresolved inferred dependencies remain in force. A phrase such as “does not override” can identify a relevant rule without resolving a conflict in its favor. These English patterns cannot disambiguate every form of negation.

The [reviewed airline example](../examples/reviewed.py) supplies the root, precedence, exception, prerequisite and definition edges and explicit tests for the two versions of the rider. Run it from the checkout after installing the package.

```sh
python examples/reviewed.py
```

For revision 3 it reports the medical waiver. Registering revision 4 drops the old annotations and signals a gap until the host has reviewed the replacement. The example then supplies the complete revision-4 mapping and reports the fare restriction. The original receipt still requires reconsideration. Review and apply annotations against the same source snapshot in your host transaction.

## Rendering and rechecking

`Budget(limit, reserve=0)` counts the entire canonical JSON body in UTF-8 bytes, including tools, schemas, history, structured-output settings, and an appended user-role message of quoted policy data. Keep the exact return value for dispatch. Use a complete counter for any provider-specific token limit.

```python
budget = Budget(8192, reserve=512, count=count_complete_chat, unit="host-template-v3-tokens")
```

The callable receives a copy of the full payload. Count the actual model template, tools, wrappers and generation prefix. Include provider overhead in the count or reserve. A bytes cap alone gives no guarantee about a token limit. The library supports chat messages with complete assistant tool-call groups and contiguous results. It rejects unfinished, reused or orphaned calls and legacy function exchanges. Resolve any pending action in host state and provide only complete conversation turns. No history is summarized or reordered. Policy text, user text and tool output stay out of higher-authority instructions. Delimiters alone cannot prevent a model from misreading untrusted data.

By default the complete approved policy wins when it fits. Use `prefer_full=False` for deployments where a scoped request has measured better outcomes. Full policy is still a fallback if the labeled excerpts are too large. A budget failure returns no request, an empty passage list and `insufficient_space`. The `required` field includes the reserve. A request may still be present for missing evidence, facts or conflicts so the host can ask for clarification. Always inspect issues.

Call `scope.reconsider(previous_receipt, fresh_decision, budget)` immediately before dispatch. `Recheck.changed` lists changed components. `reconsider` is true on any change or unresolved issue. An unchanged, issue-free receipt means the evidence is consistent with that snapshot. It does not verify caller authority, signatures, scope of consent, chronology of revisions, truth of facts or model compliance. Protect the check and dispatch against concurrent changes at the host, for example with a transaction and a conditional write against current source and fact versions. The host owns idempotency.

### Plan a byte budget

`policy-scope inspect INPUT --budget-plan` adds a `budget_plan` object.
The Python method returns the ordinary bundle and a separate plan for the
same snapshot. Try it from a checkout with the synthetic airline fixture.

```python
from policy_scope import Budget, PolicyScope
from policy_scope.airline import cancellation, documents

scope = PolicyScope(documents())
decision = cancellation()
bundle, plan = scope.plan_budget(decision, Budget(1024, reserve=128))
print(plan.trace()["transitions"])
assert plan.mode_at(1024) == bundle.mode
```

The planner measures the original host JSON and renders both the selected
passages and the full approved documents visible to this caller. It can
therefore do more work than `decide`. Each representation has a
`request_bytes` total and its increase over `host_bytes` in `policy_bytes`.
`required` includes the reserve. `shortfall` is zero for a fitting alternative.
The full row is null when there are no visible approved documents.

Read `transitions` in order. Each `from_limit` is inclusive and the listed
mode holds until the next switch. Repeated headings and source labels can
make a collection of excerpts larger than the full text. If the host prefers
excerpts, full text may fit first and later give way to scoped passages.
When no passage matches, even the bare request can fit. Always inspect
`bundle.issues` and the selected evidence.

The plan itself contains counts and modes only. The surrounding CLI inspection
still includes quotes. Changing the cap changes the binding, so repeat the
review with current inputs. This tool measures the library's canonical
[UTF-8 JSON](https://www.rfc-editor.org/rfc/rfc8259#section-8.1).
[Chat templates](https://huggingface.co/docs/transformers/chat_templating)
can change token counts. For a custom counter, continue using `decide`.
Planning refuses custom counters before invoking them.

## LangGraph

`node.context_node(read)` supplies the selected `Bundle` to a host callback. Send only its measured request after checking the issues. The callback returns a dictionary of graph state updates, such as a summary, and cannot replace the receipt or host key. The graph persists any fields you return. Keep raw policy text and private facts out of checkpointed summaries unless the storage and readers are authorized. Reading and review nodes must be safe to run again.

`EvidenceNode(resolve)` is a callable snapshot node. A trusted `resolve(key)` returns the current scope, decision and budget. Use its `evidence(key)` at the point of review and verify that the displayed receipt matches the checkpoint. The optional compiled graph pauses on a receipt and re-resolves the host key after the interrupt returns. Resume with the digest of the evidence actually shown. A boolean or mismatched resume token cannot substitute facts or consent. Check `before_dispatch(key, state["reviewed"])` again against the original receipt. On changes, collect and present a new review.

The graph persists an opaque host key, digests and issues on its own channels. Keep the checkpointer private. Hashes can reveal low-entropy data by guessing. `bundle.trace()` omits quotes, binding components and input values by default. `include_text=True`, CLI inspection and generated replay files can include sensitive policy, so limit them to authorized readers. The checked-in demo uses only synthetic values.
