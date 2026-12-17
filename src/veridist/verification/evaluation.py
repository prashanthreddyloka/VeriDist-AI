"""Candidate-level verification: schema -> compile -> integrity -> TLC.

``CandidateVerifier`` is the single entry point used by the experiment loop,
the CLI and the tests. It returns a ``CandidateReport`` that distinguishes
every outcome category required by the research protocol.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from ..benchmark import Benchmark, VerificationConfig, load_yaml_config
from ..generation.candidate_schema import Candidate
from .invariant_validator import check_compiled_spec
from .tla_compiler import CompilationError, compile_candidate
from .tlc_runner import ConfigVerification, TLCRunner, aggregate_outcome
from .trace_parser import Outcome


@dataclass
class CandidateReport:
    candidate_id: str
    fingerprint: str | None
    outcome: Outcome
    violated_property: str | None
    failing_config: str | None
    results: list[ConfigVerification] = field(default_factory=list)
    spec_text: str | None = None
    error_text: str = ""
    runtime_seconds: float = 0.0

    @property
    def passed(self) -> bool:
        return self.outcome is Outcome.PASS

    def failing(self) -> ConfigVerification | None:
        for r in self.results:
            if r.outcome is not Outcome.PASS:
                return r
        return None

    def to_dict(self, include_raw: bool = False) -> dict[str, Any]:
        return {
            "candidate_id": self.candidate_id,
            "fingerprint": self.fingerprint,
            "outcome": self.outcome.value,
            "violated_property": self.violated_property,
            "failing_config": self.failing_config,
            "runtime_seconds": round(self.runtime_seconds, 3),
            "states_generated": sum((r.states_generated or 0) for r in self.results),
            "distinct_states": sum((r.distinct_states or 0) for r in self.results),
            "error_text": self.error_text,
            "results": [r.to_dict(include_raw) for r in self.results],
        }


def training_configs(benchmark: Benchmark, fault_model: str) -> list[VerificationConfig]:
    cfg = load_yaml_config("benchmarks.yaml")[benchmark.name]
    return [benchmark.make_config(cfg["training"]["scale"], fault_model)]


def held_out_configs(benchmark: Benchmark, fault_model: str,
                     tier: str = "exploratory") -> list[VerificationConfig]:
    """Held-out configurations of one tier. Never overlaps with training;
    unsupported fault models are skipped (see ``skipped_held_out``)."""
    from dataclasses import replace
    cfg = load_yaml_config("benchmarks.yaml")[benchmark.name]
    train_scale = cfg["training"]["scale"]
    spec = cfg.get(tier) or {}
    out: list[VerificationConfig] = []

    def add(scale: dict, fm: str, kind: str) -> None:
        try:
            out.append(replace(benchmark.make_config(scale, fm), tier=tier, kind=kind))
        except ValueError:
            pass

    for scale in spec.get("scale_only", []):
        add(scale, fault_model, "scale_only")
    for fm in spec.get("fault_only", []):
        if fm != fault_model:
            add(train_scale, fm, "fault_only")
    for item in spec.get("scale_and_fault", []):
        if item["fault"] != fault_model:
            add(item["scale"], item["fault"], "scale_and_fault")
    train_keys = {c.key() for c in training_configs(benchmark, fault_model)}
    seen: set[str] = set()
    uniq = []
    for c in out:
        if c.key() not in train_keys and c.key() not in seen:
            seen.add(c.key())
            uniq.append(c)
    return uniq


def skipped_held_out(benchmark: Benchmark, fault_model: str, tier: str) -> list[str]:
    cfg = load_yaml_config("benchmarks.yaml")[benchmark.name].get(tier) or {}
    wanted = list(cfg.get("fault_only", [])) + [i["fault"] for i in cfg.get("scale_and_fault", [])]
    skipped = []
    for fm in wanted:
        try:
            benchmark.make_config(cfg_scale(benchmark), fm)
        except ValueError as exc:
            skipped.append(f"{fm}: {exc}")
    return skipped


def cfg_scale(benchmark: Benchmark) -> dict:
    return load_yaml_config("benchmarks.yaml")[benchmark.name]["training"]["scale"]


class CandidateVerifier:
    def __init__(self, benchmark: Benchmark, runner: TLCRunner | None = None):
        self.benchmark = benchmark
        self.runner = runner or TLCRunner()

    def compile(self, candidate: Candidate) -> str:
        spec = compile_candidate(candidate, self.benchmark)
        check_compiled_spec(spec, self.benchmark)
        return spec

    def verify(self, candidate: Candidate, configs: list[VerificationConfig],
               stop_on_failure: bool = True, profile: str | None = None) -> CandidateReport:
        t0 = time.monotonic()
        try:
            spec = self.compile(candidate)
        except CompilationError as exc:
            return CandidateReport(candidate.protocol_id, candidate.fingerprint(),
                                   Outcome.SCHEMA_ERROR, None, None, error_text=str(exc),
                                   runtime_seconds=time.monotonic() - t0)
        return self.verify_spec(spec, configs, candidate.protocol_id, candidate.fingerprint(),
                                stop_on_failure, t0, profile)

    def verify_spec(self, spec: str, configs: list[VerificationConfig], candidate_id: str,
                    fingerprint: str | None = None, stop_on_failure: bool = True,
                    t0: float | None = None, profile: str | None = None) -> CandidateReport:
        t0 = t0 if t0 is not None else time.monotonic()
        results = self.runner.verify_all(spec, self.benchmark, configs, stop_on_failure, profile)
        outcome = aggregate_outcome(results)
        failing = next((r for r in results if r.outcome is not Outcome.PASS), None)
        err = ""
        if failing is not None:
            run = failing.failing_run()
            err = run.error_text if run else ""
        return CandidateReport(candidate_id, fingerprint, outcome,
                               failing.violated_property if failing else None,
                               failing.config if failing else None, results, spec, err,
                               time.monotonic() - t0)
