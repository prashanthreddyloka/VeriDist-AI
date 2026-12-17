------------------------------ MODULE Properties ------------------------------
(***************************************************************************)
(* TRUSTED correctness properties for Benchmark 2 (reliable delivery).     *)
(***************************************************************************)
EXTENDS Protocol

TypeOK ==
    /\ next \in 1..(K + 1)
    /\ sendsLeft \in 0..(1 + Retries)
    /\ expected \in Nat
    /\ seenV \subseteq Ids /\ seenP \subseteq Ids
    /\ applyCount \in [Ids -> Nat]
    /\ \A i \in DOMAIN toR : toR[i] \in [type : {"data"}, id : Ids]
    /\ \A i \in DOMAIN toS : toS[i] \in [type : {"ack"}, id : Ids]
    \* Channel bounds assumed by the action quantifiers in Protocol.tla.
    /\ DOMAIN toR \subseteq DataIdx /\ DOMAIN toS \subseteq AckIdx

\* Safety: the effect of every message is applied at most once
\* (effectively-once processing), across duplicates, retransmissions and
\* receiver crashes.
NoDuplicateEffects == \A i \in Ids : applyCount[i] <= 1

\* Safety: effects are only applied for messages the sender actually sent.
\* (Holds by construction of the channel model; kept as a regression guard
\* against compiler or template errors.)
NoUnauthorizedDelivery == \A i \in Ids : applyCount[i] > 0 => i \in sent

\* Safety: once the sender considers message i acknowledged (i < next), its
\* effect has been applied. An ack must never run ahead of the effect.
AckIntegrity == \A i \in Ids : i < next => applyCount[i] >= 1

\* Non-vacuity witness (EXPECTED to be violated): the sender can finish.
NotAllAcknowledged == next <= K

\* ---------------------------------------------------------------------
\* Liveness (universal progress), verification profile v2.
\* Fairness: weak fairness of the protocol steps (ProtocolNext; never of faults). Sufficient
\* because there are no cycles of non-stuttering steps: transmissions are
\* bounded per message, messages are consumed on delivery, and
\* duplications, losses and crashes are bounded. Losses are never forced.
\* Because LossBudget <= Retries in every configuration, a correct
\* protocol must finish in EVERY fair execution, including those with
\* losses (no excuse is needed, unlike the mutual exclusion benchmark).
Fairness == WF_vars(ProtocolNext)
FairSpec == Spec /\ Fairness
EventuallyAllAcknowledged == <>(next > K)
\* ---------------------------------------------------------------------
\* Progress (deadlock freedom) as a state invariant, version 2. Every
\* reachable state is terminated, excused (see ProgressExcused in
\* Protocol.tla), or has an enabled PROTOCOL step. TLC's built-in deadlock
\* check is not sufficient on its own, because an enabled fault step (a loss
\* or a crash) counts as a successor and would hide a stuck protocol.
ProgressPossible == ProgressExcused \/ ENABLED <<ProtocolNext>>_vars
=============================================================================
