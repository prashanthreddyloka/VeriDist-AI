"""Feedback strategies: turning a verification report into the next prompt.

Version 2 arms (each adds exactly one kind of information to the previous):

* S0 - independent sampling: no history, no feedback.
* SH - history only: the previous candidates stay in the conversation and
  the model is told only to propose a different one (no verifier output).
  S0 vs SH isolates the effect of seeing one's own earlier attempts.
* S1 - generic feedback: history + failure category.
* S2 - raw counterexample: S1 + violated property (name and definition) +
  the unmodified TLC counterexample text.
* S3 - structured counterexample: S1 + the SAME property information as S2
  + a normalized transition sequence instead of the raw TLC text.
  S2 vs S3 therefore differs only in the representation of the trace.

Controlled across SH, S1-S3: identical history handling and window, identical
schema-error messages (schema validation is not verifier feedback), and an
optional equal character budget for the counterexample part of S2 and S3
(``feedback_char_budget``).

Version 1 (pilot_random) gave S2 no property information; prompt template
hashes in each experiment manifest identify which version was used.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..generation.model_client import Message
from ..generation.prompt_builder import CATEGORY_DESCRIPTIONS, PromptBuilder, extract_definition
from ..verification.evaluation import CandidateReport
from ..verification.trace_parser import Outcome
from .trace_formatter import format_structured, truncate_middle


@dataclass(frozen=True)
class FeedbackStrategy:
    id: str
    name: str
    uses_history: bool
    template: str | None

    def feedback(self, builder: PromptBuilder, report: CandidateReport | None,
                 schema_errors: list[str] | None, raw_trace_chars: int = 12000,
                 feedback_char_budget: int | None = None) -> Message | None:
        if not self.uses_history:
            return None
        if schema_errors is not None:
            errs = "\n".join(f"- {e}" for e in schema_errors[:20])
            return builder.feedback_message("schema_error.md", {"errors": errs})
        if self.id == "SH":
            return builder.feedback_message("history_only.md", {})
        assert report is not None
        category = report.outcome.value
        values: dict[str, Any] = {
            "category": category,
            "category_description": CATEGORY_DESCRIPTIONS.get(category, ""),
            "config": report.failing_config or "",
        }
        failing = report.failing()
        run = failing.failing_run() if failing else None
        if self.id in ("S2", "S3"):
            values.update(property_information(builder, report))
        budget = feedback_char_budget or raw_trace_chars
        if self.id == "S2":
            raw = run.raw_trace_text if run and run.raw_trace_text else (run.error_text if run else "")
            if report.outcome is Outcome.VACUOUS:
                raw = (f"Invariant {report.violated_property} was NOT violated: TLC explored all "
                       "reachable states and none violates it. (No counterexample exists.)")
            values["raw_trace"] = truncate_middle(raw or "(no trace produced)", budget)
        if self.id == "S3":
            if report.outcome is Outcome.VACUOUS:
                text = ("(no counterexample: TLC explored every reachable state and in none of them "
                        f"does the protocol achieve: {builder.benchmark.witness_meaning})")
            elif run and run.trace:
                text = format_structured(run.trace,
                                         message_sources=builder.benchmark.raw.get("message_sources"))
            else:
                text = "(no trace available) " + (run.error_text[:2000] if run else "")
            values["structured_trace"] = truncate_middle(text, budget)
        assert self.template is not None
        return builder.feedback_message(self.template, values)


def property_information(builder: PromptBuilder, report: CandidateReport) -> dict[str, str]:
    """Name and TLA+ definition of what failed; identical for S2 and S3."""
    b = builder.benchmark
    prop = report.violated_property or "(none)"
    if report.outcome is Outcome.DEADLOCK:
        defs = [extract_definition(b.properties_text, p) for p in b.progress_invariants] or \
            ["\\* No reachable state other than a terminated one may lack a successor step."]
        defs.append(extract_definition(b.template_text, "Terminated"))
        if "ProgressExcused" in b.template_text:
            defs.append(extract_definition(b.template_text, "ProgressExcused"))
        return {"property_name": "Progress (deadlock freedom)", "property_definition": "\n\n".join(defs)}
    if report.outcome is Outcome.LIVENESS_VIOLATION:
        defs = [extract_definition(b.properties_text, p) for p in b.liveness_properties]
        defs.append(extract_definition(b.properties_text, "Fairness"))
        return {"property_name": ", ".join(b.liveness_properties) + " (under the stated fairness)",
                "property_definition": "\n\n".join(defs)}
    if report.outcome is Outcome.VACUOUS:
        return {"property_name": f"Non-vacuity ({prop} must be violated in some reachable state)",
                "property_definition": extract_definition(b.properties_text, prop)}
    return {"property_name": prop, "property_definition": extract_definition(b.properties_text, prop)}


STRATEGIES: dict[str, FeedbackStrategy] = {
    "S0": FeedbackStrategy("S0", "independent_sampling", False, None),
    "SH": FeedbackStrategy("SH", "history_only", True, "history_only.md"),
    "S1": FeedbackStrategy("S1", "generic_feedback", True, "generic_feedback.md"),
    "S2": FeedbackStrategy("S2", "raw_counterexample", True, "raw_counterexample.md"),
    "S3": FeedbackStrategy("S3", "structured_counterexample", True, "structured_counterexample.md"),
}


def get_strategy(sid: str) -> FeedbackStrategy:
    try:
        return STRATEGIES[sid]
    except KeyError as exc:
        raise KeyError(f"unknown strategy {sid!r}; choose from {sorted(STRATEGIES)}") from exc
