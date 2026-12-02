"""
LLM configuration and initialization.

Currently supports optional local Ollama integration.
Additional providers can be added after team agreement.
"""

from langchain_core.language_models.chat_models import BaseChatModel

from backend.core.settings import get_settings


DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434"


def get_llm() -> BaseChatModel:
    """
    Initialize and return the configured language model.

    Supported providers:
        - ollama

    Raises:
        ValueError: If the provider or model is not configured.
        ImportError: If the selected provider package is unavailable.
    """

    settings = get_settings()

    provider = (settings.llm_provider or "").strip().lower()

    if not provider:
        raise ValueError(
            "LLM provider is not configured. "
            "Set LLM_PROVIDER in the environment."
        )

    if provider == "ollama":
        model = (settings.llm_model or "").strip()

        if not model:
            raise ValueError(
                "LLM_MODEL is required when using Ollama."
            )

        try:
            from langchain_ollama import ChatOllama
        except ImportError as exc:
            raise ImportError(
                "Ollama integration is not installed. "
                "Install it using: pip install langchain-ollama"
            ) from exc

        base_url = (
            settings.llm_base_url or DEFAULT_OLLAMA_BASE_URL
        ).strip().rstrip("/")

        return ChatOllama(
            model=model,
            base_url=base_url,
            temperature=0,
        )

    raise ValueError(
        f"Unsupported LLM provider: '{settings.llm_provider}'. "
        "Currently supported providers: ollama."
    )
