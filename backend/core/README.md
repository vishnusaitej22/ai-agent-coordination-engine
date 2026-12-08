# Core Configuration

## 1. Purpose

The `backend/core` folder contains the application's configuration and Large Language Model (LLM) initialization components.

These components manage application settings and provide configured language models to backend agents.

The core configuration module supports M2's LLM integration and provides the configured model to agents such as the ResponseAgent.

## 2. Files in This Folder

### `settings.py`

Manages application configuration.

Responsibilities:
- Loads application settings.
- Reads environment variables and `.env` configuration.
- Stores the selected LLM provider and model.
- Manages API key configuration.
- Provides centralized configuration to other backend modules.
- Uses cached settings to avoid repeatedly loading configuration.

### `llm_config.py`

Responsible for initializing the configured language model.

Responsibilities:
- Reads LLM settings through `settings.py`.
- Validates the configured provider and model.
- Initializes the selected language model.
- Returns a LangChain `BaseChatModel` instance.
- Provides a common integration point for backend agents.

**Current implementation:** Ollama integration is implemented and tested using LangChain's `ChatOllama` integration.

The verified local development model is `llama3.2:3b`.

Production or cloud LLM provider selection should be coordinated with M1 before deployment.

## 3. Environment Variables

The application uses environment variables for configuration.

| Variable | Purpose |
|---|---|
| `APP_NAME` | Application name |
| `ENVIRONMENT` | Application environment |
| `DEBUG` | Enables or disables debug mode |
| `LOG_LEVEL` | Application logging level |
| `LLM_PROVIDER` | Selected LLM provider |
| `LLM_MODEL` | Selected model name |
| `LLM_API_KEY` | API key for providers that require authentication |
| `LLM_BASE_URL` | Provider API URL, when required |

API keys and other sensitive configuration must be stored locally in `.env` and must never be committed to GitHub.

### Example: Local Ollama Configuration

For local development using Ollama:

```env
LLM_PROVIDER=ollama
LLM_MODEL=llama3.2:3b
LLM_BASE_URL=http://127.0.0.1:11434
```

The local Ollama server must be running, and the configured model must be installed.

Install the model using:

```powershell
ollama pull llama3.2:3b
```

Verify the installed model:

```powershell
ollama list
```

The default local Ollama API address is:

`http://127.0.0.1:11434`

### PowerShell Configuration

Environment variables can also be configured directly in PowerShell:

```powershell
$env:LLM_PROVIDER = "ollama"
$env:LLM_MODEL = "llama3.2:3b"
$env:LLM_BASE_URL = "http://127.0.0.1:11434"
```

These values apply to the current PowerShell session.

**Important:** Set these variables before starting the FastAPI application. The workflow service initializes its agents when the application is loaded.

## 4. Python Dependencies

The core configuration uses:

- `pydantic`
- `pydantic-settings`
- `python-dotenv`
- `langchain-core`

### Ollama Integration

The shared backend requirements specify:

```text
langchain-core==1.8.4
langchain-ollama>=0.2.0,<1.0.0
```

The M2 implementation was successfully tested with:

| Package | Tested version |
|---|---|
| `langchain-core` | `1.8.4` |
| `langchain-ollama` | `0.3.10` |
| `ollama` | `0.6.4` |

Install backend dependencies from the repository root:

```powershell
python -m pip install -r .\backend\requirements.txt
```

Verify dependency compatibility:

```powershell
python -m pip check
```

## 5. How to Use

### Access Application Settings

```python
from backend.core.settings import get_settings

settings = get_settings()

print(settings.app_name)
```

### Initialize the Configured LLM

```python
from backend.core.llm_config import get_llm

llm = get_llm()

response = llm.invoke(
    "Explain the purpose of an AI agent."
)

print(response.content)
```

The returned language model is a LangChain `BaseChatModel` instance.

It can be injected into backend agents that support LLM dependency injection.

## 6. Integration with M2 Agents

The core configuration module supports the M2 agent implementation.

### BaseAgent

Location:

`backend/agents/base_agent.py`

The BaseAgent provides common functionality for specialized agents, including:

- Input validation.
- Success response creation.
- Error response creation.
- Failure logging.
- LLM invocation through the injected language model.

The BaseAgent provides common functionality and does not own the specialized agent's `execute()` implementation.

### ResponseAgent

Location:

`backend/agents/response_agent.py`

The ResponseAgent is responsible for generating the final user-facing response.

It:

- Receives the shared agent input.
- Uses system and response prompt templates.
- Processes workflow context.
- Invokes the configured LLM through BaseAgent.
- Returns a structured `AgentResponse`.

Prompt templates:

- `backend/agents/prompts/system_prompt.txt`
- `backend/agents/prompts/response_prompt.txt`

The generated response is returned through the `final_response` key in the response result.

### M7 Integration

M7's workflow orchestration initializes the M2 ResponseAgent using the configured LLM and shared M5 schemas:

- `AgentInput`
- `AgentResponse`
- `AgentError`

The configured LLM is injected into ResponseAgent, allowing the workflow to generate its final response through the M2 implementation.

When the LLM provider is configured and initialization succeeds, M7 can use the real ResponseAgent instead of its fallback implementation.

A successful workflow using the fallback agent does not demonstrate successful live LLM generation. Live integration should verify that the actual ResponseAgent is loaded and can invoke the configured model.

## 7. Error Handling

The LLM configuration handles configuration and initialization errors.

Common errors include:

- `ValueError`: The provider configuration is missing or unsupported, or required model configuration is invalid.
- `ImportError`: The required provider integration package is not installed.
- Connection errors: The configured Ollama server is unavailable.
- Model errors: The configured model is not available in the Ollama installation.

When initialization fails, M7 may use its fallback ResponseAgent. Application logs should be checked to identify the actual initialization problem.

## 8. Testing

### M2 BaseAgent and ResponseAgent Tests

Test BaseAgent:

```powershell
python -m pytest -v .\backend\tests\test_base_agent.py
```

Test ResponseAgent:

```powershell
python -m pytest -v .\backend\tests\test_response_agent.py
```

Run both M2 test modules:

```powershell
python -m pytest -v .\backend\tests\test_base_agent.py .\backend\tests\test_response_agent.py
```

### Full Project Test Suite

Run all project tests:

```powershell
python -m pytest -v
```

### Live Ollama Verification

Verify that Ollama is responding:

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/tags" -Method Get
```

Initialize the configured LLM:

```powershell
python -c "from backend.core.llm_config import get_llm; llm = get_llm(); print(type(llm).__name__); print(llm.invoke('Reply exactly: LLM integration successful.').content)"
```

### Verified Test Results

During M2 integration verification:

- M2 BaseAgent and ResponseAgent tests: 18 passed.
- Full project test suite: 99 passed, 0 failed, with one non-blocking deprecation warning.
- Actual ResponseAgent invocation using Ollama: successful.
- Live FastAPI workflow integration: completed successfully.

These results record the tests performed during development; rerun the commands above to verify a later version.

## 9. Current Development Status

| Component | Status |
|---|---|
| Application settings | Implemented |
| Environment variable support | Implemented |
| LLM configuration | Implemented |
| Ollama integration | Implemented and locally tested |
| ChatOllama initialization | Tested |
| BaseAgent implementation | Completed and tested |
| ResponseAgent implementation | Completed and tested |
| Shared M5 schema compatibility | Tested |
| M7 ResponseAgent integration | Live workflow tested |
| Shared dependency compatibility | Verified locally |
| Production/cloud provider selection | Requires team confirmation |

## 10. Ownership and Maintenance

**Module Owner:** M2 - LLM Integration and Base Agent Development

Primary responsibilities:

- BaseAgent implementation.
- ResponseAgent implementation.
- LLM configuration and initialization.
- Prompt template development.
- LLM integration testing.
- Agent response validation and error handling.

Changes to shared configuration, dependencies, provider selection and workflow integration should be coordinated with M1 and the relevant team members.

API keys, local environment files and runtime database files must not be committed to the repository.