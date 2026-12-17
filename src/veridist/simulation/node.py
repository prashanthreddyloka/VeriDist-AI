"""Python semantics of the benchmark vocabularies, and the nodes that use them.

These implementations are written independently of the TLA+ fragments in
``vocabulary.yaml``; agreement between simulation and model checking on the
reference and defective protocols is a differential test of both.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from ..generation.candidate_schema import Candidate, HandlerRule

Guard = Callable[[Any, dict[str, Any]], bool]
Effect = Callable[[Any, dict[str, Any]], None]


def run_rule(rule: HandlerRule, node: Any, m: dict[str, Any], guards: dict[str, Guard],
             effects: dict[str, Effect], reject: dict[str, Effect]) -> str:
    """Shared handler semantics: accept guards -> discard, wait guards ->
    defer, otherwise apply effects atomically (reads before writes)."""
    if not all(guards[g](node, m) for g in rule.accept_guards):
        for e in sorted(rule.reject_effects):
            reject[e](node, m)
        return "discarded"
    if not all(guards[g](node, m) for g in rule.wait_guards):
        return "deferred"
    snapshot = node.snapshot()
    for e in sorted(rule.effects):
        effects[e](snapshot, m)
    node.commit(snapshot)
    return "accepted"


# ====================================================== mutual exclusion
@dataclass
class MutexState:
    owner: int | None = None
    owner_req: int = 0
    served: dict[int, int] = field(default_factory=dict)
    pc: dict[int, str] = field(default_factory=dict)
    req_id: dict[int, int] = field(default_factory=dict)
    issued: set[tuple[int, int]] = field(default_factory=set)
    outbox: list[tuple[int, dict[str, Any]]] = field(default_factory=list)

    def snapshot(self) -> "MutexState":
        return MutexState(self.owner, self.owner_req, dict(self.served), dict(self.pc),
                          dict(self.req_id), set(self.issued), [])

    def commit(self, s: "MutexState") -> None:
        self.owner, self.owner_req, self.served, self.pc = s.owner, s.owner_req, s.served, s.pc
        self.outbox.extend(s.outbox)
        for p, msg in s.outbox:
            if msg["type"] == "grant":
                self.issued.add((p, msg["req_rid"]))


def _grant(s: MutexState, m: dict[str, Any], rid: int) -> None:
    s.outbox.append((m["pid"], {"type": "grant", "pid": m["pid"], "rid": rid, "req_rid": m["rid"]}))


MUTEX_GUARDS: dict[str, Guard] = {
    "owner_is_empty": lambda s, m: s.owner is None,
    "request_is_fresh": lambda s, m: m["rid"] > s.served.get(m["pid"], 0),
    "owner_matches_process": lambda s, m: s.owner == m["pid"],
    "owner_matches_request": lambda s, m: s.owner == m["pid"] and s.owner_req == m["rid"],
    "process_is_waiting": lambda s, m: s.pc[m["pid"]] == "waiting",
    "grant_matches_request": lambda s, m: m["rid"] == s.req_id[m["pid"]],
}


def _assign(s, m):
    s.owner, s.owner_req = m["pid"], m["rid"]


def _clear(s, m):
    s.owner, s.owner_req = None, 0


def _record(s, m):
    s.served[m["pid"]] = m["rid"]


def _enter(s, m):
    s.pc[m["pid"]] = "CS"


MUTEX_EFFECTS: dict[str, Effect] = {
    "assign_request_owner": _assign,
    "record_served_request": _record,
    "send_grant_with_request_id": lambda s, m: _grant(s, m, m["rid"]),
    "send_grant_without_request_id": lambda s, m: _grant(s, m, 0),
    "clear_owner": _clear,
    "enter_critical_section": _enter,
}


# ====================================================== reliable delivery
@dataclass
class RDState:
    next: int = 1
    expected: int = 1
    seen_v: set[int] = field(default_factory=set)
    seen_p: set[int] = field(default_factory=set)
    apply_count: dict[int, int] = field(default_factory=dict)
    sent: set[int] = field(default_factory=set)
    outbox: list[dict[str, Any]] = field(default_factory=list)

    def snapshot(self) -> "RDState":
        return RDState(self.next, self.expected, set(self.seen_v), set(self.seen_p),
                       dict(self.apply_count), set(self.sent), [])

    def commit(self, s: "RDState") -> None:
        self.next, self.expected, self.seen_v, self.seen_p = s.next, s.expected, s.seen_v, s.seen_p
        self.apply_count = s.apply_count
        self.outbox.extend(s.outbox)


def _apply(s, m):
    s.apply_count[m["id"]] = s.apply_count.get(m["id"], 0) + 1


RD_GUARDS: dict[str, Guard] = {
    "id_not_in_volatile_dedup": lambda s, m: m["id"] not in s.seen_v,
    "id_not_in_persistent_dedup": lambda s, m: m["id"] not in s.seen_p,
    "id_is_expected": lambda s, m: m["id"] == s.expected,
    "ack_matches_current": lambda s, m: m["id"] == s.next,
}
RD_EFFECTS: dict[str, Effect] = {
    "apply_effect": _apply,
    "record_volatile_dedup": lambda s, m: s.seen_v.add(m["id"]),
    "record_persistent_dedup": lambda s, m: s.seen_p.add(m["id"]),
    "advance_expected": lambda s, m: setattr(s, "expected", s.expected + 1),
    "send_ack": lambda s, m: s.outbox.append({"type": "ack", "id": m["id"]}),
    "advance_next": lambda s, m: setattr(s, "next", s.next + 1),
}
RD_REJECT: dict[str, Effect] = {
    "send_ack_on_reject": lambda s, m: s.outbox.append({"type": "ack", "id": m["id"]}),
}


SEMANTICS = {
    "mutual_exclusion": (MUTEX_GUARDS, MUTEX_EFFECTS, {}),
    "reliable_delivery": (RD_GUARDS, RD_EFFECTS, RD_REJECT),
}


def check_semantics_cover(candidate: Candidate) -> None:
    if candidate.benchmark not in SEMANTICS:
        raise NotImplementedError(f"no simulation semantics for {candidate.benchmark!r}")
