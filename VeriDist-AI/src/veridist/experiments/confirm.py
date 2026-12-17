"""Confirmatory held-out evaluation.

The confirmatory tier (``configs/benchmarks.yaml``) is never used during an
experiment. After the experiment is finished and the analysis plan is frozen
(``research/research_protocol.md``), ``veridist confirm <experiment>``
evaluates every selected candidate on the confirmatory configurations exactly
once and writes ``confirmatory.jsonl`` with exclusive-create semantics. A
second invocation refuses to overwrite; ``--force`` writes a NEW, timestamped
file and records why in ``confirmatory_log.jsonl``, so any re-run is visible.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from ..benchmark import load_benchmark
from ..generation.candidate_schema import Candidate
from ..paths import RESULTS_DIR
from ..verification.evaluation import CandidateVerifier, held_out_configs
from ..verification.tlc_runner import TLCRunner
from .runner import git_state


def run_confirmatory(experiment: str, results_dir: Path = RESULTS_DIR, force: bool = False,
                     runner: TLCRunner | None = None) -> Path:
    raw = Path(results_dir) / "raw" / experiment
    manifest = json.loads((raw / "manifest.json").read_text())
    if "fingerprint" not in manifest:
        raise RuntimeError("legacy (v1) experiment: no confirmatory tier was defined for it")
    profile = manifest["fingerprint"]["verification_profile"]
    runner = runner or TLCRunner(profile=profile, jvm=manifest["fingerprint"]["jvm_flags"],
                                 timeout_seconds=600)
    target = raw / "confirmatory.jsonl"
    utc = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if target.exists():
        if not force:
            raise FileExistsError(f"{target} exists; confirmatory evaluation is run once. "
                                  "Use --force to write an additional, timestamped file.")
        target = raw / f"confirmatory_{utc.replace(':', '')}.jsonl"
    runs = {}
    for ln in (raw / "runs.jsonl").read_text().splitlines():
        if ln.strip():
            r = json.loads(ln)
            runs[r["run_id"]] = r
    attempts = {}
    for ln in (raw / "attempts.jsonl").read_text().splitlines():
        if ln.strip():
            a = json.loads(ln)
            attempts[(a["run_id"], a["attempt"])] = a
    rows = []
    for rid, r in sorted(runs.items()):
        if r.get("status") != "VERIFIED":
            continue
        a = attempts[(rid, r["selected_attempt"])]
        b = load_benchmark(r["benchmark"])
        cand = Candidate.model_validate(a["candidate"])
        cfgs = held_out_configs(b, r["fault_model"], "confirmatory")
        rep = CandidateVerifier(b, runner).verify(cand, cfgs, stop_on_failure=False, profile=profile)
        rows.append({"run_id": rid, "benchmark": r["benchmark"], "fault_model": r["fault_model"],
                     "model": r["model"], "strategy": r["strategy"], "fingerprint": cand.fingerprint(),
                     "confirmatory_pass": rep.passed,
                     "results": [x.to_dict() for x in rep.results]})
    with open(target, "x") as fh:  # exclusive create: never overwrite
        for row in rows:
            fh.write(json.dumps(row, default=str) + "\n")
    with open(raw / "confirmatory_log.jsonl", "a") as fh:
        fh.write(json.dumps({"utc": utc, "file": target.name, "forced": force, "n": len(rows),
                             **git_state()}) + "\n")
    return target
