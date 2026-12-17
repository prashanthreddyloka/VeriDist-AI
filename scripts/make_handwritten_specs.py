"""Produce benchmarks/*/baseline.tla and faulty.tla.

The handler bodies below are written by hand, directly in TLA+, and NOT via
the vocabulary or the compiler. They are spliced into the trusted template so
that environment, fault model and ghost variables are identical. Comparing
these specifications with the compiled reference candidates (same outcome,
same number of distinct states) is an independent check of the compiler.

Run from the repository root:  python scripts/make_handwritten_specs.py
"""

import re


def make_mutual_exclusion():
    import re

    s = open("benchmarks/mutual_exclusion/template.tla").read()
    base = {
        "on_request": """IF m.rid <= served[m.pid]
                   THEN UNCHANGED <<owner, ownerReq, served, toProc>>   \\* stale: discard
                   ELSE /\\ owner = None                                  \\* wait until free
                        /\\ owner'    = m.pid
                        /\\ ownerReq' = m.rid
                        /\\ served'   = [served EXCEPT ![m.pid] = m.rid]
                        /\\ toProc'   = [toProc EXCEPT ![m.pid] = Append(@, Grant(m.pid, m.rid))]""",
        "on_release": """IF owner = m.pid /\\ ownerReq = m.rid
                   THEN /\\ owner' = None
                        /\\ ownerReq' = 0
                        /\\ UNCHANGED <<served, toProc>>
                   ELSE UNCHANGED <<owner, ownerReq, served, toProc>>""",
        "on_grant": """IF pc[p] = "waiting" /\\ m.rid = reqId[p]
                   THEN pc' = [pc EXCEPT ![p] = "CS"]
                   ELSE UNCHANGED pc""",
    }
    faulty = dict(base)
    faulty["on_release"] = """IF owner = m.pid                          \\* BUG: ignores request id
                   THEN /\\ owner' = None
                        /\\ ownerReq' = 0
                        /\\ UNCHANGED <<served, toProc>>
                   ELSE UNCHANGED <<owner, ownerReq, served, toProc>>"""
    notes = {
        "baseline.tla": "(* HAND-WRITTEN REFERENCE SPECIFICATION (baseline.tla). Handlers written\n   directly in TLA+, not produced by the compiler; used to cross-check the\n   compiler (identical distinct-state counts are expected). *)\n",
        "faulty.tla": "(* HAND-WRITTEN DEFECTIVE SPECIFICATION (faulty.tla): stale-release bug.\n   Expected: ReleaseIntegrity violated under dup_reorder. *)\n",
    }
    for name, h in (("baseline.tla", base), ("faulty.tla", faulty)):
        t = s
        for k, v in h.items():
            t = t.replace(f"(*@HANDLER {k}@*)", "(" + v + ")")
        assert not re.search(r"\(\*@HANDLER [a-z_]+@\*\)", t)
        t = t.replace("EXTENDS Naturals", notes[name] + "EXTENDS Naturals", 1)
        open("benchmarks/mutual_exclusion/" + name, "w").write(t)


def make_reliable_delivery():
    s = open("benchmarks/reliable_delivery/template.tla").read()
    on_ack = """IF m.id = next
                   THEN next' = next + 1
                   ELSE UNCHANGED next"""
    base = {
        "on_data": """IF m.id \\in seenP
                   THEN /\\ toS' = Append(toS, Ack(m.id))           \\* duplicate: re-ack only
                        /\\ UNCHANGED <<expected, seenV, seenP, applyCount>>
                   ELSE /\\ applyCount' = [applyCount EXCEPT ![m.id] = @ + 1]
                        /\\ seenP' = seenP \\cup {m.id}
                        /\\ toS' = Append(toS, Ack(m.id))
                        /\\ UNCHANGED <<expected, seenV>>""",
        "on_ack": on_ack,
    }
    faulty = {
        "on_data": """IF m.id \\in seenV                                     \\* BUG: volatile dedup
                   THEN /\\ toS' = Append(toS, Ack(m.id))
                        /\\ UNCHANGED <<expected, seenV, seenP, applyCount>>
                   ELSE /\\ applyCount' = [applyCount EXCEPT ![m.id] = @ + 1]
                        /\\ seenV' = seenV \\cup {m.id}
                        /\\ toS' = Append(toS, Ack(m.id))
                        /\\ UNCHANGED <<expected, seenP>>""",
        "on_ack": on_ack,
    }
    notes = {
        "baseline.tla": "(* HAND-WRITTEN REFERENCE SPECIFICATION (baseline.tla): persistent dedup.\n   Handlers written directly in TLA+, not by the compiler. *)\n",
        "faulty.tla": "(* HAND-WRITTEN DEFECTIVE SPECIFICATION (faulty.tla): volatile dedup.\n   Expected: NoDuplicateEffects violated under crash_dup. *)\n",
    }
    for name, h in (("baseline.tla", base), ("faulty.tla", faulty)):
        t = s
        for k, v in h.items():
            t = t.replace(f"(*@HANDLER {k}@*)", "(" + v + ")")
        assert not re.search(r"\(\*@HANDLER [a-z_]+@\*\)", t)
        t = t.replace("EXTENDS Naturals", notes[name] + "EXTENDS Naturals", 1)
        open("benchmarks/reliable_delivery/" + name, "w").write(t)


def make_consensus():
    s = open("benchmarks/consensus/template.tla").read()
    prep = """IF m.bal > maxBal[a]
                   THEN /\\ maxBal' = [maxBal EXCEPT ![a] = m.bal]
                        /\\ msgs' = msgs \\cup {Promise1b(a, m.bal, maxVBal[a], maxVal[a])}
                   ELSE UNCHANGED <<maxBal, msgs>>"""
    acc = """IF m.bal >= maxBal[a]
                   THEN /\\ maxBal'  = [maxBal  EXCEPT ![a] = m.bal]
                        /\\ maxVBal' = [maxVBal EXCEPT ![a] = m.bal]
                        /\\ maxVal'  = [maxVal  EXCEPT ![a] = m.val]
                        /\\ msgs' = msgs \\cup {Accepted2b(a, m.bal, m.val)}
                   ELSE UNCHANGED <<maxBal, maxVBal, maxVal, msgs>>"""
    base = {
        "on_prepare": prep,
        "on_accept": acc,
        "on_promises": """2 * Cardinality(S) > NAcc
                   /\\ msgs' = msgs \\cup {Accept2a(b, HighestReported(m, b))}""",
    }
    faulty = dict(base)
    faulty["on_promises"] = """/\\ 2 * Cardinality(S) > NAcc
                   \\* BUG: ignores reported values\n               /\\ msgs' = msgs \\cup {Accept2a(b, initVal[b])}"""
    notes = {
        "baseline.tla": "(* HAND-WRITTEN REFERENCE SPECIFICATION (baseline.tla): Paxos-style single decree.\n   Handlers written directly in TLA+, not by the compiler. *)\n",
        "faulty.tla": "(* HAND-WRITTEN DEFECTIVE SPECIFICATION (faulty.tla): proposer ignores reported\n   accepted values. Expected: Agreement violated. *)\n",
    }
    for name, h in (("baseline.tla", base), ("faulty.tla", faulty)):
        t = s
        for k, v in h.items():
            t = t.replace(f"(*@HANDLER {k}@*)", "(" + v + ")")
        assert not re.search(r"\(\*@HANDLER [a-z_]+@\*\)", t)
        t = t.replace("EXTENDS Naturals", notes[name] + "EXTENDS Naturals", 1)
        open("benchmarks/consensus/" + name, "w").write(t)


if __name__ == "__main__":
    make_mutual_exclusion()
    make_reliable_delivery()
    make_consensus()
    print("wrote baseline.tla and faulty.tla for all benchmarks")
