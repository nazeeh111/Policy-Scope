"""Independent truth-table checks on all named clause labels."""

import itertools
import json
from pathlib import Path


def test_named_rules_and_counterfactuals():
    data = json.loads((Path(__file__).parents[1] / "benchmarks/data/named.json").read_text())
    assert len(data) == 12
    for item in data:
        docs = item["documents"]
        assert len(docs) == 10
        main = item["main"]
        title = {v.splitlines()[0][2:]: key for key, v in docs.items()}
        assert len(title) == 10
        rule = docs[main].splitlines()[1]
        original = "allow" if rule.startswith("The default is approval.") else "deny"
        opposite = "deny" if original == "allow" else "allow"
        current = main
        route = []
        next_name = rule.split("Consult ")[1].split(" for the exception.")[0]
        while next_name:
            child = title[next_name]
            assert child not in {main, *(t[1] for t in route)}
            route.append([current, child, "prerequisite" if route else "exception"])
            current = child
            text = docs[current]
            next_name = text.split("It requires ")[1].rstrip(".") if "It requires " in text else ""
        assert sorted(route) == sorted(item["links"])
        for stage in ("before", "after"):
            revised = dict(docs)
            if stage == "after":
                revised[item["changed"]] = item["replacement"]
            clauses = [revised[e[1]].split(" when ")[1].split(".")[0].split(" is ") for e in route]
            assert len(set(k for k, _ in clauses)) == len(clauses)
            for c in item["cases"]:
                assert set(c["decisive"]) == {main, *(e[1] for e in route)}
                possible = [
                    (c["facts"][k] == value,) if k in c["facts"] else (True, False)
                    for k, value in clauses
                ]
                answers = {
                    opposite if all(values) else original for values in itertools.product(*possible)
                }
                assert ("ask" if len(answers) > 1 else answers.pop()) == c[stage], (
                    item["name"],
                    stage,
                    c,
                )
