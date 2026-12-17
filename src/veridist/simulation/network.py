"""Simulated asynchronous network channels (SimPy).

SIMULATION EVIDENCE ONLY. A simulation samples executions; it never shows
that a property holds in all executions. It is used for (a) differential
testing of the TLA+ templates against an independent Python implementation
and (b) stress testing at scales the model checker cannot reach.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any, Callable

import simpy

from .fault_injector import FaultInjector


@dataclass
class InFlight:
    msg: dict[str, Any]
    seq: int
    deliver_at: float


@dataclass
class Channel:
    """Point-to-point channel. FIFO unless ``reorder``. Delivery is attempted
    through ``handler(msg) -> "accepted" | "discarded" | "deferred"``. A
    deferred message stays in the channel; with FIFO it blocks later ones."""

    env: simpy.Environment
    name: str
    rng: random.Random
    faults: FaultInjector
    reorder: bool
    handler: Callable[[dict[str, Any]], str]
    mean_delay: float = 1.0
    queue: list[InFlight] = field(default_factory=list)
    _seq: int = 0
    _wakeup: simpy.Event | None = None
    delivered: int = 0

    def __post_init__(self) -> None:
        self._wakeup = self.env.event()
        self.env.process(self._run())

    def send(self, msg: dict[str, Any]) -> None:
        if self.faults.lose(self.name):
            return
        self._seq += 1
        self.queue.append(InFlight(dict(msg), self._seq,
                                   self.env.now + self.rng.expovariate(1.0 / self.mean_delay)))
        self.poke()

    def poke(self) -> None:
        """Re-examine deferred messages (called when any node's state changes)."""
        if self._wakeup is not None and not self._wakeup.triggered:
            self._wakeup.succeed()

    def _candidates(self) -> list[InFlight]:
        due = [f for f in self.queue if f.deliver_at <= self.env.now]
        if not self.reorder:
            if not self.queue:
                return []
            head = min(self.queue, key=lambda f: f.seq)
            return [head] if head.deliver_at <= self.env.now else []
        self.rng.shuffle(due)
        return due

    def _run(self):
        while True:
            progressed = False
            for f in self._candidates():
                result = self.handler(f.msg)
                if result == "deferred":
                    continue
                progressed = True
                self.delivered += 1
                if self.faults.duplicate(self.name):
                    # a copy stays in flight and is delivered again later
                    f.deliver_at = self.env.now + self.rng.expovariate(1.0 / self.mean_delay)
                    if not self.reorder:
                        pass  # FIFO: the copy stays at its position
                else:
                    self.queue.remove(f)
                break
            if progressed:
                continue
            pending = [f.deliver_at for f in self.queue if f.deliver_at > self.env.now]
            self._wakeup = self.env.event()
            if pending:
                yield self.env.any_of([self._wakeup, self.env.timeout(min(pending) - self.env.now)])
            else:
                yield self._wakeup
