"""The generate -> validate -> compile -> verify -> feedback loop.

One *run* is a single attempt by one model with one strategy to solve one
benchmark under one fault model, with a fixed budget of candidate attempts.
The controller records every attempt (including schema errors and
duplicates), stops at the first candidate that passes all training
configurations, and then evaluates that candidate on the held-out
configurations. Held-out results are never fed back.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

from ..benchmark import Benchmark, VerificationConfig
from ..generation.model_client import Message, ModelClient, ModelInfrastructureError, ReplayClient
from ..generation.prompt_builder import PromptBuilder
from ..generation.protocol_generator import ProtocolGenerator
from ..verification.evaluation import CandidateReport, CandidateVerifier
from ..verification.trace_parser import Outcome
from .repair_engine import FeedbackStrategy
from .trace_formatter import failure_signature, structured_steps


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def derive_seed(*parts: Any) -> int:
    h = hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()
    return int(h[:8], 16)


@dataclass
class AttemptRecord:
    run_id: str
    attempt: int
    timestamp: str
    model_id: str
    strategy: str
    seed: int
    prompt_sha: str
    response_text: str
    input_tokens: int
    output_tokens: int
    latency_seconds: float
    infra_retries: int
    schema_valid: bool
    schema_errors: list[str] | None
    candidate: dict[str, Any] | None
    fingerprint: str | None
    duplicate_of_attempt: int | None
    outcome: str
    violated_property: str | None
    failing_config: str | None
    verification_runtime_seconds: float
    states_generated: int | None
    distinct_states: int | None
    failure_signature: str | None
    verification: dict[str, Any] | None = None
    # Prompt-size accounting (H2 / confound control) and response metadata.
    prompt_chars: int = 0
    prompt_messages: int = 0
    feedback_chars: int = 0
    finish_reason: str | None = None
    truncated: bool = False

    def to_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


@dataclass
class RunResult:
    run_id: str
    status: str                     # VERIFIED | BUDGET_EXHAUSTED | INFRA_FAILURE
    attempts: list[AttemptRecord]
    selected_attempt: int | None
    selected_candidate: dict[str, Any] | None
    held_out: list[dict[str, Any]] = field(default_factory=list)
    held_out_pass: bool | None = None
    infra_error: str | None = None
    wallclock_seconds: float = 0.0


class SearchController:
    def __init__(self, benchmark: Benchmark, client: ModelClient, generator: ProtocolGenerator,
                 verifier: CandidateVerifier, builder: PromptBuilder, strategy: FeedbackStrategy,
                 training: list[VerificationConfig], held_out: list[VerificationConfig],
                 budget: int = 10, history_window: int = 4, raw_trace_chars: int = 12000,
                 prompt_store: Callable[[list[Message]], str] | None = None,
                 feedback_char_budget: int | None = None):
        self.benchmark = benchmark
        self.client = client
        self.generator = generator
        self.verifier = verifier
        self.builder = builder
        self.strategy = strategy
        self.training = training
        self.held_out = held_out
        self.budget = budget
        self.history_window = history_window
        self.raw_trace_chars = raw_trace_chars
        self.feedback_char_budget = feedback_char_budget
        self.prompt_store = prompt_store or (lambda msgs: hashlib.sha256(
            json.dumps([m.__dict__ for m in msgs]).encode()).hexdigest()[:16])

    def _messages(self, initial: list[Message], history: list[tuple[Message, Message]]) -> list[Message]:
        if not self.strategy.uses_history:
            return list(initial)
        window = history[-self.history_window:] if self.history_window > 0 else []
        msgs = list(initial)
        for assistant, feedback in window:
            msgs.extend([assistant, feedback])
        return msgs

    def run(self, run_id: str, run_seed: int) -> RunResult:
        t0 = time.monotonic()
        initial = self.builder.initial_messages()
        history: list[tuple[Message, Message]] = []
        attempts: list[AttemptRecord] = []
        seen: dict[str, int] = {}
        reports: dict[str, CandidateReport] = {}

        for attempt in range(self.budget):
            msgs = self._messages(initial, history)
            prompt_sha = self.prompt_store(msgs)
            seed = derive_seed(run_seed, attempt)
            if isinstance(self.client, ReplayClient):
                self.client.key = (run_id, attempt)
            try:
                gen = self.generator.generate(msgs, protocol_id=f"{run_id}-a{attempt}", seed=seed)
            except ModelInfrastructureError as exc:
                return RunResult(run_id, "INFRA_FAILURE", attempts, None, None,
                                 infra_error=str(exc), wallclock_seconds=time.monotonic() - t0)
            resp = gen.response
            truncated = (resp.finish_reason or "").lower() in ("length", "max_tokens", "max_output_tokens")
            base = dict(run_id=run_id, attempt=attempt, timestamp=_now(), model_id=resp.model_id,
                        strategy=self.strategy.id, seed=seed, prompt_sha=prompt_sha,
                        response_text=resp.text, input_tokens=resp.input_tokens,
                        output_tokens=resp.output_tokens, latency_seconds=round(resp.latency_seconds, 3),
                        infra_retries=resp.infra_retries,
                        prompt_chars=sum(len(m.content) for m in msgs), prompt_messages=len(msgs),
                        feedback_chars=len(msgs[-1].content) if len(msgs) > len(initial) else 0,
                        finish_reason=resp.finish_reason, truncated=truncated)

            if gen.candidate is None:
                # A response cut off by the token limit is not a design error:
                # it is recorded as its own category.
                cat = Outcome.TRUNCATED if truncated else Outcome.SCHEMA_ERROR
                rec = AttemptRecord(**base, schema_valid=False, schema_errors=gen.schema_errors,
                                    candidate=None, fingerprint=None, duplicate_of_attempt=None,
                                    outcome=cat.value, violated_property=None,
                                    failing_config=None, verification_runtime_seconds=0.0,
                                    states_generated=None, distinct_states=None,
                                    failure_signature=failure_signature(cat.value, None, []))
                attempts.append(rec)
                fb = self.strategy.feedback(self.builder, None, gen.schema_errors, self.raw_trace_chars,
                                            self.feedback_char_budget)
                if fb is not None:
                    history.append((Message("assistant", resp.text), fb))
                continue

            cand = gen.candidate
            fp = cand.fingerprint()
            dup = seen.get(fp)
            if fp in reports:
                # Verification is deterministic: reuse the report of an identical
                # candidate (recorded as a duplicate; it still consumes budget).
                report = reports[fp]
            else:
                report = self.verifier.verify(cand, self.training)
                reports[fp] = report
            seen.setdefault(fp, attempt)
            if hasattr(self.client, "observe"):
                # non-LLM search baselines receive the structured report directly
                self.client.observe(cand.model_dump(), report)
            failing = report.failing()
            run = failing.failing_run() if failing else None
            sig = None if report.passed else failure_signature(
                report.outcome.value, report.violated_property, run.trace if run else [])
            rec = AttemptRecord(
                **base, schema_valid=True, schema_errors=None, candidate=cand.model_dump(),
                fingerprint=fp, duplicate_of_attempt=dup, outcome=report.outcome.value,
                violated_property=report.violated_property, failing_config=report.failing_config,
                verification_runtime_seconds=round(report.runtime_seconds if dup is None else 0.0, 3),
                states_generated=sum((r.states_generated or 0) for r in report.results),
                distinct_states=sum((r.distinct_states or 0) for r in report.results),
                failure_signature=sig, verification=report.to_dict(include_raw=True))
            attempts.append(rec)

            if report.outcome in (Outcome.TOOL_ERROR,):
                # Infrastructure failure of the verifier: do not count as model failure.
                return RunResult(run_id, "INFRA_FAILURE", attempts, None, None,
                                 infra_error=report.error_text[:2000],
                                 wallclock_seconds=time.monotonic() - t0)

            if report.passed:
                held = self.verifier.verify(cand, self.held_out, stop_on_failure=False) \
                    if self.held_out else None
                held_rows = [r.to_dict(include_raw=True) for r in held.results] if held else []
                return RunResult(run_id, "VERIFIED", attempts, attempt, cand.model_dump(),
                                 held_out=held_rows,
                                 held_out_pass=(held.passed if held else None),
                                 wallclock_seconds=time.monotonic() - t0)

            fb = self.strategy.feedback(self.builder, report, None, self.raw_trace_chars,
                                        self.feedback_char_budget)
            if fb is not None:
                history.append((Message("assistant", resp.text), fb))

        return RunResult(run_id, "BUDGET_EXHAUSTED", attempts, None, None,
                         wallclock_seconds=time.monotonic() - t0)


def counterexample_record(rec: AttemptRecord,
                          message_sources: dict[str, str] | None = None) -> dict[str, Any] | None:
    """Flatten a failing attempt into a counterexample-dataset row."""
    if rec.verification is None or rec.outcome in ("PASS", "SCHEMA_ERROR"):
        return None
    failing = next((r for r in rec.verification["results"] if r["outcome"] != "PASS"), None)
    if failing is None:
        return None
    run = failing.get("witness_run") if rec.outcome == "VACUOUS" else failing.get("safety_run")
    from ..verification.trace_parser import TraceStep
    trace = [TraceStep(**s) for s in (run or {}).get("trace", [])]
    return {
        "run_id": rec.run_id, "attempt": rec.attempt, "fingerprint": rec.fingerprint,
        "outcome": rec.outcome, "violated_property": rec.violated_property,
        "config": failing["config"], "failure_signature": rec.failure_signature,
        "trace_length": len(trace), "actions": [s.action for s in trace[1:]],
        "steps": structured_steps(trace, message_sources), "raw_trace_text": (run or {}).get("raw_trace_text", ""),
        "candidate": rec.candidate,
    }
