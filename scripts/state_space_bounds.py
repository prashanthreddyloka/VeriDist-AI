"""Record the finite instances actually model-checked in verification
version 2: for every benchmark and every training / exploratory /
confirmatory configuration (for the given training fault models), the
constants, fault budgets and the size of the reachable state space of the
REFERENCE protocol, plus verdict and TLC time.

Output: results/processed/state_space_bounds.csv
"""
from __future__ import annotations

import csv
import sys

from veridist.benchmark import list_benchmarks, load_benchmark
from veridist.generation.candidate_schema import load_candidate_file
from veridist.paths import RESULTS_DIR
from veridist.verification.evaluation import CandidateVerifier, held_out_configs, training_configs
from veridist.verification.tlc_runner import TLCRunner

TRAIN = {"mutual_exclusion": ["dup1_reorder", "normal"], "reliable_delivery": ["dup1_reorder", "normal"],
         "consensus": ["dup_reorder"]}


def main() -> None:
    out = RESULTS_DIR / "processed" / "state_space_bounds.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    runner = TLCRunner(timeout_seconds=float(sys.argv[1]) if len(sys.argv) > 1 else 900)
    rows, seen = [], set()
    for name in list_benchmarks():
        b = load_benchmark(name)
        ref = load_candidate_file(next((b.directory / "reference").glob("*.json")), b)
        v = CandidateVerifier(b, runner)
        for fm in TRAIN[name]:
            cfgs = training_configs(b, fm) + held_out_configs(b, fm, "exploratory") + \
                held_out_configs(b, fm, "confirmatory")
            for c in cfgs:
                key = (name, c.key())
                if key in seen:
                    continue
                seen.add(key)
                r = v.verify(ref, [c]).results[0]
                lv = r.liveness_run
                rows.append({"benchmark": name, "benchmark_version": b.version, "tier": c.tier,
                             "kind": c.kind, "fault_model": c.fault_model,
                             "constants": " ".join(f"{k}={v}" for k, v in c.constants.items()),
                             "reference_outcome": r.outcome.value,
                             "distinct_states": r.distinct_states,
                             "states_generated": r.states_generated,
                             "liveness_checked": r.checks.get("liveness_checked"),
                             "tlc_seconds_total": round(r.runtime_seconds, 1),
                             "tlc_seconds_liveness": round(lv.runtime_seconds, 1) if lv else None})
                print(rows[-1], flush=True)
    with out.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print("->", out)


if __name__ == "__main__":
    main()
