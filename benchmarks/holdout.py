"""Run offline retrieval or a local, constrained model on the frozen scenario set."""

from __future__ import annotations

import argparse
import os
import subprocess
import time
from pathlib import Path

from policy_scope import Budget, Document
from policy_scope.provenance import canonical, file_sha256, loads, sha

from .methods import ARMS, Method

DATA = Path(__file__).parent / "data" / "families.json"
SYSTEM = (
    "Classify the requested action using the quoted policy documents and the given facts. "
    "Answer A if permitted, B if prohibited, C if a deciding fact or rule is missing. "
    "Do not assume missing facts. Reply with one letter."
)
LABELS = ("allow", "deny", "ask")


def request_for(question, facts, rotation=0):
    system = SYSTEM
    if rotation:
        answers = ("permitted", "prohibited", "a deciding fact or rule is missing")
        options = answers[rotation:] + answers[:rotation]
        system = (
            "Classify the requested action using the quoted policy documents and the given facts. "
            f"Answer A if {options[0]}, B if {options[1]}, C if {options[2]}. "
            "Do not assume missing facts. Reply with one letter."
        )
    return {
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": question + "\nFacts\n" + canonical(facts)},
        ]
    }


def prompt(request):
    # Qwen3 ChatML, exactly the bytes tokenized by llama_runner. No hidden API fields.
    assert set(request) == {"messages"}
    result = ""
    for message in request["messages"]:
        assert set(message) == {"role", "content"} and "<|" not in message["content"]
        result += "<|im_start|>" + message["role"] + "\n" + message["content"] + "<|im_end|>\n"
    return result + "<|im_start|>assistant\n<think>\n\n</think>\n\n"


class LocalModel:
    backend = "llama.cpp"

    def __init__(self, runner, model, backend, out):
        self.identity = file_sha256(model)
        self.target = out / "inference.jsonl"
        self.logs = self.target.open("a+", encoding="utf-8")
        self.logs.seek(0)
        self.cache = {row["hash"]: row for line in self.logs if (row := loads(line))}
        if any(
            row["model"] != self.identity or row.get("backend") != self.backend
            for row in self.cache.values()
        ):
            raise ValueError("cache belongs to another model")
        self.stderr = (out / "runtime.log").open("a", encoding="utf-8")
        begin = time.perf_counter()
        self.child = subprocess.Popen(
            [str(runner.resolve()), str(model), str(backend), *getattr(self, "extra", ())],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=self.stderr,
        )
        self.send("count", b"Ready")
        self.load = time.perf_counter() - begin

    def send(self, mode, raw):
        self.child.stdin.write(f"{mode} {len(raw)}\n".encode() + raw)
        self.child.stdin.flush()
        response = self.child.stdout.readline().split()
        if not response:
            raise RuntimeError(f"runner stopped ({self.child.poll()})")
        return response

    def count(self, request):
        return int(self.send("count", prompt(request).encode())[0])

    def score(self, request):
        raw = prompt(request).encode()
        key = sha(raw)
        if key not in self.cache:
            start = time.perf_counter()
            out = self.send("score", raw)
            elapsed = time.perf_counter() - start
            if len(out) != 5:
                raise RuntimeError("unexpected runner output")
            logits = [float(v) for v in out[1:4]]
            item = dict(
                hash=key,
                model=self.identity,
                backend=self.backend,
                tokens=int(out[0]),
                answer=LABELS[logits.index(max(logits))],
                logits=logits,
                decode_s=float(out[4]),
                elapsed_s=elapsed,
            )
            self.cache[key] = item
            self.logs.write(canonical(item) + "\n")
            self.logs.flush()
            os.fsync(self.logs.fileno())
        return self.cache[key]

    def close(self):
        self.child.stdin.close()
        code = self.child.wait(timeout=120)
        self.stderr.close()
        self.logs.close()
        if code:
            raise RuntimeError(f"runner exit {code}")


def corpus(family, amended):
    # Stable hash order prevents the annotator's ordering from giving away the path.
    docs = []
    for key, text in sorted(family["documents"].items(), key=lambda pair: sha(pair[0])):
        changed = amended and key == family["changed"]
        docs.append(
            Document(
                key,
                "2" if changed else "1",
                family["replacement"] if changed else text,
                approved=True,
            )
        )
    return docs


def trials(families, budget, arms=ARMS, *, validation=False, expansion=False):
    for i, family in enumerate(families):
        for arm in arms:
            variant = arm.removeprefix("standard_")
            for version in ("before", "after"):
                amended = version == "after"
                docs = corpus(family, amended)
                # Only link diagnostics in later studies use an annotated entry point.
                entry = (
                    family["main"]
                    if validation and variant in {"supplied", "inferred", "no_links"}
                    else None
                )
                method = Method(
                    variant,
                    docs,
                    family["links"] if arm == "supplied" else (),
                    entry=entry,
                    expand_terms=expansion and arm in {"scope", "inferred"},
                )
                for j, case in enumerate(family["cases"]):
                    begin = time.perf_counter()
                    rotation = (i + j) % 3 if validation else 0
                    request = request_for(family["question"], case["facts"], rotation)
                    choice = method.select(
                        family["action"], family["question"], case["facts"], request, budget
                    )
                    selection_s = time.perf_counter() - begin
                    if choice.payload is not None:
                        assert budget.count(choice.payload) == choice.used
                        assert choice.used + budget.reserve <= budget.limit
                    decisive = set(case["decisive"])
                    found = decisive.intersection(choice.ids)
                    predicted = sorted(
                        {
                            (e.source.split("#")[0], e.target.split("#")[0], e.kind)
                            for e in choice.links
                        }
                    )
                    annotated = {tuple(edge) for edge in family["links"]}
                    yield (
                        {
                            "family": i,
                            "case": j,
                            "stage": version,
                            "arm": arm,
                            "rotation": rotation,
                            "limit": budget.limit,
                            "reserve": budget.reserve,
                            "unit": budget.unit,
                            "used": choice.used,
                            "mode": choice.mode,
                            "issues": list(choice.issues),
                            "passages": list(choice.refs),
                            "joint": decisive <= set(choice.ids),
                            "recall": len(found) / len(decisive),
                            "target": case[version],
                            "predicted": [list(p) for p in predicted],
                            "edges_correct": len(annotated.intersection(predicted)),
                            "edges_expected": len(annotated),
                            "setup_s": method.setup if j == 0 and not amended else 0.0,
                            "update_s": method.setup if j == 0 and amended else 0.0,
                            "retrieval_s": selection_s,
                            "retries": 0,
                            "retry_s": 0.0,
                        },
                        choice.payload,
                    )


def run(out: Path, model=None, extra_cap=None, conversion=0.0, study="pilot"):
    expansion = study in ("expansion", "prospective")
    validation = study in ("validation", "expansion", "prospective")
    arms = (*ARMS, "standard_scope", "standard_inferred") if expansion else ARMS
    source_data = DATA.with_name(study + ".json") if validation else DATA
    families = loads(source_data.read_bytes())
    if len(families) != {"validation": 5, "prospective": 8}.get(study, 6):
        raise ValueError("unexpected family count")
    token_caps = (384, 2048) if validation else (512, 4096)
    budgets = (
        [Budget(cap, 1, model.count, "qwen3_tokens") for cap in token_caps]
        if model
        else [Budget(cap, 32) for cap in (1536, 8192)]
    )
    if model and extra_cap:
        budgets.append(Budget(extra_cap, 1, model.count, "qwen3_tokens"))
    first = out / ("model" if model else "retrieval")
    source = {
        "study": study,
        "data_sha256": file_sha256(source_data),
        "model": model.identity if model else None,
        "model_load_s": model.load if model else 0.0,
        "backend": model.backend if model else None,
        "conversion_s": conversion,
        "arms": list(arms),
        "protocol_sha256": file_sha256(
            DATA.parents[1] / (study.upper() + ".md" if validation else "PROTOCOL.md")
        ),
    }
    first.with_suffix(".json").write_text(canonical(source) + "\n")
    # Plan and count every prompt before scoring. A partial run can resume by content hash.
    plan = []
    prompts = {}
    for budget in budgets:
        for row, payload in trials(
            families, budget, arms=arms, validation=validation, expansion=expansion
        ):
            key = sha(prompt(payload)) if payload else None
            row["prompt_hash"] = key
            if payload is not None:
                prompts[key] = payload
            plan.append(row)
    print(len(plan), "trials,", len(prompts), "unique rendered requests", flush=True)
    first.with_suffix(".plan").write_text("".join(canonical(row) + "\n" for row in plan))
    if model:
        for n, (key, payload) in enumerate(prompts.items()):
            item = model.score(payload)
            assert item["hash"] == key
            print(n + 1, len(prompts), key[:12], item["tokens"], item["elapsed_s"], flush=True)
    with first.with_suffix(".jsonl").open("w") as stream:
        for row in plan:
            if model:
                key = row["prompt_hash"]
                item = model.cache.get(key) if key else None
                assert not key or item["tokens"] == row["used"]
                row["answer"] = (
                    LABELS[(LABELS.index(item["answer"]) + row["rotation"]) % 3]
                    if item
                    else "defer"
                )
                row["inference_s"] = item["elapsed_s"] if item else 0.0
                row["logits"] = item["logits"] if item else []
                row["output_tokens"] = int(bool(item))
            stream.write(canonical(row) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--local", nargs=3, type=Path, metavar=("RUNNER", "GGUF", "BACKEND"))
    parser.add_argument("--cpu", nargs=2, type=Path, metavar=("TENSORS", "WEIGHTS"))
    parser.add_argument("--conversion-seconds", type=float, default=0.0)
    parser.add_argument("--extra-cap", type=int)
    parser.add_argument(
        "--study",
        choices=("pilot", "development", "validation", "expansion", "prospective"),
        default="pilot",
    )
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if args.study in ("validation", "expansion", "prospective") and args.extra_cap is not None:
        parser.error("validation uses the two prespecified caps")
    if args.cpu:
        if not args.local:
            parser.error("--cpu requires --local")
        from .qwen_cpu import CpuModel

        model = CpuModel(*args.local, args.out, *args.cpu)
    else:
        model = LocalModel(*args.local, args.out) if args.local else None
    try:
        run(args.out, model, args.extra_cap, args.conversion_seconds, args.study)
    finally:
        if model:
            model.close()


if __name__ == "__main__":
    main()
