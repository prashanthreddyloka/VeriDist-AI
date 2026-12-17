"""Controlled, reproducible, resumable experiment execution.

Layout written under ``results/``::

    raw/<experiment>/manifest.json        environment + configuration snapshot
    raw/<experiment>/runs.jsonl           one line per finished run
    raw/<experiment>/attempts.jsonl       one line per candidate attempt
    raw/<experiment>/prompts/<sha>.json   content-addressed prompt store
    counterexamples/<experiment>.jsonl    every counterexample produced
    generated_protocols/<experiment>/     every valid candidate (+ TLA+ of passes)

Provenance rules (version 2)
----------------------------
* ``manifest.json`` is written ONCE, when an experiment directory is first
  used, and never rewritten. It contains a *configuration fingerprint*: the
  experiment parameters, resolved model identifiers, verification profile,
  JVM flags, hashes of every trusted benchmark file, of the global
  configuration files (fault models, verification scales), of the prompt
  templates, and the TLC jar checksum.
* Resuming recomputes the fingerprint and REFUSES to continue if anything
  differs (``IncompatibleResume``). A changed configuration must use a new
  experiment name (e.g. ``pilot_random_v2``).
* A run refuses to start from a dirty git working tree unless
  ``allow_dirty`` is set; the commit, the dirty flag and a hash of the diff are
  recorded for every invocation (``invocations.jsonl``) and every run.
* Raw TLC output of every model-checking run is stored gzip-compressed and
  content-addressed under ``tlc/``; compiled specifications under ``specs/``.
* Directories without a fingerprint (created by version 1, e.g.
  ``pilot_random``) are legacy and read-only: they can be analysed but never
  resumed.

Runs already present in ``runs.jsonl`` are skipped, so an interrupted
experiment can be resumed with the same command. Runs that ended in an
infrastructure failure are recorded and retried on resume; every attempt at
a run is kept in the log.
"""

from __future__ import annotations

import json
import os
import platform
import random
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import gzip
import hashlib

from .. import __version__
from ..benchmark import load_benchmark, load_fault_models, load_yaml_config, sha256_file
from ..generation.model_client import Message, ModelClient, SamplingParams, make_client
from ..generation.prompt_builder import PromptBuilder
from ..generation.protocol_generator import ProtocolGenerator
from ..paths import REPO_ROOT, RESULTS_DIR, TLA_TOOLS_JAR
from ..refinement.repair_engine import get_strategy
from ..refinement.search_controller import (RunResult, SearchController, counterexample_record,
                                            derive_seed)
from ..verification.evaluation import CandidateVerifier, held_out_configs, training_configs
from ..verification.tlc_runner import TLCRunner


@dataclass(frozen=True)
class RunSpec:
    experiment: str
    benchmark: str
    fault_model: str
    model: str
    strategy: str
    repetition: int

    @property
    def run_id(self) -> str:
        return (f"{self.experiment}__{self.benchmark}__{self.fault_model}__{self.model}__"
                f"{self.strategy}__r{self.repetition:03d}")


def load_experiment(name: str) -> dict[str, Any]:
    cfg = load_yaml_config("experiments.yaml")
    if name not in cfg["experiments"]:
        raise KeyError(f"unknown experiment {name!r}; available: {sorted(cfg['experiments'])}")
    merged = dict(cfg.get("defaults", {}))
    merged.update(cfg["experiments"][name])
    merged["name"] = name
    return merged


def expand_runs(exp: dict[str, Any]) -> list[RunSpec]:
    specs = [RunSpec(exp["name"], b, fm, m, s, r)
             for b in exp["benchmarks"] for fm in exp["fault_models"]
             for m in exp["models"] for s in exp["strategies"]
             for r in range(exp["repetitions"])]
    if exp.get("shuffle_run_order", True):
        random.Random(exp.get("base_seed", 0)).shuffle(specs)
    return specs


def _java_version() -> str | None:
    try:
        out = subprocess.run(["java", "-version"], capture_output=True, text=True, timeout=20)
        lines = [ln for ln in (out.stderr + out.stdout).splitlines() if "version" in ln]
        return lines[0].strip() if lines else None
    except (OSError, subprocess.SubprocessError):
        return None


class IncompatibleResume(RuntimeError):
    """Raised when an existing experiment directory was produced under a
    different configuration, code state or environment fingerprint."""


def _sha_text(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _git(*args: str) -> str | None:
    try:
        out = subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, timeout=10)
        return out.stdout if out.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def git_state() -> dict[str, Any]:
    commit = (_git("rev-parse", "HEAD") or "").strip() or None
    status = _git("status", "--porcelain", "--untracked-files=no", "--", "src", "benchmarks",
                  "configs", "prompts", "scripts", "pyproject.toml")
    dirty = bool(status and status.strip())
    diff = _git("diff", "HEAD", "--", "src", "benchmarks", "configs", "prompts", "scripts") if dirty else None
    return {"git_commit": commit, "git_dirty": dirty,
            "git_diff_sha256": _sha_text(diff) if diff else None}


def dependency_versions() -> dict[str, str]:
    from importlib import metadata
    out = {}
    for pkg in ("pydantic", "PyYAML", "numpy", "pandas", "scipy", "matplotlib", "simpy"):
        try:
            out[pkg] = metadata.version(pkg)
        except metadata.PackageNotFoundError:
            out[pkg] = "missing"
    return out


class ExperimentRunner:
    def __init__(self, experiment: str, results_dir: Path = RESULTS_DIR,
                 model_overrides: dict[str, dict[str, Any]] | None = None,
                 client_factory: Callable[[str, Any], ModelClient] | None = None,
                 limit: int | None = None, parallel: int | None = None,
                 progress: Callable[[str], None] | None = None,
                 config: dict[str, Any] | None = None, allow_dirty: bool = False):
        if config is not None:
            defaults = dict(load_yaml_config("experiments.yaml").get("defaults", {}))
            self.exp = {**defaults, **config, "name": experiment}
        else:
            self.exp = load_experiment(experiment)
        self.name = experiment
        self.results_dir = Path(results_dir)
        self.raw_dir = self.results_dir / "raw" / experiment
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        (self.raw_dir / "prompts").mkdir(exist_ok=True)
        (self.results_dir / "counterexamples").mkdir(parents=True, exist_ok=True)
        self.proto_dir = self.results_dir / "generated_protocols" / experiment
        self.proto_dir.mkdir(parents=True, exist_ok=True)
        self.models_cfg = load_yaml_config("models.yaml")["models"]
        if model_overrides:
            self.models_cfg.update(model_overrides)
        self.client_factory = client_factory
        self.limit = limit
        self.parallel = parallel or int(self.exp.get("parallel_runs", 1))
        self.progress = progress or (lambda s: print(s, flush=True))
        self._lock = threading.Lock()
        self.allow_dirty = allow_dirty
        (self.raw_dir / "tlc").mkdir(exist_ok=True)
        (self.raw_dir / "specs").mkdir(exist_ok=True)
        tlc = self.exp.get("tlc", {})
        self.runner = TLCRunner(timeout_seconds=float(tlc.get("timeout_seconds", 120)),
                                workers=int(tlc.get("workers", 1)), heap=str(tlc.get("heap", "1g")),
                                profile=str(self.exp.get("verification_profile", "v2")),
                                jvm=str(tlc.get("jvm", "fast")))
        self.git = git_state()

    # -------------------------------------------------------------- storage
    def _append(self, path: Path, obj: dict[str, Any]) -> None:
        line = json.dumps(obj, default=str)
        with self._lock:
            with path.open("a") as f:
                f.write(line + "\n")

    def _store_prompt(self, msgs: list[Message]) -> str:
        import hashlib
        blob = json.dumps([m.__dict__ for m in msgs], ensure_ascii=False)
        sha = hashlib.sha256(blob.encode()).hexdigest()[:16]
        p = self.raw_dir / "prompts" / f"{sha}.json"
        if not p.exists():
            p.write_text(blob)
        return sha

    def completed_run_ids(self) -> set[str]:
        p = self.raw_dir / "runs.jsonl"
        if not p.exists():
            return set()
        done = set()
        for ln in p.read_text().splitlines():
            if ln.strip():
                rec = json.loads(ln)
                if rec.get("status") != "INFRA_FAILURE":
                    done.add(rec["run_id"])
        return done

    def fingerprint(self, specs: list[RunSpec]) -> dict[str, Any]:
        """Everything that, if changed, makes old and new runs incomparable."""
        from ..benchmark import load_benchmark as lb
        from ..paths import CONFIGS_DIR
        benches = sorted({s.benchmark for s in specs})
        bcfg = load_yaml_config("benchmarks.yaml")
        models = {}
        for m in sorted({s.model for s in specs}):
            spec = dict(self.models_cfg.get(m, {"provider": "custom"}))
            models[m] = {k: (os.path.expandvars(str(v)) if k in ("model", "base_url") else v)
                         for k, v in spec.items() if k not in ("api_key", "pricing", "label", "notes")}
        exp = {k: v for k, v in self.exp.items() if k not in ("parallel_runs", "description")}
        return {
            "experiment_config": exp,
            "models": models,
            "verification_profile": self.runner.profile,
            "jvm_flags": self.runner.jvm,
            "tlc_timeout_seconds": self.runner.timeout_seconds,
            "benchmarks": {b: {"version": lb(b).version, "trusted_hashes": lb(b).trusted_hashes(),
                               "verification_scales_sha256": _sha_text(json.dumps(bcfg[b], sort_keys=True))}
                           for b in benches},
            "fault_models_yaml_sha256": sha256_file(CONFIGS_DIR / "fault_models.yaml"),
            "benchmarks_yaml_sha256": sha256_file(CONFIGS_DIR / "benchmarks.yaml"),
            "prompt_templates": PromptBuilder(lb(benches[0]), "normal", {}).template_hashes(),
            "tla2tools_sha256": sha256_file(TLA_TOOLS_JAR) if TLA_TOOLS_JAR.exists() else None,
            "veridist_version": __version__,
        }

    def check_or_write_manifest(self, specs: list[RunSpec]) -> dict[str, Any]:
        path = self.raw_dir / "manifest.json"
        fp = self.fingerprint(specs)
        fp_id = _sha_text(json.dumps(fp, sort_keys=True, default=str))[:16]
        if path.exists():
            old = json.loads(path.read_text())
            if "fingerprint" not in old:
                raise IncompatibleResume(
                    f"{path} is a legacy (version 1) experiment without a configuration fingerprint. "
                    "It is preserved read-only; run a new, versioned experiment instead.")
            if old["fingerprint_id"] != fp_id:
                diff = sorted(k for k in set(fp) | set(old["fingerprint"])
                              if json.dumps(fp.get(k), sort_keys=True, default=str) !=
                              json.dumps(old["fingerprint"].get(k), sort_keys=True, default=str))
                raise IncompatibleResume(
                    f"cannot resume {self.name!r}: configuration differs from the original manifest "
                    f"in {diff}. Use a new experiment name for the changed configuration.")
            if old.get("git_commit") != self.git["git_commit"]:
                self.progress(f"  note: resuming under commit {self.git['git_commit']} "
                              f"(original {old.get('git_commit')}); fingerprint identical")
            return old
        manifest = {
            "experiment": self.name,
            "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "fingerprint_id": fp_id,
            "fingerprint": fp,
            **self.git,
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "java": _java_version(),
            "dependencies": dependency_versions(),
            "n_runs_planned": len(specs),
            "run_ids_sha256": _sha_text("\n".join(s.run_id for s in specs)),
        }
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(manifest, indent=2, default=str))
        tmp.replace(path)
        try:
            path.chmod(0o444)  # immutable by convention and by file mode
        except OSError:
            pass
        return manifest

    def _store_blob(self, sub: str, text: str, suffix: str) -> str:
        sha = _sha_text(text)[:24]
        p = self.raw_dir / sub / f"{sha}{suffix}"
        if not p.exists():
            if suffix.endswith(".gz"):
                with gzip.open(p, "wt") as fh:
                    fh.write(text)
            else:
                p.write_text(text)
        return sha

    def _externalise_raw(self, obj: Any) -> Any:
        """Replace raw TLC output in a report dict by a reference to the
        content-addressed store (keeps attempts.jsonl small)."""
        if isinstance(obj, dict):
            out = {}
            for k, v in obj.items():
                if k == "raw_output" and isinstance(v, str):
                    out["raw_output_ref"] = f"tlc/{self._store_blob('tlc', v, '.txt.gz')}.txt.gz"
                else:
                    out[k] = self._externalise_raw(v)
            return out
        if isinstance(obj, list):
            return [self._externalise_raw(x) for x in obj]
        return obj

    # ---------------------------------------------------------------- runs
    def make_client(self, model_name: str, benchmark) -> ModelClient:
        if self.client_factory is not None:
            return self.client_factory(model_name, benchmark)
        return make_client(self.models_cfg[model_name], benchmark)

    def execute(self, spec: RunSpec) -> RunResult:
        bench = load_benchmark(spec.benchmark)
        faults = load_fault_models()[spec.fault_model]
        client = self.make_client(spec.model, bench)
        s = self.exp.get("sampling", {})
        params = SamplingParams(temperature=float(s.get("temperature", 0.7)),
                                top_p=s.get("top_p"), max_tokens=int(s.get("max_tokens", 2000)))
        gen = ProtocolGenerator(client, bench, params,
                                use_structured_output=bool(self.exp.get("structured_output", True)))
        verifier = CandidateVerifier(bench, self.runner)
        builder = PromptBuilder(bench, spec.fault_model, faults)
        training = training_configs(bench, spec.fault_model)
        held = held_out_configs(bench, spec.fault_model, "exploratory") \
            if self.exp.get("held_out", True) else []
        ctl = SearchController(bench, client, gen, verifier, builder, get_strategy(spec.strategy),
                               training, held, budget=int(self.exp.get("budget", 10)),
                               history_window=int(self.exp.get("history_window", 4)),
                               raw_trace_chars=int(self.exp.get("raw_trace_chars", 12000)),
                               prompt_store=self._store_prompt,
                               feedback_char_budget=self.exp.get("feedback_char_budget"))
        # seed_namespace lets a versioned re-run reuse the seeds of an earlier
        # experiment (e.g. pilot_random_v2 regenerates pilot_random's candidates).
        ns = self.exp.get("seed_namespace")
        seed_id = spec.run_id if not ns else ns + spec.run_id[len(spec.experiment):]
        seed = derive_seed(self.exp.get("base_seed", 0), seed_id)
        result = ctl.run(spec.run_id, seed)
        self._persist(spec, client, result, seed, verifier)
        return result

    def _persist(self, spec: RunSpec, client: ModelClient, result: RunResult, seed: int,
                 verifier: CandidateVerifier) -> None:
        pricing = self.models_cfg.get(spec.model, {}).get("pricing") or {}
        tin = sum(a.input_tokens for a in result.attempts)
        tout = sum(a.output_tokens for a in result.attempts)
        cost = None
        if pricing.get("input_per_mtok") is not None and pricing.get("output_per_mtok") is not None:
            cost = tin / 1e6 * float(pricing["input_per_mtok"]) + tout / 1e6 * float(pricing["output_per_mtok"])
        prov = {"fingerprint_id": self.manifest["fingerprint_id"], **self.git}
        for a in result.attempts:
            rec = {**a.to_dict(), "experiment": spec.experiment, "benchmark": spec.benchmark,
                   "fault_model": spec.fault_model, "model": spec.model, "provenance": prov}
            if a.candidate is not None and a.verification is not None:
                from ..generation.candidate_schema import Candidate
                spec_text = verifier.compile(Candidate.model_validate(a.candidate))
                rec["spec_ref"] = f"specs/{self._store_blob('specs', spec_text, '.tla')}.tla"
            rec["verification"] = self._externalise_raw(rec.get("verification"))
            self._append(self.raw_dir / "attempts.jsonl", rec)
            ce = counterexample_record(a, load_benchmark(spec.benchmark).raw.get("message_sources"))
            if ce is not None:
                self._append(self.results_dir / "counterexamples" / f"{self.name}.jsonl",
                             {**ce, "benchmark": spec.benchmark, "fault_model": spec.fault_model,
                              "model": spec.model, "strategy": spec.strategy})
            if a.candidate is not None and a.duplicate_of_attempt is None:
                out = {"attempt": a.attempt, "outcome": a.outcome, "candidate": a.candidate}
                (self.proto_dir / f"{spec.run_id}__a{a.attempt:02d}.json").write_text(
                    json.dumps(out, indent=2))
        if result.selected_candidate is not None:
            from ..generation.candidate_schema import Candidate
            cand = Candidate.model_validate(result.selected_candidate)
            (self.proto_dir / f"{spec.run_id}__selected.tla").write_text(verifier.compile(cand))
        model_ids = sorted({a.model_id for a in result.attempts})
        self._append(self.raw_dir / "runs.jsonl", {
            "run_id": spec.run_id, "experiment": spec.experiment, "benchmark": spec.benchmark,
            "fault_model": spec.fault_model, "model": spec.model, "strategy": spec.strategy,
            "repetition": spec.repetition, "seed": seed, "client": client.describe(),
            "model_ids_reported": model_ids, "status": result.status,
            "attempts_used": len(result.attempts), "selected_attempt": result.selected_attempt,
            "selected_fingerprint": (result.attempts[result.selected_attempt].fingerprint
                                     if result.selected_attempt is not None else None),
            "held_out_pass": result.held_out_pass,
            "held_out": self._externalise_raw(result.held_out),
            "provenance": prov,
            "input_tokens": tin, "output_tokens": tout, "cost_usd": cost,
            "infra_error": result.infra_error, "wallclock_seconds": round(result.wallclock_seconds, 2),
            "finished_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        })

    def run(self) -> list[RunResult]:
        specs = expand_runs(self.exp)
        done = self.completed_run_ids()
        todo = [s for s in specs if s.run_id not in done]
        if self.limit is not None:
            todo = todo[: self.limit]
        if self.git["git_dirty"] and not self.allow_dirty:
            raise IncompatibleResume("working tree has uncommitted changes in code/benchmarks/configs; "
                                     "commit first or pass allow_dirty=True (recorded)")
        self.manifest = self.check_or_write_manifest(specs)
        self._append(self.raw_dir / "invocations.jsonl", {
            "utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), **self.git,
            "allow_dirty": self.allow_dirty, "runs_todo": len(todo), "limit": self.limit})
        self.progress(f"[{self.name}] {len(specs)} runs planned, {len(done)} already done, "
                      f"running {len(todo)} (parallel={self.parallel})")
        results: list[RunResult] = []
        if not todo:
            return results
        with ThreadPoolExecutor(max_workers=self.parallel) as pool:
            futs = {pool.submit(self.execute, s): s for s in todo}
            for i, fut in enumerate(as_completed(futs), 1):
                spec = futs[fut]
                try:
                    r = fut.result()
                    results.append(r)
                    ho = "" if r.held_out_pass is None else f" held-out={'PASS' if r.held_out_pass else 'FAIL'}"
                    self.progress(f"  [{i}/{len(todo)}] {spec.run_id}: {r.status} "
                                  f"after {len(r.attempts)} attempt(s){ho}")
                except Exception as exc:  # noqa: BLE001 - record and continue
                    self.progress(f"  [{i}/{len(todo)}] {spec.run_id}: ERROR {exc!r}")
                    self._append(self.raw_dir / "runs.jsonl", {
                        "run_id": spec.run_id, "experiment": spec.experiment,
                        "benchmark": spec.benchmark, "fault_model": spec.fault_model,
                        "model": spec.model, "strategy": spec.strategy,
                        "repetition": spec.repetition, "status": "INFRA_FAILURE",
                        "infra_error": repr(exc), "attempts_used": 0,
                        "provenance": {"fingerprint_id": self.manifest["fingerprint_id"], **self.git}})
        return results
