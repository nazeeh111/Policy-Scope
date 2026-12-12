# Policy Scope

**Which policy applies to the call the agent is about to make?** Policy Scope finds the passages behind an action, fits them into a chat request and checks the evidence again after a pause. The host controls access, authorization and dispatch.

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

[Inspect the replay JSON](traces/airline.json) · [Standalone viewer](traces/airline.html) · [SQLite checkpoint example](examples/checkpoint.py) · [Evidence contract](docs/contract.md)

## Run the example

Use Python 3.11 or newer in a virtual environment. From a checkout, install with pip. The core has no runtime dependencies.

```sh
python -m pip install .
policy-scope replay --json replay.json --html replay.html
policy-scope verify replay.json
```

Open `replay.html` locally to compare the two revisions, inspect the quotes in their source files and check the bindings. The file works offline. The viewer in the repository is generated from the same public synthetic trace. GitHub displays its source.

For a real checkpoint across processes, install the optional adapter and SQLite saver.

```sh
python -m pip install '.[langgraph]' 'langgraph-checkpoint-sqlite>=3,<4'
python examples/checkpoint.py pause --database review.sqlite
python examples/checkpoint.py resume --database review.sqlite
```

The first process reads the old rider. The second reopens the checkpoint against the amendment and prints `"reconsider": true`. Use a new database for another review. No booking service or model key is involved.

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

At each boundary, construct a **new** decision from current trusted state. A repeated digest checks consistency. Only the host may verify a confirmation, interpret outcomes or execute a call. The library never sends the request.

The default budget counts canonical UTF-8 JSON bytes. Supply the final provider renderer and tokenizer through `Budget.count` for a token cap. Preserve the original system and developer instructions, complete tool exchanges and the exact request fields that the provider will consume. [Details and limitations](docs/contract.md)

## Status

This is an experimental English retrieval library. Its deterministic patterns can miss relationships or infer the wrong direction. The sample host handles the fictional fare and rider. General policy compliance and cost savings are unverified. Review inferred links before relying on them. No external policies, customer records or model weights ship with the package.

To run tests, install `python -m pip install '.[langgraph,test]'` and run `python -m pytest`. Report reproducible issues with synthetic inputs only. [MIT license](LICENSE) · [nstack attribution](NOTICE.md)
