"""Construction of model prompts from versioned templates in ``prompts/``.

All prompts are rendered from files under version control so that the exact
text given to every model is reproducible and can be cited in the report.
The SHA-256 of every template is recorded with each experiment.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..benchmark import Benchmark
from ..paths import PROMPTS_DIR
from .candidate_schema import json_schema
from .model_client import Message

CATEGORY_DESCRIPTIONS = {
    "SAFETY_VIOLATION": "a safety property was violated in some reachable state.",
    "DEADLOCK": "the system can reach a state where it is stuck before completing its work.",
    "VACUOUS": "the protocol never makes useful progress, so the safety properties hold trivially.",
    "LIVENESS_VIOLATION": "a liveness (progress) property was violated.",
    "SYNTAX_ERROR": "the compiled specification could not be processed by the model checker.",
    "TIMEOUT": "verification did not finish within the time limit.",
    "SCHEMA_ERROR": "the response did not conform to the candidate schema.",
}


def describe_faults(faults: dict[str, Any]) -> str:
    parts = ["Messages may be delayed arbitrarily (asynchronous network)."]
    parts.append("Channels are NOT FIFO: messages may be reordered." if faults.get("reorder")
                 else "Channels are FIFO: messages on one channel are delivered in send order.")
    if faults.get("duplication"):
        parts.append(f"Up to {faults['duplication']} message deliveries may be duplicated "
                     "(the message stays in flight and can be delivered again later).")
    else:
        parts.append("Messages are never duplicated.")
    if faults.get("loss"):
        parts.append(f"Up to {faults['loss']} message(s) may be lost.")
    else:
        parts.append("Messages are never lost.")
    if faults.get("crash"):
        parts.append(f"Up to {faults['crash']} crash-recovery event(s) may occur at the node "
                     "that supports crashes in this benchmark; volatile state is lost, "
                     "persistent state survives.")
    return " ".join(parts)


def render_vocabulary(benchmark: Benchmark) -> str:
    out: list[str] = []
    for h in benchmark.handlers.values():
        out.append(f"### Handler `{h.name}` ({h.node})\n\n{h.description}\n")
        out.append("Guards:")
        for g in h.guards.values():
            out.append(f"- `{g.id}` — {g.description} TLA+: `{g.tla}`")
        if not h.guards:
            out.append("- (none)")
        out.append("\nEffects:")
        for e in h.effects.values():
            w = "; ".join(f"{k}' = {v}" for k, v in e.writes.items())
            out.append(f"- `{e.id}` — {e.description} TLA+: `{w}`")
        out.append("\nReject effects (applied when an accept guard rejects the message):")
        if h.reject_effects:
            for e in h.reject_effects.values():
                w = "; ".join(f"{k}' = {v}" for k, v in e.writes.items())
                out.append(f"- `{e.id}` — {e.description} TLA+: `{w}`")
        else:
            out.append("- (none available; rejected messages are silently discarded)")
        out.append("")
    return "\n".join(out).strip()


def extract_definition(module_text: str, name: str) -> str:
    """Return the text of operator definition ``name ==`` from a TLA+ module."""
    lines = module_text.splitlines()
    start = None
    for i, ln in enumerate(lines):
        if re.match(rf"^{re.escape(name)}\s*(\(.*\))?\s*==", ln):
            start = i
            break
    if start is None:
        return f"{name} (definition not found)"
    # include immediately preceding comment lines
    j = start
    while j > 0 and lines[j - 1].lstrip().startswith("\\*"):
        j -= 1
    end = start + 1
    while end < len(lines) and lines[end].strip() and \
            not re.match(r"^[A-Za-z_][A-Za-z0-9_]*\s*(\(.*\))?\s*==", lines[end]) and \
            not lines[end].startswith("===="):
        end += 1
    return "\n".join(lines[j:end]).rstrip()


def properties_excerpt(benchmark: Benchmark) -> str:
    names = list(benchmark.safety_invariants)
    if benchmark.witness_invariant:
        names.append(benchmark.witness_invariant)
    blocks = [extract_definition(benchmark.properties_text, n) for n in names]
    note = (f"\n\\* {benchmark.witness_invariant} is a non-vacuity check: a correct protocol must "
            f"make it FALSE in some reachable state ({benchmark.witness_meaning}).")
    return "\n\n".join(blocks) + (note if benchmark.witness_invariant else "")


def _sections(path: Path) -> list[tuple[str, str]]:
    text = path.read_text()
    if not text.startswith("---"):
        return [("user", text.strip())]
    parts = re.split(r"^---\s*$", text, flags=re.MULTILINE)
    # ['', 'role: system', body, 'role: user', body]
    out: list[tuple[str, str]] = []
    i = 1
    while i + 1 < len(parts):
        role = parts[i].strip().split(":", 1)[1].strip()
        out.append((role, parts[i + 1].strip()))
        i += 2
    return out


def _fill(template: str, values: dict[str, Any]) -> str:
    # Only replace known {placeholders}; leave other braces (JSON) intact.
    def repl(m: re.Match[str]) -> str:
        key = m.group(1)
        return str(values[key]) if key in values else m.group(0)
    return re.sub(r"\{([a-z_]+)\}", repl, template)


@dataclass
class PromptBuilder:
    benchmark: Benchmark
    fault_model: str
    faults: dict[str, Any]
    prompts_dir: Path = PROMPTS_DIR

    def template_hashes(self) -> dict[str, str]:
        return {p.name: hashlib.sha256(p.read_bytes()).hexdigest()[:16]
                for p in sorted(self.prompts_dir.glob("*.md"))}

    def initial_messages(self) -> list[Message]:
        values = {
            "requirements": self.benchmark.requirements_text.strip(),
            "fault_model": self.fault_model,
            "fault_description": describe_faults(self.faults),
            "vocabulary": render_vocabulary(self.benchmark),
            "properties": properties_excerpt(self.benchmark),
            "schema": json.dumps(json_schema(self.benchmark), indent=2),
        }
        return [Message(role, _fill(body, values))
                for role, body in _sections(self.prompts_dir / "initial_generation.md")]

    def feedback_message(self, template: str, values: dict[str, Any]) -> Message:
        body = (self.prompts_dir / template).read_text().strip()
        return Message("user", _fill(body, values))
