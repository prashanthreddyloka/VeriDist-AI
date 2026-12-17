"""Loading of trusted benchmark definitions and verification configurations.

A benchmark directory contains a TLA+ template with handler slots, a trusted
properties module, a vocabulary of guards and effects, and reference /
defective candidates. Nothing here is ever produced by a model.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from .paths import BENCHMARKS_DIR, CONFIGS_DIR


@dataclass(frozen=True)
class Guard:
    id: str
    tla: str
    description: str


@dataclass(frozen=True)
class Effect:
    id: str
    writes: dict[str, str]
    description: str


@dataclass(frozen=True)
class Handler:
    name: str
    node: str
    description: str
    writable: tuple[str, ...]
    guards: dict[str, Guard]
    effects: dict[str, Effect]
    reject_effects: dict[str, Effect]


@dataclass(frozen=True)
class VerificationConfig:
    """One concrete model-checking configuration (scale x fault model)."""

    name: str
    scale: dict[str, Any]
    fault_model: str
    faults: dict[str, Any]
    constants: dict[str, Any]
    check_deadlock: bool
    tier: str = "training"       # training | exploratory | confirmatory
    kind: str = "training"       # training | scale_only | fault_only | scale_and_fault

    def key(self) -> str:
        scale = ",".join(f"{k}={v}" for k, v in sorted(self.scale.items()))
        return f"{self.fault_model}[{scale}]"


@dataclass
class Benchmark:
    name: str
    title: str
    directory: Path
    template_text: str
    properties_text: str
    requirements_text: str
    handlers: dict[str, Handler]
    message_var: str
    scale_constants: list[str]
    fault_constants: dict[str, str]
    unsupported_faults: list[str]
    safety_invariants: list[str]
    witness_invariant: str | None
    witness_meaning: str
    deadlock_check_disabled_when: list[str]
    raw: dict[str, Any] = field(default_factory=dict)
    version: int = 1
    fair_spec: str = "FairSpec"
    liveness_properties: list[str] = field(default_factory=list)
    progress_invariants: list[str] = field(default_factory=list)

    # ------------------------------------------------------------------ hashes
    def trusted_files(self) -> dict[str, Path]:
        r = self.raw
        files = {
            "template": self.directory / r["template"],
            "properties": self.directory / r["properties"],
            "vocabulary": self.directory / r["vocabulary"],
            "benchmark": self.directory / "benchmark.yaml",
        }
        return files

    def trusted_hashes(self) -> dict[str, str]:
        return {k: sha256_file(p) for k, p in self.trusted_files().items()}

    # ---------------------------------------------------------- configurations
    def make_config(self, scale: dict[str, Any], fault_model: str,
                    fault_models: dict[str, dict[str, Any]] | None = None) -> VerificationConfig:
        fault_models = fault_models or load_fault_models()
        if fault_model not in fault_models:
            raise KeyError(f"unknown fault model {fault_model!r}")
        supported = self.raw.get("supported_fault_models")
        if supported is not None and fault_model not in supported:
            raise ValueError(f"benchmark {self.name} only supports fault models {supported}")
        faults = dict(fault_models[fault_model])
        for fault, value in faults.items():
            if fault in self.unsupported_faults and value:
                raise ValueError(f"benchmark {self.name} does not support fault {fault!r}")
        missing = [c for c in self.scale_constants if c not in scale]
        if missing:
            raise ValueError(f"scale is missing constants {missing}")
        constants: dict[str, Any] = {c: scale[c] for c in self.scale_constants}
        for fault, const in self.fault_constants.items():
            value = faults.get(fault, False if fault == "reorder" else 0)
            constants[const] = value
        bound = self.raw.get("max_loss_param")
        if bound and int(faults.get("loss", 0)) > int(scale[bound]):
            raise ValueError(f"{self.name}: loss budget {faults.get('loss')} exceeds {bound}={scale[bound]}; "
                             "liveness would be unattainable by construction")
        check_deadlock = bool(self.raw.get("deadlock_check", True)) and \
            not any(faults.get(f) for f in self.deadlock_check_disabled_when)
        name = f"{fault_model}-" + "-".join(f"{k}{scale[k]}" for k in self.scale_constants)
        return VerificationConfig(name=name, scale=dict(scale), fault_model=fault_model,
                                  faults=faults, constants=constants,
                                  check_deadlock=check_deadlock)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _effects(raw: dict[str, Any] | None) -> dict[str, Effect]:
    out: dict[str, Effect] = {}
    for eid, e in (raw or {}).items():
        out[eid] = Effect(id=eid, writes={k: str(v) for k, v in e["writes"].items()},
                          description=" ".join(str(e.get("description", "")).split()))
    return out


@lru_cache(maxsize=None)
def load_benchmark(name: str, root: Path | None = None) -> Benchmark:
    directory = (root or BENCHMARKS_DIR) / name
    raw = yaml.safe_load((directory / "benchmark.yaml").read_text())
    vocab = yaml.safe_load((directory / raw["vocabulary"]).read_text())
    handlers: dict[str, Handler] = {}
    for hname, h in vocab["handlers"].items():
        guards = {gid: Guard(id=gid, tla=str(g["tla"]),
                             description=" ".join(str(g.get("description", "")).split()))
                  for gid, g in (h.get("guards") or {}).items()}
        handlers[hname] = Handler(
            name=hname, node=h.get("node", ""),
            description=" ".join(str(h.get("description", "")).split()),
            writable=tuple(h["writable"]), guards=guards,
            effects=_effects(h.get("effects")),
            reject_effects=_effects(h.get("reject_effects")),
        )
        for eff in list(handlers[hname].effects.values()) + list(handlers[hname].reject_effects.values()):
            bad = set(eff.writes) - set(h["writable"])
            if bad:
                raise ValueError(f"{name}/{hname}/{eff.id} writes non-writable vars {bad}")
    req_path = directory / raw.get("requirements", "requirements.md")
    return Benchmark(
        name=raw["name"], title=raw.get("title", raw["name"]), directory=directory,
        template_text=(directory / raw["template"]).read_text(),
        properties_text=(directory / raw["properties"]).read_text(),
        requirements_text=req_path.read_text() if req_path.exists() else "",
        handlers=handlers, message_var=vocab.get("message_var", "m"),
        scale_constants=list(raw["scale_constants"]),
        fault_constants=dict(raw.get("fault_constants", {})),
        unsupported_faults=list(raw.get("unsupported_faults", [])),
        safety_invariants=list(raw["safety_invariants"]),
        witness_invariant=raw.get("witness_invariant"),
        witness_meaning=raw.get("witness_meaning", ""),
        deadlock_check_disabled_when=list(raw.get("deadlock_check_disabled_when", [])),
        raw=raw,
        version=int(raw.get("version", 1)),
        fair_spec=raw.get("fair_spec", "FairSpec"),
        liveness_properties=list(raw.get("liveness_properties", [])),
        progress_invariants=list(raw.get("progress_invariants", [])),
    )


def load_yaml_config(name: str) -> dict[str, Any]:
    return yaml.safe_load((CONFIGS_DIR / name).read_text())


def load_fault_models() -> dict[str, dict[str, Any]]:
    return load_yaml_config("fault_models.yaml")["fault_models"]


def list_benchmarks(root: Path | None = None) -> list[str]:
    base = root or BENCHMARKS_DIR
    return sorted(p.name for p in base.iterdir() if (p / "benchmark.yaml").exists())
