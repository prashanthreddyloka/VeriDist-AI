------------------------------ MODULE Properties ------------------------------
(***************************************************************************)
(* TRUSTED correctness properties for Benchmark 1 (mutual exclusion).      *)
(* This module is copied verbatim into every verification work directory   *)
(* and its SHA-256 hash is checked before every TLC run. Models can read   *)
(* these definitions in prompts but can never change them.                 *)
(***************************************************************************)
EXTENDS Protocol

\* Every state variable has a value of the expected type.
TypeOK ==
    /\ pc \in [Procs -> {"idle", "waiting", "CS"}]
    /\ reqId \in [Procs -> 0..MaxReq]
    /\ owner \in Procs \cup {None}
    /\ ownerReq \in 0..MaxReq
    /\ served \in [Procs -> 0..MaxReq]
    /\ \A p \in Procs : \A i \in DOMAIN toCoord[p] : toCoord[p][i] \in Msgs
    /\ \A p \in Procs : \A i \in DOMAIN toProc[p]  : toProc[p][i]  \in Msgs
    /\ dupLeft \in 0..DupBudget
    /\ lossLeft \in 0..LossBudget
    \* Channel bound assumed by the action quantifiers in Protocol.tla.
    /\ \A p \in Procs : DOMAIN toCoord[p] \subseteq ChanIdx /\ DOMAIN toProc[p] \subseteq ChanIdx

\* Safety: at most one client is in its critical section.
MutualExclusion ==
    Cardinality({p \in Procs : pc[p] = "CS"}) <= 1

\* Safety: a client in its critical section holds a grant that the
\* coordinator issued for that client's *current* request.
RequestIntegrity ==
    \A p \in Procs : pc[p] = "CS" => <<p, reqId[p]>> \in issued

\* Safety: a release never cleared a lock held under a different
\* (process, request) identity than the one being released.
ReleaseIntegrity == ~staleClear

\* Non-vacuity witness. This is checked as an invariant that is EXPECTED to
\* be violated: a protocol in which no client can ever enter its critical
\* section trivially satisfies every safety property above.
NoClientEverInCS == \A p \in Procs : pc[p] # "CS"

\* ---------------------------------------------------------------------
\* Liveness (universal progress), checked under an explicit fairness
\* assumption in verification profile v2.
\*
\* Fairness: weak fairness of the protocol steps (ProtocolNext; never of faults), i.e. the
\* system never stops while some step (a client action or the delivery of
\* a deliverable message) is possible. This is sufficient here because the
\* model has no cycles of non-stuttering steps: every message is consumed
\* on delivery and all sends, duplications and losses are bounded, so every
\* fair behaviour reaches a state with no enabled non-stuttering step.
\* Message loss is never forced by fairness (losses are an adversary's
\* choice, bounded by LossBudget).
Fairness == WF_vars(ProtocolNext)
FairSpec == Spec /\ Fairness

\* Every waiting client eventually enters its critical section, unless a
\* message was lost in that execution (no retransmission exists).
EveryRequestServed ==
    \A p \in Procs : (pc[p] = "waiting") ~> (pc[p] = "CS" \/ LossOccurred)
\* ---------------------------------------------------------------------
\* Progress (deadlock freedom) as a state invariant, version 2. Every
\* reachable state is terminated, excused (see ProgressExcused in
\* Protocol.tla), or has an enabled PROTOCOL step. TLC's built-in deadlock
\* check is not sufficient on its own, because an enabled fault step (a loss
\* or a crash) counts as a successor and would hide a stuck protocol.
ProgressPossible == ProgressExcused \/ ENABLED <<ProtocolNext>>_vars
=============================================================================
