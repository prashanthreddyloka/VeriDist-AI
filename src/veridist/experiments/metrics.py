"""Research metrics computed from raw experiment logs.

Per run
-------
verified                 run found a candidate passing all training configs
first_attempt_success    attempt 0 passed
iterations_to_success    attempts used (event) / budget (censored)
schema_validity_rate     schema-valid attempts / attempts
verification_runtime     seconds spent in TLC (cache hits count 0)
distinct_states          total distinct states explored by TLC
held_out_pass            selected candidate passed every held-out config
input/output tokens, cost
duplicate_rate           attempts that repeated an earlier candidate in the run
recurrence_rate          failing attempts whose failure signature already
                         occurred earlier in the same run
outcome counts           per outcome category

Per condition (benchmark x fault model x model x strategy)
------------------------------------------------------------
verified success rate (+ Wilson CI), first-attempt success, repair success
rate (runs whose first attempt failed but which were eventually verified,
among runs whose first attempt failed), mean iterations to verification
among verified runs, Kaplan-Meier median, search efficiency (candidates
generated per verified run), generalization rate (held-out pass among
verified runs, + CI), tokens and cost per verified candidate.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ..paths import RESULTS_DIR
from .statistics import kaplan_meier, wilson_ci

OUTCOMES = ["PASS", "SAFETY_VIOLATION", "DEADLOCK", "VACUOUS", "LIVENESS_VIOLATION",
            "SCHEMA_ERROR", "RESPONSE_TRUNCATED", "SYNTAX_ERROR", "TIMEOUT", "TOOL_ERROR"]
HELD_KINDS = ["scale_only", "fault_only", "scale_and_fault"]
PROGRESS_FAILURES = {"DEADLOCK", "VACUOUS", "LIVENESS_VIOLATION"}


def held_out_kind(h: dict[str, Any], run_fault_model: str) -> str:
    """Kind of a held-out record; v1 records (no 'kind') are classified from
    their fault model (same as training = scale_only, else fault_only)."""
    k = h.get("kind")
    if k and k != "training":
        return k
    return "scale_only" if h.get("fault_model") == run_fault_model else "fault_only"


def held_out_summary(held: list[dict[str, Any]] | None, run_fault_model: str,
                     tier: str = "exploratory") -> dict[str, Any]:
    """Per-run held-out results split by kind and by failure type."""
    rows = [h for h in (held or []) if h.get("tier", "exploratory") == tier]
    out: dict[str, Any] = {"held_n": len(rows)}
    if not rows:
        return out
    out["held_pass"] = all(h["outcome"] == "PASS" for h in rows)
    out["held_safety_pass"] = not any(h["outcome"] == "SAFETY_VIOLATION" for h in rows)
    out["held_progress_pass"] = not any(h["outcome"] in PROGRESS_FAILURES for h in rows)
    out["held_inconclusive"] = any(h["outcome"] in ("TIMEOUT", "TOOL_ERROR") for h in rows)
    for kind in HELD_KINDS:
        ks = [h for h in rows if held_out_kind(h, run_fault_model) == kind]
        out[f"held_{kind}_n"] = len(ks)
        out[f"held_{kind}_pass"] = all(h["outcome"] == "PASS" for h in ks) if ks else None
    return out
CONDITION = ["benchmark", "fault_model", "model", "strategy"]


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(ln) for ln in path.read_text().splitlines() if ln.strip()]


def load_raw(experiment: str, results_dir: Path = RESULTS_DIR) -> tuple[pd.DataFrame, pd.DataFrame]:
    raw = Path(results_dir) / "raw" / experiment
    runs = _read_jsonl(raw / "runs.jsonl")
    attempts = _read_jsonl(raw / "attempts.jsonl")
    # keep the last record per run_id (a retried infra failure supersedes the old one)
    runs_df = pd.DataFrame(runs)
    if not runs_df.empty:
        runs_df = runs_df.drop_duplicates("run_id", keep="last")
    att_df = pd.DataFrame(attempts)
    if not att_df.empty and not runs_df.empty:
        ok = set(runs_df.loc[runs_df.status != "INFRA_FAILURE", "run_id"])
        att_df = att_df[att_df.run_id.isin(ok)]
        att_df = att_df.drop_duplicates(["run_id", "attempt"], keep="last")
    return runs_df, att_df


def per_run_metrics(runs: pd.DataFrame, attempts: pd.DataFrame, budget: int) -> pd.DataFrame:
    if runs.empty:
        return pd.DataFrame()
    runs = runs[runs.status != "INFRA_FAILURE"].copy()
    rows = []
    by_run = {k: g.sort_values("attempt") for k, g in attempts.groupby("run_id")} if not attempts.empty else {}
    for _, r in runs.iterrows():
        g = by_run.get(r.run_id, pd.DataFrame())
        n = len(g)
        outcomes = g.outcome.tolist() if n else []
        sigs_seen: set[str] = set()
        recur = failing = 0
        for _, a in g.iterrows():
            if a.outcome != "PASS":
                failing += 1
                sig = a.get("failure_signature")
                if sig in sigs_seen:
                    recur += 1
                if sig:
                    sigs_seen.add(sig)
        verified = r.status == "VERIFIED"
        row = {
            "run_id": r.run_id, "experiment": r.experiment, "benchmark": r.benchmark,
            "fault_model": r.fault_model, "model": r.model, "strategy": r.strategy,
            "repetition": r.repetition, "status": r.status, "verified": verified,
            "attempts_used": n,
            "iterations_to_success": (int(r.selected_attempt) + 1) if verified else budget,
            "event": verified,
            "first_attempt_success": bool(n and outcomes[0] == "PASS"),
            "first_attempt_failed": bool(n and outcomes[0] != "PASS"),
            "schema_validity_rate": float(g.schema_valid.mean()) if n else np.nan,
            "duplicate_rate": float(g.duplicate_of_attempt.notna().mean()) if n else np.nan,
            "recurrence_rate": (recur / failing) if failing else np.nan,
            "distinct_failure_signatures": len(sigs_seen),
            "verification_runtime_s": float(g.verification_runtime_seconds.sum()) if n else 0.0,
            "distinct_states": float(g.distinct_states.fillna(0).sum()) if n else 0.0,
            "input_tokens": int(r.get("input_tokens", 0) or 0),
            "output_tokens": int(r.get("output_tokens", 0) or 0),
            "cost_usd": r.get("cost_usd"),
            "held_out_pass": r.get("held_out_pass"),
            "wallclock_s": r.get("wallclock_seconds"),
            "mean_prompt_chars": float(g.prompt_chars.mean()) if n and "prompt_chars" in g else np.nan,
            "mean_feedback_chars": float(g.feedback_chars[g.attempt > 0].mean())
            if n > 1 and "feedback_chars" in g else np.nan,
            "n_truncated": int(g.truncated.sum()) if n and "truncated" in g else 0,
            **(held_out_summary(r.get("held_out"), r.fault_model) if verified else {"held_n": 0}),
        }
        for o in OUTCOMES:
            row[f"n_{o.lower()}"] = int(sum(1 for x in outcomes if x == o))
        rows.append(row)
    return pd.DataFrame(rows)


def condition_summary(per_run: pd.DataFrame, confidence: float = 0.95) -> pd.DataFrame:
    if per_run.empty:
        return pd.DataFrame()
    out = []
    for key, g in per_run.groupby(CONDITION):
        n = len(g)
        s = int(g.verified.sum())
        lo, hi = wilson_ci(s, n, confidence)
        f1 = int(g.first_attempt_success.sum())
        f1_lo, f1_hi = wilson_ci(f1, n, confidence)
        failed_first = g[g.first_attempt_failed]
        rep_s = int(failed_first.verified.sum())
        rep_n = len(failed_first)
        rep_lo, rep_hi = wilson_ci(rep_s, rep_n, confidence) if rep_n else (np.nan, np.nan)
        ver = g[g.verified]
        ho = ver["held_pass"].dropna() if "held_pass" in ver else ver.held_out_pass.dropna()
        ho_s, ho_n = int(ho.astype(bool).sum()), len(ho)
        ho_lo, ho_hi = wilson_ci(ho_s, ho_n, confidence) if ho_n else (np.nan, np.nan)
        km = kaplan_meier(g.iterations_to_success, g.event)
        total_attempts = int(g.attempts_used.sum())
        cost = g.cost_usd.dropna()
        out.append({
            **dict(zip(CONDITION, key)),
            "runs": n, "verified": s, "success_rate": s / n, "success_ci_low": lo, "success_ci_high": hi,
            "first_attempt_success_rate": f1 / n, "first_ci_low": f1_lo, "first_ci_high": f1_hi,
            "repair_success_rate": rep_s / rep_n if rep_n else np.nan,
            "repair_ci_low": rep_lo, "repair_ci_high": rep_hi, "repair_n": rep_n,
            "mean_iterations_if_verified": float(ver.iterations_to_success.mean()) if len(ver) else np.nan,
            "km_median_iterations": km.median(),
            "candidates_per_verified": total_attempts / s if s else np.inf,
            "schema_validity_rate": float(g.schema_validity_rate.mean()),
            "duplicate_rate": float(g.duplicate_rate.mean()),
            "recurrence_rate": float(g.recurrence_rate.mean(skipna=True)) if g.recurrence_rate.notna().any() else np.nan,
            "mean_verification_runtime_s": float(g.verification_runtime_s.mean()),
            "mean_distinct_states": float(g.distinct_states.mean()),
            "generalization_rate": ho_s / ho_n if ho_n else np.nan,
            "gen_ci_low": ho_lo, "gen_ci_high": ho_hi, "gen_n": ho_n,
            # unconditional: verified AND passed every exploratory held-out config, over ALL runs
            "robust_success": ho_s, "robust_success_rate": ho_s / n,
            "robust_ci_low": wilson_ci(ho_s, n, confidence)[0], "robust_ci_high": wilson_ci(ho_s, n, confidence)[1],
            **_kind_rates(ver, confidence),
            "mean_prompt_chars": float(g.mean_prompt_chars.mean()) if "mean_prompt_chars" in g else np.nan,
            "mean_feedback_chars": float(g.mean_feedback_chars.mean()) if "mean_feedback_chars" in g else np.nan,
            "mean_input_tokens": float(g.input_tokens.mean()),
            "mean_output_tokens": float(g.output_tokens.mean()),
            "tokens_per_verified": float((g.input_tokens + g.output_tokens).sum() / s) if s else np.inf,
            "cost_per_verified_usd": float(cost.sum() / s) if s and len(cost) == n else np.nan,
            **{f"attempt_{o.lower()}": int(g[f"n_{o.lower()}"].sum()) for o in OUTCOMES},
        })
    return pd.DataFrame(out)


def _kind_rates(ver: pd.DataFrame, confidence: float) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for col, name in [("held_safety_pass", "gen_safety"), ("held_progress_pass", "gen_progress")] + \
            [(f"held_{k}_pass", f"gen_{k}") for k in HELD_KINDS]:
        if col not in ver:
            out[f"{name}_rate"], out[f"{name}_n"] = np.nan, 0
            continue
        vals = ver[col].dropna().astype(bool)
        out[f"{name}_n"] = len(vals)
        out[f"{name}_rate"] = float(vals.mean()) if len(vals) else np.nan
    return out


def infra_summary(runs: pd.DataFrame) -> pd.DataFrame:
    """Infrastructure failures per condition (latest record per run) and a
    worst-case success bound that counts them as failures, so exclusions
    cannot inflate success rates unnoticed."""
    if runs.empty:
        return pd.DataFrame()
    rows = []
    for key, g in runs.groupby(CONDITION):
        n_all = len(g)
        infra = int((g.status == "INFRA_FAILURE").sum())
        ver = int((g.status == "VERIFIED").sum())
        rows.append({**dict(zip(CONDITION, key)), "runs_recorded": n_all, "infra_failures": infra,
                     "success_rate_excluding_infra": ver / (n_all - infra) if n_all > infra else np.nan,
                     "success_rate_worst_case": ver / n_all})
    return pd.DataFrame(rows)


def save_processed(experiment: str, per_run: pd.DataFrame, summary: pd.DataFrame,
                   attempts: pd.DataFrame, results_dir: Path = RESULTS_DIR) -> Path:
    out = Path(results_dir) / "processed" / experiment
    out.mkdir(parents=True, exist_ok=True)
    per_run.to_csv(out / "runs.csv", index=False)
    raw_runs, _ = load_raw(experiment, results_dir)
    infra_summary(raw_runs).to_csv(out / "infra_failures.csv", index=False)
    summary.to_csv(out / "summary.csv", index=False)
    flat = attempts.drop(columns=[c for c in ("verification", "candidate", "response_text",
                                              "schema_errors") if c in attempts.columns],
                         errors="ignore") if not attempts.empty else attempts
    try:
        per_run.to_parquet(out / "runs.parquet", index=False)
        summary.to_parquet(out / "summary.parquet", index=False)
        if not flat.empty:
            flat.to_parquet(out / "attempts.parquet", index=False)
    except (ImportError, ValueError):
        pass
    with sqlite3.connect(out / "results.sqlite") as con:
        per_run.to_sql("runs", con, if_exists="replace", index=False)
        summary.to_sql("summary", con, if_exists="replace", index=False)
        if not flat.empty:
            flat.astype({c: str for c in flat.columns if flat[c].dtype == object}).to_sql(
                "attempts", con, if_exists="replace", index=False)
    return out
