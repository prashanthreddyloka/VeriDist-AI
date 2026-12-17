"""End-to-end verification with the real TLC model checker.

Confirms that the verifier distinguishes every reference protocol from every
intentionally defective variant, with the expected outcome category and
violated property, for every benchmark and fault model listed in
``defective/expected_outcomes.yaml``.
"""

import pytest
import yaml

from conftest import requires_tlc
from veridist.benchmark import list_benchmarks, load_benchmark, load_yaml_config
from veridist.generation.candidate_schema import load_candidate_file
from veridist.verification.evaluation import CandidateVerifier, held_out_configs, training_configs
from veridist.verification.tlc_runner import TLCRunner
from veridist.verification.trace_parser import Outcome

RUNNER = TLCRunner(timeout_seconds=300)


def expected_cases():
    cases = []
    for name in list_benchmarks():
        b = load_benchmark(name)
        exp = yaml.safe_load((b.directory / "defective" / "expected_outcomes.yaml").read_text())
        files = {load_candidate_file(f, b).protocol_id: f
                 for f in list((b.directory / "reference").glob("*.json")) +
                 list((b.directory / "defective").glob("*.json"))}
        for pid, by_fm in exp.items():
            for fm, want in by_fm.items():
                cases.append(pytest.param(name, files[pid], fm, want, id=f"{name}-{pid}-{fm}"))
    return cases


@requires_tlc
@pytest.mark.tlc
@pytest.mark.parametrize("name,path,fault_model,expected", expected_cases())
def test_expected_outcome(name, path, fault_model, expected):
    b = load_benchmark(name)
    cand = load_candidate_file(path, b)
    scale = load_yaml_config("benchmarks.yaml")[name]["training"]["scale"]
    rep = CandidateVerifier(b, RUNNER).verify(cand, [b.make_config(scale, fault_model)])
    outcome, _, prop = expected.partition("/")
    assert rep.outcome.value == outcome, rep.error_text
    if prop:
        assert rep.violated_property == prop
    if rep.outcome in (Outcome.SAFETY_VIOLATION, Outcome.DEADLOCK):
        run = rep.failing().failing_run()
        assert run.trace, "a counterexample trace must be recorded"
        assert run.trace[0].action == "Init"


@requires_tlc
@pytest.mark.tlc
@pytest.mark.parametrize("name", list_benchmarks())
def test_handwritten_baseline_matches_compiled_reference(name):
    """Independent cross-check of the compiler: the hand-written baseline.tla
    and the compiled reference candidate must agree, state count included."""
    b = load_benchmark(name)
    v = CandidateVerifier(b, RUNNER)
    ref = load_candidate_file(next((b.directory / "reference").glob("*.json")), b)
    fm = b.raw.get("handwritten_fault_model", "dup_reorder")
    cfg = training_configs(b, fm)
    compiled = v.verify(ref, cfg)
    hand = v.verify_spec((b.directory / "baseline.tla").read_text(), cfg, "baseline")
    faulty = v.verify_spec((b.directory / "faulty.tla").read_text(), cfg, "faulty")
    assert compiled.passed and hand.passed
    assert compiled.results[0].distinct_states == hand.results[0].distinct_states
    assert faulty.outcome is Outcome.SAFETY_VIOLATION


@requires_tlc
@pytest.mark.tlc
def test_reference_generalises_to_held_out_mutex():
    b = load_benchmark("mutual_exclusion")
    ref = load_candidate_file(b.directory / "reference" / "request_id_coordinator.json", b)
    rep = CandidateVerifier(b, RUNNER).verify(ref, held_out_configs(b, "dup_reorder"),
                                              stop_on_failure=False)
    assert rep.passed, [r.outcome for r in rep.results]
    assert len(rep.results) >= 3


def test_held_out_never_overlaps_training():
    for name in list_benchmarks():
        b = load_benchmark(name)
        fms = b.raw.get("supported_fault_models") or ["normal", "dup_reorder"]
        for fm in fms:
            train = {c.key() for c in training_configs(b, fm)}
            held = {c.key() for c in held_out_configs(b, fm)}
            assert not (train & held)


@requires_tlc
@pytest.mark.tlc
def test_timeout_is_never_reported_as_pass():
    b = load_benchmark("consensus")
    ref = load_candidate_file(b.directory / "reference" / "paxos_style.json", b)
    runner = TLCRunner(timeout_seconds=1.5, use_cache=False)
    rep = CandidateVerifier(b, runner).verify(ref, [b.make_config({"NAcc": 3, "MaxBallot": 3},
                                                                  "dup_reorder")])
    assert rep.outcome is Outcome.TIMEOUT
    assert not rep.passed


@requires_tlc
@pytest.mark.tlc
def test_missing_jar_is_tool_error_not_pass(tmp_path):
    b = load_benchmark("mutual_exclusion")
    ref = load_candidate_file(b.directory / "reference" / "request_id_coordinator.json", b)
    runner = TLCRunner(jar=tmp_path / "missing.jar", use_cache=False)
    rep = CandidateVerifier(b, runner).verify(ref, training_configs(b, "normal"))
    assert rep.outcome is Outcome.TOOL_ERROR


@requires_tlc
@pytest.mark.tlc
def test_syntax_error_is_classified():
    b = load_benchmark("mutual_exclusion")
    v = CandidateVerifier(b, TLCRunner(use_cache=False))
    broken = b.template_text.replace("(*@HANDLER on_request@*)", "(owner' = = 1)")
    broken = broken.replace("(*@HANDLER on_release@*)", "TRUE").replace("(*@HANDLER on_grant@*)", "TRUE")
    rep = v.verify_spec(broken, training_configs(b, "normal"), "broken")
    assert rep.outcome is Outcome.SYNTAX_ERROR
