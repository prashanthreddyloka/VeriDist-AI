"""TLC output classification, value parsing and counterexample formatting."""

from veridist.refinement.trace_formatter import (eval_path, failure_signature, format_structured,
                                                 structured_steps, truncate_middle)
from veridist.verification.trace_parser import (Outcome, TraceStep, action_name_from_location,
                                                classify, extract_trace_text, parse_stats,
                                                parse_text_trace, parse_tla_value)

SAMPLE = """TLC2 Version 2.19
Error: Invariant ReleaseIntegrity is violated.
Error: The behavior up to this point is:
State 1: <Initial predicate>
/\\ owner = 0
/\\ pc = <<"idle", "idle">>
/\\ toCoord = <<<<>>, <<>>>>
/\\ issued = {}

State 2: <ClientRequest(1) line 90, col 5 to line 96, col 39 of module Protocol>
/\\ owner = 0
/\\ pc = <<"waiting", "idle">>
/\\ toCoord = << << [type |-> "req", pid |-> 1, rid |-> 1] >>,
   <<>> >>
/\\ issued = {}

8786 states generated, 2715 distinct states found, 0 states left on queue.
The depth of the complete state graph search is 23.
Finished in 00s at (2026-12-09 20:36:44)
"""


def test_classify_invariant():
    outcome, prop, _ = classify(SAMPLE, 12)
    assert outcome is Outcome.SAFETY_VIOLATION and prop == "ReleaseIntegrity"


def test_classify_other_outcomes():
    assert classify("Error: Deadlock reached.\n", 11)[0] is Outcome.DEADLOCK
    ok = "Model checking completed. No error has been found.\n"
    assert classify(ok, 0)[0] is Outcome.PASS
    assert classify("***Parse Error***\n", 255)[0] is Outcome.SYNTAX_ERROR
    assert classify("Error: Temporal properties were violated.\n", 13)[0] is Outcome.LIVENESS_VIOLATION
    assert classify("java.lang.OutOfMemoryError", 1)[0] is Outcome.TOOL_ERROR
    # Exit code 0 without the success message is NOT a pass.
    assert classify("Starting...\n", 0)[0] is Outcome.TOOL_ERROR


def test_stats():
    assert parse_stats(SAMPLE) == (8786, 2715, 23)


def test_value_parser():
    v = parse_tla_value('<< [type |-> "req", pid |-> 1, rid |-> 2], <<>> >>')
    assert v == [{"type": "req", "pid": 1, "rid": 2}, []]
    assert parse_tla_value("{<<1, 2>>, <<2, 1>>}") == {"__set__": [[1, 2], [2, 1]]}
    assert parse_tla_value("TRUE") is True
    assert parse_tla_value('(1 :> "a" @@ 2 :> "b")')["__fn__"] == {"1": "a", "2": "b"}


def test_text_trace():
    raw = extract_trace_text(SAMPLE)
    assert raw.startswith("Error: Invariant")
    steps = parse_text_trace(raw)
    assert [s.action for s in steps] == ["Init", "ClientRequest"]
    assert steps[1].state["pc"] == ["waiting", "idle"]
    assert steps[1].state["toCoord"][0][0]["rid"] == 1


def test_action_name_from_location():
    spec = "line1\n    \\/ \\E p : CoordOnRequest(p, i)\n"
    loc = {"beginLine": 2, "beginColumn": 5, "endLine": 2, "endColumn": 40}
    assert action_name_from_location(loc, spec, "Next") == "CoordOnRequest"
    assert action_name_from_location(loc, spec, "ClientExit") == "ClientExit"


def _trace():
    return [
        TraceStep(1, "Init", None, {}, {"owner": 0, "toCoord": [[{"type": "rel", "pid": 1, "rid": 1}], []]}),
        TraceStep(2, "CoordOnRelease", None, {"p": 1, "i": 1, "dup": True},
                  {"owner": 0, "toCoord": [[{"type": "rel", "pid": 1, "rid": 1}], []]}),
        TraceStep(3, "CoordOnRelease", None, {"p": 1, "i": 1, "dup": False},
                  {"owner": 0, "toCoord": [[], []]}),
    ]


def test_structured_format_shows_message_and_changes():
    text = format_structured(_trace(), message_sources={"CoordOnRelease": "toCoord[p][i]"})
    assert "1. Init:" in text
    assert 'handling m = [type |-> "rel", pid |-> 1, rid |-> 1]' in text
    assert "duplicated" in text
    assert "toCoord[1]" in text
    steps = structured_steps(_trace())
    assert steps[1]["changes"] == []


def test_eval_path():
    st = {"toCoord": [[{"a": 1}], [{"a": 2}, {"a": 3}]]}
    assert eval_path("toCoord[p][i]", st, {"p": 2, "i": 2}) == {"a": 3}
    assert eval_path("toCoord[p][i]", st, {"p": 3, "i": 1}) is None


def test_failure_signature_depends_on_actions_only():
    t = _trace()
    a = failure_signature("SAFETY_VIOLATION", "X", t)
    b = failure_signature("SAFETY_VIOLATION", "X", t)
    c = failure_signature("SAFETY_VIOLATION", "Y", t)
    assert a == b != c


def test_truncate_middle():
    s = "x" * 50_000
    out = truncate_middle(s, 1000)
    assert len(out) < 1200 and "characters omitted" in out
    assert truncate_middle("short", 1000) == "short"
