"""The finite candidate space of a benchmark: deterministic enumeration,
indexing, uniform sampling and single-step neighbourhoods.

The space is the product, over handlers (sorted by name), of
  * a placement of every guard in {absent, accept, wait} (3^g options), and
  * a subset of effects, and a subset of reject effects, in which no two
    members write the same variable.
Every element is a schema-valid candidate; ``size()`` therefore equals the
"candidate space" reported elsewhere. These are SYNTACTICALLY distinct
candidates; behavioural equivalence is measured separately with TLC state
graph fingerprints (see ``TLCRunner.property_profile``).
"""

from __future__ import annotations

import itertools
import random
from dataclasses import dataclass
from functools import cached_property
from typing import Any, Iterator

from ..benchmark import Benchmark, Handler

PLACEMENTS = ("absent", "accept", "wait")


def _valid_subsets(table) -> list[tuple[str, ...]]:
    ids = sorted(table)
    out = []
    for k in range(len(ids) + 1):
        for combo in itertools.combinations(ids, k):
            written: list[str] = []
            for e in combo:
                written += list(table[e].writes)
            if len(written) == len(set(written)):
                out.append(combo)
    return out


@dataclass(frozen=True)
class HandlerSpace:
    handler: Handler

    @cached_property
    def guards(self) -> list[str]:
        return sorted(self.handler.guards)

    @cached_property
    def effect_sets(self) -> list[tuple[str, ...]]:
        return _valid_subsets(self.handler.effects)

    @cached_property
    def reject_sets(self) -> list[tuple[str, ...]]:
        return _valid_subsets(self.handler.reject_effects)

    def size(self) -> int:
        return 3 ** len(self.guards) * len(self.effect_sets) * len(self.reject_sets)

    def rule(self, idx: int) -> dict[str, Any]:
        idx, r = divmod(idx, len(self.reject_sets))
        idx, e = divmod(idx, len(self.effect_sets))
        acc, wait = [], []
        for g in self.guards:
            idx, pl = divmod(idx, 3)
            if pl == 1:
                acc.append(g)
            elif pl == 2:
                wait.append(g)
        return {"handler": self.handler.name, "accept_guards": acc, "wait_guards": wait,
                "effects": list(self.effect_sets[e]), "reject_effects": list(self.reject_sets[r])}

    def index(self, rule: dict[str, Any]) -> int:
        idx = 0
        for g in reversed(self.guards):
            pl = 1 if g in rule["accept_guards"] else 2 if g in rule["wait_guards"] else 0
            idx = idx * 3 + pl
        idx = idx * len(self.effect_sets) + self.effect_sets.index(tuple(sorted(rule["effects"])))
        idx = idx * len(self.reject_sets) + self.reject_sets.index(tuple(sorted(rule["reject_effects"])))
        return idx


class CandidateSpace:
    def __init__(self, benchmark: Benchmark):
        self.benchmark = benchmark
        self.handlers = [HandlerSpace(benchmark.handlers[h]) for h in sorted(benchmark.handlers)]

    def size(self) -> int:
        n = 1
        for h in self.handlers:
            n *= h.size()
        return n

    def candidate(self, index: int) -> dict[str, Any]:
        if not 0 <= index < self.size():
            raise IndexError(index)
        rules = []
        for h in self.handlers:
            index, i = divmod(index, h.size())
            rules.append(h.rule(i))
        return {"benchmark": self.benchmark.name, "rules": rules}

    def index(self, candidate: dict[str, Any]) -> int:
        by_name = {r["handler"]: r for r in candidate["rules"]}
        idx = 0
        for h in reversed(self.handlers):
            idx = idx * h.size() + h.index(by_name[h.handler.name])
        return idx

    def enumerate(self, start: int = 0) -> Iterator[tuple[int, dict[str, Any]]]:
        for i in range(start, self.size()):
            yield i, self.candidate(i)

    def sample(self, rng: random.Random) -> dict[str, Any]:
        """Uniform over the space (unlike RandomVocabularyClient's
        rejection sampler, whose per-handler distribution is uniform too;
        both are uniform over valid candidates)."""
        return self.candidate(rng.randrange(self.size()))

    def neighbours(self, candidate: dict[str, Any],
                   handlers: set[str] | None = None) -> list[dict[str, Any]]:
        """All candidates that differ by one decision (one guard placement,
        one effect or reject effect added/removed) in the given handlers."""
        out = []
        for h in self.handlers:
            name = h.handler.name
            if handlers is not None and name not in handlers:
                continue
            rule = next(r for r in candidate["rules"] if r["handler"] == name)
            variants: list[dict[str, Any]] = []
            for g in h.guards:
                cur = "accept" if g in rule["accept_guards"] else "wait" if g in rule["wait_guards"] else "absent"
                for pl in PLACEMENTS:
                    if pl == cur:
                        continue
                    acc = [x for x in rule["accept_guards"] if x != g]
                    wait = [x for x in rule["wait_guards"] if x != g]
                    if pl == "accept":
                        acc.append(g)
                    elif pl == "wait":
                        wait.append(g)
                    variants.append({**rule, "accept_guards": sorted(acc), "wait_guards": sorted(wait)})
            for key, sets in (("effects", h.effect_sets), ("reject_effects", h.reject_sets)):
                cur = set(rule[key])
                for s in sets:
                    if len(set(s) ^ cur) == 1:
                        variants.append({**rule, key: list(s)})
            for v in variants:
                out.append({"benchmark": candidate["benchmark"],
                            "rules": [v if r["handler"] == name else r for r in candidate["rules"]]})
        return out
