import sqlite3

import pytest

from veridist.generation import api_budget as b


def body(model="gpt-6.1-terra"):
    return {"model": model, "messages": [{"role": "user", "content": "hello"}], "max_completion_tokens": 1500}


def test_reservation_persists_and_settles(tmp_path):
    p = tmp_path / "ledger.sqlite3"
    n = b.reserve("gpt-6.1-terra", body(), p)
    b.settle(n, "gpt-6.1-terra", {"prompt_tokens": 100, "completion_tokens": 200}, p)
    with sqlite3.connect(p) as c:
        assert c.execute("select charged from requests").fetchone()[0] == b._charge("gpt-6.1-terra",100,200)


def test_no_usage_keeps_reservation_and_blocks(tmp_path, monkeypatch):
    p = tmp_path / "ledger.sqlite3"
    row = b.reserve("gpt-6.1-terra", body(), p)
    b.settle(row, "gpt-6.1-terra", {}, p)
    with sqlite3.connect(p) as c:
        reserved, charged = c.execute("select reserved,charged from requests").fetchone()
    assert charged is None
    monkeypatch.setattr(b,"LIMIT", reserved)
    with pytest.raises(b.BudgetStopped):
        b.reserve("gpt-6.1-terra", body(), p)


def test_rejects_unapproved_model_and_output_limit(tmp_path):
    p = tmp_path / "ledger.sqlite3"
    with pytest.raises(b.BudgetStopped):
        b.reserve("other", body("other"), p)
    with pytest.raises(b.BudgetStopped):
        b.reserve("gpt-6.1-terra", {**body(), "max_completion_tokens": 2001}, p)
