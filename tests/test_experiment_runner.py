"""Experiment loop, persistence, resumption, metrics and statistics."""

import json
import math

import numpy as np
import pytest

from conftest import requires_tlc
from veridist.benchmark import load_benchmark, load_fault_models
from veridist.experiments import statistics as st
from veridist.experiments.metrics import condition_summary, load_raw, per_run_metrics
from veridist.experiments.runner import ExperimentRunner, expand_runs
from veridist.generation.model_client import (RandomVocabularyClient, SamplingParams,
                                              ScriptedClient)
from veridist.generation.prompt_builder import PromptBuilder
from veridist.refinement.repair_engine import STRATEGIES, get_strategy

MUTEX = load_benchmark("mutual_exclusion")
REF = (MUTEX.directory / "reference" / "request_id_coordinator.json").read_text()
BAD = (MUTEX.directory / "defective" / "stale_release_by_process.json").read_text()


# ------------------------------------------------------------- statistics
def test_wilson_known_values():
    lo, hi = st.wilson_ci(8, 10)
    assert math.isclose(lo, 0.4902, abs_tol=1e-3) and math.isclose(hi, 0.9433, abs_tol=1e-3)
    lo, hi = st.wilson_ci(0, 10)
    assert lo == 0.0 and 0.27 < hi < 0.28


def test_newcombe_contains_point_estimate():
    d, lo, hi = st.newcombe_diff_ci(9, 10, 3, 10)
    assert math.isclose(d, 0.6) and lo < d < hi and -1 <= lo and hi <= 1


def test_holm_monotone():
    adj = st.holm([0.01, 0.04, 0.03])
    assert math.isclose(adj[0], 0.03) and math.isclose(adj[2], 0.06) and math.isclose(adj[1], 0.06)


def test_pairwise_fisher():
    res = st.pairwise_fisher({"S0": (2, 10), "S3": (9, 10)})
    assert len(res) == 1 and res[0].p_value < 0.01 and res[0].difference < 0


def test_kaplan_meier_and_logrank():
    km = st.kaplan_meier([1, 2, 2, 10, 10], [True, True, True, False, False])
    assert np.allclose(km.survival, [0.8, 0.4])
    assert km.median() == 2
    chi2, p = st.logrank_test([1, 1, 2, 2, 3], [True] * 5, [10] * 5, [False] * 5)
    assert p < 0.01
    assert st.logrank_test([1, 2], [True, True], [1, 2], [True, True])[1] > 0.9


def test_bootstrap():
    m, lo, hi = st.bootstrap_mean_ci([1, 2, 3, 4, 5])
    assert m == 3 and lo < 3 < hi


# ------------------------------------------------------------- prompts
@pytest.mark.parametrize("name", ["mutual_exclusion", "reliable_delivery", "consensus"])
def test_initial_prompt_contains_vocabulary_and_schema(name):
    b = load_benchmark(name)
    fm = (b.raw.get("supported_fault_models") or ["dup_reorder"])[0]
    msgs = PromptBuilder(b, fm, load_fault_models()[fm]).initial_messages()
    assert [m.role for m in msgs] == ["system", "user"]
    body = msgs[1].content
    for h in b.handlers.values():
        assert h.name in body
        for g in h.guards:
            assert g in body
    assert '"additionalProperties": false' in body
    assert "{requirements}" not in body and "{schema}" not in body


def test_random_client_produces_valid_candidates():
    from veridist.generation.candidate_schema import parse_candidate
    client = RandomVocabularyClient(benchmark=MUTEX)
    fps = set()
    for seed in range(200):
        text = client.complete([], SamplingParams(seed=seed)).text
        fps.add(parse_candidate(text, MUTEX).fingerprint())
    assert len(fps) > 150  # diverse
    same = client.complete([], SamplingParams(seed=5)).text == client.complete([], SamplingParams(seed=5)).text
    assert same  # reproducible


# ------------------------------------------------------------- full loop
def _scripted_factory(script):
    def factory(model, benchmark):
        return ScriptedClient(responses=list(script))
    return factory


@requires_tlc
@pytest.mark.tlc
def test_runner_end_to_end_with_feedback(tmp_path):
    cfg = {"benchmarks": ["mutual_exclusion"], "fault_models": ["dup_reorder"],
           "models": ["scripted"], "strategies": ["S0", "S3"], "repetitions": 1,
           "budget": 3, "parallel_runs": 1, "held_out": True}
    runner = ExperimentRunner("unit", results_dir=tmp_path, config=cfg,
                              client_factory=_scripted_factory(["{oops", BAD, REF]),
                              progress=lambda s: None, allow_dirty=True)
    runner.models_cfg["scripted"] = {"provider": "scripted", "pricing": {"input_per_mtok": 1, "output_per_mtok": 2}}
    results = runner.run()
    assert {r.status for r in results} == {"VERIFIED"}
    runs, attempts = load_raw("unit", tmp_path)
    assert len(runs) == 2 and len(attempts) == 6
    assert set(attempts.outcome) == {"SCHEMA_ERROR", "SAFETY_VIOLATION", "PASS"}
    assert runs.held_out_pass.all()
    kinds = {h["kind"] for h in runs.held_out.iloc[0]}
    assert kinds == {"scale_only", "fault_only", "scale_and_fault"}
    assert all(h["tier"] == "exploratory" for h in runs.held_out.iloc[0])
    assert (tmp_path / "counterexamples" / "unit.jsonl").exists()
    ce = json.loads((tmp_path / "counterexamples" / "unit.jsonl").read_text().splitlines()[0])
    assert ce["violated_property"] == "ReleaseIntegrity" and ce["steps"][0]["action"] == "Init"
    assert list((tmp_path / "generated_protocols" / "unit").glob("*__selected.tla"))
    manifest = json.loads((tmp_path / "raw" / "unit" / "manifest.json").read_text())
    assert "benchmarks" in manifest["fingerprint"] and manifest["n_runs_planned"] == 2

    # S3 must have shown the model a structured counterexample; S0 must not.
    prompts = [json.loads(p.read_text()) for p in (tmp_path / "raw" / "unit" / "prompts").glob("*.json")]
    longest = max(prompts, key=len)
    assert any("Violated property: `ReleaseIntegrity`" in m["content"] for m in longest)

    # resume: nothing left to do
    again = ExperimentRunner("unit", results_dir=tmp_path, config=cfg,
                             client_factory=_scripted_factory([]), progress=lambda s: None,
                             allow_dirty=True)
    # same model registration as the first invocation (it is part of the fingerprint)
    again.models_cfg["scripted"] = dict(runner.models_cfg["scripted"])
    assert again.run() == []

    per_run = per_run_metrics(runs, attempts, budget=3)
    assert per_run.iterations_to_success.tolist() == [3, 3]
    summary = condition_summary(per_run)
    assert summary.success_rate.tolist() == [1.0, 1.0]
    assert summary.cost_per_verified_usd.notna().all()


@requires_tlc
@pytest.mark.tlc
def test_budget_exhaustion_and_analysis(tmp_path):
    cfg = {"benchmarks": ["mutual_exclusion"], "fault_models": ["dup_reorder"],
           "models": ["scripted"], "strategies": ["S1", "S2"], "repetitions": 2,
           "budget": 2, "parallel_runs": 2, "held_out": False}
    runner = ExperimentRunner("unit2", results_dir=tmp_path, config=cfg,
                              client_factory=_scripted_factory([BAD, BAD]),
                              progress=lambda s: None, allow_dirty=True)
    runner.models_cfg["scripted"] = {"provider": "scripted"}
    res = runner.run()
    assert {r.status for r in res} == {"BUDGET_EXHAUSTED"}
    runs, attempts = load_raw("unit2", tmp_path)
    assert attempts.duplicate_of_attempt.notna().sum() == 4  # 2nd attempt repeats the 1st
    import veridist.experiments.metrics as me
    # analyze() reads the budget from configs; patch-free: compute directly
    per_run = me.per_run_metrics(runs, attempts, budget=2)
    # 2 failing attempts with the same signature: the 2nd recurs -> 1/2
    assert (per_run.recurrence_rate == 0.5).all()
    summary = me.condition_summary(per_run)
    assert (summary.success_rate == 0).all()


def test_strategies_registry():
    assert set(STRATEGIES) == {"S0", "SH", "S1", "S2", "S3"}
    assert not get_strategy("S0").uses_history
    assert all(get_strategy(s).uses_history for s in ("S1", "S2", "S3"))
    with pytest.raises(KeyError):
        get_strategy("S9")


def test_run_expansion_is_complete_and_shuffled():
    exp = {"name": "x", "benchmarks": ["a", "b"], "fault_models": ["f"], "models": ["m1", "m2"],
           "strategies": ["S0", "S1", "S2", "S3"], "repetitions": 10, "base_seed": 1}
    specs = expand_runs(exp)
    assert len(specs) == 160 and len({s.run_id for s in specs}) == 160
    assert specs != sorted(specs, key=lambda s: s.run_id)
