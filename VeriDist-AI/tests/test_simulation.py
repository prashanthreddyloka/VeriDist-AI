"""Differential testing: the SimPy simulator (independent Python semantics)
must agree with TLC on the reference and defective protocols."""

import pytest

from veridist.benchmark import load_benchmark
from veridist.generation.candidate_schema import load_candidate_file
from veridist.simulation.scheduler import simulate_candidate


def cand(bench, kind, name):
    b = load_benchmark(bench)
    return b, load_candidate_file(b.directory / kind / f"{name}.json", b)


@pytest.mark.parametrize("bench,ref,fms", [
    ("mutual_exclusion", "request_id_coordinator", ["normal", "duplication", "dup_reorder"]),
    ("reliable_delivery", "persistent_dedup", ["normal", "dup_reorder", "crash_dup", "lossy_dup"]),
])
def test_reference_never_violates_in_simulation(bench, ref, fms):
    b, c = cand(bench, "reference", ref)
    for fm in fms:
        r = simulate_candidate(b, c, fm, runs=60, seed=3)
        assert r["violations"] == 0 and r["stuck_runs"] == 0, (fm, r)
        assert r["witness_reached_runs"] == 60


@pytest.mark.parametrize("bench,name,fm,prop", [
    ("mutual_exclusion", "no_owner_check", "normal", "MutualExclusion"),
    ("mutual_exclusion", "stale_release_by_process", "dup_reorder", "ReleaseIntegrity"),
    ("mutual_exclusion", "anonymous_grants", "duplication", "RequestIntegrity"),
    ("reliable_delivery", "no_dedup", "normal", "NoDuplicateEffects"),
    ("reliable_delivery", "stale_ack_advances", "normal", "AckIntegrity"),
    ("reliable_delivery", "volatile_dedup_only", "crash_dup", "NoDuplicateEffects"),
])
def test_defects_are_found_by_simulation(bench, name, fm, prop):
    b, c = cand(bench, "defective", name)
    r = simulate_candidate(b, c, fm, runs=300, seed=1)
    assert r["violations_by_property"].get(prop, 0) > 0, r


def test_progress_defects_get_stuck_in_simulation():
    b, c = cand("mutual_exclusion", "defective", "never_releases")
    assert simulate_candidate(b, c, "normal", runs=20)["stuck_runs"] == 20


def test_simulation_is_reproducible():
    b, c = cand("mutual_exclusion", "defective", "stale_release_by_process")
    a = simulate_candidate(b, c, "dup_reorder", runs=50, seed=7)
    d = simulate_candidate(b, c, "dup_reorder", runs=50, seed=7)
    assert a == d
