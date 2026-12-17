------------------------------ MODULE Properties ------------------------------
(***************************************************************************)
(* TRUSTED correctness properties for Benchmark 3 (consensus).             *)
(***************************************************************************)
EXTENDS Protocol

TypeOK ==
    /\ initVal \in [Ballots -> Values]
    /\ maxBal  \in [Acc -> 0..MaxBallot]
    /\ maxVBal \in [Acc -> 0..MaxBallot]
    /\ maxVal  \in [Acc -> Values \cup {None}]
    /\ proposed \subseteq Ballots

\* Safety: at most one value is ever chosen.
Agreement == Cardinality(Chosen) <= 1

\* Safety: a chosen value is the input of some proposer.
Validity == Chosen \subseteq {initVal[b] : b \in Ballots}

\* Safety: an acceptor only holds an accepted proposal that a proposer
\* actually requested (no fabricated or mixed-up acceptances).
Integrity ==
    \A a \in Acc : maxVBal[a] > 0 => Accept2a(maxVBal[a], maxVal[a]) \in msgs

\* Non-vacuity witness (EXPECTED to be violated): some value can be chosen.
NothingChosen == Chosen = {}

\* ---------------------------------------------------------------------
\* Liveness, verification profile v2: under weak fairness of EVERY action
\* instance (each proposer eventually prepares; every acceptor eventually
\* handles every message that stays deliverable; a proposer eventually acts
\* on every set of promises it has), some value is eventually chosen.
\* This is a statement about this finite instance with bounded ballots: the
\* highest ballot cannot be pre-empted. It is NOT a claim that consensus
\* terminates in an asynchronous system with failures (FLP); there are no
\* crashes in this model.
Fairness ==
    /\ \A b \in Ballots : WF_vars(Phase1a(b))
    /\ \A a \in Acc : \A b \in Ballots : WF_vars(AcceptorOnPrepare(a, b))
    /\ \A a \in Acc : \A b \in Ballots : \A v \in Values : WF_vars(AcceptorOnAccept(a, b, v))
    /\ \A b \in Ballots : \A S \in SUBSET Acc : WF_vars(ProposerOnPromises(b, S))
FairSpec == Spec /\ Fairness
EventuallyChosen == <>(Chosen # {})
=============================================================================
