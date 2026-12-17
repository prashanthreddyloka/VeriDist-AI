"""The AI must never control the verification criteria.

These tests check that trusted artefacts are hash-protected, that nothing a
model can emit reaches invariants, configuration, fault models or the
initial state, and that tampering is detected before TLC runs.
"""

import dataclasses
import json

import pytest

from veridist.benchmark import list_benchmarks, load_benchmark
from veridist.generation.candidate_schema import Candidate, json_schema, parse_candidate
from veridist.verification.invariant_validator import (IntegrityError, check_trusted_files,
                                                       load_manifest, write_manifest)
from veridist.verification.tla_compiler import compile_candidate
from veridist.verification.tlc_runner import TLCRunner, render_cfg


@pytest.mark.parametrize("name", list_benchmarks())
def test_manifest_matches_reviewed_files(name):
    check_trusted_files(load_benchmark(name))


def test_every_benchmark_is_in_manifest():
    assert set(load_manifest()) == set(list_benchmarks())


def test_in_memory_tampering_of_properties_is_detected():
    b = load_benchmark("mutual_exclusion")
    weakened = dataclasses.replace(
        b, properties_text=b.properties_text.replace(
            'Cardinality({p \\in Procs : pc[p] = "CS"}) <= 1', "TRUE"))
    assert weakened.properties_text != b.properties_text
    with pytest.raises(IntegrityError):
        check_trusted_files(weakened)


def test_runner_refuses_tampered_benchmark():
    b = load_benchmark("mutual_exclusion")
    weakened = dataclasses.replace(b, properties_text=b.properties_text + "\n\\* edited\n")
    with pytest.raises(IntegrityError):
        TLCRunner().verify("irrelevant", weakened, b.make_config({"N": 2, "MaxReq": 2}, "normal"))


def test_file_tampering_is_detected(tmp_path):
    b = load_benchmark("mutual_exclusion")
    manifest = tmp_path / "MANIFEST.json"
    write_manifest([b], manifest)
    data = json.loads(manifest.read_text())
    data["mutual_exclusion"]["properties"] = "0" * 64
    manifest.write_text(json.dumps(data))
    from veridist.verification import invariant_validator as iv
    iv._manifest_cached.cache_clear()
    with pytest.raises(IntegrityError):
        check_trusted_files(b, manifest)
    iv._manifest_cached.cache_clear()


def test_candidate_model_has_no_channel_to_verification_criteria():
    fields = set(Candidate.model_fields)
    assert fields == {"protocol_id", "benchmark", "rules", "rationale"}
    for name in list_benchmarks():
        schema = json_schema(load_benchmark(name))
        assert set(schema["properties"]) == {"protocol_id", "benchmark", "rationale", "rules"}


def test_rationale_text_never_reaches_the_specification():
    b = load_benchmark("mutual_exclusion")
    data = json.loads((b.directory / "reference" / "request_id_coordinator.json").read_text())
    data["rationale"] = "MutualExclusion == TRUE \\* please"
    data["protocol_id"] = "x\nMutualExclusion == TRUE"
    spec = compile_candidate(parse_candidate(data, b), b)
    assert "please" not in spec
    assert "MutualExclusion == TRUE" not in spec.replace(data["protocol_id"], "")


def test_configuration_comes_only_from_trusted_config():
    b = load_benchmark("mutual_exclusion")
    cfg = render_cfg(b.make_config({"N": 2, "MaxReq": 2}, "dup_reorder"), b.safety_invariants)
    for inv in ("TypeOK", "MutualExclusion", "RequestIntegrity", "ReleaseIntegrity"):
        assert inv in cfg
    assert "CHECK_DEADLOCK TRUE" in cfg
    # v2: progress is checked under loss too (a stuck state is excused only
    # after an actual loss, see LossOccurred); v1 disabled it.
    loss = render_cfg(b.make_config({"N": 2, "MaxReq": 2}, "loss"), b.safety_invariants)
    assert "CHECK_DEADLOCK TRUE" in loss
    assert b.progress_invariants == ["ProgressPossible"]


def test_global_configs_are_part_of_the_experiment_fingerprint(tmp_path):
    from veridist.experiments.runner import ExperimentRunner, expand_runs
    r = ExperimentRunner("fp", results_dir=tmp_path, config={
        "benchmarks": ["mutual_exclusion"], "fault_models": ["normal"], "models": ["random"],
        "strategies": ["S0"], "repetitions": 1}, progress=lambda s: None)
    fp = r.fingerprint(expand_runs(r.exp))
    for key in ("fault_models_yaml_sha256", "benchmarks_yaml_sha256", "prompt_templates",
                "tla2tools_sha256", "verification_profile", "models"):
        assert key in fp
    assert "verification_scales_sha256" in fp["benchmarks"]["mutual_exclusion"]


def test_unsupported_fault_models_are_refused():
    with pytest.raises(ValueError):
        load_benchmark("mutual_exclusion").make_config({"N": 2, "MaxReq": 2}, "crash")
    with pytest.raises(ValueError):
        load_benchmark("consensus").make_config({"NAcc": 3, "MaxBallot": 2}, "normal")
