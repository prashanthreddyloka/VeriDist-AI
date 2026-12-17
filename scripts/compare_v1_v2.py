"""Candidate-by-candidate comparison of pilot_random (v1) and
pilot_random_v2 (v2).

pilot_random_v2 uses seed_namespace = pilot_random, so attempt k of run r
receives the same random candidate in both experiments. This script checks
that (fingerprint equality), and tabulates how verdicts changed under
verification version 2, without modifying any v1 data.

Output: results/processed/pilot_random_v1_vs_v2/
"""
from __future__ import annotations

import json

import pandas as pd

from veridist.paths import RESULTS_DIR


def load(exp: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    raw = RESULTS_DIR / "raw" / exp
    runs = pd.DataFrame([json.loads(x) for x in (raw / "runs.jsonl").read_text().splitlines() if x.strip()])
    att = pd.DataFrame([json.loads(x) for x in (raw / "attempts.jsonl").read_text().splitlines() if x.strip()])
    for df in (runs, att):
        df["key"] = df.run_id.str.split("__", n=1).str[1]
    runs = runs.drop_duplicates("run_id", keep="last")
    att = att.drop_duplicates(["run_id", "attempt"], keep="last")
    return runs, att


def main() -> None:
    out = RESULTS_DIR / "processed" / "pilot_random_v1_vs_v2"
    out.mkdir(parents=True, exist_ok=True)
    r1, a1 = load("pilot_random")
    r2, a2 = load("pilot_random_v2")
    m = a1[["key", "attempt", "fingerprint", "outcome", "violated_property"]].merge(
        a2[["key", "attempt", "fingerprint", "outcome", "violated_property"]],
        on=["key", "attempt"], how="inner", suffixes=("_v1", "_v2"))
    same_candidate = (m.fingerprint_v1 == m.fingerprint_v2)
    trans = pd.crosstab(m.outcome_v1, m.outcome_v2)
    trans.to_csv(out / "attempt_verdict_transitions.csv")
    changed = m[m.outcome_v1 != m.outcome_v2]
    changed.to_csv(out / "changed_attempts.csv", index=False)
    rr = r1[["key", "status", "selected_attempt", "held_out_pass"]].merge(
        r2[["key", "status", "selected_attempt", "held_out_pass"]], on="key", suffixes=("_v1", "_v2"))
    rr.to_csv(out / "runs.csv", index=False)
    lines = ["# pilot_random (v1) vs pilot_random_v2 (v2)", "",
             f"Attempts compared (same run, same attempt index): {len(m)}; "
             f"identical candidate: {int(same_candidate.sum())} ({100 * same_candidate.mean():.1f}%).", "",
             "Attempts beyond the point where a v1 run stopped are not compared (a run stops at its first "
             "verified candidate, so v2 runs whose v1-selected candidate no longer verifies continue further).",
             "", "## Attempt verdict transitions (rows v1, columns v2)", "", trans.to_markdown(), "",
             f"Attempts whose verdict changed: {len(changed)}.", ""]
    if len(changed):
        lines += [changed.groupby(["outcome_v1", "outcome_v2", "violated_property_v2"]).size()
                  .rename("n").reset_index().to_markdown(index=False), ""]
    st = pd.crosstab(rr.status_v1, rr.status_v2)
    lines += ["## Run status (rows v1, columns v2)", "", st.to_markdown(), ""]
    (out / "summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
