"""Parsing of TLC output: outcome classification, statistics and traces.

Two trace sources are supported:
  * TLC's ``-dumpTrace json`` file (primary; contains action names and
    parameter bindings), and
  * the plain-text trace printed on stdout (fallback; parsed with a small
    TLA+ value parser).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any


class Outcome(str, Enum):
    PASS = "PASS"                        # model checking completed, no violation
    SAFETY_VIOLATION = "SAFETY_VIOLATION"
    LIVENESS_VIOLATION = "LIVENESS_VIOLATION"
    DEADLOCK = "DEADLOCK"
    VACUOUS = "VACUOUS"                  # witness never reached: protocol does nothing useful
    SCHEMA_ERROR = "SCHEMA_ERROR"        # candidate rejected before compilation
    TRUNCATED = "RESPONSE_TRUNCATED"     # model output cut off by the token limit
    SYNTAX_ERROR = "SYNTAX_ERROR"        # TLA+ parse / semantic error
    TIMEOUT = "TIMEOUT"
    TOOL_ERROR = "TOOL_ERROR"            # TLC / JVM / infrastructure failure

    @property
    def is_success(self) -> bool:
        return self is Outcome.PASS


# TLC exit codes (tlc2.output.EC.ExitStatus).
EXIT_SUCCESS = 0
EXIT_VIOLATION_LIVENESS = 13
EXIT_VIOLATION_SAFETY = 12
EXIT_VIOLATION_DEADLOCK = 11
EXIT_VIOLATION_ASSUMPTION = 10


@dataclass
class TraceStep:
    index: int
    action: str
    location: str | None
    bindings: dict[str, Any]
    state: dict[str, Any]


@dataclass
class TLCRun:
    outcome: Outcome
    exit_code: int | None
    violated_property: str | None = None
    states_generated: int | None = None
    distinct_states: int | None = None
    search_depth: int | None = None
    runtime_seconds: float = 0.0
    trace: list[TraceStep] = field(default_factory=list)
    error_text: str = ""
    raw_output: str = ""
    raw_trace_text: str = ""

    def to_dict(self, include_raw: bool = False) -> dict[str, Any]:
        d = {
            "outcome": self.outcome.value,
            "exit_code": self.exit_code,
            "violated_property": self.violated_property,
            "states_generated": self.states_generated,
            "distinct_states": self.distinct_states,
            "search_depth": self.search_depth,
            "runtime_seconds": round(self.runtime_seconds, 3),
            "trace": [s.__dict__ for s in self.trace],
            "error_text": self.error_text,
            "raw_trace_text": self.raw_trace_text,
        }
        if include_raw:
            d["raw_output"] = self.raw_output
        return d


_RE_INVARIANT = re.compile(r"Error: Invariant (\w+) is violated")
_RE_PROPERTY = re.compile(r"Error: Temporal properties were violated|Error: The following behavior constitutes a counter-example")
_RE_DEADLOCK = re.compile(r"Error: Deadlock reached")
_RE_STATS = re.compile(r"([\d,]+) states generated, ([\d,]+) distinct states found")
_RE_DEPTH = re.compile(r"depth of the complete state graph search is (\d+)")
_RE_SYNTAX = re.compile(r"\*\*\* ?Parse Error|Semantic error|Lexical error|Could not parse|"
                        r"was undefined|Unknown operator|Encountered \"", re.IGNORECASE)
_RE_EVAL = re.compile(r"Error: (?!Invariant|Deadlock|The behavior|Temporal)(.+)")
_RE_STATE_HDR = re.compile(r"^State (\d+): <(.+?)>\s*$")
_RE_LOC = re.compile(r"line (\d+), col (\d+) to line (\d+), col (\d+) of module (\w+)")


def _int(s: str) -> int:
    return int(s.replace(",", ""))


def classify(output: str, exit_code: int | None) -> tuple[Outcome, str | None, str]:
    m = _RE_INVARIANT.search(output)
    if m:
        return Outcome.SAFETY_VIOLATION, m.group(1), ""
    if _RE_DEADLOCK.search(output):
        return Outcome.DEADLOCK, "Deadlock", ""
    if _RE_PROPERTY.search(output) and exit_code == EXIT_VIOLATION_LIVENESS:
        return Outcome.LIVENESS_VIOLATION, "TemporalProperty", ""
    if exit_code == EXIT_VIOLATION_LIVENESS:
        return Outcome.LIVENESS_VIOLATION, "TemporalProperty", ""
    if _RE_SYNTAX.search(output):
        return Outcome.SYNTAX_ERROR, None, _excerpt_error(output)
    if exit_code == EXIT_SUCCESS and "Model checking completed. No error has been found" in output:
        return Outcome.PASS, None, ""
    if exit_code == EXIT_SUCCESS and "No error has been found" in output:
        return Outcome.PASS, None, ""
    em = _RE_EVAL.search(output)
    if em and exit_code not in (None, EXIT_SUCCESS) and exit_code < 100 and exit_code >= 75:
        # Evaluation errors in the spec (e.g. applying a function outside its
        # domain) are semantic errors of the compiled candidate.
        return Outcome.SYNTAX_ERROR, None, _excerpt_error(output)
    return Outcome.TOOL_ERROR, None, _excerpt_error(output)


def _excerpt_error(output: str, limit: int = 3000) -> str:
    lines = output.splitlines()
    keep = [ln for ln in lines if not ln.startswith(("Picked up", "TLC2 Version", "Running ",
                                                       "Parsing file", "Semantic processing",
                                                       "Linting of", "Starting..."))]
    text = "\n".join(keep).strip()
    return text[-limit:]


def parse_stats(output: str) -> tuple[int | None, int | None, int | None]:
    gen = dist = depth = None
    ms = _RE_STATS.findall(output)
    if ms:
        gen, dist = _int(ms[-1][0]), _int(ms[-1][1])
    md = _RE_DEPTH.search(output)
    if md:
        depth = int(md.group(1))
    return gen, dist, depth


def extract_trace_text(output: str) -> str:
    """The raw counterexample section as printed by TLC (used by strategy S2)."""
    lines = output.splitlines()
    start = None
    for i, ln in enumerate(lines):
        if ln.startswith("Error: ") and start is None and (
                "Invariant" in ln or "Deadlock" in ln or "Temporal" in ln):
            start = i
    if start is None:
        return ""
    end = len(lines)
    for j in range(start, len(lines)):
        if re.match(r"^\d+ states generated|^Finished in|^The number of states generated", lines[j]):
            end = j
            break
    return "\n".join(ln for ln in lines[start:end] if not ln.startswith("Picked up")).strip()


# --------------------------------------------------------------------------
# Action names from source locations.

def action_name_from_location(loc: dict[str, Any] | None, spec_text: str | None,
                              fallback: str) -> str:
    """TLC labels some steps with the enclosing ``Next`` disjunct. Map the
    source range back to the operator name written on that line."""
    if fallback not in ("Next", "") or not loc or not spec_text:
        return fallback
    lines = spec_text.splitlines()
    try:
        line = lines[int(loc["beginLine"]) - 1]
        seg = line[int(loc["beginColumn"]) - 1:]
        if int(loc["endLine"]) == int(loc["beginLine"]):
            seg = line[int(loc["beginColumn"]) - 1:int(loc["endColumn"])]
    except (IndexError, KeyError, ValueError):
        return fallback
    names = re.findall(r"([A-Z][A-Za-z0-9_]*)\s*\(", seg)
    return names[-1] if names else fallback


# --------------------------------------------------------------------------
# JSON trace (tlc -dumpTrace json FILE)

def _normalise_json_value(v: Any) -> Any:
    if isinstance(v, list):
        return [_normalise_json_value(x) for x in v]
    if isinstance(v, dict):
        return {k: _normalise_json_value(x) for k, x in v.items()}
    return v


def parse_json_trace(path: Path, spec_text: str | None = None) -> list[TraceStep]:
    data = json.loads(Path(path).read_text())
    ce = data.get("counterexample") or {}
    steps: list[TraceStep] = []
    actions = ce.get("action") or []
    if not actions and ce.get("state"):
        for i, st in enumerate(ce["state"], 1):
            steps.append(TraceStep(i, "Init" if i == 1 else "?", None, {},
                                   _normalise_json_value(st[1] if isinstance(st, list) else st)))
        return steps
    for k, triple in enumerate(actions):
        src, act, dst = triple
        if k == 0:
            steps.append(TraceStep(1, "Init", None, {}, _normalise_json_value(src[1])))
        loc = act.get("location")
        name = action_name_from_location(loc, spec_text, act.get("name", "?"))
        loc_s = (f"line {loc['beginLine']}-{loc['endLine']} of {loc.get('module', '')}"
                 if loc else None)
        steps.append(TraceStep(int(dst[0]), name, loc_s, dict(act.get("context") or {}),
                               _normalise_json_value(dst[1])))
    # TLC encodes a stuttering / loop-back step for liveness; keep as is.
    return steps


# --------------------------------------------------------------------------
# Text trace fallback: a small parser for TLC value syntax.

class _ValueParser:
    def __init__(self, text: str):
        self.s = text
        self.i = 0

    def ws(self) -> None:
        while self.i < len(self.s) and self.s[self.i] in " \t\r\n":
            self.i += 1

    def peek(self, tok: str) -> bool:
        self.ws()
        return self.s.startswith(tok, self.i)

    def eat(self, tok: str) -> None:
        self.ws()
        if not self.s.startswith(tok, self.i):
            raise ValueError(f"expected {tok!r} at {self.i}: {self.s[self.i:self.i+30]!r}")
        self.i += len(tok)

    def parse(self) -> Any:
        v = self.value()
        # function literal (a :> b @@ c :> d)
        return v

    def value(self) -> Any:
        self.ws()
        if self.peek("<<"):
            self.eat("<<")
            items = []
            if not self.peek(">>"):
                items.append(self.value())
                while self.peek(","):
                    self.eat(",")
                    items.append(self.value())
            self.eat(">>")
            return items
        if self.peek("{"):
            self.eat("{")
            items = []
            if not self.peek("}"):
                items.append(self.value())
                while self.peek(","):
                    self.eat(",")
                    items.append(self.value())
            self.eat("}")
            return {"__set__": items}
        if self.peek("["):
            self.eat("[")
            rec: dict[str, Any] = {}
            while not self.peek("]"):
                self.ws()
                m = re.match(r"[A-Za-z_][A-Za-z0-9_]*", self.s[self.i:])
                if not m:
                    raise ValueError(f"bad record field at {self.i}")
                key = m.group(0)
                self.i += len(key)
                self.eat("|->")
                rec[key] = self.value()
                if self.peek(","):
                    self.eat(",")
            self.eat("]")
            return rec
        if self.peek("("):
            self.eat("(")
            fn: dict[str, Any] = {}
            while True:
                k = self.value()
                self.eat(":>")
                v = self.value()
                fn[json.dumps(k)] = v
                if self.peek("@@"):
                    self.eat("@@")
                    continue
                break
            self.eat(")")
            return {"__fn__": fn}
        if self.peek('"'):
            self.eat('"')
            j = self.i
            out = []
            while self.s[j] != '"':
                if self.s[j] == "\\":
                    j += 1
                out.append(self.s[j])
                j += 1
            self.i = j + 1
            return "".join(out)
        m = re.match(r"-?\d+", self.s[self.i:])
        if m:
            self.i += len(m.group(0))
            return int(m.group(0))
        for lit, val in (("TRUE", True), ("FALSE", False)):
            if self.s.startswith(lit, self.i):
                self.i += len(lit)
                return val
        m = re.match(r"[A-Za-z_][A-Za-z0-9_]*", self.s[self.i:])
        if m:
            self.i += len(m.group(0))
            return m.group(0)  # model value
        raise ValueError(f"cannot parse value at {self.i}: {self.s[self.i:self.i+30]!r}")


def parse_tla_value(text: str) -> Any:
    return _ValueParser(text).parse()


def parse_text_trace(trace_text: str, spec_text: str | None = None) -> list[TraceStep]:
    steps: list[TraceStep] = []
    cur_hdr = None
    buf: list[str] = []

    def flush() -> None:
        if cur_hdr is None:
            return
        idx, label = cur_hdr
        state: dict[str, Any] = {}
        block = "\n".join(buf)
        for part in re.split(r"^/\\ ", block, flags=re.MULTILINE):
            part = part.strip()
            if not part or "=" not in part:
                continue
            var, _, val = part.partition(" = ")
            try:
                state[var.strip()] = parse_tla_value(val.strip())
            except (ValueError, IndexError):
                state[var.strip()] = val.strip()
        name = label.split(" ")[0]
        name = re.sub(r"\(.*", "", name) if not label.startswith("Initial") else "Init"
        m = _RE_LOC.search(label)
        loc = None
        if m:
            loc = {"beginLine": m.group(1), "beginColumn": m.group(2),
                   "endLine": m.group(3), "endColumn": m.group(4), "module": m.group(5)}
            name = action_name_from_location(loc, spec_text, name)
        steps.append(TraceStep(idx, name, f"line {m.group(1)}-{m.group(3)}" if m else None, {}, state))

    for ln in trace_text.splitlines():
        h = _RE_STATE_HDR.match(ln)
        if h:
            flush()
            cur_hdr = (int(h.group(1)), h.group(2))
            buf = []
        elif cur_hdr is not None:
            if ln.strip() == "" and buf:
                continue
            buf.append(ln)
    flush()
    return steps
