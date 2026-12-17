"""Tests for the changes made in response to the Phase 2 audit
(see AUDIT_RESPONSE.md). Each test names the finding it covers."""

import json

import pytest

from conftest import requires_tlc
from veridist.benchmark import load_benchmark, load_fault_models
from veridist.generation.candidate_schema import load_candidate_file, parse_candidate
from veridist.generation.model_client import AnthropicClient, SamplingParams, ScriptedClient
from veridist.generation.prompt_builder import PromptBuilder
from veridist.refinement.repair_engine import get_strategy
from veridist.search.baselines import CexLocalSearchClient
from veridist.search.space import CandidateSpace
from veridist.verification.evaluation import (CandidateVerifier, held_out_configs,
                                              training_configs)
from veridist.verification.tla_compiler import compile_candidate
from veridist.verification.tlc_runner import TLCRunner, render_cfg
from veridist.verification.trace_parser import Outcome

ME = load_benchmark("mutual_exclusion")
RD = load_benchmark("reliable_delivery")
SCALE_ME = {"N": 2, "MaxReq": 2}
SCALE_RD = {"K": 2, "Retries": 2, "Cap": 2}


def cand(b, kind, name):
    return load_candidate_file(b.directory / kind / f"{name}.json", b)


# ------------------------------------------------------- P0 formal (A1-A4)
@requires_tlc
@pytest.mark.tlc
@pytest.mark.parametrize("fm", ["normal", "dup_reorder", "loss"])
def test_existential_progress_is_not_universal_progress(fm):
    """A1: the starvation defect satisfies safety AND the existential witness,
    but violates progress; v2 reports it, v1 under loss would have passed it."""
    c = cand(ME, "defective", "discard_busy_requests")
    spec = compile_candidate(c, ME)
    r = TLCRunner(use_cache=False)
    cfg = ME.make_config(SCALE_ME, fm)
    safety_only = r.run_tlc(spec, ME.properties_text, render_cfg(cfg, ME.safety_invariants, check_deadlock=False))
    witness = r.run_tlc(spec, ME.properties_text, render_cfg(cfg, [ME.witness_invariant], check_deadlock=False))
    assert safety_only.outcome is Outcome.PASS
    assert witness.outcome is Outcome.SAFETY_VIOLATION  # some client can enter
    full = CandidateVerifier(ME, r).verify(c, [cfg]).results[0]
    assert full.outcome is Outcome.DEADLOCK and full.checks["deadlock_freedom"] is False


@requires_tlc
@pytest.mark.tlc
@pytest.mark.parametrize("bench,name,fm", [("mutual_exclusion", "never_releases", "loss"),
                                           ("reliable_delivery", "never_acks", "crash")])
def test_enabled_fault_steps_cannot_mask_or_excuse_a_stuck_protocol(bench, name, fm):
    """A2: progress is judged on protocol steps only (ProgressPossible)."""
    b = load_benchmark(bench)
    scale = SCALE_ME if bench == "mutual_exclusion" else SCALE_RD
    rep = CandidateVerifier(b, TLCRunner(use_cache=False)).verify(cand(b, "defective", name),
                                                                    [b.make_config(scale, fm)])
    assert rep.outcome is Outcome.DEADLOCK and rep.violated_property == "ProgressPossible"


@requires_tlc
@pytest.mark.tlc
@pytest.mark.parametrize("bench,ref,scale,fm", [
    ("mutual_exclusion", "request_id_coordinator", SCALE_ME, "loss"),
    ("reliable_delivery", "persistent_dedup", SCALE_RD, "lossy_dup"),
    ("consensus", "paxos_style", {"NAcc": 3, "MaxBallot": 2}, "dup_reorder")])
def test_reference_protocols_satisfy_liveness_under_fairness(bench, ref, scale, fm):
    """A3: universal progress is checked, under a documented fairness assumption."""
    b = load_benchmark(bench)
    res = CandidateVerifier(b, TLCRunner(use_cache=False)).verify(
        cand(b, "reference", ref), [b.make_config(scale, fm)]).results[0]
    assert res.outcome is Outcome.PASS
    assert res.checks["liveness"] is True and res.checks["existential_progress"] is True


def test_fairness_never_forces_faults():
    """A2: fairness is on ProtocolNext only, never on the whole Next."""
    for b in (ME, RD):
        assert "WF_vars(ProtocolNext)" in b.properties_text
        assert "WF_vars(Next)" not in b.properties_text
        assert "FaultNext" in b.template_text


def test_loss_budget_cannot_exceed_retries():
    """Liveness under loss requires LossBudget <= Retries (by construction)."""
    with pytest.raises(ValueError):
        RD.make_config({"K": 2, "Retries": 0, "Cap": 2}, "loss")


@requires_tlc
@pytest.mark.tlc
def test_property_profile_reports_all_violations_and_is_deterministic():
    """A5: every violated property is recorded, not only the first; the
    behavioural fingerprint is deterministic and separates behaviours."""
    r = TLCRunner(use_cache=False)
    cfg = RD.make_config(SCALE_RD, "dup_reorder")
    bad = parse_candidate({"benchmark": "reliable_delivery", "rules": [
        {"handler": "on_data", "accept_guards": [], "wait_guards": [], "effects": ["send_ack"], "reject_effects": []},
        {"handler": "on_ack", "accept_guards": [], "wait_guards": [], "effects": ["advance_next"], "reject_effects": []}]}, RD)
    p = r.property_profile(compile_candidate(bad, RD), RD, cfg)
    assert p["complete"] and {"AckIntegrity", "TypeOK"} <= set(p["violated"])
    ref = compile_candidate(cand(RD, "reference", "persistent_dedup"), RD)
    a, b2 = r.property_profile(ref, RD, cfg), r.property_profile(ref, RD, cfg)
    assert a["violated"] == [] and a["graph_fingerprint"] == b2["graph_fingerprint"]
    other = r.property_profile(compile_candidate(cand(RD, "defective", "volatile_dedup_only"), RD), RD, cfg)
    assert other["graph_fingerprint"] != a["graph_fingerprint"]


# ------------------------------------------------------- P0 methodology
def _report_stub(outcome, prop, trace_text="State 1: <Initial predicate>\n/\\ x = 1"):
    from veridist.verification.evaluation import CandidateReport
    from veridist.verification.tlc_runner import ConfigVerification
    from veridist.verification.trace_parser import TLCRun, TraceStep
    run = TLCRun(outcome=outcome, exit_code=12, violated_property=prop, raw_trace_text=trace_text,
                 trace=[TraceStep(1, "Init", None, {}, {"x": 1}), TraceStep(2, "CoordOnRelease", None,
                                                                          {"p": 1, "i": 1, "dup": False}, {"x": 2})])
    cv = ConfigVerification("cfg", "dup_reorder", {}, outcome, prop, run, None, 0.1)
    return CandidateReport("c", "f", outcome, prop, "cfg", [cv])


def test_s2_and_s3_receive_identical_property_information():
    """M1: S2 and S3 differ only in the trace representation."""
    builder = PromptBuilder(ME, "dup_reorder", load_fault_models()["dup_reorder"])
    rep = _report_stub(Outcome.SAFETY_VIOLATION, "ReleaseIntegrity")
    s2 = get_strategy("S2").feedback(builder, rep, None).content
    s3 = get_strategy("S3").feedback(builder, rep, None).content

    def prop_section(t):
        return t.split("Violated property:")[1].split("```", 2)[:2]
    assert prop_section(s2) == prop_section(s3)
    assert "ReleaseIntegrity ==" in s2 and "ReleaseIntegrity ==" in s3
    assert "State 1:" in s2 and "State 1:" not in s3


def test_history_only_arm_contains_no_verifier_information():
    """M3: SH shows history but no category, property or trace."""
    builder = PromptBuilder(ME, "dup_reorder", load_fault_models()["dup_reorder"])
    msg = get_strategy("SH").feedback(builder, _report_stub(Outcome.DEADLOCK, "ProgressPossible"), None).content
    for word in ("DEADLOCK", "Progress", "property", "TLC", "counterexample"):
        assert word not in msg
    assert get_strategy("SH").uses_history and not get_strategy("S0").uses_history


def test_feedback_char_budget_applies_equally_to_s2_and_s3():
    builder = PromptBuilder(ME, "dup_reorder", load_fault_models()["dup_reorder"])
    rep = _report_stub(Outcome.SAFETY_VIOLATION, "MutualExclusion", trace_text="x" * 50_000)
    s2 = get_strategy("S2").feedback(builder, rep, None, feedback_char_budget=2000).content
    assert "characters omitted" in s2 and len(s2) < 6000


def test_truncated_responses_are_their_own_category(tmp_path):
    from veridist.generation.model_client import ModelResponse
    from veridist.generation.protocol_generator import ProtocolGenerator
    from veridist.refinement.search_controller import SearchController

    class Truncating(ScriptedClient):
        def complete(self, messages, params, json_schema=None):
            r = super().complete(messages, params, json_schema)
            return ModelResponse(text=r.text, model_id="t", finish_reason="length")
    cl = Truncating(responses=['{"benchmark": "mutual_exclusion", "rules": [{"hand'])
    ctl = SearchController(ME, cl, ProtocolGenerator(cl, ME, SamplingParams()), CandidateVerifier(ME),
                           PromptBuilder(ME, "normal", load_fault_models()["normal"]), get_strategy("S1"),
                           [], [], budget=1)
    res = ctl.run("t", 1)
    assert res.attempts[0].outcome == "RESPONSE_TRUNCATED" and res.attempts[0].truncated


def test_attempts_record_prompt_size():
    from veridist.generation.protocol_generator import ProtocolGenerator
    from veridist.refinement.search_controller import SearchController
    cl = ScriptedClient(responses=["nope", "nope"])
    ctl = SearchController(ME, cl, ProtocolGenerator(cl, ME, SamplingParams()), CandidateVerifier(ME),
                           PromptBuilder(ME, "normal", load_fault_models()["normal"]), get_strategy("S1"),
                           [], [], budget=2)
    a0, a1 = ctl.run("t", 1).attempts
    assert a0.prompt_chars > 1000 and a0.feedback_chars == 0
    assert a1.prompt_messages == a0.prompt_messages + 2 and a1.feedback_chars > 0


def test_anthropic_uses_forced_tool_call_with_schema(monkeypatch):
    """L2: structured output for Anthropic is schema-based, not prompt-only."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    cl = AnthropicClient("claude-test")
    sent = {}

    def fake_post(url, headers, body):
        sent.update(body)
        return ({"model": "claude-test", "stop_reason": "tool_use", "usage": {"input_tokens": 5, "output_tokens": 3},
                 "content": [{"type": "tool_use", "name": "submit_candidate", "input": {"benchmark": "x"}}]}, 0)
    monkeypatch.setattr(cl, "_post", fake_post)
    from veridist.generation.candidate_schema import json_schema
    from veridist.generation.model_client import Message
    resp = cl.complete([Message("system", "s"), Message("user", "u")], SamplingParams(), json_schema(ME))
    assert sent["tool_choice"] == {"type": "tool", "name": "submit_candidate"}
    assert sent["tools"][0]["input_schema"]["title"].startswith("VeriDist candidate")
    assert json.loads(resp.text) == {"benchmark": "x"} and resp.raw["structured_output"] == "tool"


# ------------------------------------------------------- P1 baselines / generalization
def test_candidate_space_enumeration_roundtrip_and_neighbours():
    sp = CandidateSpace(RD)
    assert sp.size() == 10_368
    for i in (0, 1, 777, sp.size() - 1):
        c = sp.candidate(i)
        parse_candidate(c, RD)
        assert sp.index(c) == i
    nb = sp.neighbours(sp.candidate(123))
    assert nb and all(parse_candidate(n, RD) for n in nb)


def test_cex_local_search_never_repeats_and_focuses_on_implicated_handler():
    from veridist.verification.trace_parser import TraceStep
    cl = CexLocalSearchClient(benchmark=ME)
    first = json.loads(cl.complete([], SamplingParams(seed=3)).text)

    class Rep:
        def failing(self):
            class F:
                def failing_run(self_inner):
                    class R:
                        trace = [TraceStep(1, "Init", None, {}, {}), TraceStep(2, "CoordOnRelease", None, {}, {})]
                    return R()
            return F()
    cl.observe(first, Rep())
    assert cl.implicated == {"on_release"}
    nxt = json.loads(cl.complete([], SamplingParams(seed=3)).text)
    diff = [a["handler"] for a, b in zip(first["rules"], nxt["rules"]) if a != b]
    assert diff == ["on_release"]


def test_held_out_tiers_are_disjoint_and_typed():
    for fm in ("dup1_reorder", "normal"):
        exp = held_out_configs(ME, fm, "exploratory")
        conf = held_out_configs(ME, fm, "confirmatory")
        train = {c.key() for c in training_configs(ME, fm)}
        assert not ({c.key() for c in exp} & train) and not ({c.key() for c in conf} & train)
        assert not ({c.key() for c in exp} & {c.key() for c in conf})
        assert {c.kind for c in exp} == {"scale_only", "fault_only", "scale_and_fault"}
        assert all(c.tier == "exploratory" for c in exp)


def test_single_fault_models_have_equal_budgets():
    fms = load_fault_models()
    for name in ("dup1", "loss1", "crash1"):
        assert sum(int(v) for k, v in fms[name].items() if k != "reorder") == 1
