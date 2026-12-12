"""Regression checks for records that can be published without upstream content."""

from pathlib import Path

from policy_scope.provenance import loads

ROOT = Path(__file__).parents[1] / "benchmarks" / "results"


def test_published_bank_records_are_paired_ordinal_counts():
    reference = loads((ROOT / "banking-reference.json").read_bytes())
    assert reference["matched"] == reference["queries"] == 97
    runs = sorted(ROOT.glob("*/banking.rows.json"))
    assert runs
    pairing = None
    for path in runs:
        raw = loads(path.read_bytes())
        assert raw["revision"] == reference["revision"]
        assert raw["corpus_sha256"] == reference["corpus_sha256"]
        assert raw["official_rewards"] is None
        for condition in raw["results"]:
            rows = condition["rows"]
            assert [r["task"] for r in rows] == list(range(97))
            needs = [r["n_required"] for r in rows]
            assert all(n > 0 for n in needs)
            if pairing is None:
                pairing = needs
            assert pairing == needs
            for r in rows:
                assert set(r) == {
                    "task",
                    "n_required",
                    "hits",
                    "complete",
                    "joint",
                    "joint_complete",
                    "deferred",
                    "used",
                    "seconds",
                    "issues",
                }
                assert r["deferred"] == (r["used"] == 0)
                if condition["limit"] == 2_097_152:
                    assert r["joint_complete"]
    host = loads((ROOT / "banking-host.json").read_bytes())
    assert host["official_task_rewards"] is None
    assert host["upstream"] == reference["revision"] and host["database_unchanged"]
    counts = host["counts"]
    assert counts["tool_exchanges"] == 97
    for cap in (16_384, 65_536, 2_097_152):
        assert counts.get(f"rendered_{cap}", 0) + counts.get(f"no_request_{cap}", 0) == 97


def test_live_changes_are_not_confused_with_coverage():
    all_runs = loads((ROOT / "lifecycle.json").read_bytes())
    assert set(all_runs["studies"]) == {"pilot", "validation", "expansion", "prospective"}
    for runs in all_runs["studies"].values():
        for name, m in runs["methods"].items():
            assert m["amendment_rechecked"] == m["withdrawal_rechecked"] == m["n"]
            assert m["affected_quote_after"] <= m["n"] - m["insufficient_after_review"]
            if name == "reviewed":
                assert m["stale_annotation_on_amendment"] == m["n"]
                assert m["withdrawal_missing_evidence"] == m["n"]
