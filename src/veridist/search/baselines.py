"""Non-LLM search baselines that plug into the same experiment loop.

* ``EnumerationClient``   – deterministic enumeration in canonical order,
  starting at a seed-dependent offset (so repetitions differ). Within one run
  it never repeats a candidate.
* ``CexLocalSearchClient`` – counterexample-guided local search (a CEGIS-style
  heuristic without an LLM): start from a uniform random candidate; after a
  failure, change ONE decision in a handler that appears in the
  counterexample (all handlers if there is no trace, e.g. VACUOUS), never
  revisiting a candidate (tabu). Random restart when the neighbourhood is
  exhausted.

Both receive structured verification reports through ``observe``, which the
search controller calls after every verification. They never see prompts.
"""

from __future__ import annotations

import json
import random
from typing import Any

from ..benchmark import Benchmark
from ..generation.model_client import Message, ModelClient, ModelResponse, SamplingParams
from .space import CandidateSpace


def _fp(c: dict[str, Any]) -> str:
    from ..generation.candidate_schema import Candidate
    return Candidate.model_validate(c).fingerprint()


class EnumerationClient(ModelClient):
    provider = "enumeration"

    def __init__(self, model: str = "canonical-enumeration", benchmark: Benchmark | None = None,
                 **kwargs: Any):
        super().__init__(model, **kwargs)
        assert benchmark is not None
        self.space = CandidateSpace(benchmark)
        self.pos: int | None = None

    def complete(self, messages: list[Message], params: SamplingParams,
                 json_schema: dict[str, Any] | None = None) -> ModelResponse:
        if self.pos is None:
            self.pos = random.Random(params.seed).randrange(self.space.size())
        cand = self.space.candidate(self.pos % self.space.size())
        self.pos += 1
        return ModelResponse(text=json.dumps(cand), model_id=self.model)


class CexLocalSearchClient(ModelClient):
    provider = "cex_local_search"

    def __init__(self, model: str = "cex-local-search", benchmark: Benchmark | None = None,
                 **kwargs: Any):
        super().__init__(model, **kwargs)
        assert benchmark is not None
        self.benchmark = benchmark
        self.space = CandidateSpace(benchmark)
        self.action_handlers: dict[str, str] = dict(benchmark.raw.get("action_handlers", {}))
        self.rng: random.Random | None = None
        self.current: dict[str, Any] | None = None
        self.tried: set[str] = set()
        self.implicated: set[str] | None = None
        self.restarts = 0

    def observe(self, candidate: dict[str, Any], report) -> None:
        """Record the verified candidate and which handlers its counterexample implicates."""
        self.current = {"benchmark": candidate["benchmark"], "rules": candidate["rules"]}
        self.tried.add(_fp(self.current))
        failing = report.failing() if report is not None else None
        run = failing.failing_run() if failing is not None else None
        acts = {s.action for s in (run.trace if run else [])}
        hs = {self.action_handlers[a] for a in acts if a in self.action_handlers}
        self.implicated = hs or None  # None = all handlers

    def _fresh_random(self) -> dict[str, Any]:
        assert self.rng is not None
        for _ in range(10_000):
            c = self.space.sample(self.rng)
            if _fp(c) not in self.tried:
                return c
        return self.space.sample(self.rng)

    def complete(self, messages: list[Message], params: SamplingParams,
                 json_schema: dict[str, Any] | None = None) -> ModelResponse:
        if self.rng is None:
            self.rng = random.Random(params.seed)
        if self.current is None:
            cand = self._fresh_random()
        else:
            nbrs = [n for n in self.space.neighbours(self.current, self.implicated)
                    if _fp(n) not in self.tried]
            if not nbrs and self.implicated is not None:
                nbrs = [n for n in self.space.neighbours(self.current) if _fp(n) not in self.tried]
            if nbrs:
                cand = self.rng.choice(nbrs)
            else:
                self.restarts += 1
                cand = self._fresh_random()
        return ModelResponse(text=json.dumps(cand), model_id=self.model)
