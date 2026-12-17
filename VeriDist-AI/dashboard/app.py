"""VeriDist AI — Research Console (Streamlit).

Shows only recorded data from results/. Run:  streamlit run dashboard/app.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from veridist.experiments.metrics import condition_summary, load_raw, per_run_metrics  # noqa: E402
from veridist.experiments.statistics import kaplan_meier  # noqa: E402
from veridist.paths import RESULTS_DIR  # noqa: E402
from veridist.refinement.trace_formatter import render_value  # noqa: E402

STRATEGY_COLORS = {"S0": "#257de0", "S1": "#f47230", "S2": "#00b894", "S3": "#f2a600"}

st.set_page_config(page_title="VeriDist AI — Research Console", layout="wide")
st.title("VeriDist AI — Research Console")
st.caption("All numbers come from recorded runs in results/raw. Verification = TLC on finite "
           "instances; simulation evidence is never shown here as verification.")

raw_root = RESULTS_DIR / "raw"
experiments = sorted(p.name for p in raw_root.iterdir() if (p / "runs.jsonl").exists()) if raw_root.exists() else []
if not experiments:
    st.info("No experiments recorded yet. Run `veridist run pilot_random` first.")
    st.stop()


@st.cache_data(show_spinner=False)
def load(exp: str):
    runs, attempts = load_raw(exp)
    budget = int(attempts.attempt.max() + 1) if not attempts.empty else 10
    per_run = per_run_metrics(runs, attempts, budget)
    return runs, attempts, per_run, condition_summary(per_run), budget


with st.sidebar:
    exp = st.selectbox("Experiment", experiments)
    runs, attempts, per_run, summary, budget = load(exp)
    manifest_p = raw_root / exp / "manifest.json"
    if manifest_p.exists():
        man = json.loads(manifest_p.read_text())
        st.caption(f"commit `{man.get('git_commit')}` · {man.get('created_utc')}")
    filt = {}
    for col in ("benchmark", "fault_model", "model", "strategy"):
        opts = sorted(per_run[col].unique()) if not per_run.empty else []
        filt[col] = st.multiselect(col.replace("_", " ").title(), opts, default=opts)

mask = pd.Series(True, index=per_run.index)
for col, vals in filt.items():
    mask &= per_run[col].isin(vals)
pr = per_run[mask]
summ = condition_summary(pr) if not pr.empty else summary.iloc[0:0]

# ---------------------------------------------------------------- KPI row
c1, c2, c3, c4 = st.columns(4)
c1.metric("Runs", f"{len(pr)}")
c2.metric("Verified runs", f"{int(pr.verified.sum())}" if len(pr) else "—",
          f"{100 * pr.verified.mean():.0f}%" if len(pr) else None, delta_color="off")
ver = pr[pr.verified]
c3.metric("Mean attempts (verified)", f"{ver.iterations_to_success.mean():.1f}" if len(ver) else "—")
ho = ver.held_out_pass.dropna()
c4.metric("Held-out pass (verified)", f"{100 * ho.astype(bool).mean():.0f}%" if len(ho) else "—",
          f"n={len(ho)}", delta_color="off")

tab_res, tab_ce, tab_att, tab_verify = st.tabs(["Results", "Counterexample explorer", "Attempts", "Verify a candidate"])

with tab_res:
    st.subheader("Verified success by condition (95% Wilson interval)")
    if not summ.empty:
        fig = go.Figure()
        summ = summ.assign(label=summ.benchmark + " · " + summ.fault_model + " · " + summ.model)
        for s, g in summ.groupby("strategy"):
            fig.add_bar(name=s, x=g.label, y=100 * g.success_rate,
                        marker_color=STRATEGY_COLORS.get(s, "#8c8c8c"),
                        error_y=dict(type="data", symmetric=False,
                                     array=100 * (g.success_ci_high - g.success_rate),
                                     arrayminus=100 * (g.success_rate - g.success_ci_low)),
                        hovertemplate="%{x}<br>" + s + ": %{y:.0f}%<extra></extra>")
        fig.update_layout(barmode="group", yaxis_title="Verified runs (%)", yaxis_range=[0, 105],
                          height=380, margin=dict(t=10))
        st.plotly_chart(fig, width="stretch")

        st.subheader("Attempts until verification (Kaplan–Meier, budget-censored)")
        fig2 = go.Figure()
        for (lab, s), g in pr.assign(label=pr.benchmark + " · " + pr.model).groupby(["label", "strategy"]):
            km = kaplan_meier(g.iterations_to_success, g.event)
            xs = [0] + list(km.times) + [budget]
            ys = [0] + list(1 - km.survival) + [1 - (km.survival[-1] if len(km.survival) else 1)]
            fig2.add_scatter(x=xs, y=ys, mode="lines", line_shape="hv", name=f"{s} · {lab}",
                             line=dict(color=STRATEGY_COLORS.get(s, "#8c8c8c"), width=2))
        fig2.update_layout(xaxis_title="Candidate attempts", yaxis_title="Cumulative share verified",
                           yaxis_range=[0, 1.05], height=360, margin=dict(t=10))
        st.plotly_chart(fig2, width="stretch")

        st.subheader("Condition summary")
        st.dataframe(summ.drop(columns=["label"]), width="stretch")
        st.download_button("Export summary (CSV)", summ.to_csv(index=False), f"{exp}_summary.csv")
        st.download_button("Export per-run metrics (CSV)", pr.to_csv(index=False), f"{exp}_runs.csv")

with tab_ce:
    st.subheader("Counterexample playback")
    att = attempts[attempts.run_id.isin(pr.run_id)] if not attempts.empty else attempts
    failing = att[~att.outcome.isin(["PASS", "SCHEMA_ERROR"])] if not att.empty else att
    if failing.empty:
        st.info("No counterexamples in the current selection.")
    else:
        prop_counts = failing.groupby(["outcome", "violated_property"], dropna=False).size() \
            .reset_index(name="attempts").sort_values("attempts", ascending=False)
        st.dataframe(prop_counts, width="stretch", hide_index=True)
        run_id = st.selectbox("Run", sorted(failing.run_id.unique()))
        rows = failing[failing.run_id == run_id].sort_values("attempt")
        a_idx = st.selectbox("Attempt", rows.attempt.tolist())
        rec = rows[rows.attempt == a_idx].iloc[0]
        st.write(f"**Outcome:** `{rec.outcome}` · **property:** `{rec.violated_property}` · "
                 f"**config:** `{rec.failing_config}`")
        left, right = st.columns([1, 2])
        with left:
            st.markdown("**Candidate**")
            st.json(rec.candidate)
        with right:
            ver_rep = rec.verification or {}
            res = next((r for r in ver_rep.get("results", []) if r["outcome"] != "PASS"), None)
            run = (res or {}).get("witness_run" if rec.outcome == "VACUOUS" else "safety_run") or {}
            trace = run.get("trace", [])
            if trace:
                k = st.slider("Step", 1, len(trace), len(trace))
                stp = trace[k - 1]
                st.markdown(f"**Step {stp['index']}: `{stp['action']}`** "
                            + ", ".join(f"{a}={render_value(v)}" for a, v in stp["bindings"].items()))
                prev = trace[k - 2]["state"] if k > 1 else {}
                st.table(pd.DataFrame([{"variable": var, "value": render_value(val),
                                        "changed": "●" if prev and prev.get(var) != val else ""}
                                       for var, val in sorted(stp["state"].items())]))
            with st.expander("Raw TLC output"):
                st.code(run.get("raw_trace_text") or run.get("error_text") or "(none)")

with tab_att:
    st.subheader("Raw attempt log")
    if not attempts.empty:
        cols = ["run_id", "attempt", "strategy", "model_id", "outcome", "violated_property",
                "failing_config", "fingerprint", "duplicate_of_attempt", "input_tokens",
                "output_tokens", "verification_runtime_seconds", "distinct_states"]
        view = attempts[attempts.run_id.isin(pr.run_id)][[c for c in cols if c in attempts.columns]]
        st.dataframe(view, width="stretch", hide_index=True)
        st.download_button("Export attempts (CSV)", view.to_csv(index=False), f"{exp}_attempts.csv")

with tab_verify:
    st.subheader("Verify a candidate with TLC")
    from veridist.benchmark import list_benchmarks, load_benchmark
    from veridist.generation.candidate_schema import CandidateValidationError, parse_candidate
    from veridist.verification.evaluation import CandidateVerifier, training_configs
    bname = st.selectbox("Benchmark", list_benchmarks())
    b = load_benchmark(bname)
    fms = b.raw.get("supported_fault_models") or ["normal", "duplication", "reordering", "dup_reorder", "loss"]
    fm = st.selectbox("Fault model", fms, index=min(3, len(fms) - 1))
    ref = next((b.directory / "reference").glob("*.json")).read_text()
    text = st.text_area("Candidate JSON", ref, height=260)
    if st.button("Run TLC"):
        try:
            cand = parse_candidate(text, b)
            with st.spinner("Model checking…"):
                rep = CandidateVerifier(b).verify(cand, training_configs(b, fm))
            st.write(f"**{rep.outcome.value}** {rep.violated_property or ''}")
            for r in rep.results:
                st.write(f"`{r.config}` → {r.outcome.value}, {r.distinct_states} distinct states, "
                         f"{r.runtime_seconds:.1f}s")
        except CandidateValidationError as exc:
            st.error("Schema errors:\n- " + "\n- ".join(exc.errors))
