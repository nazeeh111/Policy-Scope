"""Generate and verify self-contained airline replays."""

from __future__ import annotations

import argparse
import json
import sys
from importlib.resources import files
from pathlib import Path

from .airline import replay
from .model import Budget, Caller, Decision, Document, Link, Receipt, Test
from .provenance import canonical, loads
from .scope import PolicyScope


def viewer(trace: dict) -> str:
    template = files("policy_scope").joinpath("viewer.html").read_text(encoding="utf-8")
    # Escape the raw text element terminator even when a quote includes HTML.
    payload = (
        canonical(trace).replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    )
    return template.replace("__POLICY_TRACE__", payload)


def inspect_file(
    path: Path, previous: Path | None = None, include_request: bool = False, *, budget_plan=False
) -> dict:
    payload = loads(path.read_bytes())
    if type(payload) is not dict:
        raise TypeError("expected a decision input object")
    docs = [Document(**doc) for doc in payload["documents"]]
    links = [Link(**link) for link in payload.get("links", [])]
    groups = payload.get("conditions", {})
    if not isinstance(groups, dict):
        raise TypeError("conditions must be an object")
    scope = PolicyScope(
        docs,
        links=links,
        conditions={ref: tuple(Test(**t) for t in tests) for ref, tests in groups.items()},
        prefer_full=payload.get("prefer_full", True),
        infer_links=payload.get("infer_links", True),
        expand_terms=payload.get("expand_terms", False),
    )
    params = payload["decision"]
    if not isinstance(params, dict):
        raise TypeError("decision must be an object")
    caller = Caller(**params.pop("caller"))
    decision = Decision(**params, caller=caller)
    budget = Budget(**payload["budget"])
    if budget_plan:
        bundle, plan = scope.plan_budget(decision, budget)
    else:
        bundle = scope.decide(decision, budget)
    result = bundle.trace(include_text=True)
    if budget_plan:
        result["budget_plan"] = plan.trace()
    if include_request:
        result["request"] = bundle.request
    if previous is not None and "previous" in payload:
        raise ValueError("provide just one reviewed binding")
    if previous is not None:
        prior = loads(previous.read_bytes())
        old = Receipt(**prior["binding"])
        if old.digest != prior["receipt"]:
            raise ValueError("inconsistent previous receipt")
    elif "previous" in payload:
        old = Receipt(**payload["previous"])
    else:
        old = None
    if old is not None:
        result["changed"] = list(bundle.receipt.changes(old))
        result["reconsider"] = bool(result["changed"] or bundle.issues)
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="policy-scope", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("replay", help="run all synthetic airline cases")
    demo.add_argument("--json", type=Path, metavar="FILE", help="write reproducible trace")
    demo.add_argument("--html", type=Path, metavar="FILE", help="write a standalone viewer")
    verify = commands.add_parser("verify", help="recompute and compare an airline trace")
    verify.add_argument("trace", type=Path)
    custom = commands.add_parser("inspect", help="inspect a trusted host JSON input")
    custom.add_argument("path", type=Path)
    custom.add_argument("--previous", type=Path, help="compare against an earlier inspect result")
    custom.add_argument(
        "--include-request", action="store_true", help="also emit the full private chat payload"
    )
    custom.add_argument(
        "--budget-plan",
        action="store_true",
        help="measure both complete requests and show the UTF-8 limits where selection changes",
    )
    args = parser.parse_args(argv)
    try:
        if args.command == "inspect":
            print(
                json.dumps(
                    inspect_file(
                        args.path, args.previous, args.include_request, budget_plan=args.budget_plan
                    ),
                    indent=2,
                    ensure_ascii=False,
                )
            )
            return 0
        trace = replay()
        if args.command == "verify":
            if canonical(loads(args.trace.read_bytes())) != canonical(trace):
                print("Trace differs from the recomputed replay.", file=sys.stderr)
                return 1
            print(f"Verified {len(trace['steps'])} airline cases and their source bindings.")
            return 0
        if args.json and args.html and args.json.resolve() == args.html.resolve():
            raise ValueError("use distinct trace and viewer paths")
        if args.json:
            args.json.write_text(
                json.dumps(trace, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
        if args.html:
            args.html.write_text(viewer(trace), encoding="utf-8")
        for item in trace["steps"]:
            print(
                f"{item['case']:10} {item['mode']:7} {item['used']:4}/{item['limit']:<4} B  "
                f"{item['reading']}" + ("  · reconsider" if item["changed"] else "")
            )
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Cannot {args.command} ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 2
