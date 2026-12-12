from dataclasses import asdict

import pytest

from policy_scope import PolicyScope
from policy_scope.airline import AMENDED, STANDARD, cancellation, documents
from policy_scope.langgraph import EvidenceNode


def test_binding_snapshot_and_redispatch():
    scope=PolicyScope(documents())
    current=[cancellation()]
    node=EvidenceNode(lambda key:(scope,current[0],STANDARD))
    state=node({"key":"123"})
    assert not state["reconsider"] and "Q7J4" not in str(state)
    current[0]=cancellation(booking="ZZ41")
    result=node.before_dispatch("123", state["reviewed"])
    assert {"arguments","confirmations","request"}<=set(result.changed)
    assert result.reconsider
    assert state["reviewed"]!=asdict(result.bundle.receipt)


@pytest.mark.parametrize("amended,reply",[(False,True),(True,True),(False,False)])
def test_real_interrupt_resume(amended,reply):
    pytest.importorskip("langgraph")
    from langgraph.checkpoint.memory import InMemorySaver
    from langgraph.types import Command
    scope=PolicyScope(documents())
    node=EvidenceNode(lambda key:(scope,cancellation(),STANDARD))
    graph=node.compile(InMemorySaver())
    config={"configurable":{"thread_id":"x"}}
    paused=graph.invoke({"key":"k"},config)
    event=paused["__interrupt__"][0].value
    if amended:
        scope.upsert(AMENDED)
    result=graph.invoke(Command(resume=event["receipt"] if reply else {"approved":True}),config)
    assert result["reconsider"]==(amended or not reply)
    assert ("sources" in result["changed"])==amended
    assert ("review_receipt_mismatch" in result["issues"])!=reply


def test_sqlite_checkpoint_reopen(tmp_path):
    pytest.importorskip("langgraph.checkpoint.sqlite")
    from examples.checkpoint import step
    db=tmp_path/"state.sqlite"
    before=step(db,resume=False)
    after=step(db,resume=True)
    assert before["reading"]=="Medical waiver applies"
    assert after["reading"]=="Fare restriction stands" and after["reconsider"]
    assert before["receipt"]!=after["receipt"]
