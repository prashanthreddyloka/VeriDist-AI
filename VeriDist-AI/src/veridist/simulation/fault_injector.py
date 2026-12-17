"""Fault injection with budgets that mirror the TLA+ fault model.

Each fault fires with a probability, but never more often than its budget,
exactly like the DupBudget / LossBudget / CrashBudget constants in the
specifications. Budgets can be raised for stress tests beyond what model
checking can explore.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field


@dataclass
class FaultInjector:
    rng: random.Random
    dup_budget: int = 0
    loss_budget: int = 0
    crash_budget: int = 0
    p_dup: float = 0.3
    p_loss: float = 0.2
    p_crash: float = 0.05
    log: list[tuple[str, str]] = field(default_factory=list)

    def duplicate(self, where: str) -> bool:
        if self.dup_budget > 0 and self.rng.random() < self.p_dup:
            self.dup_budget -= 1
            self.log.append(("dup", where))
            return True
        return False

    def lose(self, where: str) -> bool:
        if self.loss_budget > 0 and self.rng.random() < self.p_loss:
            self.loss_budget -= 1
            self.log.append(("loss", where))
            return True
        return False

    def crash(self, where: str) -> bool:
        if self.crash_budget > 0 and self.rng.random() < self.p_crash:
            self.crash_budget -= 1
            self.log.append(("crash", where))
            return True
        return False
