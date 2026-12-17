"""Persistent conservative spending guard for the two-model exploratory pilot.

Reserve an estimated upper charge before each HTTP request. Unknown usage or
interrupted requests retain the reservation. This is NOT a provider-side cap:
server token accounting and price changes can differ. Use enforced project/key
limits as a separate safeguard. Do not delete the ledger to resume a pilot.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from ..paths import REPO_ROOT

# USD per million standard tokens, checked 2026-12-13. One unit = one microdollar.
RATES = {"gpt-6.1-terra": (1.0, 5.0), "gpt-6-luna": (0.10, 0.50)}
LIMIT = 800_000
LEDGER = REPO_ROOT / ".veridist-openai-budget.sqlite3"


class BudgetStopped(Exception):
    pass


def _charge(model: str, input_tokens: int, output_tokens: int) -> int:
    import math
    i, o = RATES[model]
    # Ignore caching discounts; include 20% headroom for applicable uplifts.
    return math.ceil(1.2 * (i * input_tokens + o * output_tokens))


def reserve(model: str, body: dict, path: Path = LEDGER) -> int:
    if model not in RATES or body.get("model") != model:
        raise BudgetStopped("Unapproved model for budgeted pilot")
    cap = body.get("max_completion_tokens")
    if not isinstance(cap, int) or not 0 < cap <= 2000:
        raise BudgetStopped("Missing or excessive completion token limit")
    # Deliberately overestimate textual tokens with serialized UTF-8 byte count
    # plus substantial framing headroom. Still an estimate, not a billing guarantee.
    input_estimate = len(json.dumps(body, ensure_ascii=False).encode("utf-8")) + 4096
    if input_estimate > 100_000:
        raise BudgetStopped("Oversized input for budgeted pilot")
    amount = _charge(model, input_estimate, cap)
    with sqlite3.connect(path, timeout=10, isolation_level=None) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS requests (id INTEGER PRIMARY KEY, model TEXT, reserved INTEGER, charged INTEGER, input_tokens INTEGER, output_tokens INTEGER)")
        conn.execute("BEGIN IMMEDIATE")
        spent = conn.execute("SELECT COALESCE(SUM(COALESCE(charged,reserved)),0) FROM requests").fetchone()[0]
        if spent + amount > LIMIT:
            conn.rollback()
            raise BudgetStopped(f"Local estimated budget reached: ${spent/1e6:.6f}; next reservation ${amount/1e6:.6f}")
        row = conn.execute("INSERT INTO requests(model,reserved) VALUES (?,?)", (model, amount)).lastrowid
        conn.commit()
    return row


def settle(row: int, model: str, usage: dict, path: Path = LEDGER) -> None:
    # Completion tokens already include reasoning tokens; never add them twice.
    i, o = usage.get("prompt_tokens"), usage.get("completion_tokens")
    if not isinstance(i, int) or not isinstance(o, int) or i < 0 or o < 0:
        return  # unknown usage remains reserved
    with sqlite3.connect(path, timeout=10) as conn:
        conn.execute("UPDATE requests SET charged=?, input_tokens=?, output_tokens=? WHERE id=? AND model=? AND charged IS NULL", (_charge(model, i, o), i, o, row, model))
