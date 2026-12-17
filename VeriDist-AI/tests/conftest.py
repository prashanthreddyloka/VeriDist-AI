import shutil

import pytest

from veridist.paths import TLA_TOOLS_JAR


def tlc_available() -> bool:
    return TLA_TOOLS_JAR.exists() and shutil.which("java") is not None


requires_tlc = pytest.mark.skipif(not tlc_available(), reason="needs Java and tools/tla2tools.jar")
