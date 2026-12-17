# Benchmark 3 (optional) — Single-decree consensus

## Problem

`NAcc` acceptors must agree on a single value proposed by competing
proposers. Each ballot `b ∈ 1..MaxBallot` belongs to one proposer with input
value `initVal[b] ∈ {"v1", "v2"}`. Design the **acceptor's prepare and
accept handlers and the proposer's promise handler** so that no two different
values can ever be chosen.

## System model (fixed)

* Messages are never removed from the network: any message can be delivered
  any number of times, in any order, or never (delay, duplication,
  reordering and loss).
* Each proposer sends its prepare `1a(b)` once and its accept request
  `2a(b, v)` at most once, after receiving promises from a non-empty set of
  acceptors of the environment's choosing.
* Acceptor state is on stable storage; crash-recovery is equivalent to delay.
* A value is **chosen** once a strict majority of acceptors has announced
  `2b` for the same ballot and value. The learner is trusted.
* Termination is not required (it cannot be guaranteed in an asynchronous
  system with failures).

## Correctness properties (trusted; checked by TLC)

* `TypeOK`.
* `Agreement` – at most one value is chosen.
* `Validity` – a chosen value is some proposer's input.
* `Integrity` – an acceptor only holds proposals that were really requested.
* **Non-vacuity** – some value can be chosen.

Passing is evidence for the configured finite instance (e.g. 3 acceptors,
2 ballots) only; it is not a proof for all instances.
