"""Integrity protection for trusted verification artefacts.

The AI must never control the verification criteria. This module enforces
that at run time:

* The template, properties module, vocabulary and benchmark definition of
  every benchmark are hashed into ``benchmarks/MANIFEST.json``. Before every
  TLC run the current files are re-hashed and compared; any mismatch aborts
  verification with ``IntegrityError``.
* A compiled specification must equal the trusted template outside the
  handler slots, so a compiler bug or tampering cannot alter the
  environment, fault model, ghost variables or initial state.

Updating the manifest is a deliberate, human action (``veridist manifest
--update``) that shows up in version control.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

from ..paths import BENCHMARKS_DIR

if TYPE_CHECKING:
    from ..benchmark import Benchmark

MANIFEST = BENCHMARKS_DIR / "MANIFEST.json"
SLOT = re.compile(r"\(\*@HANDLER ([A-Za-z_][A-Za-z0-9_]*)@\*\)")


class IntegrityError(Exception):
    pass


def load_manifest(path: Path = MANIFEST) -> dict[str, dict[str, str]]:
    if not path.exists():
        return {}
    return json.loads(path.read_text())


def write_manifest(benchmarks: list["Benchmark"], path: Path = MANIFEST) -> dict:
    data = {b.name: b.trusted_hashes() for b in benchmarks}
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    _manifest_cached.cache_clear()
    return data


@lru_cache(maxsize=None)
def _manifest_cached(path: str) -> str:
    p = Path(path)
    return p.read_text() if p.exists() else "{}"


def check_trusted_files(benchmark: "Benchmark", manifest_path: Path = MANIFEST) -> None:
    manifest = json.loads(_manifest_cached(str(manifest_path)))
    expected = manifest.get(benchmark.name)
    if expected is None:
        raise IntegrityError(f"benchmark {benchmark.name!r} is not in {manifest_path}; "
                             "run `veridist manifest --update` after human review")
    actual = benchmark.trusted_hashes()
    bad = [k for k in expected if actual.get(k) != expected[k]]
    if bad:
        raise IntegrityError(f"trusted files of {benchmark.name!r} changed since review: {bad}")
    # The in-memory copies used for verification must equal the files on disk.
    from ..benchmark import sha256_file  # noqa: F401  (import cycle guard)
    import hashlib
    if hashlib.sha256(benchmark.properties_text.encode()).hexdigest() != expected["properties"]:
        raise IntegrityError("in-memory properties module differs from the reviewed file")
    if hashlib.sha256(benchmark.template_text.encode()).hexdigest() != expected["template"]:
        raise IntegrityError("in-memory template differs from the reviewed file")


def check_compiled_spec(spec_text: str, benchmark: "Benchmark") -> None:
    """Verify that ``spec_text`` is the trusted template with only the handler
    slots filled in."""
    template = benchmark.template_text
    parts = SLOT.split(template)
    # parts = [text0, name1, text1, name2, text2, ...]
    fixed = parts[0::2]
    body = spec_text
    # Strip the one-line compiler header.
    if body.startswith("\\* Compiled by veridist"):
        body = body.split("\n", 1)[1]
    pos = 0
    for i, chunk in enumerate(fixed):
        idx = body.find(chunk, pos)
        if idx < 0 or (i == 0 and idx != 0):
            raise IntegrityError("compiled specification deviates from the trusted template")
        pos = idx + len(chunk)
    if pos != len(body):
        raise IntegrityError("compiled specification has trailing content")
