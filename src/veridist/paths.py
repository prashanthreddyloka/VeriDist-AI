"""Repository-relative paths, overridable through environment variables."""

from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(os.environ.get("VERIDIST_ROOT", Path(__file__).resolve().parents[2]))
BENCHMARKS_DIR = REPO_ROOT / "benchmarks"
CONFIGS_DIR = REPO_ROOT / "configs"
PROMPTS_DIR = REPO_ROOT / "prompts"
RESULTS_DIR = Path(os.environ.get("VERIDIST_RESULTS", REPO_ROOT / "results"))
TLA_TOOLS_JAR = Path(os.environ.get("TLA_TOOLS_JAR", REPO_ROOT / "tools" / "tla2tools.jar"))
