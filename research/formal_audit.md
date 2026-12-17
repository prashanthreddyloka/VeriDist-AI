# Formal audit of the TLA+ benchmarks (verification version 2)

*Status: written during the Phase 2 audit response (2026-12-13) by the AI
coding assistant that also wrote the templates. **It has not yet been
independently reviewed by the human researcher**; see the checklist at the
end. Every empirical statement is backed by a test or a recorded TLC run
named next to it.*

## 1. What a verdict means

Every verdict is about **one finite instance** (fixed constants and fault
budgets), explored exhaustively by TLC. No verdict is a proof for other
instances. Verdicts are reported at four separate levels
(`ConfigVerification.checks`):

| Level | Question | How it is checked | Applies to |
|---|---|---|---|
| Safety | Does every reachable state satisfy the safety invariants? | TLC invariants | all benchmarks |
| Deadlock freedom (progress) | Is every reachable state terminated, excused, or able to take a *protocol* step? | state invariant `ProgressPossible == ProgressExcused \/ ENABLED <<ProtocolNext>>_vars` | ME, RD |
| Existential progress (non-vacuity) | Does **some** execution reach the useful state? | witness invariant that must be *violated* (`NoClientEverInCS`, `NotAllAcknowledged`, `NothingChosen`) | all |
| Liveness (universal progress) | Does **every** fair execution make the required progress? | TLC temporal property under `FairSpec` | all (profile v2) |

A candidate is *verified* only if all levels that apply hold. Version 1
(`pilot_random`) checked safety, TLC's built-in deadlock check (except
ME under `loss`, where it was disabled) and the existential witness only.

## 2. Findings

| ID | Finding | Severity | Resolution | Evidence |
|---|---|---|---|---|
| F1 | The non-vacuity witness is existential: it shows that *some* client can enter, not that every request is served. | high | Liveness properties under explicit fairness (profile v2); defect `discard_busy_requests` satisfies safety and the witness in every fault model but starves a client. | `test_existential_progress_is_not_universal_progress` |
| F2 | ME under `loss` disabled deadlock checking (v1), so progress was not checked at all there. `never_releases` passed. | high | v2 keeps progress checking on under loss and excuses a stuck state only **after an actual loss** (`LossOccurred`). The criterion is the same in every fault model: no loss-free execution may get stuck. | expected_outcomes.yaml (v1→v2 diff) |
| F3 | Fault steps (loss, crash) are ordinary successors, so in principle an enabled fault step can hide a stuck protocol from TLC's deadlock check. In v1 this did **not** cause missed deadlocks, because fault budgets are finite: a stuck execution can always exhaust them and then deadlock (verified: `never_acks` is reported as DEADLOCK under `crash`, `crash_dup`, `lossy_dup`, `loss` with the v1 check). The issue became real in a **first v2 draft** (never used for experiments): there, the excuse "stuck after a loss" could be obtained by losing a message *in* the stuck state, and fairness on the whole `Next` would even force that loss. | high (design) | Templates now separate `ProtocolNext` from `FaultNext`; progress is `ENABLED <<ProtocolNext>>_vars`; fairness is `WF_vars(ProtocolNext)`, so faults are never forced. | `test_enabled_fault_steps_cannot_mask_or_excuse_a_stuck_protocol`, `test_fairness_never_forces_faults` |
| F4 | `NoUnauthorizedDelivery` (RD) holds **by construction**: channels only ever carry ids the sender transmitted. It cannot discriminate between candidates. `TypeOK` violations never occur alone (always with another violated property), and in the ME sample never at all. | medium | Kept as regression guards against template/compiler errors but reported as *non-discriminating*. Exhaustive RD enumeration: `NoUnauthorizedDelivery` violated by 0 of 10,368 candidates; `TypeOK` by 948, sole violation for 0. | `results/enumeration/reliable_delivery/dup1_reorder/summary.json` |
| F5 | `TypeOK` failures can be secondary: in RD an unguarded `advance_next` can push `next` beyond `K+1`. This is a real flaw (the sender advances after finishing), but it is a *type* violation rather than one of the named service properties. | low | Reported separately in the property profile; first-violation verdicts are unchanged. | property profiles |
| F6 | ME/RD channel indices are quantified over constant ranges (`ChanIdx`, `DataIdx`, `AckIdx`) so that TLC names actions. If a channel ever exceeded the range, behaviours would be silently missing. | medium | The bound is a lemma (§3) **and** is checked in every run by `TypeOK`; a violation would surface as a `TypeOK` failure, never as a missed behaviour. No such failure was observed for any reference/defective candidate. | §3; `TypeOK` |
| F7 | Consensus: `HighestReported` uses `CHOOSE`, which is deterministic. If two reported proposals had the same ballot but different values, a real proposer could pick either while the model picks one, which could mask a bug. | low | Lemma: at most one `2a` message per ballot exists (`proposed` set), and acceptors only record values from `2a` messages, so equal-ballot reports always carry equal values. Ties with different values are unreachable. | §3 |
| F8 | ME/RD liveness and deadlock freedom coincide (RD confirmed over the whole candidate space: 0 of 10,368 candidates pass progress but fail the witness or liveness). Every protocol step consumes a message or advances a bounded counter, so there are no infinite fair behaviours other than stuttering at a terminal/excused state. Hence "no stuck state" ⇔ "every fair execution terminates". Liveness checking is therefore a **confirmation** for ME/RD, not an independent filter; it is an independent filter for consensus (no deadlock check). | info | Measured by exhaustive enumeration: number of candidates that pass progress and the witness but fail liveness. | enumeration summary `witness_ok_but_liveness_violated` |
| F9 | v1 fault models confound fault *type* with *budget* (`duplication` = 2 duplications, `crash_dup` = 1). | medium | Added single-fault models with equal budgets (`dup1`, `reorder`, `loss1`, `crash1`) and combinations with budget 1 per fault type; v1 models kept unchanged for provenance. | `configs/fault_models.yaml`, `test_single_fault_models_have_equal_budgets` |
| F10 | The SimPy simulator is an independent implementation, but agreement with TLC on sampled executions is **supporting evidence, not proof of equivalence** (§6). | info | Documented; differential test kept as a regression check. | `scripts/differential_test.py` |

## 3. Lemmas relied on (argued, not mechanically proved)

**L1 (ME channel bound).** For every client `p`, `Len(toCoord[p]) <=
2*MaxReq + DupBudget` and `Len(toProc[p]) <= 2*MaxReq + DupBudget`.
*Argument.* A client sends at most `MaxReq` requests. Grants sent to `p` are
at most the number of request deliveries, i.e. at most `MaxReq` plus the
duplicated request deliveries `d1`. Grant deliveries are at most grants sent
plus duplicated grant deliveries `d2`, with `d1 + d2 <= DupBudget`. Each
critical-section entry needs a grant delivery, and each release needs an
entry, so releases are at most `MaxReq + DupBudget`. A duplicated delivery
leaves the channel length unchanged. *Checked at run time by `TypeOK`.*

**L2 (RD channel bounds).** `Len(toR) <= Cap` (guard of `SenderTransmit`).
`Len(toS) <= K*(1+Retries) + DupBudget`, because each data delivery causes
at most one ack (accepted or rejected, never both), data deliveries are at
most transmissions plus duplications, and transmissions are at most
`1+Retries` per message. *Checked by `TypeOK`.*

**L3 (no non-stuttering cycles in ME/RD).** Every `ProtocolNext` step
either removes a message from a channel (non-duplicated delivery), decreases
`dupLeft` (duplicated delivery), or performs a bounded client/sender action
(`reqId`, `sendsLeft` and the per-request CS entry are bounded). A
lexicographic measure over (remaining client requests, messages in flight
weighted by type, remaining budgets) decreases with every step. *Consequence:
F8.*

**L4 (consensus, one 2a per ballot).** `ProposerOnPromises(b, S)` requires
`b \notin proposed` and adds `b` whenever it sends. The only effects that write
`msgs` with type `2a` are the two `propose_*` effects of that handler. Hence
at most one `2a(b, ·)` exists per ballot. *Consequence: F7.*

## 4. Assumptions per benchmark (explicit)

| | Mutual exclusion | Reliable delivery | Consensus |
|---|---|---|---|
| Network | per-client FIFO channels; reorder optional | FIFO data/ack channels; reorder optional | message set (delay, duplication, reordering, loss) |
| Duplication | delivered message may stay in flight, budget `DupBudget` | same | unbounded (set semantics) |
| Loss | `LossBudget`, no retransmission; progress excused after a loss | `LossBudget <= Retries`, retransmission per message; no excuse | implicit (never delivered) |
| Crashes | none | receiver crash-recovery, `CrashBudget`; volatile vs persistent state; handler steps atomic | none (stable storage ⇒ crash ≈ delay) |
| Fairness (liveness) | `WF_vars(ProtocolNext)` | `WF_vars(ProtocolNext)` | weak fairness of every action instance |
| Termination required | yes (`Terminated`) | yes (`next > K`) | no (FLP), only `EventuallyChosen` under fairness in a crash-free finite instance |
| Trusted ghost state | `issued`, `staleClear` | `sent` | none (`Chosen` is a definition) |

## 5. Finite-state bounds actually checked

See `results/processed/state_space_bounds.csv`
(`scripts/state_space_bounds.py`). It lists all 32 configurations used in v2
(training, exploratory and confirmatory, for the training fault models
`dup1_reorder`/`normal` and consensus `dup_reorder`), with their constants and
the reachable states of the reference protocol. These range from 47 (RD,
`normal`, K=2) to 580,552 (consensus, MaxBallot=3, 432 s of TLC time including
liveness). The reference protocol passes every configuration, so all held-out
configurations are realizable.

## 6. Simulator ↔ TLA+ correspondence

| TLA+ element | Python (src/veridist/simulation) | Correspondence |
|---|---|---|
| Handler semantics (accept/wait/effects) | `node.run_rule` | same three-way semantics; effects applied to a snapshot (atomic) |
| Guard/effect fragments (`vocabulary.yaml`) | `MUTEX_*`, `RD_*` tables | hand-written independently, one entry per identifier |
| FIFO vs reorder | `Channel._candidates` | FIFO: only the oldest message; reorder: any due message |
| Duplication | `FaultInjector.duplicate` | delivered copy re-scheduled; budget as in TLA+ |
| Loss | `FaultInjector.lose` at send time | TLA+ can also lose a message later; simulation covers a subset |
| Crash (RD) | `crasher` process | resets `expected`, `seen_v` like `ReceiverCrash` |
| Retransmission (RD) | random timeouts | a subset of the TLA+ environment's choices |
| Progress | run "stuck" if work remains at `max_time` | approximates deadlock; loss-excuse not modelled for ME |
| Consensus | not implemented | — |

**Direction of the relation.** Every simulated execution corresponds to a
behaviour of the TLA+ specification: the simulator makes a subset of the
environment's choices. So a simulated violation predicts a TLC violation,
but the absence of simulated violations predicts nothing. Agreement on the
outcome *category* for 60/60 (candidate, fault model) pairs (v1 data) is
evidence that the two independent implementations encode the same
semantics, **not** a proof of equivalence.

## 7. Review checklist for the human researcher

These items still need **your own** independent review. Tick them only after
you have done it yourself.

- [ ] Read every line of the three `template.tla` files and say, for each action, which real-world behaviour it models.
- [ ] Re-derive L1–L4 by hand.
- [ ] For each safety property: construct by hand one protocol in the vocabulary that violates it, or confirm it cannot be violated (F4).
- [ ] Decide whether `WF_vars(ProtocolNext)` is the right fairness assumption for ME/RD, and justify per-action fairness for consensus.
- [ ] Decide whether excusing progress after a loss (ME) is the right criterion, or whether a retransmission mechanism should be added.
- [ ] Check every row of `defective/expected_outcomes.yaml` against your own prediction before running TLC.
