"""冻结用例回放。每行是独立会话，:old 用之前的待审版本尝试批准。"""

import argparse
import json
from pathlib import Path

from agent.deal_lab import Choice, Configure, Conflict, Message, SimulatedBoundary


def run(script: str) -> list[str | int]:
    now = [1000.0]
    lab = SimulatedBoundary(clock=lambda: now[0])
    old = ""
    for i, step in enumerate(script.split("|")):
        view = lab.read()
        rev = view.revision
        if step == ":old":
            if not old:
                raise ValueError("missing pending revision")
            try:
                lab.apply(Choice(action="approve", revision=old))
            except Conflict:
                return ["conflict" if lab.read() == view else "mutated"]
            return ["reused"]
        if step == ":fee":
            lab.apply(
                Configure(
                    action="configure",
                    revision=rev,
                    minimum=16000,
                    shipping=1200,
                    fee=250,
                    rate=0,
                    cap=None,
                )
            )
        elif step.startswith("+"):
            now[0] += float(step[1:])
        elif step.startswith(":"):
            state = lab.apply(Choice.model_validate(dict(action=step[1:], revision=rev)))
            if state.status == "pending":
                old = state.revision
        else:
            state = lab.apply(Message(action="message", revision=rev, message_id=str(i), text=step))
            if state.result or state.policy != view.policy:
                return ["implicit_action"]
    view = lab.read()
    if view.status == "identified" and view.terms:
        return [view.status, view.terms.amount, view.terms.payer]
    return [view.status]


def failures(group: str) -> list[str]:
    rows = json.loads(Path(__file__).with_name(f"deal_{group}.json").read_text(encoding="utf8"))
    issues = []
    for name, script, *expected in rows:
        got = run(script)
        if got != expected:
            issues.append(f"{name}: {got} expected {expected}")
    return issues


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("group", choices=["dev", "hold"])
    group = parser.parse_args().group
    errors = failures(group)
    print(group, len(errors), "mismatches", *errors, sep="\n")
    raise SystemExit(bool(errors))
