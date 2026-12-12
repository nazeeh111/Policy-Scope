# Policy Scope

**Which policy applies to the call the agent is about to make?** Policy Scope finds the passages behind an action, fits them into a chat request and checks the evidence again after a pause. The host controls access, authorization and dispatch.

A passenger wants to cancel a Saver ticket six days after purchase. The fare rules prohibit it. A separate rider makes an exception for illness. While the review is paused the insurer replaces *illness* with *evacuation*. With the same booking, confirmation and facts, the old reading expires.

[Offline viewer source](traces/airline.html) · [Replay JSON](traces/airline.json) · [Evidence contract](docs/contract.md) · [Evaluation](benchmarks/README.md)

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

From a checkout, use Python 3.11 or newer in a virtual environment. The core has no runtime dependencies.

```sh
python -m pip install .
policy-scope replay --json replay.json --html replay.html
policy-scope verify replay.json
```

Open `replay.html` locally to compare the two revisions, inspect the quotes in their source files and check the bindings. The file works offline. The [viewer in the repository](traces/airline.html) is generated from the same public synthetic trace. GitHub displays its source.

Try the optional [LangGraph checkpoint example](examples/checkpoint.py) across two processes with a local SQLite saver.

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

To run tests, install `python -m pip install '.[langgraph,test]'` and run `python -m pytest`. Report reproducible issues with synthetic inputs only. [MIT license](LICENSE) · [nstack attribution](NOTICE.md)
