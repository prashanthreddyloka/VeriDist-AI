"""Model-independent generation interface.

Providers
---------
* ``openai``            – OpenAI Chat Completions API.
* ``openai_compatible`` – any server speaking the same API (Qwen via vLLM,
                          Ollama, OpenRouter, DashScope, Together, ...).
* ``anthropic``         – Anthropic Messages API.
* ``random``            – uniform random sampling over the trusted
                          vocabulary. Not an LLM: a search baseline that
                          tells us how hard each benchmark is by chance.
* ``replay``            – replays recorded responses (exact re-analysis).
* ``scripted``          – fixed responses, for tests.

HTTP is done with the standard library so that the core framework has no
provider SDK dependency. Infrastructure failures (network, 429, 5xx) are
retried with exponential backoff and never count against a run's candidate
budget; persistent failures raise ``ModelInfrastructureError``.
"""

from __future__ import annotations

import json
import os
import random
import time
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..benchmark import Benchmark


@dataclass
class Message:
    role: str  # "system" | "user" | "assistant"
    content: str


@dataclass
class ModelResponse:
    text: str
    model_id: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_seconds: float = 0.0
    infra_retries: int = 0
    finish_reason: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class SamplingParams:
    temperature: float = 0.7
    top_p: float | None = None
    max_tokens: int = 2000
    seed: int | None = None


class ModelInfrastructureError(Exception):
    """The provider could not be reached / kept failing. Not a model error."""


class ModelClient(ABC):
    provider: str = "abstract"

    def __init__(self, model: str, **kwargs: Any):
        self.model = model
        self.options = kwargs

    @abstractmethod
    def complete(self, messages: list[Message], params: SamplingParams,
                 json_schema: dict[str, Any] | None = None) -> ModelResponse:
        ...

    def describe(self) -> dict[str, Any]:
        return {"provider": self.provider, "model": self.model}


# ------------------------------------------------------------------ HTTP base
class _HTTPClient(ModelClient):
    max_retries = 6
    backoff_base = 2.0
    timeout = 180

    def _post(self, url: str, headers: dict[str, str], body: dict[str, Any]) -> tuple[dict, int]:
        data = json.dumps(body).encode()
        last_err: Exception | None = None
        for attempt in range(self.max_retries):
            req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json",
                                                                   **headers}, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    return json.loads(resp.read().decode()), attempt
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode(errors="replace")[:500]
                if exc.code in (408, 409, 429) or exc.code >= 500:
                    last_err = ModelInfrastructureError(f"HTTP {exc.code}: {detail}")
                else:
                    raise ModelInfrastructureError(f"HTTP {exc.code}: {detail}") from exc
            except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
                last_err = exc
            time.sleep(min(60.0, self.backoff_base ** attempt + random.random()))
        raise ModelInfrastructureError(f"provider unreachable after {self.max_retries} attempts: {last_err}")


class OpenAIClient(_HTTPClient):
    provider = "openai"

    def __init__(self, model: str, base_url: str | None = None, api_key_env: str = "OPENAI_API_KEY",
                 structured_output: bool = True, **kwargs: Any):
        super().__init__(model, **kwargs)
        self.base_url = (base_url or os.environ.get("OPENAI_BASE_URL") or
                         "https://api.openai.com/v1").rstrip("/")
        self.api_key = os.environ.get(api_key_env, "")
        self.structured_output = structured_output
        if not self.api_key and "api.openai.com" in self.base_url:
            raise ModelInfrastructureError(f"environment variable {api_key_env} is not set")

    def complete(self, messages: list[Message], params: SamplingParams,
                 json_schema: dict[str, Any] | None = None) -> ModelResponse:
        body: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "max_completion_tokens" if self.provider == "openai" else "max_tokens": params.max_tokens,
        }
        # Some models reject sampling parameters; this must be established by
        # `veridist smoke` and configured per model, never silently dropped.
        if not self.options.get("omit_temperature"):
            body["temperature"] = params.temperature
        if params.top_p is not None:
            body["top_p"] = params.top_p
        if params.seed is not None and not self.options.get("omit_seed"):
            body["seed"] = params.seed
        if self.options.get("reasoning_effort") is not None:
            body["reasoning_effort"] = self.options["reasoning_effort"]
        if json_schema is not None and self.structured_output:
            body["response_format"] = {"type": "json_schema", "json_schema": {
                "name": "candidate", "schema": json_schema, "strict": False}}
        elif json_schema is not None:
            body["response_format"] = {"type": "json_object"}
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        t0 = time.monotonic()
        if self.options.get("budget_guard"):
            from .api_budget import BudgetStopped, reserve, settle
            if self.base_url != "https://api.openai.com/v1":
                raise ModelInfrastructureError("Budgeted pilot requires the standard OpenAI endpoint")
            # No automatic retry: a failed/ambiguous HTTP request could be billed.
            self.max_retries = 1
            try:
                reservation = reserve(self.model, body)
            except BudgetStopped as exc:
                raise ModelInfrastructureError(str(exc)) from exc
            data, retries = self._post(f"{self.base_url}/chat/completions", headers, body)
            settle(reservation, self.model, data.get("usage") or {})
        else:
            data, retries = self._post(f"{self.base_url}/chat/completions", headers, body)
        choice = (data.get("choices") or [{}])[0]
        usage = data.get("usage") or {}
        return ModelResponse(
            text=(choice.get("message") or {}).get("content") or "",
            model_id=data.get("model", self.model),
            input_tokens=int(usage.get("prompt_tokens", 0)),
            output_tokens=int(usage.get("completion_tokens", 0)),
            latency_seconds=time.monotonic() - t0, infra_retries=retries,
            finish_reason=choice.get("finish_reason"),
            raw={"id": data.get("id"), "system_fingerprint": data.get("system_fingerprint"),
                 "structured_output": ("json_schema" if (json_schema is not None and self.structured_output)
                                       else "json_object" if json_schema is not None else "none"),
                 "usage": usage})


class OpenAICompatibleClient(OpenAIClient):
    provider = "openai_compatible"

    def __init__(self, model: str, base_url: str | None = None,
                 api_key_env: str = "OPENAI_COMPATIBLE_API_KEY",
                 structured_output: bool = False, **kwargs: Any):
        base_url = base_url or os.environ.get("OPENAI_COMPATIBLE_BASE_URL", "http://localhost:11434/v1")
        super().__init__(model, base_url=base_url, api_key_env=api_key_env,
                         structured_output=structured_output, **kwargs)


class AnthropicClient(_HTTPClient):
    """Anthropic Messages API.

    ``structured_output: tool`` (default) forces a single tool call whose
    ``input_schema`` is the candidate JSON Schema, the Anthropic counterpart of
    OpenAI's ``response_format: json_schema``. ``structured_output: none``
    relies on the prompt alone. Which mode was used is recorded per attempt;
    the two modes are NOT assumed to be equivalent (see research/experiment_design.md).
    """

    provider = "anthropic"

    def __init__(self, model: str, api_key_env: str = "ANTHROPIC_API_KEY",
                 base_url: str = "https://api.anthropic.com", structured_output: str | bool = "tool",
                 **kwargs: Any):
        super().__init__(model, **kwargs)
        self.structured_output = "tool" if structured_output is True else (structured_output or "none")
        self.api_key = os.environ.get(api_key_env, "")
        self.base_url = base_url.rstrip("/")
        if not self.api_key:
            raise ModelInfrastructureError(f"environment variable {api_key_env} is not set")

    def complete(self, messages: list[Message], params: SamplingParams,
                 json_schema: dict[str, Any] | None = None) -> ModelResponse:
        system = "\n\n".join(m.content for m in messages if m.role == "system")
        convo = [{"role": m.role, "content": m.content} for m in messages if m.role != "system"]
        body: dict[str, Any] = {"model": self.model, "max_tokens": params.max_tokens, "messages": convo}
        if not self.options.get("omit_temperature"):
            body["temperature"] = params.temperature
        if system:
            body["system"] = system
        if params.top_p is not None:
            body["top_p"] = params.top_p
        mode = self.structured_output if json_schema is not None else "none"
        if mode == "tool":
            body["tools"] = [{"name": "submit_candidate",
                              "description": "Submit the candidate protocol.",
                              "input_schema": json_schema}]
            body["tool_choice"] = {"type": "tool", "name": "submit_candidate"}
        headers = {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"}
        t0 = time.monotonic()
        data, retries = self._post(f"{self.base_url}/v1/messages", headers, body)
        blocks = data.get("content", [])
        tool = next((b for b in blocks if b.get("type") == "tool_use"), None)
        if tool is not None:
            text = json.dumps(tool.get("input", {}))
        else:
            text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
        usage = data.get("usage") or {}
        return ModelResponse(text=text, model_id=data.get("model", self.model),
                             input_tokens=int(usage.get("input_tokens", 0)),
                             output_tokens=int(usage.get("output_tokens", 0)),
                             latency_seconds=time.monotonic() - t0, infra_retries=retries,
                             finish_reason=data.get("stop_reason"),
                             raw={"id": data.get("id"), "structured_output": mode, "usage": usage})


# --------------------------------------------------------------- baselines
class RandomVocabularyClient(ModelClient):
    """Uniform random candidate from the benchmark vocabulary.

    For each handler and each guard, the guard is independently placed in
    {absent, accept, wait} with equal probability; each effect / reject
    effect is included with probability 1/2, re-sampling until no two
    effects write the same variable (rejection sampling keeps the
    distribution uniform over the *valid* candidate space).
    """

    provider = "random"

    def __init__(self, model: str = "uniform-vocabulary", benchmark: Benchmark | None = None,
                 **kwargs: Any):
        super().__init__(model, **kwargs)
        if benchmark is None:
            raise ValueError("random client needs the benchmark")
        self.benchmark = benchmark

    def _effects(self, rng: random.Random, table) -> list[str]:
        while True:
            chosen = [e for e in sorted(table) if rng.random() < 0.5]
            written: set[str] = set()
            ok = True
            for e in chosen:
                if written & set(table[e].writes):
                    ok = False
                    break
                written |= set(table[e].writes)
            if ok:
                return chosen

    def sample(self, rng: random.Random) -> dict[str, Any]:
        rules = []
        for h in self.benchmark.handlers.values():
            acc, wait = [], []
            for g in sorted(h.guards):
                r = rng.randrange(3)
                if r == 1:
                    acc.append(g)
                elif r == 2:
                    wait.append(g)
            rules.append({"handler": h.name, "accept_guards": acc, "wait_guards": wait,
                          "effects": self._effects(rng, h.effects),
                          "reject_effects": self._effects(rng, h.reject_effects)})
        return {"benchmark": self.benchmark.name, "rules": rules,
                "rationale": "uniform random sample (non-LLM baseline)"}

    def complete(self, messages: list[Message], params: SamplingParams,
                 json_schema: dict[str, Any] | None = None) -> ModelResponse:
        rng = random.Random(params.seed)
        return ModelResponse(text=json.dumps(self.sample(rng)), model_id=self.model)


class ScriptedClient(ModelClient):
    """Returns pre-defined responses in order (tests, demonstrations)."""

    provider = "scripted"

    def __init__(self, model: str = "scripted", responses: list[str] | None = None, **kwargs: Any):
        super().__init__(model, **kwargs)
        self.responses = list(responses or [])
        self.calls: list[list[Message]] = []

    def complete(self, messages: list[Message], params: SamplingParams,
                 json_schema: dict[str, Any] | None = None) -> ModelResponse:
        self.calls.append(list(messages))
        if not self.responses:
            raise ModelInfrastructureError("scripted client ran out of responses")
        text = self.responses.pop(0)
        return ModelResponse(text=text, model_id=self.model,
                             input_tokens=sum(len(m.content) // 4 for m in messages),
                             output_tokens=len(text) // 4)


class ReplayClient(ModelClient):
    """Replays responses recorded in an attempts.jsonl file, keyed by
    (run_id, attempt). Allows re-running verification and analysis on the
    exact model outputs of an earlier experiment without new API calls."""

    provider = "replay"

    def __init__(self, model: str, attempts_file: str | Path, **kwargs: Any):
        super().__init__(model, **kwargs)
        self.table: dict[tuple[str, int], dict[str, Any]] = {}
        for line in Path(attempts_file).read_text().splitlines():
            if line.strip():
                rec = json.loads(line)
                self.table[(rec["run_id"], int(rec["attempt"]))] = rec
        self.key: tuple[str, int] | None = None

    def complete(self, messages: list[Message], params: SamplingParams,
                 json_schema: dict[str, Any] | None = None) -> ModelResponse:
        if self.key is None or self.key not in self.table:
            raise ModelInfrastructureError(f"no recorded response for {self.key}")
        rec = self.table[self.key]
        return ModelResponse(text=rec["response_text"], model_id=rec.get("model_id", self.model),
                             input_tokens=rec.get("input_tokens", 0),
                             output_tokens=rec.get("output_tokens", 0))


PROVIDERS = {
    "openai": OpenAIClient,
    "openai_compatible": OpenAICompatibleClient,
    "anthropic": AnthropicClient,
    "random": RandomVocabularyClient,
    "scripted": ScriptedClient,
    "replay": ReplayClient,
}


def _search_providers() -> dict[str, type]:
    from ..search.baselines import CexLocalSearchClient, EnumerationClient
    return {"enumeration": EnumerationClient, "cex_local_search": CexLocalSearchClient}


def make_client(spec: dict[str, Any], benchmark: Benchmark | None = None) -> ModelClient:
    spec = dict(spec)
    provider = spec.pop("provider")
    model = os.path.expandvars(str(spec.pop("model", provider)))
    for k in ("pricing", "label", "sampling", "notes"):
        spec.pop(k, None)
    cls = {**PROVIDERS, **_search_providers()}[provider]
    if provider in ("random", "enumeration", "cex_local_search"):
        return cls(model, benchmark=benchmark, **spec)
    return cls(model, **spec)
