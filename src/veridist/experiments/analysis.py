"""Figures, statistical tests and report tables generated directly from
recorded experiment data. Nothing in this module invents or smooths data:
every number comes from ``results/raw/<experiment>``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ..benchmark import load_yaml_config
from ..paths import RESULTS_DIR
from .metrics import (CONDITION, condition_summary, load_raw, per_run_metrics, save_processed)
from .statistics import kaplan_meier, logrank_test, mcnemar_exact, pairwise_fisher, wilson_ci

# Categorical slots 1-4 of the reference palette, fixed order S0..S3 (validated
# adjacent-pair CVD separation; identity is also carried by direct labels).
STRATEGY_COLORS = {"S0": "#257de0", "S1": "#f47230", "S2": "#00b894", "S3": "#f2a600"}
OTHER = "#8c8c8c"
TEXT = "#191919"
TEXT2 = "#666666"
GRID = "#e6e6e6"
OUTCOME_ORDER = ["PASS", "SAFETY_VIOLATION", "DEADLOCK", "VACUOUS", "SCHEMA_ERROR",
                 "SYNTAX_ERROR", "TIMEOUT"]


def _color(strategy: str) -> str:
    return STRATEGY_COLORS.get(strategy, OTHER)


def _style(ax) -> None:
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=TEXT2, labelsize=8)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def _panels(summary: pd.DataFrame) -> list[tuple[str, pd.DataFrame]]:
    out = []
    for key, g in summary.groupby(["benchmark", "fault_model", "model"]):
        out.append((" / ".join(key), g.sort_values("strategy")))
    return out


def fig_success(summary: pd.DataFrame, path: Path, metric: str = "success_rate",
                lo: str = "success_ci_low", hi: str = "success_ci_high",
                ylabel: str = "Verified runs (%)", title: str = "Verified protocol success by feedback strategy",
                n_col: str = "runs", n_label: str = "n") -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    panels = _panels(summary)
    ncol = min(3, len(panels)) or 1
    nrow = int(np.ceil(len(panels) / ncol)) or 1
    fig, axes = plt.subplots(nrow, ncol, figsize=(3.4 * ncol, 2.8 * nrow), squeeze=False)
    for ax, (name, g) in zip(axes.flat, panels):
        x = np.arange(len(g))
        vals = g[metric].to_numpy(dtype=float) * 100
        err_lo = vals - g[lo].to_numpy(dtype=float) * 100
        err_hi = g[hi].to_numpy(dtype=float) * 100 - vals
        colors = [_color(s) for s in g.strategy]
        ax.bar(x, vals, width=0.6, color=colors, edgecolor="white", linewidth=1.5)
        ax.errorbar(x, vals, yerr=[np.clip(np.nan_to_num(err_lo), 0, None), np.clip(np.nan_to_num(err_hi), 0, None)], fmt="none",
                    ecolor=TEXT2, elinewidth=1, capsize=3)
        tops = np.nan_to_num(g[hi].to_numpy(dtype=float) * 100)
        for xi, v, top in zip(x, vals, tops):
            if not np.isnan(v):
                ax.text(xi, max(v, top) + 3, f"{v:.0f}%", ha="center", va="bottom", fontsize=7, color=TEXT)
        pad = max(0.0, (3 - len(g)) / 2)
        ax.set_xlim(-0.6 - pad, len(g) - 0.4 + pad)
        ax.set_xticks(x, [f"{s}\n({n_label}={int(n)})" for s, n in zip(g.strategy, g[n_col])], fontsize=7)
        if np.all(np.isnan(vals)):
            ax.text(np.mean(x), 50, "no data in this condition", ha="center", fontsize=7, color=TEXT2)
        ax.set_ylim(0, 115)
        ax.set_yticks([0, 25, 50, 75, 100])
        ax.set_title(name, fontsize=8, color=TEXT)
        _style(ax)
    for ax in list(axes.flat)[len(panels):]:
        ax.axis("off")
    axes[0][0].set_ylabel(ylabel, fontsize=8, color=TEXT2)
    fig.suptitle(title, fontsize=10, color=TEXT)
    fig.text(0.01, 0.005, "Bars: observed proportion; whiskers: 95% Wilson interval. "
             "Generated from recorded runs.", fontsize=6, color=TEXT2)
    fig.tight_layout(rect=(0, 0.03, 1, 0.95))
    fig.savefig(path, dpi=200)
    fig.savefig(path.with_suffix(".pdf"))
    plt.close(fig)
    return path


def fig_km(per_run: pd.DataFrame, path: Path, budget: int) -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    groups = list(per_run.groupby(["benchmark", "fault_model", "model"]))
    ncol = min(3, len(groups)) or 1
    nrow = int(np.ceil(len(groups) / ncol)) or 1
    fig, axes = plt.subplots(nrow, ncol, figsize=(3.4 * ncol, 2.8 * nrow), squeeze=False)
    for ax, (key, g) in zip(axes.flat, groups):
        for strat, gs in sorted(g.groupby("strategy")):
            km = kaplan_meier(gs.iterations_to_success, gs.event)
            t = np.concatenate([[0], km.times, [budget]])
            s = np.concatenate([[1.0], km.survival, [km.survival[-1] if len(km.survival) else 1.0]])
            ax.step(t, 1 - s, where="post", color=_color(strat), linewidth=2)
            ax.text(budget + 0.15, 1 - s[-1], strat, fontsize=7, color=TEXT, va="center")
        ax.set_xlim(0, budget + 1.2)
        ax.set_ylim(0, 1.05)
        ax.set_xlabel("Candidate attempts", fontsize=8, color=TEXT2)
        ax.set_title(" / ".join(key), fontsize=8, color=TEXT)
        _style(ax)
    for ax in list(axes.flat)[len(groups):]:
        ax.axis("off")
    axes[0][0].set_ylabel("Cumulative share verified", fontsize=8, color=TEXT2)
    fig.suptitle("Attempts until verification (Kaplan-Meier, budget-censored)", fontsize=10, color=TEXT)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(path, dpi=200)
    fig.savefig(path.with_suffix(".pdf"))
    plt.close(fig)
    return path


def fig_outcomes(attempts: pd.DataFrame, path: Path) -> Path:
    """Distribution of attempt outcomes per strategy (share of attempts)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    tab = (attempts.groupby(["strategy", "outcome"]).size().unstack(fill_value=0))
    tab = tab[[o for o in OUTCOME_ORDER if o in tab.columns]]
    share = tab.div(tab.sum(axis=1), axis=0) * 100
    fig, ax = plt.subplots(figsize=(5.5, 2.6))
    # Outcomes are categories of a single measure; use one sequential hue
    # (light -> dark) with direct segment labels rather than 7 hues.
    shades = ["#0d3e76", "#1a5fb0", "#257de0", "#5c9ee8", "#93bff0", "#c4dcf7", "#e3eefb"]
    left = np.zeros(len(share))
    for i, col in enumerate(share.columns):
        w = share[col].to_numpy()
        ax.barh(share.index, w, left=left, color=shades[i % len(shades)], edgecolor="white",
                linewidth=1.5, label=col)
        for y, (x0, v) in enumerate(zip(left, w)):
            if v >= 9:
                ax.text(x0 + v / 2, y, f"{v:.0f}%", ha="center", va="center", fontsize=6,
                        color="white" if i < 3 else TEXT)
        left += w
    ax.set_xlim(0, 100)
    ax.set_xlabel("Share of candidate attempts (%)", fontsize=8, color=TEXT2)
    ax.legend(fontsize=6, ncol=4, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.3))
    ax.set_title("Attempt outcomes by strategy", fontsize=10, color=TEXT)
    _style(ax)
    ax.yaxis.grid(False)
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    fig.savefig(path.with_suffix(".pdf"))
    plt.close(fig)
    return path


def h3_table(per_run: pd.DataFrame) -> pd.DataFrame:
    """Primary analysis (protocol v2, H3): within verified runs, paired
    comparison of scale-only vs fault-only held-out success (exploratory tier)."""
    need = {"held_scale_only_pass", "held_fault_only_pass"}
    if per_run.empty or not need <= set(per_run.columns):
        return pd.DataFrame()
    rows = []
    for key, g in per_run[per_run.verified].groupby(CONDITION):
        g = g.dropna(subset=list(need))
        sc, fo = g.held_scale_only_pass.astype(bool), g.held_fault_only_pass.astype(bool)
        b, c = int((sc & ~fo).sum()), int((~sc & fo).sum())
        n = len(g)
        rows.append({**dict(zip(CONDITION, key)), "verified_with_both": n,
                     "scale_only_pass": int(sc.sum()), "fault_only_pass": int(fo.sum()),
                     "scale_only_rate": sc.mean() if n else np.nan,
                     "fault_only_rate": fo.mean() if n else np.nan,
                     "scale_ci": wilson_ci(int(sc.sum()), n) if n else (np.nan, np.nan),
                     "fault_ci": wilson_ci(int(fo.sum()), n) if n else (np.nan, np.nan),
                     "discordant_scale_only": b, "discordant_fault_only": c,
                     "mcnemar_p": mcnemar_exact(b, c)})
    return pd.DataFrame(rows)


def fig_held_out_kinds(summary: pd.DataFrame, path: Path) -> Path | None:
    """Held-out pass rate of verified candidates by held-out kind, and the
    split of held-out failures into safety vs progress."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    kinds = [("gen_scale_only", "scale only"), ("gen_fault_only", "fault only"),
             ("gen_scale_and_fault", "scale + fault"), ("gen_safety", "safety kept"),
             ("gen_progress", "progress kept")]
    if f"{kinds[0][0]}_rate" not in summary:
        return None
    sub = summary[summary.gen_n > 0]
    if sub.empty:
        return None
    labels = [f"{r.benchmark}\n{r.fault_model}\n{r.model}/{r.strategy}" for r in sub.itertuples()]
    fig, ax = plt.subplots(figsize=(max(5, 1.3 * len(sub) + 2), 3.2))
    x = np.arange(len(sub))
    w = 0.15
    shades = ["#0d3e76", "#257de0", "#93bff0", "#5c5c5c", "#b3b3b3"]
    for i, (col, lab) in enumerate(kinds):
        vals = sub[f"{col}_rate"].to_numpy(dtype=float) * 100
        ax.bar(x + (i - 2) * w, np.nan_to_num(vals), width=w * 0.92, color=shades[i], label=lab)
    for xi, n in zip(x, sub.gen_n):
        ax.text(xi, 103, f"n={int(n)}", ha="center", fontsize=6, color=TEXT2)
    ax.set_xticks(x, labels, fontsize=6)
    ax.set_ylim(0, 112)
    ax.set_ylabel("Verified candidates (%)", fontsize=8, color=TEXT2)
    ax.legend(fontsize=6, ncol=5, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.32))
    ax.set_title("Held-out (exploratory) results of verified candidates, by kind", fontsize=9, color=TEXT)
    _style(ax)
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    fig.savefig(path.with_suffix(".pdf"))
    plt.close(fig)
    return path


def statistical_tests(per_run: pd.DataFrame) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, g in per_run.groupby(["benchmark", "fault_model", "model"]):
        k = " / ".join(key)
        groups = {s: (int(gs.verified.sum()), len(gs)) for s, gs in g.groupby("strategy")}
        fisher = [r.__dict__ for r in pairwise_fisher(groups)]
        lr = []
        strategies = sorted(groups)
        for i, a in enumerate(strategies):
            for b in strategies[i + 1:]:
                ga, gb = g[g.strategy == a], g[g.strategy == b]
                chi2, p = logrank_test(ga.iterations_to_success, ga.event,
                                       gb.iterations_to_success, gb.event)
                lr.append({"a": a, "b": b, "chi2": chi2, "p_value": p})
        out[k] = {"success_counts": groups, "pairwise_fisher_holm": fisher, "logrank": lr}
    return out


def _fmt_pct(x: float) -> str:
    return "–" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{100 * x:.0f}%"


def markdown_report(experiment: str, summary: pd.DataFrame, tests: dict[str, Any],
                    manifest: dict[str, Any] | None) -> str:
    lines = [f"# Results: `{experiment}`", ""]
    if manifest:
        lines += [f"Generated from `results/raw/{experiment}` (git commit "
                  f"`{manifest.get('git_commit')}`, created {manifest.get('created_utc')}).", ""]
        lines += ["Models: " + ", ".join(f"`{k}` → `{v.get('model')}`" for k, v in
                                          manifest.get("models", {}).items()), ""]
    lines += ["| benchmark | fault | model | strategy | runs | verified (95% CI) | first-attempt | "
              "repair | median attempts (KM) | held-out pass | tokens / verified |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
    for _, r in summary.iterrows():
        ci = f"{_fmt_pct(r.success_rate)} [{_fmt_pct(r.success_ci_low)}, {_fmt_pct(r.success_ci_high)}]"
        gen = f"{_fmt_pct(r.generalization_rate)} (n={r.gen_n})"
        tok = "–" if not np.isfinite(r.tokens_per_verified) else f"{r.tokens_per_verified:,.0f}"
        med = "not reached" if not np.isfinite(r.km_median_iterations) else f"{r.km_median_iterations:.0f}"
        lines.append(f"| {r.benchmark} | {r.fault_model} | {r.model} | {r.strategy} | {r.runs} | {ci} | "
                     f"{_fmt_pct(r.first_attempt_success_rate)} | {_fmt_pct(r.repair_success_rate)} "
                     f"(n={r.repair_n}) | {med} | {gen} | {tok} |")
    lines += ["", "## Attempt outcome counts", "",
              "| benchmark | fault | model | strategy | " + " | ".join(OUTCOME_ORDER) + " |",
              "|---|---|---|---|" + "---|" * len(OUTCOME_ORDER)]
    for _, r in summary.iterrows():
        lines.append(f"| {r.benchmark} | {r.fault_model} | {r.model} | {r.strategy} | " +
                     " | ".join(str(r[f'attempt_{o.lower()}']) for o in OUTCOME_ORDER) + " |")
    lines += ["", "## Pairwise comparisons (Fisher exact, Holm-adjusted; log-rank on attempts)", ""]
    for k, t in tests.items():
        lines.append(f"### {k}")
        if not t["pairwise_fisher_holm"]:
            lines.append("(single condition: no comparison)")
        for f in t["pairwise_fisher_holm"]:
            lines.append(f"- {f['a']} vs {f['b']}: Δ = {100*f['difference']:+.0f} pp "
                         f"[{100*f['diff_ci_low']:+.0f}, {100*f['diff_ci_high']:+.0f}], "
                         f"Cohen's h = {f['cohens_h']:+.2f}, p = {f['p_value']:.3g}, "
                         f"p_Holm = {f['p_holm']:.3g}")
        for lr in t["logrank"]:
            lines.append(f"- log-rank {lr['a']} vs {lr['b']}: χ² = {lr['chi2']:.2f}, p = {lr['p_value']:.3g}")
        lines.append("")
    if {"robust_success_rate", "gen_scale_only_rate"} <= set(summary.columns):
        lines += ["## Generalisation (exploratory tier)", "",
                  "| benchmark | fault | model | strategy | verified | robust success (all runs) | "
                  "scale-only | fault-only | scale+fault | safety kept | progress kept |",
                  "|---|---|---|---|---|---|---|---|---|---|---|"]
        for _, r in summary.iterrows():
            lines.append(f"| {r.benchmark} | {r.fault_model} | {r.model} | {r.strategy} | {r.verified}/{r.runs} | "
                         f"{_fmt_pct(r.robust_success_rate)} [{_fmt_pct(r.robust_ci_low)}, {_fmt_pct(r.robust_ci_high)}] | "
                         f"{_fmt_pct(r.gen_scale_only_rate)} | {_fmt_pct(r.gen_fault_only_rate)} | "
                         f"{_fmt_pct(r.gen_scale_and_fault_rate)} | {_fmt_pct(r.gen_safety_rate)} | "
                         f"{_fmt_pct(r.gen_progress_rate)} |")
        lines += ["", "Held-out rates are among verified runs (n = verified). Robust success = verified AND "
                  "every exploratory held-out configuration passed, over all runs.", ""]
    lines += ["Proportions use Wilson score intervals; differences use Newcombe's method. "
              "Runs that ended in infrastructure failures are excluded and listed in runs.jsonl. "
              "Verification is finite-instance model checking, not a proof for all parameters."]
    return "\n".join(lines) + "\n"


def latex_table(summary: pd.DataFrame) -> str:
    rows = [r"\begin{tabular}{lllrrrrr}", r"\toprule",
            r"Benchmark & Model & Strategy & Runs & Verified & 95\% CI & 1st attempt & Held-out \\",
            r"\midrule"]
    for _, r in summary.iterrows():
        rows.append(f"{r.benchmark.replace('_', ' ')} & {r.model} & {r.strategy} & {r.runs} & "
                    f"{100*r.success_rate:.0f}\\% & [{100*r.success_ci_low:.0f}, {100*r.success_ci_high:.0f}] & "
                    f"{100*r.first_attempt_success_rate:.0f}\\% & "
                    + ("--" if np.isnan(r.generalization_rate) else f"{100*r.generalization_rate:.0f}\\%")
                    + r" \\")
    rows += [r"\bottomrule", r"\end{tabular}"]
    return "\n".join(rows) + "\n"


def analyze(experiment: str, results_dir: Path = RESULTS_DIR) -> dict[str, Path]:
    runs, attempts = load_raw(experiment, results_dir)
    if runs.empty:
        raise FileNotFoundError(f"no runs recorded for experiment {experiment!r}")
    exp_cfg = load_yaml_config("experiments.yaml")
    budget = int(exp_cfg["experiments"].get(experiment, {}).get(
        "budget", exp_cfg.get("defaults", {}).get("budget", 10)))
    per_run = per_run_metrics(runs, attempts, budget)
    summary = condition_summary(per_run)
    out = save_processed(experiment, per_run, summary, attempts, results_dir)
    figs = Path(results_dir) / "figures" / experiment
    figs.mkdir(parents=True, exist_ok=True)
    paths = {"processed": out,
             "success": fig_success(summary, figs / "success_by_strategy.png"),
             "km": fig_km(per_run, figs / "attempts_to_verification.png", budget),
             "outcomes": fig_outcomes(attempts, figs / "attempt_outcomes.png")}
    if summary.generalization_rate.notna().any():
        paths["generalization"] = fig_success(
            summary.fillna({"generalization_rate": np.nan}), figs / "held_out_generalization.png",
            metric="generalization_rate", lo="gen_ci_low", hi="gen_ci_high",
            ylabel="Verified runs passing held-out (%)",
            title="Held-out generalization of verified candidates", n_col="gen_n", n_label="verified")
    tests = statistical_tests(per_run)
    (out / "statistics.json").write_text(json.dumps(tests, indent=2, default=float))
    h3 = h3_table(per_run)
    if not h3.empty:
        h3.to_csv(out / "h3_scale_vs_fault.csv", index=False)
    kinds_fig = fig_held_out_kinds(summary, figs / "held_out_by_kind.png")
    if kinds_fig:
        paths["held_out_by_kind"] = kinds_fig
    manifest_p = Path(results_dir) / "raw" / experiment / "manifest.json"
    manifest = json.loads(manifest_p.read_text()) if manifest_p.exists() else None
    (out / "report.md").write_text(
    markdown_report(experiment, summary, tests, manifest),
    encoding="utf-8"
)
    (out / "summary_table.tex").write_text(latex_table(summary))
    paths["report"] = out / "report.md"
    return paths
