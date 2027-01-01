from collections.abc import Iterator

import pytest

from app.config import get_settings


@pytest.fixture(autouse=True)
def settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Tests never use the real .env values: the environment wins over the file."""
    monkeypatch.setenv("CITY_KEY", "test-key")
    monkeypatch.setenv("BRAIN", "fake")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
