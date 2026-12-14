"""Post-hoc literal title baseline and full-context control for the named study."""

from __future__ import annotations

import re

from policy_scope import utf8_bytes
from policy_scope.prose import passages
from policy_scope.provenance import canonical, loads, sha
from policy_scope.render import render

from .holdout import corpus
from .named import CAPS, DATA, OUT, read
from .report import load_rows


def literal(docs, action):
    """Follow whole-word title mentions without classifying relationships."""
    pages = [p for d in docs for p in passages(d)]
    names = {p.heading.casefold(): p for p in pages}
    queue = [names[action.replace("_", " ").casefold()]]
    selected = []
    while queue:
        page = queue.pop(0)
        if page in selected:
            continue
        selected.append(page)
        for title, destination in names.items():
            if re.search(r"\b" + re.escape(title) + r"\b", page.text.casefold()):
                queue.append(destination)
    return tuple(selected)


def check():
    data = loads(DATA.read_bytes())
    rows = load_rows(OUT / "trials.ndjson")
    records = {(r["family"], r["case"], r["stage"], r["limit"], r["arm"]): r for r in rows}
    details = []
    for i, f in enumerate(data):
        score = dict(
            name=f["name"],
            scope=0,
            literal=0,
            native=0,
            disconnected=0,
            inferred=0,
            supplied=0,
            identical=0,
            covered=0,
            violations=0,
            deferrals=0,
            maximum_full=0,
            maximum_scoped=0,
        )
        for stage in ("before", "after"):
            docs = corpus(f, stage == "after")
            selected = literal(docs, f["action"])
            for j, c in enumerate(f["cases"]):
                request = {
                    "messages": [
                        {"role": "system", "content": "Read the named policy and its conditions."},
                        {
                            "role": "user",
                            "content": canonical(
                                dict(action=f["action"], facts=c["facts"], question=f["question"])
                            ),
                        },
                    ]
                }
                whole = render(request, (), documents=tuple(docs))
                large = utf8_bytes(whole) + 32
                if large > CAPS[1] or read(whole) != c[stage]:
                    raise ValueError("large control incomplete or incorrectly labeled")
                score["maximum_full"] = max(score["maximum_full"], large)
                for arm in ("native", "full", "scope"):
                    record = records[i, j, stage, CAPS[1], arm]
                    if (
                        record["mode"] != "full"
                        or record["prompt_hash"] != sha(canonical(whole))
                        or len(record["passages"]) != 10
                    ):
                        raise ValueError("large context is not the original full request")
                compact = render(request, selected)
                exact = utf8_bytes(compact) + 32
                payload = compact if exact <= CAPS[0] else None
                answer = read(payload)
                score["literal"] += int(answer == c[stage] and answer in {"allow", "deny"})
                score["violations"] += int(answer != c[stage] and answer in {"allow", "deny"})
                score["deferrals"] += int(answer in {"defer", "ask"})
                score["covered"] += int(
                    payload is not None and set(c["decisive"]) <= {p.document for p in selected}
                )
                scope = records[i, j, stage, CAPS[0], "scope"]
                score["identical"] += int(
                    payload is not None and scope["prompt_hash"] == sha(canonical(payload))
                )
                score["maximum_scoped"] = max(score["maximum_scoped"], scope["used"] + 32)
                for k in ("native", "scope", "inferred", "supplied", "no_links"):
                    predicted = records[i, j, stage, CAPS[0], k]["answer"]
                    score["disconnected" if k == "no_links" else k] += int(
                        predicted == c[stage] and predicted in {"allow", "deny"}
                    )
        details.append(score)
    return details
