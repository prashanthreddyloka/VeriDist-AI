"""Deterministic compiler from a validated candidate to a TLA+ module.

The compiler copies the trusted template and replaces each handler slot
``(*@HANDLER name@*)`` with an expression built only from trusted vocabulary
fragments. Candidates cannot inject TLA+ text: every substituted string comes
from ``vocabulary.yaml``.
"""

from __future__ import annotations

import re

from ..benchmark import Benchmark, Handler
from ..generation.candidate_schema import Candidate, HandlerRule, semantic_errors

SLOT = re.compile(r"\(\*@HANDLER ([A-Za-z_][A-Za-z0-9_]*)@\*\)")


class CompilationError(Exception):
    pass


def _conj(parts: list[str]) -> str:
    if not parts:
        return "TRUE"
    return " /\\ ".join(f"({p})" for p in parts)


def _branch(handler: Handler, effect_ids: list[str], table, guards: list[str] | None) -> str:
    assigns: dict[str, str] = {}
    for eid in sorted(effect_ids):
        for var, expr in table[eid].writes.items():
            assigns[var] = expr
    parts: list[str] = []
    if guards:
        parts.append(_conj([handler.guards[g].tla for g in sorted(guards)]))
    for var in handler.writable:
        if var in assigns:
            parts.append(f"{var}' = {assigns[var]}")
    unchanged = [v for v in handler.writable if v not in assigns]
    if unchanged:
        parts.append(f"UNCHANGED <<{', '.join(unchanged)}>>")
    if not parts:
        return "TRUE"
    return " /\\ ".join(f"({p})" for p in parts)


def expand_handler(handler: Handler, rule: HandlerRule) -> str:
    accept = _conj([handler.guards[g].tla for g in sorted(rule.accept_guards)])
    then_branch = _branch(handler, rule.effects, handler.effects, rule.wait_guards)
    else_branch = _branch(handler, rule.reject_effects, handler.reject_effects, None)
    return (f"(IF {accept}\n"
            f"            THEN {then_branch}\n"
            f"            ELSE {else_branch})")


def compile_candidate(candidate: Candidate, benchmark: Benchmark) -> str:
    errs = semantic_errors(candidate, benchmark)
    if errs:
        raise CompilationError("; ".join(errs))
    text = benchmark.template_text
    slots = SLOT.findall(text)
    if sorted(slots) != sorted(benchmark.handlers):
        raise CompilationError(f"template slots {slots} do not match handlers {sorted(benchmark.handlers)}")

    def repl(m: re.Match[str]) -> str:
        name = m.group(1)
        return expand_handler(benchmark.handlers[name], candidate.rule(name))

    body = SLOT.sub(repl, text)
    header = (f"\\* Compiled by veridist from candidate {candidate.protocol_id} "
              f"(fingerprint {candidate.fingerprint()}). Do not edit.\n")
    return header + body
