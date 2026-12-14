"""Build the offline trial comparison using only released synthetic records."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from policy_scope.provenance import file_sha256, loads

HOME = Path(__file__).parent
TARGET = HOME.parent / "traces" / "decisions.html"
STUDIES = {
    "prospective": "Final test",
    "expansion": "Term expansion",
    "validation": "Validation",
    "pilot": "Pilot",
}


def dataset():
    hashes = {}
    groups = {}
    # Do not combine a partial set of model results with a completed study.
    modeled = all((HOME / "results" / study / "model.json").exists() for study in STUDIES)
    for study, name in {**STUDIES, "named": "Named clauses"}.items():
        directory = HOME / "results" / study
        data = HOME / "data" / ("families.json" if study == "pilot" else study + ".json")
        families = loads(data.read_bytes())
        variants = {}
        modes = ("model", "retrieval") if modeled else ("retrieval",)
        for mode in ("named",) if study == "named" else modes:
            summary = "summary.json" if mode == "named" else mode + ".json"
            meta = loads((directory / summary).read_bytes())
            recorded = directory / ("trials.ndjson" if mode == "named" else mode + ".jsonl")
            if meta["trials_sha256"] != file_sha256(recorded) or meta["data_sha256"] != file_sha256(
                data
            ):
                raise ValueError("different data from the published trial")
            for line in recorded.read_bytes().splitlines():
                r = loads(line)
                cap = str(r["limit"])
                study_arm = variants.setdefault(
                    cap,
                    {
                        "tokens": mode == "model",
                        "reserve": r["reserve"],
                        "cases": {},
                        "totals": {
                            a: info["complete_evidence"]
                            for a, info in meta["results"][cap]["arms"].items()
                        },
                        "n": meta["results"][cap]["arms"]["scope"]["n"],
                    },
                )
                key = "/".join(str(r[k]) for k in ("family", "case", "stage"))
                comparison = study_arm["cases"].setdefault(key, {})
                if r["arm"] in comparison:
                    raise ValueError("duplicate row")
                digest = r["prompt_hash"]
                comparison[r["arm"]] = {
                    "mode": r["mode"],
                    "used": r["used"],
                    "docs": [p.split("#", 1)[0] for p in r["passages"]],
                    "links": r["predicted"],
                    "flags": r["issues"],
                    "answer": r.get("answer"),
                    "hash": hashes.setdefault(digest, len(hashes)) if digest else None,
                }
        groups[study] = {
            "name": name,
            "families": families,
            "primary": {"pilot": "512", "named": "1024"}.get(study, "384"),
            "caps": variants,
        }
    return {"sets": groups, "hashes": list(hashes), "modeled": modeled}


def build():
    template = (HOME / "viewer.html").read_text(encoding="utf-8")
    marker = "__TRIAL_DATA__"
    if template.count(marker) != 1:
        raise ValueError("expected a single data block")
    raw = json.dumps(dataset(), ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return template.replace(
        marker, raw.replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e")
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    html = build().encode()
    if args.check:
        if TARGET.read_bytes() != html:
            raise ValueError("replay differs from the released trial rows")
    else:
        TARGET.write_bytes(html)
    print(TARGET.name, len(html), "bytes")
