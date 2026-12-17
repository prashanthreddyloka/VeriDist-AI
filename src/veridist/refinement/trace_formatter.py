"""Normalisation of TLC counterexamples for strategy S3 and for analysis.

Turns a list of full TLC states into a numbered sequence of transitions that
shows the action, its parameter bindings and only the variables that changed,
plus a canonical *failure signature* used to measure counterexample
recurrence across attempts.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from ..verification.trace_parser import TraceStep


def render_value(v: Any) -> str:
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, str):
        return f'"{v}"'
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, list):
        return "<<" + ", ".join(render_value(x) for x in v) + ">>"
    if isinstance(v, dict):
        if "__set__" in v:
            return "{" + ", ".join(render_value(x) for x in v["__set__"]) + "}"
        if "__fn__" in v:
            return "(" + " @@ ".join(f"{k} :> {render_value(x)}" for k, x in v["__fn__"].items()) + ")"
        return "[" + ", ".join(f"{k} |-> {render_value(x)}" for k, x in v.items()) + "]"
    return str(v)


def diff_values(path: str, old: Any, new: Any, out: list[tuple[str, Any, Any]]) -> None:
    if old == new:
        return
    if isinstance(old, list) and isinstance(new, list) and len(old) == len(new) and \
            all(isinstance(x, (list, dict)) for x in old + new):
        for i, (a, b) in enumerate(zip(old, new), 1):
            diff_values(f"{path}[{i}]", a, b, out)
        return
    if isinstance(old, list) and isinstance(new, list) and len(old) == len(new) and len(old) <= 8:
        for i, (a, b) in enumerate(zip(old, new), 1):
            diff_values(f"{path}[{i}]", a, b, out)
        return
    if isinstance(old, dict) and isinstance(new, dict) and set(old) == set(new) and \
            "__set__" not in old and "__fn__" not in old:
        for k in old:
            diff_values(f"{path}.{k}", old[k], new[k], out)
        return
    out.append((path, old, new))


def eval_path(expr: str, state: dict[str, Any], bindings: dict[str, Any]) -> Any:
    """Evaluate a simple path like ``toCoord[p][i]`` (1-based TLA+ indices)
    against a JSON-decoded TLC state, substituting action parameters."""
    m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)((?:\[[A-Za-z0-9_]+\])*)$", expr.strip())
    if not m:
        return None
    val = state.get(m.group(1))
    for idx in re.findall(r"\[([A-Za-z0-9_]+)\]", m.group(2)):
        key = bindings.get(idx, idx)
        try:
            key = int(key)
        except (TypeError, ValueError):
            return None
        if isinstance(val, list) and 1 <= key <= len(val):
            val = val[key - 1]
        elif isinstance(val, dict) and str(key) in val:
            val = val[str(key)]
        else:
            return None
    return val


def structured_steps(trace: list[TraceStep],
                     message_sources: dict[str, str] | None = None) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []
    prev: dict[str, Any] | None = None
    for st in trace:
        if prev is None:
            steps.append({"step": st.index, "action": "Init",
                          "state": {k: st.state[k] for k in sorted(st.state)}})
        else:
            changes: list[tuple[str, Any, Any]] = []
            for var in sorted(set(prev) | set(st.state)):
                diff_values(var, prev.get(var), st.state.get(var), changes)
            msg = None
            if message_sources and st.action in message_sources:
                msg = eval_path(message_sources[st.action], prev, st.bindings)
            steps.append({"step": st.index, "action": st.action, "bindings": st.bindings,
                          "message": msg,
                          "changes": [{"var": p, "from": a, "to": b} for p, a, b in changes]})
        prev = st.state
    return steps


def format_structured(trace: list[TraceStep], max_steps: int = 40,
                      message_sources: dict[str, str] | None = None) -> str:
    steps = structured_steps(trace, message_sources)
    lines: list[str] = []
    shown = steps
    omitted = 0
    if len(steps) > max_steps:
        omitted = len(steps) - max_steps
        shown = steps[:1] + steps[-(max_steps - 1):]
    for s in shown:
        if s["action"] == "Init":
            init = ", ".join(f"{k} = {render_value(v)}" for k, v in s["state"].items())
            lines.append(f"{s['step']}. Init: {init}")
            if omitted:
                lines.append(f"   ... {omitted} intermediate steps omitted ...")
            continue
        b = s.get("bindings") or {}
        args = ", ".join(f"{k}={render_value(v)}" for k, v in b.items())
        head = f"{s['step']}. {s['action']}({args})" if args else f"{s['step']}. {s['action']}"
        if s.get("message") is not None:
            head += f" handling m = {render_value(s['message'])}"
            if b.get("dup") is True:
                head += " [delivery duplicated: a copy stays in flight]"
        if not s["changes"]:
            lines.append(f"{head}: (no variable changed)")
            continue
        lines.append(head + ":")
        for c in s["changes"]:
            lines.append(f"     {c['var']}: {render_value(c['from'])} -> {render_value(c['to'])}")
    return "\n".join(lines)


def truncate_middle(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    head = max_chars // 3
    tail = max_chars - head - 80
    return (text[:head] + f"\n... [{len(text) - head - tail} characters omitted] ...\n" +
            text[-tail:])


def failure_signature(outcome: str, violated: str | None, trace: list[TraceStep]) -> str:
    """A canonical fingerprint of *how* a candidate failed: the outcome, the
    violated property and the sequence of action names in the counterexample.
    Two attempts with the same signature failed for the same reason."""
    actions = [s.action for s in trace[1:]]
    blob = json.dumps([outcome, violated, actions])
    return hashlib.sha256(blob.encode()).hexdigest()[:12]
