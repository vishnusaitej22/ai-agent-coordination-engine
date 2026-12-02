
import sys
from types import ModuleType, SimpleNamespace

import pytest

from backend.core import llm_config


class FakeChatOllama:
    """Mock Ollama chat model for unit testing."""

    def __init__(self, **kwargs):
        self.kwargs = kwargs


@pytest.fixture(autouse=True)
def install_fake_chat_ollama(monkeypatch):
    """Provide a fake Ollama module without requiring its package."""

    fake_module = ModuleType("langchain_ollama")
    fake_module.ChatOllama = FakeChatOllama

    monkeypatch.setitem(
        sys.modules,
        "langchain_ollama",
        fake_module,
    )


def make_settings(**overrides):
    """Create test settings without reading the real .env file."""

    defaults = {
        "llm_provider": "ollama",
        "llm_model": "llama3.2:3b",
        "llm_base_url": "http://127.0.0.1:11434",
    }

    defaults.update(overrides)

    return SimpleNamespace(**defaults)


def test_missing_provider_raises_error(monkeypatch):
    monkeypatch.setattr(
        llm_config,
        "get_settings",
        lambda: make_settings(llm_provider=None),
    )

    with pytest.raises(
        ValueError,
        match="LLM provider is not configured",
    ):
        llm_config.get_llm()


def test_unsupported_provider_raises_error(monkeypatch):
    monkeypatch.setattr(
        llm_config,
        "get_settings",
        lambda: make_settings(llm_provider="unknown"),
    )

    with pytest.raises(
        ValueError,
        match="Unsupported LLM provider",
    ):
        llm_config.get_llm()


def test_missing_ollama_model_raises_error(monkeypatch):
    monkeypatch.setattr(
        llm_config,
        "get_settings",
        lambda: make_settings(llm_model=None),
    )

    with pytest.raises(
        ValueError,
        match="LLM_MODEL is required",
    ):
        llm_config.get_llm()


def test_ollama_initializes_with_configured_settings(monkeypatch):
    monkeypatch.setattr(
        llm_config,
        "get_settings",
        lambda: make_settings(),
    )

    model = llm_config.get_llm()

    assert isinstance(model, FakeChatOllama)
    assert model.kwargs == {
        "model": "llama3.2:3b",
        "base_url": "http://127.0.0.1:11434",
        "temperature": 0,
    }


def test_ollama_uses_default_url_when_not_configured(monkeypatch):
    monkeypatch.setattr(
        llm_config,
        "get_settings",
        lambda: make_settings(llm_base_url=None),
    )

    model = llm_config.get_llm()

    assert (
        model.kwargs["base_url"]
        == llm_config.DEFAULT_OLLAMA_BASE_URL
    )


def test_ollama_configuration_values_are_trimmed(monkeypatch):
    monkeypatch.setattr(
        llm_config,
        "get_settings",
        lambda: make_settings(
            llm_provider=" OLLAMA ",
            llm_model=" llama3.2:3b ",
            llm_base_url=" http://127.0.0.1:11434/ ",
        ),
    )

    model = llm_config.get_llm()

    assert model.kwargs["model"] == "llama3.2:3b"
    assert model.kwargs["base_url"] == "http://127.0.0.1:11434"
