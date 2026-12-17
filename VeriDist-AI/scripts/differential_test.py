"""Differential test: TLC outcome (expected_outcomes.yaml, confirmed by
`veridist validate`) vs. SimPy simulation (independent Python semantics).

Writes results/processed/differential_tlc_vs_simulation.csv. Simulation
results are SIMULATION EVIDENCE (sampled executions), reported only as a
cross-check of the TLA+ templates.
"""
from __future__ import annotations

import argparse
import csv

import yaml

from veridist.benchmark import load_benchmark
from veridist.generation.candidate_schema import load_candidate_file
from veridist.paths import RESULTS_DIR
from veridist.simulation.scheduler import simulate_candidate

FAULTS = {"mutual_exclusion": ["normal", "duplication", "reordering", "dup_reorder"],
          "reliable_delivery": ["normal", "duplication", "dup_reorder", "crash", "crash_dup", "lossy_dup"]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=300)
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()
    out = RESULTS_DIR / "processed" / "differential_tlc_vs_simulation.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for bn, fms in FAULTS.items():
        b = load_benchmark(bn)
        exp = yaml.safe_load((b.directory / "defective" / "expected_outcomes.yaml").read_text())
        files = sorted((b.directory / "reference").glob("*.json")) + sorted((b.directory / "defective").glob("*.json"))
        for f in files:
            c = load_candidate_file(f, b)
            for fm in fms:
                tlc = exp.get(c.protocol_id, {}).get(fm)
                if tlc is None:
                    continue
                r = simulate_candidate(b, c, fm, runs=args.runs, seed=args.seed)
                tlc_cat = tlc.split("/")[0]
                sim_cat = ("SAFETY_VIOLATION" if r["violations"] else
                           "DEADLOCK" if r["stuck_runs"] else "PASS")
                if tlc_cat == "VACUOUS":
                    tlc_cat = "DEADLOCK"  # simulation cannot distinguish vacuity from being stuck
                rows.append({"benchmark": bn, "candidate": c.protocol_id, "fault_model": fm,
                             "tlc": tlc, "sim_category": sim_cat,
                             "sim_runs": r["runs"], "sim_runs_violating": sum(r["violations_by_property"].values()) and
                             max(r["violations_by_property"].values()),
                             "sim_properties": ";".join(sorted(r["violations_by_property"])),
                             "sim_stuck_runs": r["stuck_runs"], "agree": sim_cat == tlc_cat})
                print(f"{bn:18s} {c.protocol_id:28s} {fm:12s} TLC={tlc:38s} sim={sim_cat:16s} "
                      f"{'agree' if rows[-1]['agree'] else 'DISAGREE'}")
    with out.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    agree = sum(r["agree"] for r in rows)
    print(f"\n{agree}/{len(rows)} agree -> {out}")


if __name__ == "__main__":
    main()
