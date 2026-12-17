"""Check the core recorded results without API calls or model-checker runs."""
from collections import Counter
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def read_jsonl(name: str):
    return [json.loads(line) for line in (ROOT / name).read_text(encoding="utf-8").splitlines() if line.strip()]

validation = json.loads((ROOT / "results/processed/benchmark_validation_v2.json").read_text())
assert len(validation["records"]) == 93 and validation["mismatches"] == 0
assert all(record["ok"] for record in validation["records"])
pilot = read_jsonl("results/raw/pilot_ollama_v2/runs.jsonl")
selected = [run for run in pilot if run["status"] == "VERIFIED"]
assert len(pilot) == 20 and sum(run["attempts_used"] for run in pilot) == 36
assert len(selected) == 5 and {run["benchmark"] for run in selected} == {"reliable_delivery"}
assert len({run["selected_fingerprint"] for run in selected}) == 3
assert all(run["held_out_pass"] is False for run in selected)
checks = Counter((check["fault_model"], check["outcome"]) for run in selected for check in run["held_out"])
assert checks[("crash1", "SAFETY_VIOLATION")] == 6 and checks[("crash1", "DEADLOCK")] == 4
assert sum(n for (_, outcome), n in checks.items() if outcome == "PASS") == 20
followup = read_jsonl("results/raw/followup_ollama_v2/runs.jsonl")
assert len(followup) == 7 and all(run["status"] == "BUDGET_EXHAUSTED" for run in followup)
print("Archived evidence checks passed.")
print("Validation:", len(validation["records"]), "records; mismatches:", validation["mismatches"])
print("Pilot:", len(pilot), "runs;", len(selected), "training passes; 3 distinct fingerprints; 0 robust successes")
print("Held-out:", dict(checks))
print("Interrupted follow-up:", len(followup), "runs; 0 verified.")
