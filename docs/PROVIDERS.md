# Provider setup

Copy `apps/api/.env.example` to `apps/api/.env`. Keys are server environment variables, never `NEXT_PUBLIC_*` values. Restart both the API and worker after configuration changes. Do not commit the filled `.env` file.

## Start with Gemini

```dotenv
AI_PROVIDER=gemini
GEMINI_API_KEY=your-key-here
GEMINI_MODEL=gemini-3.5-flash-lite
EMBEDDING_PROVIDER=none
```

This uses Gemini for explanations and the local keyword index for retrieval. It lets you test your chat key without consuming embedding quota. To enable semantic retrieval too, set `EMBEDDING_PROVIDER=gemini`, restart both services, and reindex the documents. The worker uses `gemini-embedding-001` with 768-dimensional output. Reindexing sends extracted notes to the embedding vendor. A question sends retrieved passages, the question, and the most recent three chat exchanges to the selected answer vendor; original PDFs are not sent by these adapters.

The default is Gemini 3.5 Flash-Lite, which returned a valid cited answer on the full public-notes diagnostic in 2.45 seconds on November 16, 2026. Gemini 3.8 Flash also passed a short check but returned overloads or timed out on longer requests during this investigation. The smaller model favors responsiveness; answer quality on difficult questions still needs evaluation. See [Google's model documentation](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite). Model IDs are configurable because availability and deprecation schedules change. Review [Google's current deprecations](https://ai.google.dev/gemini-api/docs/deprecations) and your account's accessible models when configuring a key. Other vendors' defaults are examples, not a guarantee of account access or indefinite availability.

Gemini 3 models default to `thinkingLevel=low` for short, source-grounded answers. Set `GEMINI_THINKING_LEVEL=high` for greater reasoning effort when the selected model supports it, or set an empty value to omit the parameter. Non-Gemini-3 models omit it unless explicitly configured. This changes the latency/reasoning tradeoff; low thinking is not a guarantee of correctness.

## Supported adapters

| Provider                 | Key variable                | Model variable     | API contract                                       |
| ------------------------ | --------------------------- | ------------------ | -------------------------------------------------- |
| Google Gemini            | `GEMINI_API_KEY`            | `GEMINI_MODEL`     | Native generateContent + JSON schema               |
| OpenAI                   | `OPENAI_API_KEY`            | `OPENAI_MODEL`     | Chat Completions                                   |
| Anthropic Claude         | `ANTHROPIC_API_KEY`         | `ANTHROPIC_MODEL`  | Native Messages; configurable `ANTHROPIC_VERSION`  |
| Mistral                  | `MISTRAL_API_KEY`           | `MISTRAL_MODEL`    | OpenAI-compatible chat                             |
| Groq                     | `GROQ_API_KEY`              | `GROQ_MODEL`       | OpenAI-compatible chat                             |
| DeepSeek                 | `DEEPSEEK_API_KEY`          | `DEEPSEEK_MODEL`   | OpenAI-compatible chat                             |
| xAI                      | `XAI_API_KEY`               | `XAI_MODEL`        | Chat Completions                                   |
| Together                 | `TOGETHER_API_KEY`          | `TOGETHER_MODEL`   | OpenAI-compatible chat                             |
| OpenRouter               | `OPENROUTER_API_KEY`        | `OPENROUTER_MODEL` | OpenAI-compatible chat                             |
| Cohere                   | `COHERE_API_KEY`            | `COHERE_MODEL`     | Native v2 Chat                                     |
| Ollama                   | none; `OLLAMA_ENABLED=true` | `OLLAMA_MODEL`     | Local `/api/chat` with JSON schema                 |
| Custom / Azure OpenAI v1 | `CUSTOM_API_KEY`            | `CUSTOM_MODEL`     | Configured `CUSTOM_BASE_URL` + `/chat/completions` |
| Evidence mode            | none                        | none               | Deterministic source excerpts, no model            |

Set any subset of keys. The model selector enables configured entries. “Available” means configured; it does not verify key validity, billing, network reachability, or model access. The application never automatically fails over to another vendor because that would send your notes to a vendor you did not select. A failed call reports an actionable error and preserves the question for retry.

For Ollama, install Ollama separately, pull the chat model named in `OLLAMA_MODEL`, and set `OLLAMA_ENABLED=true`. Pull a compatible 768-dimensional embedding model separately if you set `EMBEDDING_PROVIDER=ollama`. Hardware requirements depend on the chosen models. No model downloads are bundled here.

The custom endpoint is an administrator-only environment setting, never a URL supplied by uploaded text or the browser. For Azure, use the documented OpenAI v1 base URL and a deployment name your resource exposes. Azure variants requiring different versioned routes or Entra authentication are outside this adapter's contract. AWS Bedrock and Google Vertex IAM are not native integrations in this release.

## Embeddings and reindexing

Chat and embeddings are separate choices. You can use Gemini embeddings with Claude chat, or keyword retrieval with any chat provider. Supported embedding backends are `none`, `gemini`, `openai`, and `ollama`.

The database stores a provider/model/dimension fingerprint with each document. An incompatible stored vector is ignored; keyword search still works. After changing embeddings, reindex each ready note:

Use the circular-arrow **Reindex** button on a ready note in the library. The API equivalent is `POST /api/documents/<document-id>/retry` with the current workspace cookie. Re-uploading an identical file without reindexing it reuses its existing index. Existing conversation source snapshots do not automatically gain new content.

## Verification and failures

The test suite checks request payloads, response normalization, JSON validation, citation IDs, secret-safe error messages, and embedding shapes with mocked HTTP calls. These are contract tests, not live vendor certification. No paid live-provider test was performed without a configured key.

- HTTP 401/403: check the key, permissions and region availability.
- HTTP 404: check the model ID and endpoint, especially a custom deployment.
- HTTP 429: wait or inspect provider quota/billing.
- HTTP 503: the model may be overloaded even when the key and model are valid. The app retries temporary 502/503/504 responses on the same endpoint up to twice, with 1-second and 2-second waits. It does not silently switch vendors or models.
- Invalid JSON: retry or choose a model that follows structured instructions reliably.
- Invalid citation IDs: the answer is replaced with an insufficient-evidence response.
- Documents stay queued: start the separate worker.

Quota, authentication, and network-timeout errors are not automatically retried. An explicit temporary 502/503/504 service response is retried at most twice. This favors recovery from brief outages at the cost of additional latency; provider usage accounting may differ. Usage/token accounting and budget enforcement are later deployment work. Provider terms and billing remain separate from the app.

Check a configured provider without sending any uploaded documents:

```powershell
.\.venv\Scripts\python.exe scripts\check_ai.py
# Test the full retrieval prompt on the included public course notes:
.\.venv\Scripts\python.exe scripts\check_ai.py --sample-notes
# Test another Gemini model for this invocation only, without editing .env:
.\.venv\Scripts\python.exe scripts\check_ai.py --model <accessible-model-id>
```

The command sends one small public example through the app's generation adapter and validates its citation. It never prints the key or reads private notes. A successful check tests generation as well as configuration; listing a model alone cannot prove it is currently serving requests.

The Next.js `/api` proxy uses a finite 300-second timeout, covering the backend's three attempts of up to 90 seconds plus backoff and persistence. Its original 30-second default could terminate a slow Gemini request before the answer reached the browser. Production reverse proxies and hosting request limits must also accommodate the chosen budget; this local setting cannot override a hosting platform's limit.

## Official references

Adapters use the documented [Gemini generation](https://ai.google.dev/api/generate-content) and [embedding](https://ai.google.dev/api/embeddings) APIs, [OpenAI Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create), [Anthropic Messages](https://platform.claude.com/docs/en/api/messages), and [Cohere v2 Chat](https://docs.cohere.com/v2/reference/chat).

The shared adapter is based on the vendors' API contracts: [Mistral](https://docs.mistral.ai/api), [Groq](https://console.groq.com/docs/openai), [DeepSeek](https://api-docs.deepseek.com/), [xAI](https://docs.x.ai/docs/api-reference), [Together](https://docs.together.ai/docs/openai-api-compatibility), [OpenRouter](https://openrouter.ai/docs/api-reference/overview), and [Ollama](https://docs.ollama.com/api). Check these references when adding a new model family; matching endpoint names does not guarantee identical parameter support.
