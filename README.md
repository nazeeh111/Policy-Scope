# Policy Scope

**Which policy applies to the call the agent is about to make?** Policy Scope finds the passages behind an action, fits them into a chat request and checks the evidence again after a pause. The host controls access, authorization and dispatch.

[Download the airline viewer](https://github.com/nazeeh111/Policy-Scope/releases/download/v0.2.0/airline.html) · [Compare the experiments](https://github.com/nazeeh111/Policy-Scope/releases/download/v0.2.0/decisions.html) · [Results](benchmarks/RESULTS.md) · [Evidence contract](docs/contract.md)

**What changed in 0.2.0**

An edit to a restricted exception keeps the public evidence gap intact. Reviewed remaps can retire a renamed target. A negated override preserves both readings. Hosts can now reject annotation updates based on an obsolete catalog.

**When rules name their dependencies**, the deterministic reader completed 53 of 72 cases correctly at 1,024 bytes. It asked for the missing facts in the remaining 19 cases and made no wrong decisions. Native context completed 10 at that cap. A simple title lookup added after the experiment tied Policy Scope, and native context also tied it at 8,192 bytes. See the [new study and banking controls](benchmarks/FOLLOWUP.md).

**Free-form evidence.** On the [separate Linux run](benchmarks/RESULTS.md#timing-on-a-separate-linux-runner) at 384 tokens, native context, the default reader and optional term expansion each completed 7 of 48 decisions correctly. They produced 16, 18 and 20 violations respectively. The optional reader used less time per correct answer, but missed the safety margin. At 2,048 tokens all 48 scoped prompts matched the full native inputs. Use reviewed links for consequential exceptions.

## A cancellation during review

A passenger wants to cancel a Saver ticket six days after purchase. The fare rules prohibit it. A separate rider makes an exception for illness. While the review is paused the insurer replaces *illness* with *evacuation*. With the same booking, confirmation and facts, the old reading expires.

| Replay | Evidence returned to the host |
| --- | --- |
| Active insurance, illness | Revision 3 covers illness |
| Inactive insurance | The fare restriction stands |
| Missing insurance status | Both readings remain possible. Ask for insurance |
| Amended during review | Revision 4 excludes illness. Reconsider |
| Rider withdrawn | The bundle loses a dependency. Review missing evidence |
| 120-byte limit | No sendable request. Nothing is truncated |
| 8,192-byte limit | The complete approved policy fits |

## Run the example

Use Python 3.11 or newer in a virtual environment. The [0.2.0 release](https://github.com/nazeeh111/Policy-Scope/releases/tag/v0.2.0) includes a wheel with no core runtime dependencies.

```sh
python -m pip install https://github.com/nazeeh111/Policy-Scope/releases/download/v0.2.0/policy_scope-0.2.0-py3-none-any.whl
policy-scope replay --json replay.json --html replay.html
policy-scope verify replay.json
```

Open `replay.html` locally to compare the two revisions, inspect the quotes in their source files and check the bindings. Both downloadable viewers work offline. The [airline viewer](traces/airline.html) is generated from the [public synthetic trace](traces/airline.json). The [experiment viewer](traces/decisions.html) compares methods and shows each source passage at both revisions.

From a checkout, install the core with `python -m pip install .`. Try the optional [LangGraph checkpoint example](examples/checkpoint.py) across two processes with a local SQLite saver.

```sh
python -m pip install '.[langgraph]' 'langgraph-checkpoint-sqlite>=3,<4'
python examples/checkpoint.py pause --database review.sqlite
python examples/checkpoint.py resume --database review.sqlite
```

The first process reads the old rider. The second reopens the checkpoint against the amendment and prints `"reconsider": true`. Use a new database for another review. No booking service or model key is involved.

For a custom review, start with the [sample input](examples/cancellation.json).

```sh
policy-scope inspect examples/cancellation.json > before.json
python -c 'import json, pathlib
p = json.loads(pathlib.Path("examples/cancellation.json").read_text())
d = next(d for d in p["documents"] if d["id"] == "insurance")
d.update(revision="4", text=d["text"].replace("illness", "evacuation"))
pathlib.Path("amended.json").write_text(json.dumps(p))'
policy-scope inspect amended.json --previous before.json
```

The second inspection reports the changed bindings and quotes the new rider. Add `--include-request` only in a private environment where the complete chat payload is safe to display.

## Why did the request miss its budget?

From a checkout installed with `python -m pip install .`, inspect the same
decision with a 1,024-byte cap. The planner is newer than the 0.2.0 wheel.

```sh
python -c 'import json, pathlib
p = json.loads(pathlib.Path("examples/cancellation.json").read_text())
p["budget"]["limit"] = 1024
pathlib.Path("small.json").write_text(json.dumps(p))'
policy-scope inspect small.json --budget-plan
```

The host request already uses 199 bytes. The plan counts both complete
alternatives and adds the 128-byte reserve once.

| Representation | Added policy bytes | Request bytes | With reserve | Shortfall |
| --- | ---: | ---: | ---: | ---: |
| Scoped passages | 722 | 921 | 1,049 | 25 |
| Full documents | 803 | 1,002 | 1,130 | 106 |

At 1,024 bytes the result has no request. The first usable byte limit for
this example is **1,049**. The sample prefers excerpts, so raising the
limit past 1,130 still selects the scoped request. Read
[`budget_plan.transitions`](docs/contract.md#plan-a-byte-budget) for all
actual switches. A fit leaves any missing facts and conflicts for review.

## Use your own prose

```python
from policy_scope import Budget, Caller, Decision, Document, PolicyScope

policy = PolicyScope([
    Document("manual", "5", "# Cancel order\nCancellation is prohibited.", approved=True),
    Document("rider", "2", "# Recall\nAn exception to Cancel order applies when recall is true.",
             approved=True),
])
decision = Decision(
    "cancel_order", {"order": "A81"}, caller=Caller("support"),
    confirmations=[{"event": "customer-reply-71", "order": "A81"}],
    facts={"recall": True},
    request={"messages": [{"role": "user", "content": "Cancel order A81."}]},
)
budget = Budget(4096, reserve=128)
bundle = policy.decide(decision, budget)
print(bundle.mode, bundle.issues, [p.ref for p in bundle.passages])

policy.withdraw("rider", revision="2")
check = policy.reconsider(bundle.receipt, decision, budget)
print(check.reconsider, check.changed, check.bundle.issues)
```

At each boundary, construct a **new** decision from current trusted state. A repeated digest checks consistency. Only the host may verify a confirmation, interpret outcomes or execute a call. The library never sends the request. For an exception that must always be considered, see the [reviewed link and condition example](examples/reviewed.py).

The default budget counts canonical UTF-8 JSON bytes. Supply the final provider renderer and tokenizer through `Budget.count` for a token cap. Preserve the original system and developer instructions, complete tool exchanges and the exact request fields that the provider will consume. [Details and limitations](docs/contract.md)

## Integrate with LangGraph

`EvidenceNode(resolve)` looks up trusted inputs using an opaque host key. Use `node.context_node(read)` to pass the bundle directly to a reader in your graph. Save its receipt and compare against a fresh lookup before dispatch.

```python
from langgraph.graph import END, START, StateGraph
from policy_scope import PolicyScope
from policy_scope.airline import AMENDED, STANDARD, cancellation, documents, host_reading
from policy_scope.langgraph import EvidenceNode, ReviewState

class DeskState(ReviewState, total=False):
    reading: str

scope = PolicyScope(documents())

def resolve(key):
    if key != "desk-17":
        raise KeyError(key)
    return scope, cancellation(), STANDARD

def read(bundle):
    # The host can pass bundle.request to its reader when the issues are resolved.
    return {"reading": host_reading(bundle, cancellation())}

node = EvidenceNode(resolve)
graph = StateGraph(DeskState)
graph.add_node("read_policy", node.context_node(read))
graph.add_edge(START, "read_policy")
graph.add_edge("read_policy", END)
state = graph.compile().invoke({"key": "desk-17"})
print(state["reading"])

scope.upsert(AMENDED, expected_revision="3")
check = node.before_dispatch(state["key"], state["reviewed"])
assert check.reconsider and "sources" in check.changed
print(host_reading(check.bundle, cancellation()))
```

This example uses a local reader for the fictional fare. In a host application, resolve the current caller, action, inputs and budget at every boundary. A callback's return value goes into graph state. Keep private text out of persistent state unless readers and storage are authorized.

## Status

This is an experimental English retrieval library. Its deterministic patterns can miss relationships or infer the wrong direction. The sample host handles the fictional fare and rider. General policy compliance and cost savings are unverified. Review inferred links before relying on them. No external policies, customer records or model weights ship with the package.

To run the library tests, install `python -m pip install '.[langgraph,test]'` and run `python -m pytest`. The [evaluation guide](benchmarks/README.md) lists the optional analysis dependencies and reproduction commands. Report reproducible issues with synthetic inputs only.

## Origins

Policy Scope began as Context Governor. [Tripwire](https://github.com/simonrueba/tripwire/tree/7e2d91194f836b807b21655f26813c869af32596) provided a reference for triggering context delivery at the point of use. Policy Scope uses the proposed action and the review boundary as its triggers. The library adapts nstack’s JSON evidence utilities, Markdown reference handling and checkpoint pattern. See [attribution](NOTICE.md) and the [MIT license](LICENSE).
