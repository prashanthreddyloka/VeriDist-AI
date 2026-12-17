"""Candidate generation: one model call -> one validated candidate or a list
of schema errors. The model is never asked to and never able to produce
TLA+, invariants or configuration."""

from __future__ import annotations

from dataclasses import dataclass

from ..benchmark import Benchmark
from .candidate_schema import Candidate, CandidateValidationError, json_schema, parse_candidate
from .model_client import Message, ModelClient, ModelResponse, SamplingParams


@dataclass
class GenerationResult:
    response: ModelResponse
    candidate: Candidate | None
    schema_errors: list[str] | None


class ProtocolGenerator:
    def __init__(self, client: ModelClient, benchmark: Benchmark, params: SamplingParams,
                 use_structured_output: bool = True):
        self.client = client
        self.benchmark = benchmark
        self.params = params
        self.schema = json_schema(benchmark) if use_structured_output else None

    def generate(self, messages: list[Message], protocol_id: str, seed: int | None) -> GenerationResult:
        params = SamplingParams(temperature=self.params.temperature, top_p=self.params.top_p,
                                max_tokens=self.params.max_tokens, seed=seed)
        resp = self.client.complete(messages, params, self.schema)
        try:
            cand = parse_candidate(resp.text, self.benchmark, protocol_id=protocol_id)
            return GenerationResult(resp, cand, None)
        except CandidateValidationError as exc:
            return GenerationResult(resp, None, exc.errors)
