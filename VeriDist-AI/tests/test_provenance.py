"""Experiment provenance (audit issue 2 / P0 provenance)."""

import gzip
import json

import pytest

from conftest import requires_tlc
from veridist.benchmark import load_benchmark
from veridist.experiments import runner as runner_mod
from veridist.experiments.runner import ExperimentRunner, IncompatibleResume
from veridist.generation.model_client import ScriptedClient

ME = load_benchmark("mutual_exclusion")
REF = (ME.directory / "reference" / "request_id_coordinator.json").read_text()
BAD = (ME.directory / "defective" / "stale_release_by_process.json").read_text()
CFG = {"benchmarks": ["mutual_exclusion"], "fault_models": ["dup_reorder"], "models": ["scripted"],
       "strategies": ["S1"], "repetitions": 1, "budget": 2, "parallel_runs": 1, "held_out": False}


def make(tmp_path, cfg=CFG, script=(BAD, REF), **kw):
    r = ExperimentRunner("prov", results_dir=tmp_path, config=dict(cfg),
                         client_factory=lambda m, b: ScriptedClient(responses=list(script)),
                         progress=lambda s: None, allow_dirty=True, **kw)
    r.models_cfg["scripted"] = {"provider": "scripted"}
    return r


@requires_tlc
@pytest.mark.tlc
def test_manifest_is_written_once_and_resume_with_same_config_is_allowed(tmp_path):
    make(tmp_path).run()
    m = tmp_path / "raw" / "prov" / "manifest.json"
    before = m.read_text()
    assert json.loads(before)["fingerprint_id"]
    assert make(tmp_path, script=()).run() == []  # nothing left, no error
    assert m.read_text() == before                # never rewritten
    inv = (tmp_path / "raw" / "prov" / "invocations.jsonl").read_text().splitlines()
    assert len(inv) == 2


@requires_tlc
@pytest.mark.tlc
def test_resume_with_changed_configuration_is_refused(tmp_path):
    make(tmp_path).run()
    with pytest.raises(IncompatibleResume) as exc:
        make(tmp_path, cfg={**CFG, "budget": 3}, script=()).run()
    assert "experiment_config" in str(exc.value)


def test_legacy_manifest_cannot_be_resumed(tmp_path):
    d = tmp_path / "raw" / "prov"
    d.mkdir(parents=True)
    (d / "manifest.json").write_text(json.dumps({"experiment": "prov", "git_commit": None}))
    with pytest.raises(IncompatibleResume) as exc:
        make(tmp_path, script=()).run()
    assert "legacy" in str(exc.value)


def test_dirty_tree_is_refused_unless_allowed(tmp_path, monkeypatch):
    monkeypatch.setattr(runner_mod, "git_state", lambda: {"git_commit": "abc", "git_dirty": True,
                                                         "git_diff_sha256": "d"})
    r = ExperimentRunner("prov", results_dir=tmp_path, config=dict(CFG),
                         client_factory=lambda m, b: ScriptedClient(responses=[]),
                         progress=lambda s: None, allow_dirty=False)
    with pytest.raises(IncompatibleResume):
        r.run()


@requires_tlc
@pytest.mark.tlc
def test_runs_carry_provenance_and_raw_tlc_output_is_stored(tmp_path):
    make(tmp_path).run()
    raw = tmp_path / "raw" / "prov"
    run = json.loads((raw / "runs.jsonl").read_text().splitlines()[0])
    assert {"fingerprint_id", "git_commit", "git_dirty"} <= set(run["provenance"])
    att = [json.loads(ln) for ln in (raw / "attempts.jsonl").read_text().splitlines()]
    ref = att[0]["verification"]["results"][0]["safety_run"]["raw_output_ref"]
    text = gzip.open(raw / ref, "rt").read()
    assert "Invariant ReleaseIntegrity is violated" in text
    assert (raw / att[0]["spec_ref"]).read_text().count("MODULE Protocol") == 1
