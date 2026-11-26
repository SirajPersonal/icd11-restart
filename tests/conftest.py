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
