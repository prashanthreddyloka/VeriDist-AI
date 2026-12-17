# Benchmark 1 — Coordinator-based distributed mutual exclusion

## Problem

`N` client processes compete for a single shared resource. A central
coordinator decides which client may enter its critical section. Clients and
coordinator communicate only by asynchronous messages over an unreliable
network. Your task is to design the **coordinator's request and release
handlers and the client's grant handler** so that the protocol is safe and
makes progress under the stated fault model.

## System model (fixed; you cannot change it)

* Clients `1..N`, one coordinator.
* A client is `idle`, `waiting` or in its critical section (`CS`).
* Each client issues at most `MaxReq` requests. Request identifiers are
  `1, 2, ..., MaxReq` per client and strictly increase.
* Client behaviour outside the grant handler is fixed:
  * `idle → waiting`: increment its request id `r`, send `req(p, r)`.
  * `CS → idle`: send `rel(p, r)` for its current request id `r`.
* There is one channel client→coordinator and one coordinator→client per
  client. Messages can be delayed arbitrarily.
* Depending on the fault model, the network may additionally
  * **duplicate** messages (a delivered message stays in flight and may be
    delivered again later),
  * **reorder** messages (channels are not FIFO),
  * **lose** messages (no retransmission exists in this benchmark).
* Nodes do not crash. Coordinator state is: `owner` (client holding the lock
  or `None`), `ownerReq` (its request id), `served[p]` (last request id
  granted to client `p`).

## Handler semantics

Each handler processes one delivered message `m`:

1. If any **accept guard** is false, the message is consumed and discarded.
2. Otherwise, if any **wait guard** is false, the message stays in the channel
   and the handler cannot run until the guard becomes true. With FIFO
   channels a waiting message blocks every later message on that channel.
3. Otherwise the chosen **effects** are applied atomically.

## Correctness properties (trusted; checked by TLC)

* `TypeOK` – all variables have well-typed values.
* `MutualExclusion` – at most one client is in its critical section.
* `RequestIntegrity` – a client in its critical section holds a grant that
  the coordinator issued for that client's *current* request.
* `ReleaseIntegrity` – a release never clears a lock owned under a different
  (client, request id) pair.
* **No deadlock** – the system never gets stuck before all clients have
  completed all their requests (not checked under message loss, which can
  legitimately block progress without retransmission).
* **Non-vacuity** – some client can actually enter its critical section.

A protocol passes only if all of the above hold in every reachable state of
the finite model. Passing is evidence for the configured finite instance
only; it is not a proof for all `N`.
