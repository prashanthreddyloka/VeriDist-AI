"""Experimental strategies S0-S3 (re-exported for the experiment layer)."""

from ..refinement.repair_engine import STRATEGIES, FeedbackStrategy, get_strategy

STRATEGY_LABELS = {
    "S0": "S0 Independent sampling",
    "SH": "SH History only (control)",
    "S1": "S1 Generic feedback",
    "S2": "S2 Raw counterexample",
    "S3": "S3 Structured counterexample",
}

__all__ = ["STRATEGIES", "STRATEGY_LABELS", "FeedbackStrategy", "get_strategy"]
