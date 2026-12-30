# IntelliArchive

**Study with Studio** · Organize your notes, ask questions, and check answers against the original pages.

IntelliArchive is a local-first study workspace built with **Next.js, TypeScript, and FastAPI**. Upload course notes, organize them by subject, and ask questions through a retrieval-augmented generation (RAG) pipeline. Answers link to the supporting document and page so you can check the evidence yourself.

[Using Studio](#using-studio) · [Getting started](#getting-started) · [Model setup](#configure-a-model) · [Architecture](#architecture) · [Verification](#tests-and-evaluation) · [Troubleshooting](#troubleshooting)

![Studio study desk showing subject folders, search, and the notes list](assets/studio-desk.png)

## Using Studio

Studio opens at the workspace root. The screenshot shows an example library. A new workspace starts with a General subject.

| To | In Studio |
| --- | --- |
| Make room for notes | Click **Collapse sidebar** beside the logo. The compact sidebar keeps Home, Study chat, Bookmarks, subject and chat creation, settings, and the theme switch. Click **Expand sidebar** for the subject list and recent chats. |
| Navigate on mobile | Use the menu button to open the full drawer. Tap outside it or press Escape to dismiss it. |
| Add course material | Choose **Upload notes** and pick a subject, or use **New subject** without leaving the dialog. Files you already selected stay in the list. |
| Find a note | Open a subject folder or press `/` in the library to focus search. Switch between list and grid views, or bookmark notes for quick access. |
| Check an answer | Open a citation to read the source. Use the fixed arrows or enter a page number and press **Enter** or **Go**. Choose **Original** to download the file. |
| Manage a note | Open the three-dot menu beside the note to retry a failed upload, reindex a ready note, or delete it. |

The desktop sidebar preference, bookmarks, and theme are stored in the current browser. They do not sync between devices. The mobile drawer works independently of the desktop setting.

The [design gallery](http://127.0.0.1:3000/designs) compares Studio, Folio, and Signal with sample data. These previews keep changes in memory. Use the [main workspace](http://127.0.0.1:3000/) for saved notes.

## Features

- **Light and dark themes:** a sun/moon toggle remembers your browser preference and initially follows your system theme.
- **Notes library:** subjects, search, file previews, original-file downloads, and deletion.
- **PDF, TXT, and Markdown uploads:** selectable-text PDFs and UTF-8 text files, with page references preserved during extraction.
- **Background processing:** visible queued, processing, ready, and failed states; deduplication, retries, persisted job leases, and transactional reindexing.
- **Source-linked answers:** clickable citations open the retrieved passage and its original page text.
- **Scoped retrieval:** questions search only the current workspace/account and selected subject.
- **Hybrid search:** local BM25 or PostgreSQL full-text ranking combines with optional vector similarity using reciprocal rank fusion.
- **Saved conversations:** chat history and a short-history heuristic for follow-up questions.
- **Personal keys and demo access:** encrypted account keys and model IDs for major providers, with an explicit Gemini demo option and a configurable daily allowance.
- **No-key evidence mode:** try the workflow using source excerpts without calling a generation model.
- **Sample workspace:** original notes on operating systems, database systems, and computer networks.
- **Optional accounts and cloud persistence:** Supabase email/password sign-in, JWT verification, private originals, account-scoped SQL policies, and durable PGMQ jobs.

## Tech stack

| Layer               | Current implementation                                                                             |
| ------------------- | -------------------------------------------------------------------------------------------------- |
| Frontend            | Next.js 16, React 19, TypeScript, CSS, Lucide icons                                                |
| API                 | Python 3.12, FastAPI, Uvicorn                                                                      |
| Persistence         | SQLite/local files by default; opt-in PostgreSQL/pgvector and private Supabase Storage             |
| Accounts and jobs   | Local cookie workspaces/SQL jobs; opt-in Supabase Auth and PGMQ                                    |
| Document processing | pypdf, page-aware word windows, separate Python worker                                             |
| Retrieval           | Local BM25 or cloud English FTS; optional 768-dimensional vectors and rank fusion                  |
| AI                  | Native Gemini, Anthropic, Cohere, and Ollama adapters; shared OpenAI-compatible adapter            |
| Verification        | pytest, PostgreSQL/PGlite RLS tests, TypeScript, production builds, retrieval smoke evaluation, CI |

Supported generation providers include **Gemini, OpenAI, Anthropic, Mistral, Groq, DeepSeek, xAI, Together AI, OpenRouter, Cohere, Ollama**, and a configurable OpenAI-compatible endpoint. Azure OpenAI v1 can use the custom endpoint where its deployment supports that contract. See the [backend configuration template](apps/api/.env.example) for provider settings.

## Getting started

### Prerequisites

- **Node.js 22+** and npm.
- **Python 3.12**.
- A provider API key for AI-generated answers. Keys are optional for evidence mode.

Run the following commands from the repository root after cloning your copy of the project. Setup uses a project virtual environment without requiring shell activation.

### Windows / PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r apps\api\requirements.lock -r apps\api\requirements-dev.txt
npm ci

if (-not (Test-Path apps\api\.env)) {
    Copy-Item apps\api\.env.example apps\api\.env
}
```

### macOS / Linux

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r apps/api/requirements.lock -r apps/api/requirements-dev.txt
npm ci

if [ ! -f apps/api/.env ]; then
    cp apps/api/.env.example apps/api/.env
fi
```

### Configure a model

Edit `apps/api/.env`. For the current Gemini setup:

```dotenv
AI_PROVIDER=gemini
GEMINI_API_KEY=your_api_key_here
GEMINI_MODEL=gemini-3.5-flash-lite
EMBEDDING_PROVIDER=none
```

The key belongs only in the backend environment file. Keep an existing configured `.env`; the example above is for a fresh setup. The full list of settings is in [`.env.example`](apps/api/.env.example).

This administrator key powers **Gemini · Demo**. Users add their own keys through **Models & API keys**, and can select **My key** or **Demo** in chat. Run `scripts/configure_key_store.py` once to initialize the separate encryption secret, apply the cloud migrations, and restart both backend services. Back up the encryption secret separately from the database.

Leave all API keys blank to use **evidence mode**. It quotes a retrieved source passage and does not generate an explanation. If you want local model inference, configure Ollama separately using the Ollama settings in [the backend template](apps/api/.env.example).

### Start the app

Windows:

```powershell
.\.venv\Scripts\python.exe scripts\dev.py
```

macOS / Linux:

```bash
.venv/bin/python scripts/dev.py
```

The launcher starts the frontend, API, and document worker. Keep all three running while you study. Running `npm run dev` alone starts only the frontend, so uploads will stay queued without a worker. Use **Ctrl+C** to stop the launcher.

| Service                       | Local address                                                        |
| ----------------------------- | -------------------------------------------------------------------- |
| Study workspace               | [http://127.0.0.1:3000](http://127.0.0.1:3000)                       |
| Interactive API documentation | [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)             |
| API health check              | [http://127.0.0.1:8000/api/health](http://127.0.0.1:8000/api/health) |

Use `127.0.0.1` consistently. `localhost` uses a different cookie host, so switching between them can open a different workspace. Restart the API and worker after editing backend environment settings. The frontend supports development reloads.

### Try the complete workflow

1. Open the study workspace and choose **Explore sample notes**.
2. Wait for the processing indicators to disappear, then open a note to check the extracted text.
3. Open **Study chat** and select a configured provider, or evidence mode.
4. Ask **“What are the four conditions for deadlock?”**
5. Click the source number to read the supporting passage.
6. Return to the conversation from the sidebar.

You can also create a subject and upload your own notes. Each upload is limited to **10 MB**, each PDF to **200 pages**, and each document to **500,000 extracted characters**. A local workspace supports up to **50 documents**.

## How retrieval works

### Upload and index

The API validates an upload, hashes its original bytes, stores the file, and records a processing job. A separate worker extracts page text, creates **350-word chunks with 60-word overlap**, optionally generates embeddings, and commits the processed index. Chunks stay within a page to preserve accurate page citations.

Local jobs persist in SQLite. Cloud workspaces use PostgreSQL and PGMQ. A claim token prevents an older attempt from publishing after a retry or deletion.

### Retrieve, answer, and verify

For a question, the API filters by workspace and subject before ranking passages. It retrieves up to six passages using local BM25 or PostgreSQL full-text search and, when compatible vectors exist, embedding similarity. Rank fusion combines those result lists. The selected model receives the passages, the question, and limited recent conversation context, then returns a structured answer with source IDs. The server validates those IDs before saving the response.

For questions asking for examples, search prioritizes bullet lists under matching headings. If the model returns invalid citations, the app can quote a matching list directly with its page number. Otherwise it reports insufficient evidence. Always check the cited passage against the answer.

### Enable semantic search

Generation and embeddings are independent settings. Gemini can answer questions using keyword-retrieved passages even when semantic search is disabled.

```dotenv
EMBEDDING_PROVIDER=gemini
GEMINI_EMBEDDING_MODEL=gemini-embedding-001
```

After enabling embeddings, restart both backend services and choose **Reindex** from each existing note’s three-dot menu. Changing `.env` does not retroactively embed documents. The chat shows index coverage for the selected notes. A provider/model/dimension fingerprint prevents incompatible stored vectors from being compared.

In local mode, vectors live in SQLite as JSON and similarity is computed in Python. Cloud mode uses indexed PostgreSQL full-text retrieval and pgvector cosine search with owner/subject filters. Cloud keyword ranking differs from local BM25; both fuse keyword and semantic result lists.

### Duplicate uploads

Duplicate detection uses **SHA-256 of the original file bytes within one workspace and one subject**. Renaming an identical file reuses the existing document. Uploading it into another subject or workspace creates a separate record and physical copy so ownership and deletion stay independent. Changes to file bytes, including PDF metadata, create a different hash. This is scoped deduplication, not global storage deduplication.

## Architecture

Local mode is the default. Cloud mode replaces cookie identity, local files, SQLite, and local job polling with verified Supabase accounts, private Storage, PostgreSQL/pgvector, and PGMQ. It preserves the document, citation, and conversation API. The [database migrations](apps/api/migrations) define the schema, queue, and access policies. Existing local data is never automatically assigned to a cloud account.

```mermaid
flowchart LR
    subgraph Ingestion[Upload and index]
        Upload[PDF / TXT / Markdown] --> API[FastAPI]
        API --> Files[Private local files]
        API --> DB[(SQLite)]
        DB -->|Persisted jobs| Worker[Python worker]
        Files --> Worker
        Worker --> Chunks[Page-aware chunks]
        Chunks --> Embeddings[Optional embedding provider]
        Chunks --> DB
        Embeddings --> DB
    end

    subgraph Study[Ask and verify]
        UI[Next.js workspace] -->|Same-origin API proxy| API
        API --> Retrieval[Workspace and subject filter, then retrieval]
        DB --> Retrieval
        Retrieval --> Model[Selected model or evidence mode]
        Model --> Validation[Validate source IDs and save chat]
        Validation --> UI
    end
```

## Design decisions and tradeoffs

| Decision                                   | Benefit                                                     | Tradeoff                                                               |
| ------------------------------------------ | ----------------------------------------------------------- | ---------------------------------------------------------------------- |
| Next.js + FastAPI                          | React interface with Python document-processing tools       | Two languages and application services to maintain                     |
| SQLite + local files                       | Runs without cloud accounts or infrastructure               | Single-machine storage and limited concurrency                         |
| Explicit ingestion and retrieval modules   | The pipeline is readable without a large RAG framework      | More responsibility for processing and retrieval behavior              |
| Keyword baseline + optional embeddings     | A useful no-key demo and exact-term retrieval               | Paraphrases can be missed without embeddings                           |
| Page-aware chunks and validated citations  | Readers can trace an answer back to their notes             | Page boundaries can split context; semantic support still needs review |
| Separate generation and embedding settings | Switch answer vendors without rebuilding a compatible index | More provider-specific behavior to test and maintain                   |
| Completed answers before display           | Validate source IDs before presenting the response          | True token streaming remains future work                               |

## Tests and evaluation

From the repository root on Windows:

```powershell
npm run typecheck
npm run test:postgres
npm run build
.\.venv\Scripts\python.exe -m pytest -c apps\api\pytest.ini apps\api\tests -q
.\.venv\Scripts\python.exe apps\api\evals\run.py --output artifacts\retrieval-report.json
```

On macOS/Linux, replace `.\.venv\Scripts\python.exe` with `.venv/bin/python` and use forward slashes in paths.

Verification includes backend regression tests, embedded PostgreSQL tests for two-account RLS/native search, TypeScript checks, production builds, and the earlier live Gemini browser check. New tests cover JWT verification, cloud-key classification, private Storage request contracts, abandoned-upload cleanup, and queue retry/stale-delivery handling.

The retrieval smoke set contains **15 synthetic questions** on the included notes. Keyword retrieval found the labeled passage within the top three results for **12 of 12 answerable questions** and returned no passage for **2 of 3 unsupported questions**. The remaining lexical false positive demonstrates why matching passages does not establish answerability.

These results are development checks on a small authored dataset, not held-out accuracy or production performance claims. Gemini has been checked live; the other vendor adapters have mocked contract coverage.

### Check your provider configuration

```powershell
.\.venv\Scripts\python.exe scripts\check_ai.py
.\.venv\Scripts\python.exe scripts\check_ai.py --sample-notes
```

The diagnostic sends public example text through the configured generation adapter and checks its citation. It does not read private uploads or print the key. It makes live provider calls and may consume quota.

## Data handling and current limits

- **Sessions:** local workspaces use an HttpOnly, SameSite cookie with a 30-day lifetime and no recovery UI. Cloud mode requires Supabase account tokens; local cookies cannot authenticate cloud requests. The browser SDK persists cloud sessions in browser storage.
- **Persistence:** originals, SQLite records, and derived indexes are under `apps/api/data/`. That directory is excluded from Git. Back up the directory if you need to preserve a local workspace.
- **External processing:** originals stay on disk in local mode or in private Supabase Storage in cloud mode. Embedding providers receive extracted chunks; generation providers receive the question, retrieved passages, and recent conversation context. Review vendor policies before using sensitive notes.
- **Deletion:** removing a document deletes its file, pages, chunks, and saved source excerpts. Existing generated answer text remains and may contain quotations from the deleted note.
- **Extraction:** scanned PDFs, handwriting, DOCX, and image uploads are unsupported. Columns, equations, tables, and diagrams may not extract accurately.
- **Answer quality:** prompts and citation validation reduce errors but cannot guarantee factual correctness, semantic grounding, or resistance to instructions embedded in notes.
- **Local access** — The launcher binds the web app and API to 127.0.0.1. You can use Supabase for accounts, storage, and indexing while running all three services locally.

## Troubleshooting

| Symptom                                   | What to check                                                                                                    |
| ----------------------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| Notes remain queued                       | Start the separate document worker; the combined launcher starts it automatically                                |
| Gemini is unavailable in the selector     | Save a personal key in Models & API keys, or configure a backend key for demo access and restart the API         |
| Semantic search shows keyword only        | Enable an embedding provider, restart the API and worker, then reindex existing notes                            |
| An identical upload appears twice on disk | Check whether the records belong to different subjects or browser workspaces                                     |
| Model returns HTTP 503                    | Temporary overload is retried up to twice on the same endpoint; try later or configure another accessible model  |
| Model returns HTTP 429                    | Check the error: a demo allowance resets at 00:00 UTC; vendor limits require checking provider quota and billing |
| A PDF has no readable text                | Use a PDF containing selectable text; this release does not perform OCR                                          |
| A different library appears               | Use the same browser profile and `127.0.0.1` host as before                                                      |

The API proxy allows a finite 300-second request window to accommodate bounded provider attempts. Authentication, quota errors, and ambiguous network timeouts are not retried automatically. Providers and models are never silently switched after a failure.

## Project structure

```text
IntelliArchive/
├── apps/
│   ├── api/
│   │   ├── app/                 # API, storage, ingestion, retrieval, providers, worker
│   │   ├── evals/               # Labeled smoke questions and retrieval runner
│   │   ├── tests/               # Backend integration and provider contract tests
│   │   ├── migrations/          # Versioned PostgreSQL schema, RLS, and queue wrappers
│   │   ├── .env.example         # Public configuration template; no real keys
│   │   ├── .env.cloud.example   # Optional cloud configuration template
│   │   └── requirements*        # Runtime/development requirements and tested lock
│   └── web/
│       ├── src/app/             # Library, chat, dialogs, and styles
│       ├── src/lib/             # Typed API client
│       └── next.config.ts       # API proxy and request timeout
├── assets/                     # Studio screenshot for the README
├── examples/                   # Original sample course notes
├── scripts/                    # Launcher, diagnostics, migrator, PostgreSQL checks
├── supabase/                   # Private bucket policy and restricted login setup
├── .github/workflows/          # Application and native cloud-database CI
├── package-lock.json           # Locked frontend dependency tree
└── README.md
```

Use `npm ci` for the locked JavaScript dependencies. `apps/api/requirements.lock` records the current tested Python runtime snapshot; install it alongside `requirements-dev.txt` to reproduce the checked environment. Bounded requirements allow intentional updates.

## Account recovery and deletion

In Supabase mode, select **Forgot password?** on the sign-in screen. Open the email link in the same browser profile that requested it, then enter the new password twice. Allow the exact local web origin in Supabase Auth redirect settings.

Open **Account** beside **Sign out** to delete the signed-in workspace. Enter the current password and type `DELETE`. This permanently removes the account, originals, notes, conversations, stored provider keys, usage records and local timing history. Separately retained backups have their own lifecycle. If private storage is unavailable, the worker retries file cleanup. Repeat the account deletion if the app reports an incomplete removal. The server needs an admin-capable Supabase backend key for this operation. Never put it in browser settings.

## Backup and restore

[workspace_backup.py](scripts/workspace_backup.py) creates an encrypted archive for one Supabase workspace, including its private originals, pages, index, conversations, citations, encrypted credentials and demo counts. Pause writes and let indexing finish first. Set `IA_BACKUP_KEY` to a dedicated Fernet key from a secret manager. Keep that key and the original `CREDENTIAL_ENCRYPTION_KEY` separately from the archive.

```sh
python scripts/workspace_backup.py backup ACCOUNT_UUID notes.iabackup
python scripts/workspace_backup.py restore ACCOUNT_UUID notes.iabackup
```

Restore requires the same Auth identity and a migrated target without that workspace. Restore before opening the app, which initializes missing workspaces on sign-in. Existing workspaces and differing originals are never overwritten. If interrupted, retry with the same archive. The script checks each original against its saved hash. Verify source pages, downloads and chat history after recovery. Treat archives as private and retire them under your retention policy.

This is application-level recovery. Supabase Auth users, project settings, SQL migrations, in-flight jobs, temporary logs and timing samples are outside the archive. Managed project backups and email delivery need separate operational checks.

### Development acceptance check

With other workers stopped, run `python scripts/phase5_check.py --development` against a development project. It creates two temporary users, verifies generated confirmation and recovery links without emailing anyone, tests cross-account isolation, restarts a worker with an expired test lease, restores synthetic notes, and removes the test accounts. It targets only its own jobs. The normal shared queue stays available for other work. If interrupted, check for leftover test users before repeating the run.

## Roadmap

- [x] Local library, background ingestion, cited chat, and saved conversations.
- [x] Multiple provider adapters, optional semantic retrieval, and a no-key evidence mode.
- [x] Dark/light themes, encrypted personal API keys, and explicit demo access with daily allowances.
- [x] Regression coverage, retrieval smoke evaluation, and Gemini browser verification.
- [x] Supabase account integration and private object storage; development project configured and readiness checks passing.
- [x] PostgreSQL/pgvector migrations, owner policies, and PGMQ job integration.
- [x] Automated checks for the application and PostgreSQL integration.
- [x] Two-account development checks, worker restart, encrypted workspace backup and restore, password recovery and account deletion.
- [ ] Public launch (on hold).
- [ ] A larger held-out evaluation set, retrieval experiments, and measured reranking.
- [ ] Source-linked flashcards and quizzes, followed by DOCX/OCR support.
