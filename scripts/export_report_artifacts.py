"""Generate LaTeX fragments for research/report/ from RECORDED data only.

Inputs (whatever exists):
  results/processed/benchmark_validation.json   (veridist validate --json ...)
  results/processed/<exp>/summary.csv           (veridist analyze <exp>)
  results/processed/differential_tlc_vs_simulation.csv
Outputs: research/report/generated/*.tex

A fragment is only written if its source data exists; otherwise the report
shows a red "pending" box. Nothing here types numbers by hand.
"""
from __future__ import annotations

import json

import pandas as pd

from veridist.benchmark import list_benchmarks, load_benchmark, load_yaml_config
from veridist.paths import REPO_ROOT, RESULTS_DIR

OUT = REPO_ROOT / "research" / "report" / "generated"
ABBR = {"PASS": "P", "SAFETY_VIOLATION": "S", "DEADLOCK": "D", "VACUOUS": "V", "TIMEOUT": "T",
        "SYNTAX_ERROR": "E", "TOOL_ERROR": "X"}


def tex(s: str) -> str:
    return str(s).replace("_", r"\_").replace("%", r"\%").replace("&", r"\&")


def fmt_int(x) -> str:
    return "--" if x is None or pd.isna(x) else f"{int(x):,}"


def pct(x: float) -> str:
    return "--" if pd.isna(x) else f"{100 * x:.0f}\\%"


def design_table() -> None:
    b = load_yaml_config("benchmarks.yaml")

    def fmt_tier(t: dict) -> str:
        parts = []
        for sc in t.get("scale_only", []):
            parts.append("scale " + ", ".join(f"{k}={v}" for k, v in sc.items()))
        if t.get("fault_only"):
            parts.append("faults " + ", ".join(t["fault_only"]))
        for it in t.get("scale_and_fault", []):
            parts.append("scale+fault " + ", ".join(f"{k}={v}" for k, v in it["scale"].items()) + " / " + it["fault"])
        return "; ".join(parts) or "--"

    rows = [r"\begin{table}[h]\centering\scriptsize", r"\begin{tabular}{lp{2.6cm}p{5cm}p{5cm}}\toprule",
            r"Benchmark & Training scale & Exploratory held-out & Confirmatory held-out \\\midrule"]
    for name in list_benchmarks():
        c = b[name]
        tr = ", ".join(f"{k}={v}" for k, v in c["training"]["scale"].items())
        rows.append(f"{tex(name)} & {tr} & {tex(fmt_tier(c.get('exploratory') or {}))} & "
                    f"{tex(fmt_tier(c.get('confirmatory') or {}))} \\\\")
    rows += [r"\bottomrule\end{tabular}",
             r"\caption{Verification configurations (version 2). Held-out configurations are never fed back; a "
             r"held-out configuration equal to the training configuration is dropped.}",
             r"\end{table}"]
    (OUT / "design_table.tex").write_text("\n".join(rows) + "\n")


def validation_tables() -> None:
    p = RESULTS_DIR / "processed" / "benchmark_validation_v2.json"
    if not p.exists():
        p = RESULTS_DIR / "processed" / "benchmark_validation.json"
    if not p.exists():
        return
    data = json.loads(p.read_text())
    df = pd.DataFrame(data["records"])
    lines = [r"\begin{table}[h]\centering\scriptsize"]
    for name, g in df[df.kind != "handwritten"].groupby("benchmark"):
        fms = [fm for fm in ["normal", "duplication", "reordering", "dup_reorder", "loss", "crash",
                             "crash_dup", "lossy_dup"] if fm in set(g.fault_model)]
        lines += [r"\begin{adjustbox}{max width=\linewidth}\begin{tabular}{l" + "c" * len(fms) + "}", r"\toprule",
                  f"\\textbf{{{tex(name)}}} & " + " & ".join(tex(f) for f in fms) + r" \\\midrule"]
        for cand, gc in g.groupby("candidate", sort=False):
            cells = []
            for fm in fms:
                r = gc[gc.fault_model == fm]
                if r.empty:
                    cells.append("")
                    continue
                r = r.iloc[0]
                cell = ABBR.get(r.outcome, "?")
                if r.outcome == "SAFETY_VIOLATION":
                    cell += f"\\textsubscript{{{tex(r.violated_property)}}}"
                if not r.ok:
                    cell = r"\textbf{!}" + cell
                cells.append(cell)
            lines.append(f"{tex(cand)} & " + " & ".join(cells) + r" \\")
        lines += [r"\bottomrule\end{tabular}\end{adjustbox}\\[4pt]"]
    n, bad = len(df), int((~df.ok).sum())
    lines += [f"\\caption{{TLC outcomes of reference (\\texttt{{ref\\_*}}) and defective protocols at the "
              f"training scale. P = pass, S = safety violation (property), D = deadlock, V = vacuous. "
              f"{n - bad}/{n} checks matched the expected outcome. Recorded {tex(data['created_utc'])}.}}",
              r"\label{tab:validation}\end{table}"]
    (OUT / "validation_table.tex").write_text("\n".join(lines) + "\n")

    hw = df[df.kind == "handwritten"]
    rows = [r"\begin{table}[h]\centering\small", r"\begin{tabular}{llllr}\toprule",
            r"Benchmark & Specification & Fault model & Outcome & Distinct states \\\midrule"]
    for _, r in hw.iterrows():
        rows.append(f"{tex(r.benchmark)} & {tex(r.candidate)} (hand-written) & {tex(r.fault_model)} & "
                    f"{tex(r.outcome)} & {fmt_int(r.distinct_states)} \\\\")
        comp = df[(df.benchmark == r.benchmark) & (df.kind == "reference") & (df.fault_model == r.fault_model)]
        if r.candidate == "baseline.tla" and not comp.empty:
            c = comp.iloc[0]
            rows.append(f" & compiled reference & {tex(c.fault_model)} & {tex(c.outcome)} & "
                        f"{fmt_int(c.distinct_states)} \\\\")
    rows += [r"\bottomrule\end{tabular}",
             r"\caption{Independent cross-check of the compiler: hand-written specifications vs. the "
             r"compiled reference candidate (identical distinct-state counts are expected).}",
             r"\end{table}"]
    (OUT / "crosscheck_table.tex").write_text("\n".join(rows) + "\n")


def experiment_table(exp: str, fname: str, caption: str) -> pd.DataFrame | None:
    p = RESULTS_DIR / "processed" / exp / "summary.csv"
    if not p.exists():
        return None
    s = pd.read_csv(p)
    rows = [r"\begin{table}[h]\centering\small", r"\begin{tabular}{llllrrrrr}\toprule",
            r"Benchmark & Fault & Model & Str. & Runs & Verified [95\% CI] & 1st try & Held-out & Cand./verified \\\midrule"]
    for _, r in s.iterrows():
        cpv = "--" if r.candidates_per_verified == float("inf") else f"{r.candidates_per_verified:.1f}"
        ho = "--" if pd.isna(r.generalization_rate) else f"{pct(r.generalization_rate)} ({int(r.gen_n)})"
        rows.append(f"{tex(r.benchmark)} & {tex(r.fault_model)} & {tex(r.model)} & {r.strategy} & {r.runs} & "
                    f"{pct(r.success_rate)} [{pct(r.success_ci_low)}, {pct(r.success_ci_high)}] & "
                    f"{pct(r.first_attempt_success_rate)} & {ho} & {cpv} \\\\")
    rows += [r"\bottomrule\end{tabular}", f"\\caption{{{caption}}}", r"\end{table}"]
    (OUT / fname).write_text("\n".join(rows) + "\n")
    return s


def random_text(s: pd.DataFrame) -> None:
    parts = []
    for _, r in s.iterrows():
        parts.append(f"{tex(r.benchmark)}/{tex(r.fault_model)}: {int(r.verified)} of {int(r.runs)} runs "
                     f"({pct(r.success_rate)}, 95\\% CI {pct(r.success_ci_low)}--{pct(r.success_ci_high)})"
                     + ("" if pd.isna(r.generalization_rate) else
                        f", of which {pct(r.generalization_rate)} passed held-out"))
    text = ("Uniform random sampling over the vocabulary, with a budget of 10 candidates per run, found a "
            "candidate passing the training configuration in: " + "; ".join(parts) + ". "
            "These rates are the bar that LLM strategies must clear. They also show how much each fault "
            "model shrinks the set of correct protocols.\n")
    runs_p = RESULTS_DIR / "raw" / "pilot_random" / "runs.jsonl"
    if runs_p.exists():
        runs = [json.loads(ln) for ln in runs_p.read_text().splitlines() if ln.strip()]
        ver = [r for r in runs if r.get("status") == "VERIFIED"]
        scale_fail = fault_fail = 0
        failing_runs = 0
        for r in ver:
            fails = [h for h in r["held_out"] if h["outcome"] != "PASS"]
            failing_runs += bool(fails)
            scale_fail += sum(1 for h in fails if h["fault_model"] == r["fault_model"])
            fault_fail += sum(1 for h in fails if h["fault_model"] != r["fault_model"])
        n_scale = sum(1 for r in ver for h in r["held_out"] if h["fault_model"] == r["fault_model"])
        n_fault = sum(1 for r in ver for h in r["held_out"] if h["fault_model"] != r["fault_model"])
        text += (f"\n\\paragraph{{Held-out failures (H3, random baseline).}} Of the {len(ver)} verified runs, "
                 f"{failing_runs} selected a candidate that failed at least one held-out configuration. "
                 f"Failures occurred in {fault_fail} of {n_fault} checks under \\emph{{unseen fault models}} "
                 f"and in {scale_fail} of {n_scale} checks at \\emph{{larger scales}} under the training fault "
                 f"model. In this baseline, therefore, generalisation fails across fault models rather than "
                 f"across scale.\n")
    diff = RESULTS_DIR / "processed" / "differential_tlc_vs_simulation.csv"
    if diff.exists():
        d = pd.read_csv(diff)
        text += (f"\n\\paragraph{{Differential check.}} The SimPy simulator, which reimplements the "
                 f"vocabulary semantics independently in Python, agreed with TLC on the outcome category "
                 f"in {int(d.agree.sum())} of {len(d)} (candidate, fault model) pairs for mutual exclusion "
                 f"and reliable delivery ({int(d.sim_runs.iloc[0])} sampled executions each). "
                 f"Simulation results are sampled executions, not verification.\n")
    (OUT / "pilot_random_text.tex").write_text(text)


def stale_trace() -> None:
    from veridist.generation.candidate_schema import load_candidate_file
    from veridist.refinement.trace_formatter import format_structured
    from veridist.verification.evaluation import CandidateVerifier, training_configs
    b = load_benchmark("mutual_exclusion")
    c = load_candidate_file(b.directory / "defective" / "stale_release_by_process.json", b)
    rep = CandidateVerifier(b).verify(c, training_configs(b, "dup_reorder"))
    run = rep.failing().failing_run()
    text = format_structured(run.trace, message_sources=b.raw.get("message_sources"))
    keep = []
    for ln in text.splitlines():
        if ln.strip().startswith(("issued", "dupLeft")):
            continue
        keep.append(ln[:150])
    (OUT / "stale_release_trace.tex").write_text(
        "\\begin{figure}[h]\\begin{lstlisting}\n" + "\n".join(keep) +
        f"\n\\end{{lstlisting}}\\caption{{TLC counterexample ({tex(rep.violated_property)} violated, "
        f"configuration {tex(rep.failing_config)}), structured as in strategy S3 (ghost-variable "
        "changes omitted for space). The duplicated release of request 1 (step 7 keeps a copy) clears "
        "the lock that the same process re-acquired with request 2 (step 9).}\\label{fig:stale}\\end{figure}\n")


def vocabulary_table() -> None:
    b = load_benchmark("mutual_exclusion")
    rows = [r"\begin{small}\begin{tabular}{lllp{6.5cm}}\toprule",
            r"Handler & Kind & Identifier & TLA\textsuperscript{+} meaning \\\midrule"]
    for h in b.handlers.values():
        for g in h.guards.values():
            meaning = tex(g.tla).replace(chr(92) + "/", "$" + chr(92) + "land$")
            rows.append(f"{tex(h.name)} & guard & {tex(g.id)} & " + r"\texttt{" + meaning + r"} \\")
        for e in h.effects.values():
            w = "; ".join(f"{k}'" for k in e.writes)
            rows.append(f"{tex(h.name)} & effect & {tex(e.id)} & writes {tex(w)} \\\\")
    rows += [r"\bottomrule\end{tabular}\end{small}"]
    (OUT / "vocabulary_mutex.tex").write_text("\n".join(rows) + "\n")


def v2_tables() -> None:
    """Tables for verification version 2 results (written only if data exist)."""
    proc = RESULTS_DIR / "processed"
    # v1 vs v2 attempt verdict transitions
    t = proc / "pilot_random_v1_vs_v2" / "attempt_verdict_transitions.csv"
    if t.exists():
        df = pd.read_csv(t, index_col=0)
        cols = list(df.columns)
        rows = [r"\begin{table}[h]\centering\small", r"\begin{tabular}{l" + "r" * len(cols) + r"}\toprule",
                r"v1 $\downarrow$ / v2 $\rightarrow$ & " + " & ".join(tex(c) for c in cols) + r" \\\midrule"]
        for idx, r in df.iterrows():
            rows.append(tex(idx) + " & " + " & ".join(str(int(r[c])) for c in cols) + r" \\")
        rows += [r"\bottomrule\end{tabular}",
                 r"\caption{The same random candidates (identical seeds) verified under version 1 and version 2: "
                 r"verdict of each attempt. Off-diagonal cells are candidates whose verdict changed because of "
                 r"the v2 criteria (progress under loss, liveness).}\label{tab:v1v2}\end{table}"]
        (OUT / "v1_v2_table.tex").write_text("\n".join(rows) + "\n")
    # enumeration
    ens = sorted((RESULTS_DIR / "enumeration").glob("*/*/summary.json"))
    if ens:
        rows = [r"\begin{table}[h]\centering\small", r"\begin{tabular}{llrrrrrr}\toprule",
                r"Benchmark & Mode & Evaluated & PASS & Pass fraction & $P$(random $\le$10) & Behaviours & Passing behaviours \\\midrule"]
        for f in ens:
            d = json.loads(f.read_text())
            rows.append(f"{tex(d['benchmark'])} ({tex(d['fault_model'])}) & {tex(d['mode'])} & {d['evaluated']:,} & "
                        f"{d['verdicts'].get('PASS', 0)} & {100 * d['pass_fraction']:.2f}\\% & "
                        f"{100 * d['random_success_probability_10_draws']:.1f}\\% & {d['distinct_behaviours']:,} & "
                        f"{d['distinct_passing_behaviours']} \\\\")
        rows += [r"\bottomrule\end{tabular}",
                 r"\caption{Enumeration of the candidate space with TLC at the training scale. Behaviours = distinct "
                 r"labelled state graphs (an upper bound on observably distinct protocols).}\label{tab:enum}\end{table}"]
        (OUT / "enumeration_table.tex").write_text("\n".join(rows) + "\n")
        prop_rows = [r"\begin{table}[h]\centering\small", r"\begin{tabular}{llrr}\toprule",
                     r"Benchmark & Property & Candidates violating & \ldots{} as the only violation \\\midrule"]
        for f in ens:
            d = json.loads(f.read_text())
            for q, n in d["property_violations"].items():
                prop_rows.append(f"{tex(d['benchmark'])} & {tex(q)} & {n:,} & {d['property_sole_violation'][q]:,} \\\\")
        prop_rows += [r"\bottomrule\end{tabular}",
                      r"\caption{Which properties discriminate between candidates (all violations per candidate, "
                      r"not only the first). A property never violated holds by construction in this "
                      r"vocabulary.}\label{tab:propdisc}\end{table}"]
        (OUT / "property_discrimination_table.tex").write_text("\n".join(prop_rows) + "\n")
    # state-space bounds
    bnd = proc / "state_space_bounds.csv"
    if bnd.exists():
        b = pd.read_csv(bnd)
        rows = [r"\begin{table}[h]\centering\scriptsize", r"\begin{tabular}{lllllrr}\toprule",
                r"Benchmark & Tier & Kind & Fault model & Constants & States (ref.) & TLC s \\\midrule"]
        for _, r in b.iterrows():
            rows.append(f"{tex(r.benchmark)} & {tex(r.tier)} & {tex(r.kind)} & {tex(r.fault_model)} & "
                        f"{tex(r.constants)} & {fmt_int(r.distinct_states)} & {r.tlc_seconds_total} \\\\")
        rows += [r"\bottomrule\end{tabular}",
                 r"\caption{Finite instances model-checked in version 2, with the reachable states of the reference "
                 r"protocol. All verdicts hold for these instances only.}\label{tab:bounds}\end{table}"]
        (OUT / "bounds_table.tex").write_text("\n".join(rows) + "\n")


def baselines_text() -> None:
    """Factual sentences comparing baselines, built only from recorded numbers."""
    proc = RESULTS_DIR / "processed"
    parts = []
    enum = RESULTS_DIR / "enumeration" / "reliable_delivery" / "dup1_reorder" / "summary.json"
    base = proc / "baselines_v2" / "summary.csv"
    if enum.exists():
        d = json.loads(enum.read_text())
        parts.append(
            f"Exhaustive enumeration of all {d['evaluated']:,} reliable-delivery candidates under "
            f"\\texttt{{dup1\\_reorder}} found {d['verdicts'].get('PASS', 0)} passing candidates "
            f"(pass fraction {100 * d['pass_fraction']:.2f}\\%), which form "
            f"{d['distinct_passing_behaviours']} distinct behaviours among {d['distinct_behaviours']:,} "
            f"behaviours overall. Uniform random search with 10 draws therefore succeeds with probability "
            f"{100 * d['random_success_probability_10_draws']:.1f}\\%. "
            f"Candidates passing safety, progress and the witness but failing liveness: "
            f"{d['witness_ok_but_liveness_violated']}. Never-violated properties: "
            f"{', '.join(tex(q) for q in d['never_violated_properties']) or 'none'}.")
    if base.exists():
        b = pd.read_csv(base)
        for bench, g in b.groupby("benchmark"):
            rows = {r.model: r for r in g.itertuples()}
            txt = []
            for m, label in (("random", "uniform random search"), ("cex_local_search",
                                                                    "counterexample-guided local search")):
                if m in rows:
                    r = rows[m]
                    txt.append(f"{label} verified {int(r.verified)}/{int(r.runs)} runs "
                               f"({pct(r.success_rate)}, 95\\% CI {pct(r.success_ci_low)}--{pct(r.success_ci_high)}); "
                               f"robust success {pct(r.robust_success_rate)}")
            if txt:
                parts.append(f"For {tex(bench)} under \\texttt{{dup1\\_reorder}}: " + "; ".join(txt) + ".")
    if parts:
        (OUT / "baselines_text.tex").write_text("\n\n".join(parts) + "\n")


def generalization_breakdown(exp: str, fname: str, caption: str) -> None:
    p = RESULTS_DIR / "processed" / exp / "summary.csv"
    if not p.exists():
        return
    s = pd.read_csv(p)
    if "robust_success_rate" not in s:
        return
    rows = [r"\begin{table}[h]\centering\scriptsize", r"\begin{tabular}{llllrrrrrrr}\toprule",
            r"Benchmark & Fault & Model & Str. & Verified & Robust [95\% CI] & Scale & Fault & Scale+fault & Safety kept & Progress kept \\\midrule"]
    for _, r in s.iterrows():
        rows.append(f"{tex(r.benchmark)} & {tex(r.fault_model)} & {tex(r.model)} & {r.strategy} & "
                    f"{int(r.verified)}/{int(r.runs)} & {pct(r.robust_success_rate)} "
                    f"[{pct(r.robust_ci_low)}, {pct(r.robust_ci_high)}] & {pct(r.gen_scale_only_rate)} & "
                    f"{pct(r.gen_fault_only_rate)} & {pct(r.gen_scale_and_fault_rate)} & "
                    f"{pct(r.gen_safety_rate)} & {pct(r.gen_progress_rate)} \\\\")
    rows += [r"\bottomrule\end{tabular}", f"\\caption{{{caption}}}", r"\end{table}"]
    (OUT / fname).write_text("\n".join(rows) + "\n")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    design_table()
    validation_tables()
    v2_tables()
    baselines_text()
    for exp in ("pilot_random_v2", "baselines_v2", "baselines_cex_v2"):
        experiment_table(exp, f"{exp}_table.tex", f"{tex(exp)}: verified success (training configuration, "
                         "verification version 2).")
        generalization_breakdown(exp, f"{exp}_generalization.tex",
                                 f"{tex(exp)}: exploratory held-out results. Held-out rates are among verified "
                                 "runs; robust success is over all runs.")
    s = experiment_table("pilot_random", "pilot_random_table.tex",
                         "Uniform random-search baseline (no LLM). Runs = independent runs with a "
                         "budget of 10 candidates; Verified = found a candidate passing the training "
                         "configuration.")
    if s is not None:
        random_text(s)
    experiment_table("main", "main_table.tex", "LLM feedback strategies S0--S3.")
    experiment_table("generalization", "generalization_table.tex",
                     "Training under benign faults, held-out under harsher faults and larger scales.")
    vocabulary_table()
    try:
        stale_trace()
    except Exception as exc:  # TLC not available
        print("skipping trace figure:", exc)
    # Every generated table fits the text width.
    for p in sorted(OUT.glob("*.tex")):
        t = p.read_text()
        if r"\begin{tabular}" in t and "adjustbox" not in t:
            t = t.replace(r"\begin{tabular}", r"\begin{adjustbox}{max width=\linewidth}\begin{tabular}")
            t = t.replace(r"\end{tabular}", r"\end{tabular}\end{adjustbox}")
            p.write_text(t)
        print("wrote", p.relative_to(REPO_ROOT))


if __name__ == "__main__":
    main()
