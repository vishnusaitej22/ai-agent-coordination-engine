
# Core Configuration

## 1. Purpose

The `core` folder contains the application's configuration and LLM initialization components.

These components manage application settings and provide configured language models to backend agents.

## 2. Files in This Folder

### settings.py

Manages application configuration. It is responsible for:
- Loading application settings.
- Reading environment variables.
- Storing the selected LLM provider and model.
- Managing API keys securely.
- Providing configuration to other modules.

### llm_config.py

Responsible for LLM initialization.

It:
- Reads LLM settings from `settings.py`.
- Checks provider and model configuration.
- Initializes the selected language model.
- Returns a LangChain `BaseChatModel` instance.
- Provides a configurable integration point for additional providers.

**Current implementation:** Optional local Ollama integration is available for development and testing. The team's official provider and model selection is still pending.

## 3. Environment Variables

| Variable | Purpose |
|---|---|
| APP_NAME | Application name |
| ENVIRONMENT | Application environment |
| DEBUG | Enable or disable debug mode |
| LOG_LEVEL | Application logging level |
| LLM_PROVIDER | Selected LLM provider |
| LLM_MODEL | Selected model name |
| LLM_API_KEY | API key for providers that require one |
| LLM_BASE_URL | Provider API URL, when required |

API keys must be stored in a local `.env` file and must never be committed to GitHub.

### Example: Local Ollama Configuration

For local development with Ollama:

```env
LLM_PROVIDER=ollama
LLM_MODEL=llama3.2:3b
LLM_BASE_URL=http://127.0.0.1:11434
```

Ollama must be installed and running, and the configured model must be available locally.

The Ollama integration package can be installed with:

```powershell
python -m pip install "langchain-ollama==1.2.0"
```

This package is currently an optional local-development dependency and has not yet been added to the team's shared requirements.

## 4. Python Dependencies

The core configuration uses:

- pydantic
- pydantic-settings
- python-dotenv
- langchain-core

Optional Ollama integration:

- langchain-ollama

Python 3.11 is used for local development.

## 5. How to Use

Access application settings:

```python
from backend.core.settings import get_settings

settings = get_settings()

print(settings.app_name)
```

Initialize the configured language model:

```python
from backend.core.llm_config import get_llm

llm = get_llm()

response = llm.invoke("Explain the purpose of an AI agent.")

print(response.content)
```

The returned model can also be injected into an agent that accepts a `BaseChatModel`, such as the M2 ResponseAgent.

## 6. Error Handling

The LLM configuration raises:

- `ValueError` when the provider is missing.
- `ValueError` when the selected provider is unsupported.
- `ValueError` when the Ollama model is missing.
- `ImportError` when the optional Ollama integration package is unavailable.

## 7. Current Development Status

| Component | Status |
|---|---|
| Application settings | Implemented |
| Environment variable support | Implemented |
| Secure API key configuration | Prepared |
| LLM configuration structure | Implemented |
| Optional Ollama integration | Implemented and locally tested |
| Official team provider selection | Pending |
| Additional provider integrations | Pending |

## 8. Testing

LLM configuration tests are located in:

`backend/tests/test_llm_config.py`

The tests cover provider validation, model validation, Ollama initialization, default URL handling, and configuration normalization.

## 9. Ownership

**Module Owner:** M2 – LLM Integration and Base Agent Development

Changes to shared configuration and provider selection should be coordinated with M1 and the relevant team members.
