# Benchmark 2 — Reliable, effectively-once message delivery

## Problem

A sender must deliver messages `1..K` to a receiver over an unreliable
network. The receiver applies each message's effect to the outside world
(think: a database write or a sink commit in a stream processor). Design the
**receiver's data handler and the sender's acknowledgement handler** so that
every message's effect is applied **exactly once** and the sender only treats
a message as done after its effect was applied, despite duplication,
reordering, loss and receiver crashes.

## System model (fixed; you cannot change it)

* Stop-and-wait sender: it transmits message `next` (possibly several times)
  until it accepts an acknowledgement, then moves on. Each message may be
  transmitted at most `1 + Retries` times; the environment chooses when to
  retransmit, which covers every possible timeout value.
* The data channel holds at most `Cap` messages. Both channels are FIFO
  unless the fault model allows reordering.
* Depending on the fault model, messages may be **duplicated**, **reordered**,
  **lost** (at most `Retries` losses, so retransmission can always recover),
  and the receiver may **crash and recover**.
* On a crash the receiver loses its **volatile** state (`expected`, the
  in-memory dedup set `seenV`). Its **persistent** dedup set `seenP` and all
  effects already applied survive. All effects of one handler step happen
  atomically (e.g. one transaction).

## Handler semantics

As in every VeriDist benchmark: accept guards discard (and apply reject
effects), wait guards defer, effects are applied atomically.

## Correctness properties (trusted; checked by TLC)

* `TypeOK`.
* `NoDuplicateEffects` – each message's effect is applied at most once.
* `NoUnauthorizedDelivery` – effects only for messages that were sent.
* `AckIntegrity` – whenever the sender has moved past message `i`, the
  effect of `i` has been applied.
* **No deadlock** – the protocol never gets stuck before the sender has had
  every message acknowledged.
* **Non-vacuity** – the sender can finish.

Passing is evidence for the configured finite instance only.
