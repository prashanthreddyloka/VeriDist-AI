"""Exhaustive (or uniformly sampled) enumeration of a benchmark's candidate
space with TLC, under one fault model at the training scale.

For every candidate (canonical order, see src/veridist/search/space.py):
  1. property profile: the set of ALL safety and progress invariants violated
     in some reachable state, plus an exact behavioural fingerprint (hash of
     TLC's labelled state graph) and the number of distinct states;
  2. if nothing is violated: the non-vacuity witness, then liveness under the
     benchmark's fairness assumption (verification profile v2).
Candidates with an identical state-graph fingerprint behave identically on
this instance, so steps 2+ are reused for them.

Output (resumable): results/enumeration/<benchmark>/<fault_model>[_sample<N>]/
  candidates.jsonl   one line per candidate
  summary.json       written by --summarize (and at the end of a run)

Usage:
  python scripts/enumerate_space.py reliable_delivery dup1_reorder
  python scripts/enumerate_space.py mutual_exclusion dup1_reorder --sample 2000
  python scripts/enumerate_space.py reliable_delivery dup1_reorder --summarize
"""
from __future__ import annotations

import argparse
import json
import random
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from veridist.benchmark import load_benchmark, load_yaml_config
from veridist.generation.candidate_schema import parse_candidate
from veridist.paths import RESULTS_DIR
from veridist.search.space import CandidateSpace
from veridist.verification.tla_compiler import compile_candidate
from veridist.verification.tlc_runner import TLCRunner, render_cfg
from veridist.verification.trace_parser import Outcome

_STATE: dict = {}


def _init(bench: str, fm: str) -> None:
    b = load_benchmark(bench)
    scale = load_yaml_config("benchmarks.yaml")[bench]["training"]["scale"]
    _STATE.update(b=b, cfg=b.make_config(scale, fm), space=CandidateSpace(b),
                  runner=TLCRunner(timeout_seconds=300, use_cache=False), behav={})


def evaluate(index: int) -> dict:
    b, cfg, space, runner = _STATE["b"], _STATE["cfg"], _STATE["space"], _STATE["runner"]
    cand = parse_candidate(space.candidate(index), b)
    spec = compile_candidate(cand, b)
    t0 = time.monotonic()
    prof = runner.property_profile(spec, b, cfg)
    rec = {"index": index, "fingerprint": cand.fingerprint(), "violated": prof["violated"],
           "graph": prof["graph_fingerprint"], "distinct_states": prof["distinct_states"],
           "profile_complete": prof["complete"], "witness": None, "liveness": None}
    if not prof["complete"]:
        rec["verdict"] = Outcome.TIMEOUT.value if prof["outcome"] == "TIMEOUT" else Outcome.TOOL_ERROR.value
        rec["error"] = prof["error_text"][-500:]
    elif prof["violated"]:
        safety = [p for p in prof["violated"] if p not in b.progress_invariants]
        rec["verdict"] = "SAFETY_VIOLATION" if safety else "DEADLOCK"
    else:
        cached = _STATE["behav"].get(prof["graph_fingerprint"])
        if cached is None:
            w = runner.run_tlc(spec, b.properties_text,
                               render_cfg(cfg, [b.witness_invariant], check_deadlock=False), tag="w")
            witness = w.outcome is Outcome.SAFETY_VIOLATION
            liveness = None
            if witness and b.liveness_properties:
                lv = runner.run_tlc(spec, b.properties_text,
                                    render_cfg(cfg, [], specification=b.fair_spec,
                                               properties=b.liveness_properties, check_deadlock=False),
                                    tag="l")
                liveness = {Outcome.PASS: True, Outcome.LIVENESS_VIOLATION: False}.get(lv.outcome)
            cached = (witness, liveness)
            if prof["graph_fingerprint"]:
                _STATE["behav"][prof["graph_fingerprint"]] = cached
        rec["witness"], rec["liveness"] = cached
        if not rec["witness"]:
            rec["verdict"] = "VACUOUS"
        elif rec["liveness"] is False:
            rec["verdict"] = "LIVENESS_VIOLATION"
        elif rec["liveness"] is None and b.liveness_properties:
            rec["verdict"] = "TIMEOUT"
        else:
            rec["verdict"] = "PASS"
    rec["seconds"] = round(time.monotonic() - t0, 3)
    return rec


def summarize(path: Path, bench: str, fm: str, total: int, sample: int | None) -> dict:
    recs = [json.loads(ln) for ln in (path / "candidates.jsonl").read_text().splitlines() if ln.strip()]
    b = load_benchmark(bench)
    props = b.safety_invariants + b.progress_invariants
    n = len(recs)
    verdicts = Counter(r["verdict"] for r in recs)
    passes = [r for r in recs if r["verdict"] == "PASS"]
    viol = Counter(p for r in recs for p in r["violated"])
    only = Counter(r["violated"][0] for r in recs if len(r["violated"]) == 1)
    graphs = {r["graph"] for r in recs if r["graph"]}
    pass_graphs = {r["graph"] for r in passes if r["graph"]}
    p = len(passes) / n if n else 0.0
    summary = {
        "benchmark": bench, "fault_model": fm, "benchmark_version": b.version,
        "candidate_space_size": total, "evaluated": n,
        "mode": f"uniform sample of {sample}" if sample else "exhaustive",
        "complete": n == (sample or total),
        "verdicts": dict(verdicts),
        "pass_fraction": p,
        "random_success_probability_10_draws": 1 - (1 - p) ** 10,
        "distinct_behaviours": len(graphs), "distinct_passing_behaviours": len(pass_graphs),
        "first_pass_index_canonical_order": min((r["index"] for r in passes), default=None),
        "property_violations": {q: viol.get(q, 0) for q in props},
        "property_sole_violation": {q: only.get(q, 0) for q in props},
        "never_violated_properties": [q for q in props if viol.get(q, 0) == 0],
        "safety_and_progress_ok_but_vacuous": verdicts.get("VACUOUS", 0),
        "witness_ok_but_liveness_violated": verdicts.get("LIVENESS_VIOLATION", 0),
        "inconclusive": verdicts.get("TIMEOUT", 0) + verdicts.get("TOOL_ERROR", 0),
        "total_tlc_seconds": round(sum(r["seconds"] for r in recs), 1),
        "mean_seconds_per_candidate": round(sum(r["seconds"] for r in recs) / n, 3) if n else None,
        "passing_candidates": [r["index"] for r in passes][:200],
    }
    (path / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("benchmark")
    ap.add_argument("fault_model")
    ap.add_argument("--sample", type=int, help="uniform random sample size instead of exhaustive")
    ap.add_argument("--seed", type=int, default=20261213)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--summarize", action="store_true")
    args = ap.parse_args()
    b = load_benchmark(args.benchmark)
    total = CandidateSpace(b).size()
    sub = args.fault_model + (f"_sample{args.sample}" if args.sample else "")
    out = RESULTS_DIR / "enumeration" / args.benchmark / sub
    out.mkdir(parents=True, exist_ok=True)
    if args.summarize:
        print(json.dumps(summarize(out, args.benchmark, args.fault_model, total, args.sample), indent=2))
        return
    if args.sample:
        indices = sorted(random.Random(args.seed).sample(range(total), args.sample))
    else:
        indices = list(range(total))
    cand_file = out / "candidates.jsonl"
    done = set()
    if cand_file.exists():
        done = {json.loads(ln)["index"] for ln in cand_file.read_text().splitlines() if ln.strip()}
    todo = [i for i in indices if i not in done]
    meta = out / "meta.json"
    if not meta.exists():
        from veridist.experiments.runner import dependency_versions, git_state
        meta.write_text(json.dumps({"benchmark": args.benchmark, "fault_model": args.fault_model,
                                    "benchmark_version": b.version, "trusted_hashes": b.trusted_hashes(),
                                    "sample": args.sample, "seed": args.seed, **git_state(),
                                    "dependencies": dependency_versions()}, indent=2))
    print(f"{args.benchmark}/{sub}: {len(indices)} candidates, {len(done)} done, {len(todo)} to go", flush=True)
    t0 = time.time()
    with ProcessPoolExecutor(args.workers, initializer=_init, initargs=(args.benchmark, args.fault_model)) as pool, \
            cand_file.open("a") as fh:
        for k, rec in enumerate(pool.map(evaluate, todo, chunksize=8), 1):
            fh.write(json.dumps(rec) + "\n")
            if k % 500 == 0:
                fh.flush()
                rate = k / (time.time() - t0)
                print(f"  {k}/{len(todo)}  {rate:.2f} cand/s  eta {(len(todo) - k) / rate / 60:.0f} min", flush=True)
    s = summarize(out, args.benchmark, args.fault_model, total, args.sample)
    print(json.dumps({k: s[k] for k in ("evaluated", "verdicts", "pass_fraction", "distinct_behaviours",
                                        "distinct_passing_behaviours", "never_violated_properties")}, indent=2))


if __name__ == "__main__":
    main()
