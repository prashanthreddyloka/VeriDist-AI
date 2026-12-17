------------------------------- MODULE Protocol -------------------------------
(***************************************************************************)
(* VeriDist AI -- Benchmark 3 (optional, advanced): single-decree          *)
(* ballot-based consensus among NAcc acceptors.                            *)
(*                                                                         *)
(* TRUSTED TEMPLATE. The compiler only fills the handler slots             *)
(*      (*@HANDLER <name>@*)                                               *)
(*                                                                         *)
(* System model:                                                           *)
(*  * Ballots 1..MaxBallot, each owned by a distinct proposer whose input  *)
(*    value initVal[b] is chosen non-deterministically from Values.        *)
(*  * Messages are kept in a set `msgs` and never removed: any message can *)
(*    be delivered any number of times, in any order, or never. This       *)
(*    single network model covers delay, duplication, reordering and loss *)
(*    (loss = never delivered), so the benchmark has no fault parameters. *)
(*  * Each proposer sends its prepare (1a) once and its accept request     *)
(*    (2a) at most once. Acceptors keep their state across crashes         *)
(*    (stable storage), so crash-recovery is equivalent to slowness.       *)
(*  * A value is CHOSEN when a strict majority of acceptors sent 2b        *)
(*    messages for the same ballot and value. The learner and its quorum  *)
(*    size are trusted, not synthesised.                                   *)
(*  * Termination is not required (FLP): no deadlock check.               *)
(***************************************************************************)
(* HAND-WRITTEN DEFECTIVE SPECIFICATION (faulty.tla): proposer ignores reported
   accepted values. Expected: Agreement violated. *)
EXTENDS Naturals, FiniteSets

CONSTANTS NAcc, MaxBallot

Acc     == 1..NAcc
Ballots == 1..MaxBallot
Values  == {"v1", "v2"}
None    == "none"

VARIABLES
    initVal,   \* proposer input per ballot (fixed after Init)
    maxBal,    \* acceptor: highest ballot promised
    maxVBal,   \* acceptor: ballot of the last accepted proposal (0 = none)
    maxVal,    \* acceptor: value of the last accepted proposal
    msgs,      \* set of all messages ever sent
    proposed   \* proposer: ballots that already sent their 2a

vars == <<initVal, maxBal, maxVBal, maxVal, msgs, proposed>>

Prepare1a(b)            == [type |-> "1a", bal |-> b]
Promise1b(a, b, vb, v)  == [type |-> "1b", acc |-> a, bal |-> b, mbal |-> vb, mval |-> v]
Accept2a(b, v)          == [type |-> "2a", bal |-> b, val |-> v]
Accepted2b(a, b, v)     == [type |-> "2b", acc |-> a, bal |-> b, val |-> v]

\* Highest-ballot value reported in a set of promises, else the proposer's own.
HighestReported(M, b) ==
    LET R == {r \in M : r.mbal > 0}
    IN IF R = {} THEN initVal[b]
       ELSE (CHOOSE r \in R : \A r2 \in R : r2.mbal <= r.mbal).mval

-----------------------------------------------------------------------------
Init ==
    /\ initVal \in [Ballots -> Values]
    /\ maxBal  = [a \in Acc |-> 0]
    /\ maxVBal = [a \in Acc |-> 0]
    /\ maxVal  = [a \in Acc |-> None]
    /\ msgs = {}
    /\ proposed = {}

\* Proposer b starts phase 1 (trusted environment).
Phase1a(b) ==
    /\ Prepare1a(b) \notin msgs
    /\ msgs' = msgs \cup {Prepare1a(b)}
    /\ UNCHANGED <<initVal, maxBal, maxVBal, maxVal, proposed>>

-----------------------------------------------------------------------------
(* Synthesised handlers.                                                   *)

\* Acceptor a handles prepare m = 1a(b). Candidate-writable: maxBal, msgs.
AcceptorOnPrepare(a, b) ==
    /\ Prepare1a(b) \in msgs
    /\ LET m == Prepare1a(b) IN
        /\ (IF m.bal > maxBal[a]
                   THEN /\ maxBal' = [maxBal EXCEPT ![a] = m.bal]
                        /\ msgs' = msgs \cup {Promise1b(a, m.bal, maxVBal[a], maxVal[a])}
                   ELSE UNCHANGED <<maxBal, msgs>>)
    /\ UNCHANGED <<initVal, maxVBal, maxVal, proposed>>

\* Acceptor a handles accept request m = 2a(b, v).
\* Candidate-writable: maxBal, maxVBal, maxVal, msgs.
AcceptorOnAccept(a, b, v) ==
    /\ Accept2a(b, v) \in msgs
    /\ LET m == Accept2a(b, v) IN
        /\ (IF m.bal >= maxBal[a]
                   THEN /\ maxBal'  = [maxBal  EXCEPT ![a] = m.bal]
                        /\ maxVBal' = [maxVBal EXCEPT ![a] = m.bal]
                        /\ maxVal'  = [maxVal  EXCEPT ![a] = m.val]
                        /\ msgs' = msgs \cup {Accepted2b(a, m.bal, m.val)}
                   ELSE UNCHANGED <<maxBal, maxVBal, maxVal, msgs>>)
    /\ UNCHANGED <<initVal, proposed>>

\* Proposer b handles the set m of promises for ballot b received from the
\* acceptors in S (the environment chooses which responses have arrived).
\* It may send its accept request at most once. Candidate-writable: msgs.
ProposerOnPromises(b, S) ==
    /\ b \notin proposed
    /\ S # {}
    /\ \A a \in S : \E r \in msgs : r.type = "1b" /\ r.bal = b /\ r.acc = a
    /\ LET m == {r \in msgs : r.type = "1b" /\ r.bal = b /\ r.acc \in S} IN
        /\ (/\ 2 * Cardinality(S) > NAcc
                   \* BUG: ignores reported values
               /\ msgs' = msgs \cup {Accept2a(b, initVal[b])})
    /\ proposed' = IF msgs' # msgs THEN proposed \cup {b} ELSE proposed
    /\ UNCHANGED <<initVal, maxBal, maxVBal, maxVal>>

-----------------------------------------------------------------------------
\* No separate fault steps: the message-set network already models delay,
\* duplication, reordering and loss. Termination is not required.
ProtocolNext ==
    \/ \E b \in Ballots : Phase1a(b)
    \/ \E a \in Acc : \E b \in Ballots : AcceptorOnPrepare(a, b)
    \/ \E a \in Acc : \E b \in Ballots : \E v \in Values : AcceptorOnAccept(a, b, v)
    \/ \E b \in Ballots : \E S \in SUBSET Acc : ProposerOnPromises(b, S)

Next == ProtocolNext

Spec == Init /\ [][Next]_vars

\* Trusted learner: v is chosen if a strict majority sent 2b for (b, v).
Chosen == {v \in Values :
             \E b \in Ballots : \E Q \in SUBSET Acc :
                /\ 2 * Cardinality(Q) > NAcc
                /\ \A a \in Q : Accepted2b(a, b, v) \in msgs}
=============================================================================
