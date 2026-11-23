# DeepSeek cloud integration

Configure these values in the local, ignored .env file at the repository root.

```dotenv
DEEPSEEK_API_KEY=your-own-key
TRIGUARD_PROVIDER_MODE=deepseek
TRIGUARD_MODEL_NAME=deepseek-flash
TRIGUARD_MODEL_MAX_TOKENS=1024
TRIGUARD_MODEL_TIMEOUT=45
```

Restart the API and Celery worker after editing configuration. Start PostgreSQL and Redis and run migrations as described in getting-started.md.
A configured key does not establish service availability, account balance or access rights.

Cloud requests can incur charges. The client does not automatically retry them or upload the full audit log.
Use synthetic documents. L1 checks published output, and the provider adapter validates response structure and completion status.
LangGraph and LangChain Runnable coordinate calls. The workflow records model identity and token usage.
The initial integration handled text generation. See agent-demo.md for the subsequent native tool-calling workflow.

API reference: https://api-docs.deepseek.com/api/create-chat-completion/
Provider unit tests use httpx.MockTransport and require no key or API expenditure.
