"""Execution of the TLC model checker with time and resource limits.

Every candidate verification on one configuration consists of up to two TLC
runs in an isolated temporary directory:

1. **Safety run** – all trusted safety invariants, plus deadlock detection
   unless the fault model legitimately blocks progress.
2. **Witness run** – only if (1) passed: checks the benchmark's non-vacuity
   invariant, which a useful protocol must *violate* (e.g. "no client is ever
   in its critical section"). If TLC finds no violation the candidate is
   classified VACUOUS, never PASS.

3. **Liveness run** – verification profile ``v2`` only, if (1) and (2)
   passed: the benchmark's liveness properties under its explicitly
   documented fairness assumption (``FairSpec``).

Progress guarantees are therefore reported at four distinct levels, never
conflated (see ``ConfigVerification.checks``):

* ``safety``                – all safety invariants hold in every reachable state;
* ``deadlock_freedom``      – no reachable state is stuck before termination
                              (with the excuse rules of the benchmark);
* ``existential_progress``  – SOME execution reaches the useful state
                              (non-vacuity witness);
* ``liveness``              – EVERY fair execution makes the required progress.

A timeout is always recorded as TIMEOUT and never as verified. All results
hold for the finite instance checked; they are not proofs for all instances.
"""

from __future__ import annotations

import hashlib
import re
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..benchmark import Benchmark, VerificationConfig
from ..paths import TLA_TOOLS_JAR
from .invariant_validator import check_trusted_files
from .trace_parser import (Outcome, TLCRun, classify, extract_trace_text, parse_json_trace,
                           parse_stats, parse_text_trace)


def _fmt_const(v: Any) -> str:
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    return str(v)


PROFILES = {
    # v1: used by pilot_random (2026-12-09)
    "v1": {"liveness": False},
    # v2: adds universal progress under explicit fairness
    "v2": {"liveness": True},
}

JVM_FLAGS = {
    # Default HotSpot flags used for pilot_random (v1 runs).
    "standard": ["-XX:+UseParallelGC"],
    # Faster start-up for the many tiny models of this project. TLC's results
    # do not depend on JIT/GC settings; only wall-clock time changes.
    "fast": ["-XX:+UseSerialGC", "-XX:TieredStopAtLevel=1", "-Xshare:auto"],
}


def render_cfg(config: VerificationConfig, invariants: list[str],
               specification: str = "Spec", properties: list[str] | None = None,
               check_deadlock: bool | None = None) -> str:
    lines = [f"SPECIFICATION {specification}", "CONSTANTS"]
    for k, v in config.constants.items():
        lines.append(f"    {k} = {_fmt_const(v)}")
    if invariants:
        lines.append("INVARIANT")
        lines.extend(f"    {inv}" for inv in invariants)
    if properties:
        lines.append("PROPERTY")
        lines.extend(f"    {p}" for p in properties)
    dl = config.check_deadlock if check_deadlock is None else check_deadlock
    lines.append(f"CHECK_DEADLOCK {'TRUE' if dl else 'FALSE'}")
    return "\n".join(lines) + "\n"


_DOT_NODE = re.compile(r'^(-?\d+) \[label="((?:[^"\\]|\\.)*)"')
_DOT_EDGE = re.compile(r'^(-?\d+) -> (-?\d+) \[label="((?:[^"\\]|\\.)*)"')


def graph_fingerprint(dot_text: str) -> str:
    """Canonical hash of a TLC state graph dump. TLC's node ids are hashes
    seeded per run, so nodes are identified by their state CONTENT (variable
    lines sorted) and edges by (source content, action label, target content)."""
    labels: dict[str, str] = {}
    edges: list[tuple[str, str, str]] = []
    for ln in dot_text.splitlines():
        ln = ln.strip()
        m = _DOT_EDGE.match(ln)
        if m:
            edges.append((m.group(1), m.group(3), m.group(2)))
            continue
        m = _DOT_NODE.match(ln)
        if m:
            labels[m.group(1)] = "\n".join(sorted(m.group(2).split("\\n")))
    canon_nodes = sorted(set(labels.values()))
    canon_edges = sorted({(labels.get(a, a), act, labels.get(b, b)) for a, act, b in edges})
    blob = json.dumps([canon_nodes, canon_edges])
    return hashlib.sha256(blob.encode()).hexdigest()[:20]


@dataclass
class ConfigVerification:
    """Result of verifying one specification on one configuration."""

    config: str
    fault_model: str
    scale: dict[str, Any]
    outcome: Outcome
    violated_property: str | None
    safety_run: TLCRun | None
    witness_run: TLCRun | None
    runtime_seconds: float
    cached: bool = False
    liveness_run: TLCRun | None = None
    profile: str = "v1"
    tier: str = "training"
    kind: str = "training"
    # Which progress levels were checked and their result:
    # True = holds, False = violated, None = not checked / not reached.
    checks: dict[str, Any] = field(default_factory=dict)

    @property
    def states_generated(self) -> int | None:
        return self.safety_run.states_generated if self.safety_run else None

    @property
    def distinct_states(self) -> int | None:
        return self.safety_run.distinct_states if self.safety_run else None

    def failing_run(self) -> TLCRun | None:
        """The TLC run that determined a non-PASS outcome."""
        if self.outcome is Outcome.PASS:
            return None
        if self.outcome is Outcome.VACUOUS:
            return self.witness_run
        if self.outcome is Outcome.LIVENESS_VIOLATION:
            return self.liveness_run
        for run in (self.safety_run, self.witness_run, self.liveness_run):
            if run is None:
                continue
            if run is self.witness_run and run.outcome is Outcome.SAFETY_VIOLATION:
                continue  # the witness is supposed to be violated
            if run.outcome is not Outcome.PASS:
                return run
        return self.safety_run

    def to_dict(self, include_raw: bool = False) -> dict[str, Any]:
        return {
            "config": self.config,
            "fault_model": self.fault_model,
            "scale": self.scale,
            "outcome": self.outcome.value,
            "violated_property": self.violated_property,
            "runtime_seconds": round(self.runtime_seconds, 3),
            "states_generated": self.states_generated,
            "distinct_states": self.distinct_states,
            "search_depth": self.safety_run.search_depth if self.safety_run else None,
            "cached": self.cached,
            "safety_run": self.safety_run.to_dict(include_raw) if self.safety_run else None,
            "witness_run": self.witness_run.to_dict(include_raw) if self.witness_run else None,
            "liveness_run": self.liveness_run.to_dict(include_raw) if self.liveness_run else None,
            "profile": self.profile,
            "tier": self.tier,
            "kind": self.kind,
            "checks": self.checks,
        }


@dataclass
class TLCRunner:
    jar: Path = field(default_factory=lambda: TLA_TOOLS_JAR)
    java: str = field(default_factory=lambda: os.environ.get("JAVA", "java"))
    timeout_seconds: float = 120.0
    workers: int = 1
    heap: str = "1g"
    keep_workdirs: Path | None = None
    use_cache: bool = True
    profile: str = "v2"
    jvm: str = "fast"
    _cache: dict[str, ConfigVerification] = field(default_factory=dict, repr=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def __post_init__(self) -> None:
        self.jar = Path(self.jar)

    # --------------------------------------------------------------- low level
    def available(self) -> bool:
        return self.jar.exists() and shutil.which(self.java) is not None

    def run_tlc(self, spec_text: str, properties_text: str, cfg_text: str,
                tag: str = "run", extra_args: list[str] | None = None) -> TLCRun:
        if not self.jar.exists():
            return TLCRun(outcome=Outcome.TOOL_ERROR, exit_code=None,
                          error_text=f"tla2tools.jar not found at {self.jar} (run `make tools`)")
        workdir = Path(tempfile.mkdtemp(prefix=f"veridist-{tag}-"))
        try:
            (workdir / "Protocol.tla").write_text(spec_text)
            (workdir / "Properties.tla").write_text(properties_text)
            (workdir / "MC.cfg").write_text(cfg_text)
            trace_json = workdir / "trace.json"
            cmd = [self.java, f"-Xmx{self.heap}", *JVM_FLAGS[self.jvm],
                   "-cp", str(self.jar), "tlc2.TLC",
                   "-workers", str(self.workers), "-config", "MC.cfg",
                   "-metadir", str(workdir / "states"), "-noGenerateSpecTE",
                   "-dumpTrace", "json", str(trace_json), "-cleanup",
                   *(extra_args or []), "Properties.tla"]
            env = dict(os.environ)
            t0 = time.monotonic()
            try:
                proc = subprocess.run(cmd, cwd=workdir, capture_output=True, text=True,
                                      timeout=self.timeout_seconds, env=env)
            except subprocess.TimeoutExpired as exc:
                out = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
                return TLCRun(outcome=Outcome.TIMEOUT, exit_code=None,
                              runtime_seconds=time.monotonic() - t0,
                              error_text=f"TLC exceeded {self.timeout_seconds}s", raw_output=out)
            except OSError as exc:
                return TLCRun(outcome=Outcome.TOOL_ERROR, exit_code=None,
                              error_text=f"failed to start TLC: {exc}")
            runtime = time.monotonic() - t0
            output = proc.stdout + ("\n" + proc.stderr if proc.stderr else "")
            outcome, prop, err = classify(output, proc.returncode)
            gen, dist, depth = parse_stats(output)
            run = TLCRun(outcome=outcome, exit_code=proc.returncode, violated_property=prop,
                         states_generated=gen, distinct_states=dist, search_depth=depth,
                         runtime_seconds=runtime, error_text=err, raw_output=output,
                         raw_trace_text=extract_trace_text(output))
            if outcome in (Outcome.SAFETY_VIOLATION, Outcome.DEADLOCK, Outcome.LIVENESS_VIOLATION):
                try:
                    if trace_json.exists():
                        run.trace = parse_json_trace(trace_json, spec_text)
                except (ValueError, KeyError, json.JSONDecodeError):
                    run.trace = []
                if not run.trace and run.raw_trace_text:
                    run.trace = parse_text_trace(run.raw_trace_text, spec_text)
            return run
        finally:
            if self.keep_workdirs is not None:
                dest = Path(self.keep_workdirs) / workdir.name
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copytree(workdir, dest, dirs_exist_ok=True,
                                ignore=shutil.ignore_patterns("states"))
            shutil.rmtree(workdir, ignore_errors=True)

    # -------------------------------------------------------------- high level
    def verify(self, spec_text: str, benchmark: Benchmark,
               config: VerificationConfig, profile: str | None = None) -> ConfigVerification:
        check_trusted_files(benchmark)  # refuse to run on tampered properties
        profile = profile or self.profile
        if profile not in PROFILES:
            raise ValueError(f"unknown verification profile {profile!r}")
        want_liveness = PROFILES[profile]["liveness"] and bool(benchmark.liveness_properties)
        key = hashlib.sha256((spec_text + "\0" + benchmark.properties_text + "\0" +
                              json.dumps(config.constants, sort_keys=True) + profile +
                              str(config.check_deadlock) + str(self.timeout_seconds)).encode()).hexdigest()
        if self.use_cache:
            with self._lock:
                hit = self._cache.get(key)
            if hit is not None:
                return ConfigVerification(**{**hit.__dict__, "cached": True,
                                             "tier": config.tier, "kind": config.kind,
                                             "config": config.name})

        t0 = time.monotonic()
        checks: dict[str, Any] = {"safety": None, "deadlock_freedom": None,
                                  "deadlock_checked": config.check_deadlock,
                                  "existential_progress": None,
                                  "liveness": None, "liveness_checked": want_liveness}
        # v2 checks progress as a state invariant (ProgressPossible) so that an
        # enabled fault step cannot mask a stuck protocol; v1 relied on TLC's
        # deadlock check only.
        prog = list(benchmark.progress_invariants) if (profile != "v1" and config.check_deadlock) else []
        safety_cfg = render_cfg(config, benchmark.safety_invariants + prog)
        safety = self.run_tlc(spec_text, benchmark.properties_text, safety_cfg, tag="safety")
        if safety.outcome is Outcome.SAFETY_VIOLATION and safety.violated_property in prog:
            safety.outcome = Outcome.DEADLOCK
        witness = liveness = None
        outcome, prop = safety.outcome, safety.violated_property
        if safety.outcome is Outcome.PASS:
            checks["safety"] = True
            checks["deadlock_freedom"] = True if config.check_deadlock else None
        elif safety.outcome is Outcome.SAFETY_VIOLATION:
            checks["safety"] = False
        elif safety.outcome is Outcome.DEADLOCK:
            checks["deadlock_freedom"] = False
            # A progress failure is found before the safety exploration
            # completes, so safety is unknown (None), not "holds".
        if safety.outcome is Outcome.PASS and benchmark.witness_invariant:
            witness_cfg = render_cfg(config, [benchmark.witness_invariant], check_deadlock=False)
            witness = self.run_tlc(spec_text, benchmark.properties_text, witness_cfg, tag="witness")
            if witness.outcome is Outcome.SAFETY_VIOLATION and \
                    witness.violated_property == benchmark.witness_invariant:
                outcome, prop = Outcome.PASS, None
                checks["existential_progress"] = True
            elif witness.outcome is Outcome.PASS:
                outcome, prop = Outcome.VACUOUS, benchmark.witness_invariant
                checks["existential_progress"] = False
            else:
                outcome, prop = witness.outcome, witness.violated_property
        if outcome is Outcome.PASS and want_liveness:
            live_cfg = render_cfg(config, [], specification=benchmark.fair_spec,
                                  properties=benchmark.liveness_properties, check_deadlock=False)
            liveness = self.run_tlc(spec_text, benchmark.properties_text, live_cfg, tag="liveness")
            if liveness.outcome is Outcome.PASS:
                checks["liveness"] = True
            elif liveness.outcome is Outcome.LIVENESS_VIOLATION:
                checks["liveness"] = False
                outcome, prop = Outcome.LIVENESS_VIOLATION, ",".join(benchmark.liveness_properties)
            else:
                outcome, prop = liveness.outcome, liveness.violated_property
        result = ConfigVerification(config=config.name, fault_model=config.fault_model,
                                    scale=config.scale, outcome=outcome, violated_property=prop,
                                    safety_run=safety, witness_run=witness,
                                    runtime_seconds=time.monotonic() - t0,
                                    liveness_run=liveness, profile=profile, checks=checks,
                                    tier=config.tier, kind=config.kind)
        if self.use_cache and outcome not in (Outcome.TOOL_ERROR,):
            with self._lock:
                self._cache[key] = result
        return result

    def property_profile(self, spec_text: str, benchmark: Benchmark,
                         config: VerificationConfig, graph_hash: bool = True) -> dict[str, Any]:
        """One complete exploration that records EVERY safety and progress
        invariant violated in some reachable state (not only the first), plus
        an exact behavioural fingerprint of the candidate on this instance.

        A generated analysis module (``Profile.tla``, built from trusted
        property names only) sets a TLC register when a property fails, and
        prints all registers in a POSTCONDITION, so TLC never stops early or
        prints traces. The fingerprint is a hash of TLC's labelled reachable
        state graph (``-dump dot,actionlabels``): two candidates with the same
        fingerprint have identical reachable states and transitions on this
        instance, hence identical verdicts for every property."""
        check_trusted_files(benchmark)
        props = list(benchmark.safety_invariants) + list(benchmark.progress_invariants)
        mon = ["---- MODULE Profile ----", "EXTENDS Properties, TLC",
               "ASSUME " + " /\\ ".join(f"TLCSet({i + 1}, FALSE)" for i in range(len(props))),
               "ProfileMonitor =="]
        mon += [f"    /\\ (~({p}) => TLCSet({i + 1}, TRUE))" for i, p in enumerate(props)]
        mon += ["ProfileReport == PrintT(<<" + ", ".join(
            f'<<"{p}", TLCGet({i + 1})>>' for i, p in enumerate(props)) + ">>)", "===="]
        cfg = render_cfg(config, ["ProfileMonitor"], check_deadlock=False) + "POSTCONDITION ProfileReport\n"
        import re as _re
        import tempfile as _tf
        dump_dir = Path(_tf.mkdtemp(prefix="veridist-dump-"))
        extra = ["-dump", "dot,actionlabels", str(dump_dir / "graph")] if graph_hash else []
        run = self.run_tlc_module(spec_text, benchmark.properties_text, "\n".join(mon) + "\n", cfg,
                                  extra_args=extra)
        violated = set(_re.findall(r'<<"(\w+)", TRUE>>', run.raw_output))
        reported = set(_re.findall(r'<<"(\w+)", (?:TRUE|FALSE)>>', run.raw_output))
        complete = reported == set(props)
        fp = None
        dot = next(iter(dump_dir.glob("graph*")), None)
        if graph_hash and dot is not None and complete:
            fp = graph_fingerprint(dot.read_text())
        shutil.rmtree(dump_dir, ignore_errors=True)
        return {"complete": complete and run.outcome is Outcome.PASS, "violated": sorted(violated),
                "graph_fingerprint": fp, "distinct_states": run.distinct_states,
                "runtime_seconds": round(run.runtime_seconds, 3),
                "outcome": run.outcome.value, "error_text": run.error_text}

    def run_tlc_module(self, spec_text: str, properties_text: str, module_text: str,
                       cfg_text: str, extra_args: list[str] | None = None) -> TLCRun:
        """Like run_tlc, but checks an additional trusted analysis module
        that EXTENDS Properties (used for property profiling)."""
        if not self.jar.exists():
            return TLCRun(outcome=Outcome.TOOL_ERROR, exit_code=None, error_text="tla2tools.jar not found")
        workdir = Path(tempfile.mkdtemp(prefix="veridist-profile-"))
        try:
            (workdir / "Protocol.tla").write_text(spec_text)
            (workdir / "Properties.tla").write_text(properties_text)
            name = module_text.split("MODULE", 1)[1].split()[0]
            (workdir / f"{name}.tla").write_text(module_text)
            (workdir / "MC.cfg").write_text(cfg_text)
            cmd = [self.java, f"-Xmx{self.heap}", *JVM_FLAGS[self.jvm], "-cp", str(self.jar),
                   "tlc2.TLC", "-workers", "1", "-config", "MC.cfg", "-metadir",
                   str(workdir / "states"), "-noGenerateSpecTE", "-cleanup", *(extra_args or []),
                   f"{name}.tla"]
            t0 = time.monotonic()
            try:
                proc = subprocess.run(cmd, cwd=workdir, capture_output=True, text=True,
                                      timeout=self.timeout_seconds)
            except subprocess.TimeoutExpired:
                return TLCRun(outcome=Outcome.TIMEOUT, exit_code=None,
                              runtime_seconds=time.monotonic() - t0)
            out = proc.stdout + ("\n" + proc.stderr if proc.stderr else "")
            outcome, prop, err = classify(out, proc.returncode)
            gen, dist, depth = parse_stats(out)
            return TLCRun(outcome=outcome, exit_code=proc.returncode, violated_property=prop,
                          states_generated=gen, distinct_states=dist, search_depth=depth,
                          runtime_seconds=time.monotonic() - t0, error_text=err, raw_output=out)
        finally:
            shutil.rmtree(workdir, ignore_errors=True)

    def verify_all(self, spec_text: str, benchmark: Benchmark,
                   configs: list[VerificationConfig], stop_on_failure: bool = True,
                   profile: str | None = None) -> list[ConfigVerification]:
        results: list[ConfigVerification] = []
        for cfg in configs:
            r = self.verify(spec_text, benchmark, cfg, profile)
            results.append(r)
            if stop_on_failure and r.outcome is not Outcome.PASS:
                break
        return results


def aggregate_outcome(results: list[ConfigVerification]) -> Outcome:
    """PASS only if every configuration passed. Otherwise the first failure."""
    if not results:
        return Outcome.TOOL_ERROR
    for r in results:
        if r.outcome is not Outcome.PASS:
            return r.outcome
    return Outcome.PASS
