"""Constrained, typed candidate representation.

Models never emit TLA+. They emit a JSON object that chooses, for every
handler of a benchmark, identifiers from the trusted vocabulary. This module
defines the generic Pydantic model, a benchmark-specific JSON Schema (with
enums, used for structured generation and for prompting) and the semantic
validation that the schema alone cannot express.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..benchmark import Benchmark


class HandlerRule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    handler: str
    accept_guards: list[str] = Field(default_factory=list)
    wait_guards: list[str] = Field(default_factory=list)
    effects: list[str] = Field(default_factory=list)
    reject_effects: list[str] = Field(default_factory=list)


class Candidate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    protocol_id: str = "candidate"
    benchmark: str
    rules: list[HandlerRule]
    rationale: str | None = Field(default=None, max_length=4000)

    def canonical(self) -> dict[str, Any]:
        """Order-independent representation used for hashing / deduplication."""
        return {
            "benchmark": self.benchmark,
            "rules": sorted(
                [{"handler": r.handler,
                  "accept_guards": sorted(set(r.accept_guards)),
                  "wait_guards": sorted(set(r.wait_guards)),
                  "effects": sorted(set(r.effects)),
                  "reject_effects": sorted(set(r.reject_effects))} for r in self.rules],
                key=lambda r: r["handler"]),
        }

    def fingerprint(self) -> str:
        blob = json.dumps(self.canonical(), sort_keys=True).encode()
        return hashlib.sha256(blob).hexdigest()[:16]

    def rule(self, handler: str) -> HandlerRule:
        for r in self.rules:
            if r.handler == handler:
                return r
        raise KeyError(handler)


class CandidateValidationError(Exception):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def json_schema(benchmark: Benchmark) -> dict[str, Any]:
    """Benchmark-specific JSON Schema with enumerated identifiers."""
    rule_schemas = []
    for h in benchmark.handlers.values():
        def arr(ids: list[str]) -> dict[str, Any]:
            if not ids:
                return {"type": "array", "maxItems": 0, "items": {"type": "string"}}
            return {"type": "array", "uniqueItems": True, "items": {"type": "string", "enum": ids}}
        rule_schemas.append({
            "type": "object",
            "additionalProperties": False,
            "required": ["handler", "accept_guards", "wait_guards", "effects", "reject_effects"],
            "properties": {
                "handler": {"type": "string", "const": h.name},
                "accept_guards": arr(sorted(h.guards)),
                "wait_guards": arr(sorted(h.guards)),
                "effects": arr(sorted(h.effects)),
                "reject_effects": arr(sorted(h.reject_effects)),
            },
        })
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": f"VeriDist candidate for {benchmark.name}",
        "type": "object",
        "additionalProperties": False,
        "required": ["benchmark", "rules", "rationale"],
        "properties": {
            "protocol_id": {"type": "string"},
            "benchmark": {"type": "string", "const": benchmark.name},
            "rationale": {"type": "string", "description": "Short explanation (not used for verification)."},
            "rules": {"type": "array", "minItems": len(rule_schemas),
                      "maxItems": len(rule_schemas), "items": {"anyOf": rule_schemas}},
        },
    }


def semantic_errors(candidate: Candidate, benchmark: Benchmark) -> list[str]:
    errors: list[str] = []
    if candidate.benchmark != benchmark.name:
        errors.append(f"benchmark must be {benchmark.name!r}, got {candidate.benchmark!r}")
    seen: dict[str, int] = {}
    for r in candidate.rules:
        seen[r.handler] = seen.get(r.handler, 0) + 1
    for h in benchmark.handlers:
        if seen.get(h, 0) == 0:
            errors.append(f"missing rule for handler {h!r}")
        elif seen[h] > 1:
            errors.append(f"handler {h!r} has {seen[h]} rules; exactly one is required")
    for hname in seen:
        if hname not in benchmark.handlers:
            errors.append(f"unknown handler {hname!r}; allowed: {sorted(benchmark.handlers)}")
    for r in candidate.rules:
        h = benchmark.handlers.get(r.handler)
        if h is None:
            continue
        for field_name, allowed in (("accept_guards", h.guards), ("wait_guards", h.guards),
                                    ("effects", h.effects), ("reject_effects", h.reject_effects)):
            values = getattr(r, field_name)
            if len(values) != len(set(values)):
                errors.append(f"{r.handler}.{field_name} contains duplicates")
            for v in values:
                if v not in allowed:
                    errors.append(f"{r.handler}.{field_name}: unknown identifier {v!r}; "
                                  f"allowed: {sorted(allowed)}")
        both = set(r.accept_guards) & set(r.wait_guards)
        if both:
            errors.append(f"{r.handler}: guards {sorted(both)} are both accept and wait guards")
        for field_name, table in (("effects", h.effects), ("reject_effects", h.reject_effects)):
            written: dict[str, str] = {}
            for eid in getattr(r, field_name):
                eff = table.get(eid)
                if eff is None:
                    continue
                for var in eff.writes:
                    if var in written:
                        errors.append(f"{r.handler}.{field_name}: {eid!r} and {written[var]!r} "
                                      f"both write variable {var!r}")
                    written[var] = eid
    return errors


_JSON_BLOCK = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


def extract_json(text: str) -> Any:
    """Extract the first JSON object from a model response."""
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    m = _JSON_BLOCK.search(text)
    if m:
        return json.loads(m.group(1))
    start = text.find("{")
    if start >= 0:
        depth = 0
        in_str = False
        esc = False
        for i, ch in enumerate(text[start:], start):
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            elif ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return json.loads(text[start:i + 1])
    raise ValueError("no JSON object found in response")


def parse_candidate(data: Any, benchmark: Benchmark, protocol_id: str | None = None) -> Candidate:
    """Parse + validate. Raises CandidateValidationError with readable messages."""
    if isinstance(data, str):
        try:
            data = extract_json(data)
        except (ValueError, json.JSONDecodeError) as exc:
            raise CandidateValidationError([f"response is not valid JSON: {exc}"]) from exc
    if not isinstance(data, dict):
        raise CandidateValidationError(["top-level JSON value must be an object"])
    data = dict(data)
    data.setdefault("benchmark", benchmark.name)
    if protocol_id is not None:
        data["protocol_id"] = protocol_id
    try:
        cand = Candidate.model_validate(data)
    except ValidationError as exc:
        msgs = [f"{'.'.join(str(x) for x in e['loc'])}: {e['msg']}" for e in exc.errors()]
        raise CandidateValidationError(msgs) from exc
    errs = semantic_errors(cand, benchmark)
    if errs:
        raise CandidateValidationError(errs)
    return cand


def load_candidate_file(path, benchmark: Benchmark) -> Candidate:
    from pathlib import Path
    data = json.loads(Path(path).read_text())
    return parse_candidate(data, benchmark)
