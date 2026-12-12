import json
from dataclasses import asdict, replace
from pathlib import Path

import pytest

from policy_scope import Budget, Caller, Decision, Document, PolicyScope, Receipt
from policy_scope import Test as FactTest
from policy_scope.airline import STANDARD, cancellation, documents, host_reading
from policy_scope.cli import main, viewer
from policy_scope.prose import passages
from policy_scope.provenance import canonical, loads


def test_stale_writer_and_snapshot_changes():
    s = PolicyScope(documents())
    original = documents()[0]
    b = s.decide(cancellation(), STANDARD)
    assert b.receipt.matches_inputs(cancellation())
    changed = cancellation(booking="X2")
    assert not b.receipt.matches_inputs(changed)
    assert "changed" in host_reading(b, changed)
    s.upsert(replace(original, revision="13"), expected_revision="12")
    with pytest.raises(ValueError, match="stale"):
        s.upsert(replace(original, revision="14"), expected_revision="12")
    assert any(p.revision == "13" for p in s.decide(cancellation(), STANDARD).passages)


def test_location_verification_checks_id_heading_and_line_separators():
    doc = Document("source", "v", "# Fee\rFirst line\r\rLine two\u2028and three.", True)
    rows = passages(doc)
    assert len(rows) == 2
    assert all(p.verify(doc) for p in rows)
    assert (rows[-1].line, rows[-1].end_line) == (4, 5)
    assert not replace(rows[0], ref="wrong").verify(doc)
    assert not replace(rows[0], heading="wrong").verify(doc)


def test_immutable_receipts_are_not_arbitrary_strings():
    b = PolicyScope(documents()).decide(cancellation(), STANDARD)
    with pytest.raises(ValueError):
        Receipt(**(asdict(b.receipt) | {"action": "cancel"}))
    assert not FactTest("/coverage", "active", True).evaluate({"coverage": "unknown"})
    assert FactTest("/coverage", "active", True).evaluate({"coverage": "unknown"}) is None


def test_inspect_and_reconsider(tmp_path, capsys):
    p = tmp_path / "call.json"
    source = loads((Path(__file__).parents[1] / "examples" / "cancellation.json").read_bytes())
    p.write_text(canonical(source))
    assert main(["inspect", str(p)]) == 0
    initial = loads(capsys.readouterr().out)
    assert "request" not in initial
    result = tmp_path / "before.json"
    result.write_text(canonical(initial))
    assert main(["inspect", str(p), "--previous", str(result)]) == 0
    assert not loads(capsys.readouterr().out)["reconsider"]
    rider = next(d for d in source["documents"] if d["id"] == "insurance")
    rider["revision"] = "4"
    rider["text"] = rider["text"].replace("illness", "evacuation")
    p.write_text(canonical(source))
    assert main(["inspect", str(p), "--previous", str(result), "--include-request"]) == 0
    amended = loads(capsys.readouterr().out)
    assert amended["reconsider"] and "sources" in amended["changed"]
    assert amended["request"]["messages"][-1]["role"] == "user"
    assert "evacuation" in amended["request"]["messages"][-1]["content"]
    result.write_text(canonical(initial | {"receipt": "0" * 64}))
    assert main(["inspect", str(p), "--previous", str(result)]) == 2
    assert "inconsistent" in capsys.readouterr().err


def test_replay_detects_tampering_and_cannot_overwrite_itself(tmp_path, capsys):
    p = tmp_path / "trace.json"
    assert main(["replay", "--json", str(p), "--html", str(p)]) == 2
    assert not p.exists()
    assert main(["replay", "--json", str(p)]) == 0
    trace = json.loads(p.read_text())
    trace["steps"][0]["reading"] = "tampered"
    p.write_text(canonical(trace))
    assert main(["verify", str(p)]) == 1
    assert "differs" in capsys.readouterr().err
    trace["steps"][0]["reading"] = "</script><h1>bad</h1>"
    assert "</script><h1>bad" not in viewer(trace)


def test_byte_bound_does_not_apply_to_host_counter():
    d = Document("one", "r", "# Fee\n" + "不可" * 500, True)
    s = PolicyScope([d])
    b = Budget(5, 1, lambda body: len(body["messages"]), "custom")
    assert s.decide(Decision("fee", {}, caller=Caller("a")), b).mode == "full"
