"""Command-line interface: ``veridist <command> ...``"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

from .benchmark import list_benchmarks, load_benchmark, load_fault_models
from .generation.candidate_schema import CandidateValidationError, json_schema, load_candidate_file


def _scale(text: str | None) -> dict[str, int] | None:
    if not text:
        return None
    out = {}
    for part in text.split(","):
        k, _, v = part.partition("=")
        out[k.strip()] = int(v)
    return out


def cmd_benchmarks(args: argparse.Namespace) -> int:
    from .generation.candidate_schema import Candidate  # noqa: F401
    for name in list_benchmarks():
        b = load_benchmark(name)
        size = search_space_size(b)
        print(f"{name:22s} {b.title}  | handlers: {', '.join(b.handlers)} | "
              f"candidate space: {size:,}")
    return 0


def search_space_size(b) -> int:
    from itertools import combinations
    total = 1
    for h in b.handlers.values():
        guards = 3 ** len(h.guards)

        def valid_subsets(table) -> int:
            ids = sorted(table)
            n = 0
            for k in range(len(ids) + 1):
                for combo in combinations(ids, k):
                    written: list[str] = []
                    for e in combo:
                        written += list(table[e].writes)
                    if len(written) == len(set(written)):
                        n += 1
            return n
        total *= guards * valid_subsets(h.effects) * valid_subsets(h.reject_effects)
    return total


def cmd_schema(args: argparse.Namespace) -> int:
    print(json.dumps(json_schema(load_benchmark(args.benchmark)), indent=2))
    return 0


def cmd_compile(args: argparse.Namespace) -> int:
    from .verification.evaluation import CandidateVerifier
    b = load_benchmark(args.benchmark)
    try:
        cand = load_candidate_file(args.candidate, b)
    except CandidateValidationError as exc:
        print("Schema errors:\n- " + "\n- ".join(exc.errors), file=sys.stderr)
        return 2
    print(CandidateVerifier(b).compile(cand))
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    from .refinement.trace_formatter import format_structured
    from .verification.evaluation import CandidateVerifier, held_out_configs, training_configs
    from .verification.tlc_runner import TLCRunner
    b = load_benchmark(args.benchmark)
    try:
        cand = load_candidate_file(args.candidate, b)
    except CandidateValidationError as exc:
        print("SCHEMA_ERROR\n- " + "\n- ".join(exc.errors))
        return 2
    runner = TLCRunner(timeout_seconds=args.timeout,
                       keep_workdirs=Path(args.keep) if args.keep else None)
    v = CandidateVerifier(b, runner)
    if args.scale:
        configs = [b.make_config(_scale(args.scale), args.fault_model)]
    else:
        configs = training_configs(b, args.fault_model)
        if args.held_out:
            configs += held_out_configs(b, args.fault_model)
    rep = v.verify(cand, configs, stop_on_failure=not args.all)
    for r in rep.results:
        extra = f" ({r.violated_property})" if r.violated_property else ""
        print(f"{r.config:40s} {r.outcome.value}{extra}  states={r.distinct_states} "
              f"time={r.runtime_seconds:.1f}s")
    print(f"OVERALL: {rep.outcome.value}")
    failing = rep.failing()
    if failing and args.trace:
        run = failing.failing_run()
        if run and run.trace:
            print("\nCounterexample:\n" + format_structured(
                run.trace, message_sources=b.raw.get("message_sources")))
        elif run:
            print("\n" + (run.error_text or run.raw_trace_text))
    if args.json:
        Path(args.json).write_text(json.dumps(rep.to_dict(), indent=2, default=str))
    return 0 if rep.passed else 1


def cmd_validate(args: argparse.Namespace) -> int:
    """Check reference and defective variants against their expected outcomes."""
    from .verification.evaluation import CandidateVerifier
    from .verification.tlc_runner import TLCRunner
    names = [args.benchmark] if args.benchmark else list_benchmarks()
    failures = 0
    records: list[dict] = []
    for name in names:
        b = load_benchmark(name)
        exp_path = b.directory / "defective" / "expected_outcomes.yaml"
        expected = yaml.safe_load(exp_path.read_text()) if exp_path.exists() else {}
        scale = yaml.safe_load((Path(__file__).resolve().parents[2] / "configs" /
                                "benchmarks.yaml").read_text())[name]["training"]["scale"]
        v = CandidateVerifier(b, TLCRunner(timeout_seconds=args.timeout))
        files = sorted((b.directory / "reference").glob("*.json")) + \
            sorted((b.directory / "defective").glob("*.json"))
        print(f"== {name} (scale {scale})")
        for f in files:
            cand = load_candidate_file(f, b)
            exp = expected.get(cand.protocol_id, {})
            for fm, want in exp.items():
                rep = v.verify(cand, [b.make_config(scale, fm)])
                got = rep.outcome.value + (f"/{rep.violated_property}" if rep.violated_property
                                           and rep.outcome.value != "DEADLOCK" else "")
                ok = got == want or (want == rep.outcome.value)
                failures += 0 if ok else 1
                records.append({"benchmark": name, "candidate": cand.protocol_id,
                                "kind": "reference" if "reference" in str(f) else "defective",
                                "fault_model": fm, "scale": scale, "expected": want,
                                "outcome": rep.outcome.value,
                                "violated_property": rep.violated_property,
                                "distinct_states": rep.results[0].distinct_states if rep.results else None,
                                "runtime_seconds": round(rep.runtime_seconds, 2), "ok": ok})
                print(f"  {'ok ' if ok else 'BAD'} {cand.protocol_id:32s} {fm:12s} "
                      f"expected {want:38s} got {got}")
        for hw, want_pass in (("baseline.tla", True), ("faulty.tla", False)):
            p = b.directory / hw
            if p.exists():
                fm = b.raw.get("handwritten_fault_model", "dup_reorder")
                rep = v.verify_spec(p.read_text(), [b.make_config(scale, fm)], hw)
                # The defective hand-written spec must fail for the intended
                # reason (a safety violation), not e.g. a syntax error.
                ok = rep.passed if want_pass else rep.outcome.value == "SAFETY_VIOLATION"
                failures += 0 if ok else 1
                records.append({"benchmark": name, "candidate": hw, "kind": "handwritten",
                                "fault_model": fm, "scale": scale,
                                "expected": "PASS" if want_pass else "SAFETY_VIOLATION",
                                "outcome": rep.outcome.value,
                                "violated_property": rep.violated_property,
                                "distinct_states": rep.results[0].distinct_states if rep.results else None,
                                "runtime_seconds": round(rep.runtime_seconds, 2), "ok": ok})
                print(f"  {'ok ' if ok else 'BAD'} {hw:32s} {fm:12s} "
                      f"expected {'PASS' if want_pass else 'SAFETY_VIOLATION':38s} got {rep.outcome.value}")
    print("ALL EXPECTED OUTCOMES CONFIRMED" if not failures else f"{failures} MISMATCH(ES)")
    if args.json:
        from datetime import datetime, timezone
        from .benchmark import sha256_file
        from .paths import TLA_TOOLS_JAR
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps({
            "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "tla2tools_sha256": sha256_file(TLA_TOOLS_JAR) if TLA_TOOLS_JAR.exists() else None,
            "trusted_hashes": {n: load_benchmark(n).trusted_hashes() for n in names},
            "mismatches": failures, "records": records}, indent=2, default=str))
    return 0 if not failures else 1


def cmd_prompt(args: argparse.Namespace) -> int:
    from .generation.prompt_builder import PromptBuilder
    b = load_benchmark(args.benchmark)
    pb = PromptBuilder(b, args.fault_model, load_fault_models()[args.fault_model])
    for m in pb.initial_messages():
        print(f"===== {m.role.upper()} =====\n{m.content}\n")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    from .experiments.runner import ExperimentRunner
    r = ExperimentRunner(args.experiment, limit=args.limit, parallel=args.parallel,
                         allow_dirty=args.allow_dirty)
    r.run()
    return 0


def cmd_analyze(args: argparse.Namespace) -> int:
    from .experiments.analysis import analyze
    paths = analyze(args.experiment)
    for k, p in paths.items():
        print(f"{k:16s} {p}")
    print(Path(paths["report"]).read_text())
    return 0


def cmd_manifest(args: argparse.Namespace) -> int:
    from .verification.invariant_validator import MANIFEST, check_trusted_files, write_manifest
    benches = [load_benchmark(n) for n in list_benchmarks()]
    if args.update:
        write_manifest(benches)
        print(f"updated {MANIFEST}")
        return 0
    bad = 0
    for b in benches:
        try:
            check_trusted_files(b)
            print(f"ok   {b.name}")
        except Exception as exc:  # noqa: BLE001
            bad += 1
            print(f"FAIL {b.name}: {exc}")
    return 1 if bad else 0


def cmd_smoke(args: argparse.Namespace) -> int:
    """One real request per model: records what the provider actually
    returns. Run this before any paid experiment (research_protocol.md §4)."""
    from datetime import datetime, timezone

    from .benchmark import load_yaml_config
    from .generation.candidate_schema import CandidateValidationError, json_schema, parse_candidate
    from .generation.model_client import ModelInfrastructureError, SamplingParams, make_client
    from .generation.prompt_builder import PromptBuilder
    from .paths import RESULTS_DIR
    b = load_benchmark(args.benchmark)
    spec = load_yaml_config("models.yaml")["models"][args.model]
    exp = load_yaml_config("experiments.yaml")["defaults"]["sampling"]
    fm = (b.raw.get("supported_fault_models") or ["dup_reorder"])[0]
    msgs = PromptBuilder(b, fm, load_fault_models()[fm]).initial_messages()
    rec: dict = {"utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "model": args.model,
                 "configured": {k: v for k, v in spec.items() if k != "pricing"},
                 "prompt_chars": sum(len(m.content) for m in msgs)}
    try:
        client = make_client(spec, b)
        resp = client.complete(msgs, SamplingParams(temperature=float(exp["temperature"]),
                                                    max_tokens=int(exp["max_tokens"]), seed=1),
                               json_schema(b))
        rec.update({"model_id_reported": resp.model_id, "finish_reason": resp.finish_reason,
                    "input_tokens": resp.input_tokens, "output_tokens": resp.output_tokens,
                    "latency_seconds": round(resp.latency_seconds, 2), "infra_retries": resp.infra_retries,
                    "provider_metadata": resp.raw, "response_text": resp.text})
        try:
            cand = parse_candidate(resp.text, b)
            rec["schema_valid"] = True
            if args.verify:
                from .verification.evaluation import CandidateVerifier, training_configs
                rep = CandidateVerifier(b).verify(cand, training_configs(b, fm))
                rec["verification_outcome"] = rep.outcome.value
        except CandidateValidationError as exc:
            rec["schema_valid"] = False
            rec["schema_errors"] = exc.errors
    except ModelInfrastructureError as exc:
        rec["error"] = str(exc)
    out = RESULTS_DIR / "smoke" / f"{args.model}_{rec['utc'].replace(':', '')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rec, indent=2, default=str))
    for k in ("model_id_reported", "finish_reason", "input_tokens", "output_tokens", "schema_valid",
              "verification_outcome", "error"):
        if k in rec:
            print(f"{k:22s} {rec[k]}")
    print(f"recorded -> {out}")
    return 0 if rec.get("schema_valid") else 1


def cmd_confirm(args: argparse.Namespace) -> int:
    from .experiments.confirm import run_confirmatory
    out = run_confirmatory(args.experiment, force=args.force)
    print(f"confirmatory results -> {out}")
    return 0


def cmd_simulate(args: argparse.Namespace) -> int:
    from .simulation.scheduler import simulate_candidate
    b = load_benchmark(args.benchmark)
    cand = load_candidate_file(args.candidate, b)
    res = simulate_candidate(b, cand, args.fault_model, _scale(args.scale), runs=args.runs,
                             seed=args.seed)
    print(json.dumps(res, indent=2, default=str))
    return 0 if res["violations"] == 0 else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="veridist", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("benchmarks", help="list benchmarks and search-space sizes").set_defaults(fn=cmd_benchmarks)

    s = sub.add_parser("schema", help="print the candidate JSON Schema")
    s.add_argument("benchmark")
    s.set_defaults(fn=cmd_schema)

    s = sub.add_parser("compile", help="compile a candidate JSON file to TLA+")
    s.add_argument("candidate")
    s.add_argument("--benchmark", "-b", default="mutual_exclusion")
    s.set_defaults(fn=cmd_compile)

    s = sub.add_parser("verify", help="verify a candidate with TLC")
    s.add_argument("candidate")
    s.add_argument("--benchmark", "-b", default="mutual_exclusion")
    s.add_argument("--fault-model", "-f", default="dup_reorder")
    s.add_argument("--scale", help="e.g. N=3,MaxReq=2 (default: training scale)")
    s.add_argument("--held-out", action="store_true", help="also run held-out configurations")
    s.add_argument("--all", action="store_true", help="do not stop at the first failing config")
    s.add_argument("--trace", action="store_true", help="print the structured counterexample")
    s.add_argument("--timeout", type=float, default=300)
    s.add_argument("--keep", help="copy TLC work directories here")
    s.add_argument("--json", help="write the full report as JSON")
    s.set_defaults(fn=cmd_verify)

    s = sub.add_parser("validate", help="check reference/defective variants against expected outcomes")
    s.add_argument("benchmark", nargs="?")
    s.add_argument("--timeout", type=float, default=300)
    s.add_argument("--json", help="write all validation records to this file")
    s.set_defaults(fn=cmd_validate)

    s = sub.add_parser("prompt", help="print the initial generation prompt (dry run)")
    s.add_argument("benchmark")
    s.add_argument("--fault-model", "-f", default="dup_reorder")
    s.set_defaults(fn=cmd_prompt)

    s = sub.add_parser("run", help="run (or resume) an experiment from configs/experiments.yaml")
    s.add_argument("experiment")
    s.add_argument("--limit", type=int)
    s.add_argument("--parallel", type=int)
    s.add_argument("--allow-dirty", action="store_true",
                   help="run from a working tree with uncommitted changes (recorded in provenance)")
    s.set_defaults(fn=cmd_run)

    s = sub.add_parser("analyze", help="metrics, statistics, figures and report for an experiment")
    s.add_argument("experiment")
    s.set_defaults(fn=cmd_analyze)

    s = sub.add_parser("manifest", help="check (or --update) hashes of trusted files")
    s.add_argument("--update", action="store_true")
    s.set_defaults(fn=cmd_manifest)

    s = sub.add_parser("smoke", help="one real API request: record model id, finish reason, usage, schema validity")
    s.add_argument("model")
    s.add_argument("--benchmark", "-b", default="mutual_exclusion")
    s.add_argument("--verify", action="store_true", help="also verify the returned candidate with TLC")
    s.set_defaults(fn=cmd_smoke)

    s = sub.add_parser("confirm", help="evaluate selected candidates on the CONFIRMATORY tier (once)")
    s.add_argument("experiment")
    s.add_argument("--force", action="store_true", help="recompute even if results exist (logged)")
    s.set_defaults(fn=cmd_confirm)

    s = sub.add_parser("simulate", help="discrete-event simulation of a candidate (not a proof)")
    s.add_argument("candidate")
    s.add_argument("--benchmark", "-b", default="mutual_exclusion")
    s.add_argument("--fault-model", "-f", default="dup_reorder")
    s.add_argument("--scale")
    s.add_argument("--runs", type=int, default=200)
    s.add_argument("--seed", type=int, default=0)
    s.set_defaults(fn=cmd_simulate)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.fn(args) or 0)


if __name__ == "__main__":
    sys.exit(main())
