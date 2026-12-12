from dataclasses import asdict

import pytest

from policy_scope import PolicyScope
from policy_scope.airline import AMENDED, STANDARD, cancellation, documents
from policy_scope.langgraph import EvidenceNode


def test_binding_snapshot_and_redispatch():
    scope = PolicyScope(documents())
    current = [cancellation()]
    node = EvidenceNode(lambda key: (scope, current[0], STANDARD))
    state = node({"key": "123"})
    assert not state["reconsider"] and "Q7J4" not in str(state)
    current[0] = cancellation(booking="ZZ41")
    result = node.before_dispatch("123", state["reviewed"])
    assert {"arguments", "confirmations", "request"} <= set(result.changed)
    assert result.reconsider
    assert state["reviewed"] != asdict(result.bundle.receipt)


@pytest.mark.parametrize("amended,reply", [(False, True), (True, True), (False, False)])
def test_real_interrupt_resume(amended, reply):
    pytest.importorskip("langgraph")
    from langgraph.checkpoint.memory import InMemorySaver
    from langgraph.types import Command

    scope = PolicyScope(documents())
    node = EvidenceNode(lambda key: (scope, cancellation(), STANDARD))
    graph = node.compile(InMemorySaver())
    config = {"configurable": {"thread_id": "x"}}
    paused = graph.invoke({"key": "k"}, config)
    event = paused["__interrupt__"][0].value
    if amended:
        scope.upsert(AMENDED)
    result = graph.invoke(Command(resume=event["receipt"] if reply else {"approved": True}), config)
    assert result["reconsider"] == (amended or not reply)
    assert ("sources" in result["changed"]) == amended
    assert ("review_receipt_mismatch" in result["issues"]) != reply


def test_sqlite_checkpoint_reopen(tmp_path):
    pytest.importorskip("langgraph.checkpoint.sqlite")
    from examples.checkpoint import step

    db = tmp_path / "state.sqlite"
    before = step(db, resume=False)
    after = step(db, resume=True)
    assert before["reading"] == "Medical waiver applies"
    assert after["reading"] == "Fare restriction stands" and after["reconsider"]
    assert before["receipt"] != after["receipt"]


def test_context_node_delivers_exact_budgeted_payload_in_real_graph():
    pytest.importorskip("langgraph")
    from langgraph.graph import END, START, StateGraph

    from policy_scope import utf8_bytes
    from policy_scope.langgraph import ReviewState

    class ReaderState(ReviewState, total=False):
        reading: str

    scope = PolicyScope(documents())
    node = EvidenceNode(lambda k: (scope, cancellation(), STANDARD))
    received = []

    def reader(bundle):
        assert not bundle.issues and bundle.request is not None
        assert utf8_bytes(bundle.request) == bundle.used
        assert bundle.request["messages"][:-1] == cancellation().data()["request"]["messages"]
        received.append(bundle.request)
        return {"reading": "illness" if "reason is illness" in str(bundle.request) else "amended"}

    workflow = StateGraph(ReaderState)
    workflow.add_node("supply", node.context_node(reader))
    workflow.add_edge(START, "supply")
    workflow.add_edge("supply", END)
    result = workflow.compile().invoke({"key": "r17"})
    assert result["reading"] == "illness" and len(received) == 1
    assert "insurance#medical-waiver" not in str(result)
    scope.upsert(AMENDED)
    assert node.before_dispatch("r17", result["reviewed"]).reconsider


def test_model_callback_cannot_replace_host_bindings():
    scope = PolicyScope(documents())
    node = EvidenceNode(lambda k: (scope, cancellation(), STANDARD))
    with pytest.raises(ValueError, match="separate"):
        node.context_node(lambda b: {"reviewed": {}})({"key": "test"})


@pytest.mark.parametrize("state", [{}, {"key": " "}, {"key": None}, {"key": 3}])
def test_graph_rejects_unbound_keys_before_access(state):
    node = EvidenceNode(lambda key: pytest.fail("host lookup with invalid key"))
    with pytest.raises(ValueError, match="host key"):
        node(state)
    with pytest.raises(ValueError, match="host key"):
        node.context_node(lambda bundle: {})(state)


def test_resume_rejects_missing_saved_snapshot_before_interrupt():
    pytest.importorskip("langgraph")
    node = EvidenceNode(lambda key: pytest.fail("missing snapshot"))
    for state in ({"key": "k"}, {"key": "k", "reviewed": {}}, {"key": "k", "issues": []}):
        with pytest.raises(ValueError, match="saved receipt"):
            node.resume(state)


@pytest.mark.parametrize(
    "field",
    ["action", "arguments", "confirmations", "facts", "caller", "request", "budget", "sources"],
)
def test_resume_and_last_dispatch_recheck_original_review(field):
    pytest.importorskip("langgraph")
    from langgraph.checkpoint.memory import InMemorySaver
    from langgraph.types import Command

    from policy_scope import Budget, Caller, Decision, Receipt

    catalog = PolicyScope(documents())
    call = cancellation()
    budget = STANDARD

    def resolve(key):
        assert key == "host-key"
        return catalog, call, budget

    node = EvidenceNode(resolve)
    graph = node.compile(InMemorySaver())
    config = {"configurable": {"thread_id": field}}
    paused = graph.invoke({"key": "host-key"}, config)
    event = paused["__interrupt__"][0].value
    original = node.evidence("host-key").receipt
    assert event["receipt"] == original.digest

    # Change exactly one host input. Deliberately leave the earlier conversation
    # intact when the proposed call changes, as a stale host might do.
    kwargs = dict(action=call.action, caller=call.caller, roots=call.roots, **call.data())
    if field == "sources":
        catalog.withdraw("insurance", revision="3")
    elif field == "budget":
        budget = Budget(120, 32)
    elif field == "caller":
        kwargs[field] = Caller("other-reader")
    elif field == "confirmations":
        kwargs[field][0]["event"] = "correction"
    elif field == "request":
        kwargs[field]["model"] = "different-template"
    elif field == "facts":
        kwargs[field]["insurance"] = "inactive"
    elif field == "arguments":
        kwargs[field]["booking"] = "DIFFERENT"
    else:
        kwargs[field] = "change_booking"
    call = Decision(**kwargs)

    state = graph.invoke(Command(resume=original.digest), config)
    assert state["reconsider"] and field in state["changed"]
    assert Receipt(**state["reviewed"]) == original
    assert state["latest"] != state["reviewed"]
    final = node.before_dispatch("host-key", state["reviewed"])
    assert final.reconsider and list(final.changed) == state["changed"]
    assert state["latest"] == asdict(final.bundle.receipt)
    if field == "sources":
        assert "missing_evidence" in state["issues"]
        assert "waiver" not in str(final.bundle.request)
    if field == "budget":
        assert "insufficient_space" in state["issues"] and final.bundle.request is None
