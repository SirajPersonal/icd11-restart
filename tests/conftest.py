import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="session")
def coder():
    """One Coder for the whole run; building the index takes about 20 s."""
    from coder import Coder

    return Coder.load()


@pytest.fixture(autouse=True)
def no_real_api(monkeypatch):
    """No test may reach a real API or a gateway configured on the host."""
    for k in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_BASE_URL", "ANTHROPIC_BASE_URL",
              "HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "NO_PROXY", "no_proxy",
              "CODER_OPENAI_URL", "CODER_ANTHROPIC_URL", "CODER_MODEL", "CODER_BUDGET_USD",
              "CODER_DEADLINE_S", "CODER_WORKERS", "CODER_FLUSH_S"):
        monkeypatch.delenv(k, raising=False)
