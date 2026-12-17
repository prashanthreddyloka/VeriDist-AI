"""Candidate schema validation and deterministic compilation to TLA+."""

import copy
import json

import pytest

from veridist.benchmark import list_benchmarks, load_benchmark
from veridist.generation.candidate_schema import (CandidateValidationError, json_schema,
                                                  load_candidate_file, parse_candidate)
from veridist.verification.invariant_validator import IntegrityError, check_compiled_spec
from veridist.verification.tla_compiler import SLOT, compile_candidate

ALL = list_benchmarks()


def reference(name):
    b = load_benchmark(name)
    path = next((b.directory / "reference").glob("*.json"))
    return b, json.loads(path.read_text())


@pytest.mark.parametrize("name", ALL)
def test_reference_compiles_and_fills_every_slot(name):
    b, data = reference(name)
    cand = parse_candidate(data, b)
    spec = compile_candidate(cand, b)
    assert not SLOT.search(spec), "all handler slots must be replaced"
    assert "MODULE Protocol" in spec
    check_compiled_spec(spec, b)


@pytest.mark.parametrize("name", ALL)
def test_compilation_is_deterministic_and_order_independent(name):
    b, data = reference(name)
    shuffled = copy.deepcopy(data)
    shuffled["rules"] = list(reversed(shuffled["rules"]))
    for r in shuffled["rules"]:
        r["effects"] = list(reversed(r["effects"]))
    a = compile_candidate(parse_candidate(data, b), b)
    c = compile_candidate(parse_candidate(shuffled, b), b)
    assert a == c
    assert parse_candidate(data, b).fingerprint() == parse_candidate(shuffled, b).fingerprint()


def test_unknown_identifier_is_rejected():
    b, data = reference("mutual_exclusion")
    data["rules"][0]["effects"].append("owner' = 1")  # attempted TLA+ injection
    with pytest.raises(CandidateValidationError) as exc:
        parse_candidate(data, b)
    assert "unknown identifier" in str(exc.value)


def test_extra_fields_are_rejected():
    b, data = reference("mutual_exclusion")
    data["invariants"] = ["TRUE"]
    with pytest.raises(CandidateValidationError):
        parse_candidate(data, b)
    b, data = reference("mutual_exclusion")
    data["rules"][0]["tla"] = "TRUE"
    with pytest.raises(CandidateValidationError):
        parse_candidate(data, b)


def test_conflicting_effects_are_rejected():
    b, data = reference("mutual_exclusion")
    data["rules"][0]["effects"] = ["send_grant_with_request_id", "send_grant_without_request_id"]
    with pytest.raises(CandidateValidationError) as exc:
        parse_candidate(data, b)
    assert "both write variable" in str(exc.value)


def test_guard_cannot_be_accept_and_wait():
    b, data = reference("mutual_exclusion")
    data["rules"][0]["wait_guards"] = ["request_is_fresh"]
    with pytest.raises(CandidateValidationError):
        parse_candidate(data, b)


def test_missing_and_duplicate_handlers_are_rejected():
    b, data = reference("mutual_exclusion")
    data["rules"] = data["rules"][:2]
    with pytest.raises(CandidateValidationError) as exc:
        parse_candidate(data, b)
    assert "missing rule" in str(exc.value)
    b, data = reference("mutual_exclusion")
    data["rules"].append(copy.deepcopy(data["rules"][0]))
    with pytest.raises(CandidateValidationError):
        parse_candidate(data, b)


def test_json_extraction_from_markdown_and_prose():
    b, data = reference("mutual_exclusion")
    text = "Here is my design:\n```json\n" + json.dumps(data) + "\n```\nThanks"
    assert parse_candidate(text, b).fingerprint() == parse_candidate(data, b).fingerprint()
    text2 = "Sure! " + json.dumps(data) + " -- done"
    assert parse_candidate(text2, b).fingerprint() == parse_candidate(data, b).fingerprint()
    with pytest.raises(CandidateValidationError):
        parse_candidate("I cannot do that.", b)


@pytest.mark.parametrize("name", ALL)
def test_json_schema_enumerates_vocabulary(name):
    b = load_benchmark(name)
    schema = json_schema(b)
    assert schema["additionalProperties"] is False
    rules = schema["properties"]["rules"]["items"]["anyOf"]
    assert {r["properties"]["handler"]["const"] for r in rules} == set(b.handlers)


@pytest.mark.parametrize("name", ALL)
def test_every_defective_variant_is_schema_valid(name):
    b = load_benchmark(name)
    for f in (b.directory / "defective").glob("*.json"):
        load_candidate_file(f, b)


def test_tampered_compiled_spec_is_detected():
    b, data = reference("mutual_exclusion")
    spec = compile_candidate(parse_candidate(data, b), b)
    tampered = spec.replace("MutualExclusion", "MutualExclusion") \
        .replace("Init ==\n    /\\ pc       = [p \\in Procs |-> \"idle\"]",
                 "Init ==\n    /\\ pc       = [p \\in Procs |-> \"CS\"]")
    assert tampered != spec
    with pytest.raises(IntegrityError):
        check_compiled_spec(tampered, b)
