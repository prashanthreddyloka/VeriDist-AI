------------------------------- MODULE Protocol -------------------------------
(***************************************************************************)
(* VeriDist AI -- Benchmark 1: coordinator-based distributed mutual        *)
(* exclusion over an unreliable asynchronous network.                      *)
(*                                                                         *)
(* TRUSTED TEMPLATE. Authored by the benchmark author, never by a model.   *)
(* The compiler only substitutes the three handler slots marked            *)
(*      (*@HANDLER <name>@*)                                               *)
(* with deterministic expansions of vocabulary entries listed in           *)
(* vocabulary.yaml. Everything else in this file -- the environment,       *)
(* the network and fault model, the ghost variables used by the safety     *)
(* properties, and the initial state -- is fixed.                          *)
(*                                                                         *)
(* System model (see requirements.md for the prose version):               *)
(*  * N client processes 1..N and one coordinator (node 0).                *)
(*  * Each client issues at most MaxReq requests, numbered 1..MaxReq.      *)
(*  * One channel client->coordinator and one coordinator->client per      *)
(*    client. Channels are FIFO unless Reorder = TRUE.                     *)
(*  * A delivered message may be duplicated (it stays in the channel) up   *)
(*    to DupBudget times in total, and lost up to LossBudget times.        *)
(*  * Nodes do not crash in this benchmark.                                *)
(***************************************************************************)
(* HAND-WRITTEN REFERENCE SPECIFICATION (baseline.tla). Handlers written
   directly in TLA+, not produced by the compiler; used to cross-check the
   compiler (identical distinct-state counts are expected). *)
EXTENDS Naturals, Sequences, FiniteSets

CONSTANTS N, MaxReq, DupBudget, LossBudget, Reorder

Procs == 1..N
None  == 0
ReqIds == 1..MaxReq
\* Every channel holds at most MaxReq requests + MaxReq releases (or MaxReq
\* grants) plus one copy per duplication; ChanIdx is a constant superset of
\* every channel's index set (checked by ChannelBound in Properties.tla), so
\* quantifying over it lets TLC name each action with its parameters.
ChanIdx == 1..(2 * MaxReq + DupBudget)
Msgs  == [type : {"req", "rel", "grant"}, pid : Procs, rid : 0..MaxReq]

VARIABLES
    pc,         \* client control state: "idle" | "waiting" | "CS"
    reqId,      \* client's current (latest) request identifier
    owner,      \* coordinator: process currently holding the lock, or None
    ownerReq,   \* coordinator: request id of the current owner, or 0
    served,     \* coordinator: highest request id granted per process
    toCoord,    \* channel per client, client -> coordinator
    toProc,     \* channel per client, coordinator -> client
    dupLeft,    \* remaining duplication budget (fault model)
    lossLeft,   \* remaining loss budget (fault model)
    issued,     \* GHOST: set of <<p, rid>> for which a grant was issued
    staleClear  \* GHOST: TRUE once a release cleared a lock it did not own

vars == <<pc, reqId, owner, ownerReq, served, toCoord, toProc,
          dupLeft, lossLeft, issued, staleClear>>

-----------------------------------------------------------------------------
(* Network helpers (trusted).                                              *)

RemoveAt(s, i) == SubSeq(s, 1, i - 1) \o SubSeq(s, i + 1, Len(s))

\* Positions in a channel that may be delivered next.
Deliverable(s) == IF Reorder THEN DOMAIN s
                  ELSE IF Len(s) > 0 THEN {1} ELSE {}

\* Consume message i from channel function ch at key k. If dup = TRUE the
\* environment duplicates the delivery: the message is delivered but a copy
\* stays in flight (only while duplication budget remains).
ConsumeFrom(ch, k, i, dup, chOut) ==
    /\ dup => dupLeft > 0
    /\ chOut    = IF dup THEN ch ELSE [ch EXCEPT ![k] = RemoveAt(@, i)]
    /\ dupLeft' = IF dup THEN dupLeft - 1 ELSE dupLeft

Grant(p, r)   == [type |-> "grant", pid |-> p, rid |-> r]
Request(p, r) == [type |-> "req",   pid |-> p, rid |-> r]
Release(p, r) == [type |-> "rel",   pid |-> p, rid |-> r]

-----------------------------------------------------------------------------
Init ==
    /\ pc       = [p \in Procs |-> "idle"]
    /\ reqId    = [p \in Procs |-> 0]
    /\ owner    = None
    /\ ownerReq = 0
    /\ served   = [p \in Procs |-> 0]
    /\ toCoord  = [p \in Procs |-> << >>]
    /\ toProc   = [p \in Procs |-> << >>]
    /\ dupLeft  = DupBudget
    /\ lossLeft = LossBudget
    /\ issued   = {}
    /\ staleClear = FALSE

-----------------------------------------------------------------------------
(* Client environment actions (trusted, not synthesised).                  *)

ClientRequest(p) ==
    /\ pc[p] = "idle"
    /\ reqId[p] < MaxReq
    /\ pc'      = [pc EXCEPT ![p] = "waiting"]
    /\ reqId'   = [reqId EXCEPT ![p] = @ + 1]
    /\ toCoord' = [toCoord EXCEPT ![p] = Append(@, Request(p, reqId[p] + 1))]
    /\ UNCHANGED <<owner, ownerReq, served, toProc, dupLeft, lossLeft,
                   issued, staleClear>>

ClientExit(p) ==
    /\ pc[p] = "CS"
    /\ pc'      = [pc EXCEPT ![p] = "idle"]
    /\ toCoord' = [toCoord EXCEPT ![p] = Append(@, Release(p, reqId[p]))]
    /\ UNCHANGED <<reqId, owner, ownerReq, served, toProc, dupLeft, lossLeft,
                   issued, staleClear>>

-----------------------------------------------------------------------------
(* Synthesised handlers. Each handler receives one message m.              *)
(* A handler has accept guards (if any is false the message is consumed   *)
(* and the reject effects apply), wait guards (if any is false the         *)
(* message is left in the channel and the handler is not enabled), and    *)
(* effects. Variables not written by the chosen effects stay unchanged.    *)

\* Coordinator receives a request. Candidate-writable: owner, ownerReq,
\* served, toProc.
CoordOnRequest(p, i, dup) ==
    /\ i \in Deliverable(toCoord[p])
    /\ toCoord[p][i].type = "req"
    /\ LET m == toCoord[p][i] IN
        /\ ConsumeFrom(toCoord, p, i, dup, toCoord')
        /\ (IF m.rid <= served[m.pid]
                   THEN UNCHANGED <<owner, ownerReq, served, toProc>>   \* stale: discard
                   ELSE /\ owner = None                                  \* wait until free
                        /\ owner'    = m.pid
                        /\ ownerReq' = m.rid
                        /\ served'   = [served EXCEPT ![m.pid] = m.rid]
                        /\ toProc'   = [toProc EXCEPT ![m.pid] = Append(@, Grant(m.pid, m.rid))])
        \* GHOST bookkeeping derived from the transition, never from the
        \* candidate: a grant was issued iff the channel to m.pid grew.
        /\ issued' = IF Len(toProc'[m.pid]) > Len(toProc[m.pid])
                     THEN issued \cup {<<m.pid, m.rid>>} ELSE issued
    /\ UNCHANGED <<pc, reqId, lossLeft, staleClear>>

\* Coordinator receives a release. Candidate-writable: owner, ownerReq,
\* served, toProc.
CoordOnRelease(p, i, dup) ==
    /\ i \in Deliverable(toCoord[p])
    /\ toCoord[p][i].type = "rel"
    /\ LET m == toCoord[p][i] IN
        /\ ConsumeFrom(toCoord, p, i, dup, toCoord')
        /\ (IF owner = m.pid /\ ownerReq = m.rid
                   THEN /\ owner' = None
                        /\ ownerReq' = 0
                        /\ UNCHANGED <<served, toProc>>
                   ELSE UNCHANGED <<owner, ownerReq, served, toProc>>)
        \* GHOST: did this step clear a lock that m does not own?
        /\ staleClear' = (staleClear \/
                            (owner # None /\ owner' = None
                             /\ ~(owner = m.pid /\ ownerReq = m.rid)))
    /\ UNCHANGED <<pc, reqId, lossLeft, issued>>

\* Client p receives a grant. Candidate-writable: pc.
ClientOnGrant(p, i, dup) ==
    /\ i \in Deliverable(toProc[p])
    /\ toProc[p][i].type = "grant"
    /\ LET m == toProc[p][i] IN
        /\ ConsumeFrom(toProc, p, i, dup, toProc')
        /\ (IF pc[p] = "waiting" /\ m.rid = reqId[p]
                   THEN pc' = [pc EXCEPT ![p] = "CS"]
                   ELSE UNCHANGED pc)
    /\ UNCHANGED <<reqId, owner, ownerReq, served, toCoord, lossLeft,
                   issued, staleClear>>

-----------------------------------------------------------------------------
(* Fault: message loss (trusted).                                          *)

LoseToCoord(p, i) ==
    /\ lossLeft > 0
    /\ i \in DOMAIN toCoord[p]
    /\ toCoord'  = [toCoord EXCEPT ![p] = RemoveAt(@, i)]
    /\ lossLeft' = lossLeft - 1
    /\ UNCHANGED <<pc, reqId, owner, ownerReq, served, toProc, dupLeft,
                   issued, staleClear>>

LoseToProc(p, i) ==
    /\ lossLeft > 0
    /\ i \in DOMAIN toProc[p]
    /\ toProc'   = [toProc EXCEPT ![p] = RemoveAt(@, i)]
    /\ lossLeft' = lossLeft - 1
    /\ UNCHANGED <<pc, reqId, owner, ownerReq, served, toCoord, dupLeft,
                   issued, staleClear>>

-----------------------------------------------------------------------------
\* Intended final state: every client finished all its requests. Allowing
\* stuttering here means TLC reports a deadlock only when the protocol gets
\* stuck before that point.
Terminated == \A p \in Procs : pc[p] = "idle" /\ reqId[p] = MaxReq

\* This benchmark has no retransmission, so after a message has been lost
\* the protocol cannot be required to make progress. Instead of disabling
\* deadlock checking under loss (benchmark version 1), version 2 excuses a
\* stuck state only if a loss has actually occurred in that execution. The
\* progress criterion is therefore the same in every fault model: "no
\* execution without message loss gets stuck before Terminated".
LossOccurred == lossLeft < LossBudget

\* Steps of the protocol and its (non-faulty) environment. Fault steps are
\* kept separate so that (a) progress is judged by whether a PROTOCOL step is
\* possible, never by whether a fault could still happen, and (b) fairness
\* assumptions never force a fault (benchmark version 2).
ProtocolNext ==
    \/ \E p \in Procs : ClientRequest(p)
    \/ \E p \in Procs : ClientExit(p)
    \/ \E p \in Procs : \E i \in ChanIdx : \E dup \in BOOLEAN : CoordOnRequest(p, i, dup)
    \/ \E p \in Procs : \E i \in ChanIdx : \E dup \in BOOLEAN : CoordOnRelease(p, i, dup)
    \/ \E p \in Procs : \E i \in ChanIdx : \E dup \in BOOLEAN : ClientOnGrant(p, i, dup)

FaultNext ==
    \/ \E p \in Procs : \E i \in ChanIdx : LoseToCoord(p, i)
    \/ \E p \in Procs : \E i \in ChanIdx : LoseToProc(p, i)

\* A stuck state is acceptable only at termination or after an actual loss.
ProgressExcused == Terminated \/ LossOccurred

Next ==
    \/ ProtocolNext
    \/ FaultNext
    \/ (ProgressExcused /\ UNCHANGED vars)

Spec == Init /\ [][Next]_vars
=============================================================================
