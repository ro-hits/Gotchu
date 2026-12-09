import os

import pytest

# Set before gotchu.api.app is imported, so tests never use a real key.
os.environ["OPENROUTER_API_KEY"] = "test-key"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"
