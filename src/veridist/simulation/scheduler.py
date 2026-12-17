"""Randomised discrete-event simulation of candidate protocols.

Each run samples one execution with random delays and randomly placed faults
(within budgets), monitors the benchmark's safety properties at every step,
and reports whether the run completed, got stuck, or violated a property.
Results are SIMULATION EVIDENCE and are reported separately from TLC
verification everywhere in this project.
"""

from __future__ import annotations

import random
from collections import Counter
from typing import Any

import simpy

from ..benchmark import Benchmark, load_fault_models, load_yaml_config
from ..generation.candidate_schema import Candidate
from .fault_injector import FaultInjector
from .network import Channel
from .node import (MUTEX_EFFECTS, MUTEX_GUARDS, RD_EFFECTS, RD_GUARDS, RD_REJECT, MutexState,
                   RDState, check_semantics_cover, run_rule)


class _Monitor:
    def __init__(self, env: simpy.Environment):
        self.env = env
        self.violations: list[tuple[str, float]] = []

    def fail(self, prop: str) -> None:
        if not any(p == prop for p, _ in self.violations):
            self.violations.append((prop, self.env.now))


# --------------------------------------------------------- mutual exclusion
def simulate_mutex(cand: Candidate, scale: dict[str, int], faults: dict[str, Any],
                   rng: random.Random, budgets_scale: int = 1, max_time: float = 2000.0) -> dict[str, Any]:
    env = simpy.Environment()
    N, MaxReq = scale["N"], scale["MaxReq"]
    fi = FaultInjector(rng, dup_budget=int(faults.get("duplication", 0)) * budgets_scale,
                       loss_budget=int(faults.get("loss", 0)) * budgets_scale)
    st = MutexState(pc={p: "idle" for p in range(1, N + 1)}, req_id={p: 0 for p in range(1, N + 1)})
    mon = _Monitor(env)
    entered = [False]
    to_coord: dict[int, Channel] = {}
    to_proc: dict[int, Channel] = {}

    def check() -> None:
        in_cs = [p for p, s in st.pc.items() if s == "CS"]
        if len(in_cs) > 1:
            mon.fail("MutualExclusion")
        for p in in_cs:
            entered[0] = True
            if (p, st.req_id[p]) not in st.issued:
                mon.fail("RequestIntegrity")

    def flush() -> None:
        out, st.outbox[:] = list(st.outbox), []
        for p, msg in out:
            to_proc[p].send(msg)
        for ch in list(to_coord.values()) + list(to_proc.values()):
            ch.poke()

    def coord_handler(m: dict[str, Any]) -> str:
        before = (st.owner, st.owner_req)
        rule = cand.rule("on_request" if m["type"] == "req" else "on_release")
        res = run_rule(rule, st, m, MUTEX_GUARDS, MUTEX_EFFECTS, {})
        if m["type"] == "rel" and before[0] is not None and st.owner is None and \
                before != (m["pid"], m["rid"]):
            mon.fail("ReleaseIntegrity")
        if res != "deferred":
            check()
            flush()
        return res

    def client_handler(m: dict[str, Any]) -> str:
        res = run_rule(cand.rule("on_grant"), st, m, MUTEX_GUARDS, MUTEX_EFFECTS, {})
        if res != "deferred":
            check()
            flush()
        return res

    reorder = bool(faults.get("reorder"))
    for p in range(1, N + 1):
        to_coord[p] = Channel(env, f"toCoord{p}", rng, fi, reorder, coord_handler)
        to_proc[p] = Channel(env, f"toProc{p}", rng, fi, reorder, client_handler)

    def client(p: int):
        while st.req_id[p] < MaxReq:
            yield env.timeout(rng.expovariate(1.0))
            if st.pc[p] != "idle":
                continue
            st.req_id[p] += 1
            st.pc[p] = "waiting"
            to_coord[p].send({"type": "req", "pid": p, "rid": st.req_id[p]})
            while st.pc[p] != "CS":
                yield env.timeout(0.5)
            yield env.timeout(rng.expovariate(1.0))
            st.pc[p] = "idle"
            to_coord[p].send({"type": "rel", "pid": p, "rid": st.req_id[p]})
            check()

    procs = [env.process(client(p)) for p in range(1, N + 1)]
    env.run(until=max_time)
    done = all(pr.triggered for pr in procs) and all(st.pc[p] == "idle" for p in st.pc)
    return {"violations": [v for v, _ in mon.violations], "completed": done,
            "stuck": not done, "witness_reached": entered[0],
            "faults": Counter(k for k, _ in fi.log)}


# --------------------------------------------------------- reliable delivery
def simulate_rd(cand: Candidate, scale: dict[str, int], faults: dict[str, Any],
                rng: random.Random, budgets_scale: int = 1, max_time: float = 2000.0) -> dict[str, Any]:
    env = simpy.Environment()
    K, Retries, Cap = scale["K"], scale["Retries"], scale["Cap"]
    fi = FaultInjector(rng, dup_budget=int(faults.get("duplication", 0)) * budgets_scale,
                       loss_budget=int(faults.get("loss", 0)) * budgets_scale,
                       crash_budget=int(faults.get("crash", 0)) * budgets_scale)
    st = RDState(apply_count={i: 0 for i in range(1, K + 1)})
    mon = _Monitor(env)
    chans: dict[str, Channel] = {}

    def check() -> None:
        for i, c in st.apply_count.items():
            if c > 1:
                mon.fail("NoDuplicateEffects")
            if c > 0 and i not in st.sent:
                mon.fail("NoUnauthorizedDelivery")
        for i in range(1, min(st.next, K + 1)):
            if st.apply_count[i] < 1:
                mon.fail("AckIntegrity")

    def flush() -> None:
        out, st.outbox[:] = list(st.outbox), []
        for msg in out:
            chans["toS"].send(msg)
        for ch in chans.values():
            ch.poke()

    def on_data(m):
        res = run_rule(cand.rule("on_data"), st, m, RD_GUARDS, RD_EFFECTS, RD_REJECT)
        if res != "deferred":
            check()
            flush()
        return res

    def on_ack(m):
        res = run_rule(cand.rule("on_ack"), st, m, RD_GUARDS, RD_EFFECTS, {})
        if res != "deferred":
            check()
            flush()
        return res

    reorder = bool(faults.get("reorder"))
    chans["toR"] = Channel(env, "toR", rng, fi, reorder, on_data)
    chans["toS"] = Channel(env, "toS", rng, fi, reorder, on_ack)

    def sender():
        while st.next <= K:
            cur, sends_left = st.next, 1 + Retries
            while st.next == cur and sends_left > 0:
                if len(chans["toR"].queue) < Cap:
                    chans["toR"].send({"type": "data", "id": cur})
                    st.sent.add(cur)
                    sends_left -= 1
                yield env.timeout(rng.uniform(0.5, 6.0))  # random timeout
            while st.next == cur:          # budget exhausted: wait for a late ack
                yield env.timeout(1.0)

    def crasher():
        while True:
            yield env.timeout(rng.expovariate(0.5))
            if fi.crash("receiver"):
                st.expected, st.seen_v = 1, set()

    proc = env.process(sender())
    env.process(crasher())
    env.run(until=max_time)
    return {"violations": [v for v, _ in mon.violations], "completed": st.next > K,
            "stuck": st.next <= K, "witness_reached": st.next > K,
            "faults": Counter(k for k, _ in fi.log), "sender_done": proc.triggered}


SIMULATORS = {"mutual_exclusion": simulate_mutex, "reliable_delivery": simulate_rd}


def simulate_candidate(benchmark: Benchmark, cand: Candidate, fault_model: str,
                       scale: dict[str, int] | None = None, runs: int = 200, seed: int = 0,
                       budgets_scale: int = 1) -> dict[str, Any]:
    check_semantics_cover(cand)
    if scale is None:
        scale = load_yaml_config("benchmarks.yaml")[benchmark.name]["training"]["scale"]
    faults = load_fault_models()[fault_model]
    sim = SIMULATORS[benchmark.name]
    viol: Counter[str] = Counter()
    completed = stuck = witness = 0
    first_violation_run = None
    fault_counts: Counter[str] = Counter()
    for r in range(runs):
        res = sim(cand, scale, faults, random.Random(seed * 1_000_003 + r), budgets_scale)
        for v in res["violations"]:
            viol[v] += 1
        if res["violations"] and first_violation_run is None:
            first_violation_run = r
        completed += res["completed"]
        stuck += res["stuck"]
        witness += res["witness_reached"]
        fault_counts.update(res["faults"])
    return {
        "evidence": "SIMULATION (sampled executions; not a proof)",
        "benchmark": benchmark.name, "candidate": cand.protocol_id, "fault_model": fault_model,
        "scale": scale, "runs": runs, "seed": seed, "budgets_scale": budgets_scale,
        "violations": sum(viol.values()), "violations_by_property": dict(viol),
        "runs_with_violation_first": first_violation_run,
        "completed_runs": completed, "stuck_runs": stuck, "witness_reached_runs": witness,
        "faults_injected": dict(fault_counts),
    }
