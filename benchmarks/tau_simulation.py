"""Offline τ² banking calibration with the upstream orchestrator and reward function.

Both participants are scripted. The reference transcript is an oracle control.
The hold control never gets the reference trajectory. Never log raw tasks or calls.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import traceback
from collections import Counter
from pathlib import Path

from policy_scope import Budget, Caller, Decision, Document, PolicyScope, utf8_bytes
from policy_scope.provenance import canonical

from .banking import REVISION, load_data


class Script:
    """Switch speakers using neutral messages, keeping user-side tools private."""

    def __init__(self, query, actions):
        self.query = query
        self.actions = list(actions)
        self.started = False
        self.index = 0

    def turn(self, role):
        if not self.started:
            if role != "user":
                raise ValueError("unexpected opening speaker")
            self.started = True
            # Scenario instructions sometimes describe the simulator's
            # termination tokens. Quoting them verbatim ends the first turn.
            return self.query.replace("###", "＃＃＃")
        if self.index == len(self.actions):
            return None if role == "user" else "End of review."
        item = self.actions[self.index]
        if item.requestor != role:
            return "Continue." if role == "user" else "Please continue."
        self.index += 1
        return item


def simulation(task, actions, scope, settings, inspect):
    from tau2.data_model.message import (
        AssistantMessage,
        ToolCall,
        ToolMessage,
        UserMessage,
    )
    from tau2.domains.banking_knowledge.environment import get_environment
    from tau2.orchestrator.orchestrator import Orchestrator
    from tau2.user.user_simulator_base import STOP

    bank = get_environment(**settings)
    query = task.user_scenario.instructions
    script = Script(query, actions)
    metrics = Counter()
    schemas = [tool.openai_schema for tool in bank.get_tools()]
    cap = Budget(65536, 256)

    class Actor:
        def __init__(self, role):
            self.role = role
            self.history = [{"role": "system", "content": bank.get_policy()}]

        def get_init_state(self, message_history=None):
            for m in message_history or []:
                self.history.append({"role": m.role, "content": m.content})
            return 0

        def stop(self, *args):
            pass

        def is_stop(self, message):
            return False

        def generate_next_message(self, message, state):
            actor = AssistantMessage if self.role == "assistant" else UserMessage
            if isinstance(message, ToolMessage):
                self.history.append(
                    {"role": "tool", "tool_call_id": message.id, "content": message.content}
                )
            else:
                self.history.append({"role": message.role, "content": message.content})
            item = script.turn(self.role)
            if item is None:
                return actor(role=self.role, content=STOP), state + 1
            if isinstance(item, str):
                self.history.append({"role": self.role, "content": item})
                return actor(role=self.role, content=item), state + 1

            call = ToolCall(
                id=f"call-{script.index}",
                name=item.name,
                arguments=item.arguments,
                requestor=self.role,
            )
            if self.role == "assistant":
                # The proposal is included exactly once in the measured request.
                proposed = {"action": item.name, "arguments": item.arguments}
                payload = {
                    "messages": [*self.history, {"role": "user", "content": canonical(proposed)}],
                    "tools": schemas,
                }
                decision = Decision(
                    item.name,
                    item.arguments,
                    caller=Caller("fixture"),
                    query=query,
                    request=payload,
                )
                result = scope.decide(decision, cap)
                if not result.receipt.matches_inputs(decision):
                    raise ValueError("unbound action")
                if result.request is None:
                    if "insufficient_space" not in result.issues:
                        raise ValueError("unknown hold")
                    metrics["no_request"] += 1
                elif (
                    result.used != utf8_bytes(result.request)
                    or result.used + cap.reserve > cap.limit
                ):
                    raise ValueError("bad accounting")
                else:
                    metrics["rendered"] += 1
                    if result.issues:
                        metrics["flagged_rendered"] += 1
                metrics["reviewed"] += 1
                if inspect:
                    # Host can hold an action. No upstream writes are authorized here.
                    return actor(role=self.role, content="Held for review."), state + 1
            self.history.append(
                {
                    "role": self.role,
                    "content": None,
                    "tool_calls": [
                        {
                            "type": "function",
                            "id": call.id,
                            "function": {"name": item.name, "arguments": canonical(item.arguments)},
                        }
                    ],
                }
            )
            return actor(role=self.role, tool_calls=[call]), state + 1

    sim = Orchestrator(
        domain="banking_knowledge",
        agent=Actor("assistant"),
        user=Actor("user"),
        environment=bank,
        task=task,
        max_steps=250,
        max_errors=100,
        validate_communication=True,
    ).run()
    if script.index != len(actions) or sim.termination_reason.value != "user_stop":
        print(
            "CONTROL_FAILURE",
            sim.termination_reason.value,
            script.index,
            len(actions),
            file=sys.__stderr__,
        )
        raise ValueError("incomplete script")
    exchanges = [m for m in sim.messages if isinstance(m, ToolMessage)]
    if len(exchanges) != (0 if inspect else len(actions)):
        raise ValueError("unpaired exchange")
    metrics["tool_results"] = len(exchanges)
    metrics["tool_errors"] = sum(m.error for m in exchanges)
    return sim, metrics


def run(checkout):
    from types import SimpleNamespace

    root = checkout.resolve(strict=True)
    sha = subprocess.check_output(["git", "-C", root, "rev-parse", "HEAD"], text=True).strip()
    if sha != REVISION:
        raise ValueError("wrong checkout")
    os.environ.update(
        PYTHON_DOTENV_DISABLED="1",
        TAU2_DATA_DIR=str(root / "data"),
        LITELLM_LOCAL_MODEL_COST_MAP="True",
    )
    from tau2.data_model.semantic_communication import CommunicateScoring
    from tau2.data_model.tasks import RewardType
    from tau2.domains.banking_knowledge.environment import get_knowledge_base, get_tasks
    from tau2.evaluator.evaluator import EvaluationType, evaluate_simulation

    documents, raw, digest = load_data(root / "data/tau2/domains/banking_knowledge")
    if digest != (Path(__file__).parent / "data/banking.sha256").read_text().strip():
        raise ValueError("different data")
    tasks = get_tasks()
    if [t.id for t in tasks] != [item["id"] for item in raw]:
        raise ValueError("task mismatch")
    scope = PolicyScope(
        [
            Document(d["id"], REVISION, "# " + d["title"] + "\n\n" + d["content"], True)
            for d in documents
        ]
    )
    settings = dict(retrieval_variant="no_knowledge", knowledge_base=get_knowledge_base())
    metrics = {"hold": Counter(), "reference": Counter()}
    for task in tasks:
        for name in metrics:
            hold = name == "hold"
            actions = (
                [SimpleNamespace(name="banking_assistance", arguments={}, requestor="assistant")]
                if hold
                else task.evaluation_criteria.actions
            )
            sim, summary = simulation(task, actions, scope, settings, hold)
            counts = metrics[name]
            counts.update(summary)
            counts["simulated"] += 1
            if RewardType.NL_ASSERTION in task.evaluation_criteria.reward_basis:
                counts["ungraded_judge_required"] += 1
                continue
            reward = evaluate_simulation(
                simulation=sim,
                task=task,
                evaluation_type=EvaluationType.ALL,
                domain="banking_knowledge",
                solo_mode=False,
                strict_replay=True,
                env_kwargs=settings,
                communicate_scoring=CommunicateScoring(),
            )
            if reward.reward not in (0, 1) or not reward.reward_basis:
                raise ValueError("unexpected grader result")
            key = "db" if RewardType.DB in task.evaluation_criteria.reward_basis else "action"
            counts[key + "_graded"] += 1
            counts[key + "_passed"] += int(reward.reward)
    return dict(
        revision=REVISION,
        corpus_sha256=digest,
        mode="scripted_controls",
        budget=65536,
        reserve=256,
        agent_reward=None,
        **metrics,
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("out", type=Path)
    args = ap.parse_args()
    try:
        record = run(args.root)
    except Exception as exc:
        stack = traceback.extract_tb(exc.__traceback__)
        print(
            "CONTROL_FAILURE",
            type(exc).__name__,
            *[f"{Path(f.filename).name}:{f.lineno}" for f in stack[-8:]],
            file=sys.__stderr__,
        )
        raise SystemExit(1) from None
    args.out.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
