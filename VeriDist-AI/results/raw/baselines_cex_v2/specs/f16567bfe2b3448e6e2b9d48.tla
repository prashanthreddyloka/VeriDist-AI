\* Compiled by veridist from candidate baselines_cex_v2__reliable_delivery__dup_reorder__cex_local_search__S0__r024-a2 (fingerprint 65384f898c332e26). Do not edit.
------------------------------- MODULE Protocol -------------------------------
(***************************************************************************)
(* VeriDist AI -- Benchmark 2: reliable, effectively-once message delivery *)
(* with acknowledgements, retransmission and receiver crash-recovery.      *)
(*                                                                         *)
(* TRUSTED TEMPLATE. The compiler only fills the handler slots             *)
(*      (*@HANDLER <name>@*)                                               *)
(* with fragments from vocabulary.yaml.                                    *)
(*                                                                         *)
(* System model (see requirements.md):                                     *)
(*  * A sender must deliver messages with ids 1..K, in order, stop-and-    *)
(*    wait: it (re)transmits message `next` until it accepts an ack.       *)
(*  * Each message may be transmitted at most 1 + Retries times. The       *)
(*    environment decides when to retransmit (this models every possible  *)
(*    timeout value). The data channel holds at most Cap messages.         *)
(*  * The receiver applies each message's effect to the outside world      *)
(*    (applyCount, e.g. a database write) and acknowledges.                *)
(*  * The receiver may crash and recover (CrashBudget times): volatile     *)
(*    state (expected, seenV) is lost; persistent state (seenP) and the    *)
(*    applied external effects survive. Apply + record is atomic.          *)
(*  * Messages may be duplicated, reordered and lost per the fault model.  *)
(***************************************************************************)
EXTENDS Naturals, Sequences, FiniteSets

CONSTANTS K, Retries, Cap, DupBudget, LossBudget, Reorder, CrashBudget

Ids == 1..K
\* Constant bounds on channel index sets (checked in Properties.tla).
DataIdx == 1..Cap
AckIdx  == 1..(K * (1 + Retries) + DupBudget)

VARIABLES
    next,        \* sender: id of the message currently being sent (K+1 = done)
    sendsLeft,   \* sender: transmissions left for message `next`
    toR,         \* channel sender -> receiver (data)
    toS,         \* channel receiver -> sender (acks)
    expected,    \* receiver VOLATILE: next id expected in sequence
    seenV,       \* receiver VOLATILE: dedup set (lost on crash)
    seenP,       \* receiver PERSISTENT: dedup set (survives crash)
    applyCount,  \* external world: how often each message's effect was applied
    sent,        \* GHOST: ids transmitted at least once
    dupLeft, lossLeft, crashLeft  \* fault budgets

vars == <<next, sendsLeft, toR, toS, expected, seenV, seenP, applyCount, sent,
          dupLeft, lossLeft, crashLeft>>

Data(i) == [type |-> "data", id |-> i]
Ack(i)  == [type |-> "ack",  id |-> i]

RemoveAt(s, i) == SubSeq(s, 1, i - 1) \o SubSeq(s, i + 1, Len(s))
Deliverable(s) == IF Reorder THEN DOMAIN s
                  ELSE IF Len(s) > 0 THEN {1} ELSE {}

\* Delivery of position i of channel ch; dup = TRUE keeps a copy in flight.
Consume(ch, i, dup, chOut) ==
    /\ dup => dupLeft > 0
    /\ chOut    = IF dup THEN ch ELSE RemoveAt(ch, i)
    /\ dupLeft' = IF dup THEN dupLeft - 1 ELSE dupLeft

-----------------------------------------------------------------------------
Init ==
    /\ next = 1
    /\ sendsLeft = 1 + Retries
    /\ toR = << >>
    /\ toS = << >>
    /\ expected = 1
    /\ seenV = {}
    /\ seenP = {}
    /\ applyCount = [i \in Ids |-> 0]
    /\ sent = {}
    /\ dupLeft = DupBudget
    /\ lossLeft = LossBudget
    /\ crashLeft = CrashBudget

-----------------------------------------------------------------------------
(* Sender environment: (re)transmit the current message.                   *)
SenderTransmit ==
    /\ next <= K
    /\ sendsLeft > 0
    /\ Len(toR) < Cap
    /\ toR' = Append(toR, Data(next))
    /\ sendsLeft' = sendsLeft - 1
    /\ sent' = sent \cup {next}
    /\ UNCHANGED <<next, toS, expected, seenV, seenP, applyCount,
                   dupLeft, lossLeft, crashLeft>>

-----------------------------------------------------------------------------
(* Synthesised handlers.                                                   *)

\* Receiver handles data message m. Candidate-writable: expected, seenV,
\* seenP, applyCount, toS.
ReceiverOnData(i, dup) ==
    /\ i \in Deliverable(toR)
    /\ LET m == toR[i] IN
        /\ Consume(toR, i, dup, toR')
        /\ (IF (m.id \notin seenV)
            THEN ((m.id = expected) /\ (m.id \notin seenP)) /\ (expected' = expected + 1) /\ (seenV' = seenV \cup {m.id}) /\ (seenP' = seenP \cup {m.id}) /\ (applyCount' = [applyCount EXCEPT ![m.id] = @ + 1]) /\ (toS' = Append(toS, Ack(m.id)))
            ELSE (toS' = Append(toS, Ack(m.id))) /\ (UNCHANGED <<expected, seenV, seenP, applyCount>>))
    /\ UNCHANGED <<next, sendsLeft, sent, lossLeft, crashLeft>>

\* Sender handles ack message m. Candidate-writable: next. Whenever `next`
\* changes, the per-message retransmission budget is reset (trusted).
SenderOnAck(i, dup) ==
    /\ i \in Deliverable(toS)
    /\ LET m == toS[i] IN
        /\ Consume(toS, i, dup, toS')
        /\ (IF TRUE
            THEN ((m.id = next)) /\ (UNCHANGED <<next>>)
            ELSE (UNCHANGED <<next>>))
        /\ sendsLeft' = IF next' # next THEN 1 + Retries ELSE sendsLeft
    /\ UNCHANGED <<toR, expected, seenV, seenP, applyCount, sent,
                   lossLeft, crashLeft>>

-----------------------------------------------------------------------------
(* Faults (trusted).                                                       *)

LoseData(i) ==
    /\ lossLeft > 0 /\ i \in DOMAIN toR
    /\ toR' = RemoveAt(toR, i) /\ lossLeft' = lossLeft - 1
    /\ UNCHANGED <<next, sendsLeft, toS, expected, seenV, seenP, applyCount,
                   sent, dupLeft, crashLeft>>

LoseAck(i) ==
    /\ lossLeft > 0 /\ i \in DOMAIN toS
    /\ toS' = RemoveAt(toS, i) /\ lossLeft' = lossLeft - 1
    /\ UNCHANGED <<next, sendsLeft, toR, expected, seenV, seenP, applyCount,
                   sent, dupLeft, crashLeft>>

\* Receiver crashes and immediately recovers: volatile state is reset.
ReceiverCrash ==
    /\ crashLeft > 0
    /\ expected' = 1
    /\ seenV' = {}
    /\ crashLeft' = crashLeft - 1
    /\ UNCHANGED <<next, sendsLeft, toR, toS, seenP, applyCount, sent,
                   dupLeft, lossLeft>>

-----------------------------------------------------------------------------
Terminated == next > K

\* Protocol/environment steps vs fault steps (benchmark version 2): progress
\* is judged on ProtocolNext only, and fairness never forces a fault.
ProtocolNext ==
    \/ SenderTransmit
    \/ \E i \in DataIdx : \E dup \in BOOLEAN : ReceiverOnData(i, dup)
    \/ \E i \in AckIdx  : \E dup \in BOOLEAN : SenderOnAck(i, dup)

FaultNext ==
    \/ \E i \in DataIdx : LoseData(i)
    \/ \E i \in AckIdx  : LoseAck(i)
    \/ ReceiverCrash

\* Losses are bounded by Retries, so no loss excuses getting stuck here.
ProgressExcused == Terminated

Next ==
    \/ ProtocolNext
    \/ FaultNext
    \/ (ProgressExcused /\ UNCHANGED vars)

Spec == Init /\ [][Next]_vars
=============================================================================
