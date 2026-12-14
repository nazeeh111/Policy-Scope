"""Controlled-language fixture. The reader only consumes the measured request."""

from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path

from policy_scope import Budget, utf8_bytes
from policy_scope.provenance import canonical, file_sha256, loads, sha
from policy_scope.render import LABEL, ROWS

from .audit import compare
from .holdout import corpus
from .methods import ARMS, Method
from .report import paired, summarize_arm, term_effect, validate

HOME = Path(__file__).parent
DATA = HOME / "data/named.json"
OUT = HOME / "results/named"
CAPS = (1024, 8192)
DEFAULT = re.compile(
    r"The default is (approval|refusal)\. Consult ([A-Za-z ]+) for the exception\."
)
CHECK = re.compile(
    r"(The exception applies|This condition holds) when ([a-z_]+) is ([a-z]+)\.(?: It requires ([A-Za-z ]+)\.)?"
)


def read(payload):
    """Parse quoted data anew without the selector's graph, issues or markers."""
    if payload is None:
        return "defer"
    messages = payload["messages"]
    if len(messages) != 3:
        return "defer"
    call = loads(messages[1]["content"])
    label, _, body = messages[2]["content"].partition("\n")
    lines = {}
    for row in loads(body):
        if label == LABEL:
            heading, _, text = row["text"].partition("\n")
            title = heading.removeprefix("# ")
        elif label == ROWS:
            title, text = row[-2:]
        else:
            return "defer"
        if title.casefold() in lines:
            return "defer"
        lines[title.casefold()] = text
    root = call["action"].replace("_", " ").casefold()
    default = DEFAULT.fullmatch(lines.get(root, ""))
    if default is None:
        return "defer"
    name = default[2].casefold()
    seen = set()
    checks = []
    while name:
        if name in seen:
            return "defer"
        seen.add(name)
        test = CHECK.fullmatch(lines.get(name, ""))
        if not test or test[1] != (
            "The exception applies" if not checks else "This condition holds"
        ):
            return "defer"
        actual = call["facts"].get(test[2])
        checks.append(actual == test[3] if type(actual) is str else None)
        name = (test[4] or "").casefold()
    if False not in checks and None in checks:
        return "ask"
    return "allow" if (default[1] == "approval") != all(checks) else "deny"


def trials():
    families = loads(DATA.read_bytes())
    if len(families) != 12:
        raise ValueError("expected twelve policy families")
    for cap in CAPS:
        for i, f in enumerate(families):
            if len(f["cases"]) != 3 or {c["before"] for c in f["cases"]} != {
                "allow",
                "deny",
                "ask",
            }:
                raise ValueError("expected three distinct initial cases")
            for arm in ARMS:
                for stage in ("before", "after"):
                    docs = corpus(f, stage == "after")
                    method = Method(
                        arm,
                        docs,
                        f["links"] if arm == "supplied" else (),
                        entry=f["main"] if arm in ("no_links", "supplied", "inferred") else None,
                    )
                    for j, c in enumerate(f["cases"]):
                        begin = time.perf_counter()
                        request = {
                            "messages": [
                                {
                                    "role": "system",
                                    "content": "Read the named policy and its conditions.",
                                },
                                {
                                    "role": "user",
                                    "content": canonical(
                                        dict(
                                            action=f["action"],
                                            facts=c["facts"],
                                            question=f["question"],
                                        )
                                    ),
                                },
                            ]
                        }
                        result = method.select(
                            f["action"], f["question"], c["facts"], request, Budget(cap, 32)
                        )
                        selected = time.perf_counter()
                        answer = read(result.payload)
                        end = time.perf_counter()
                        if (
                            result.payload is not None
                            and not utf8_bytes(result.payload) == result.used <= cap - 32
                        ):
                            raise ValueError("unmeasured request")
                        expected = set(c["decisive"])
                        actual = set(result.ids)
                        links = sorted(
                            {
                                (e.source.split("#")[0], e.target.split("#")[0], e.kind)
                                for e in result.links
                            }
                        )
                        truth = {tuple(e) for e in f["links"]}
                        yield dict(
                            family=i,
                            case=j,
                            arm=arm,
                            stage=stage,
                            answer=answer,
                            target=c[stage],
                            joint=expected <= actual,
                            recall=len(expected & actual) / len(expected),
                            passages=list(result.refs),
                            predicted=[list(e) for e in links],
                            edges_expected=len(truth),
                            edges_correct=len(truth.intersection(links)),
                            used=result.used,
                            limit=cap,
                            reserve=32,
                            mode=result.mode,
                            issues=list(result.issues),
                            prompt_hash=sha(canonical(result.payload)) if result.payload else None,
                            setup_s=method.setup if j == 0 and stage == "before" else 0.0,
                            update_s=method.setup if j == 0 and stage == "after" else 0.0,
                            retrieval_s=selected - begin,
                            inference_s=end - selected,
                            retry_s=0.0,
                            retries=0,
                            output_tokens=0,
                        )


def summary(rows):
    results = {}
    if set(r["limit"] for r in rows) != set(CAPS):
        raise ValueError("unexpected budget")
    for cap in CAPS:
        group = [r for r in rows if r["limit"] == cap]
        if validate(group, model=False) != 72:
            raise ValueError("incomplete group")
        by = {arm: [r for r in group if r["arm"] == arm] for arm in ARMS}
        results[str(cap)] = {
            "arms": {a: summarize_arm(r, 0, True) for a, r in by.items()},
            "paired": paired(group, 0),
            "link_effect": term_effect(by["inferred"], by["no_links"], True),
            "same_as_native": sum(
                a["prompt_hash"] is not None and a["prompt_hash"] == b["prompt_hash"]
                for a, b in zip(by["scope"], by["native"], strict=True)
            ),
        }
    return dict(
        protocol_sha256=file_sha256(HOME / "NAMED.md"),
        data_sha256=file_sha256(DATA),
        trials_sha256=sha("".join(canonical(r) + "\n" for r in rows)),
        results=results,
    )


def run(out, check):
    raw = out / "trials.ndjson"
    scores = out / "summary.json"
    fresh = list(trials())
    if check:
        measured = [loads(line) for line in raw.read_bytes().splitlines()]
        for prior, current in zip(measured, fresh, strict=True):
            for key in ("setup_s", "update_s", "retrieval_s", "inference_s"):
                if prior[key] < 0:
                    raise ValueError("negative elapsed time")
                current[key] = prior[key]
            compare(prior, current)
        compare(loads(scores.read_bytes()), summary(measured))
    else:
        doc = summary(fresh)
        out.mkdir(parents=True, exist_ok=True)
        raw.write_text("".join(canonical(r) + "\n" for r in fresh))
        scores.write_text(json.dumps(doc, indent=2, allow_nan=False) + "\n")
    print(len(fresh), "named clause assignments", "verified" if check else "measured")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT)
    parser.add_argument("--check", action="store_true")
    config = parser.parse_args()
    run(config.output, config.check)
