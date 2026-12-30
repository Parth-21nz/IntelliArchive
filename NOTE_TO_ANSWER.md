# From uploaded note to cited answer

The two sequence diagrams follow one note through the current IntelliArchive implementation. Both show the application’s database calls in order, with repeated connection setup, workspace refreshes, and performance writes described below.

## 1. Upload and index a note

```mermaid
sequenceDiagram
    participant UI as React / Next.js
    participant API as FastAPI
    participant DB as SQLite or PostgreSQL
    participant F as Private file storage
    participant W as Indexing worker
    participant E as Embedding service

    UI->>API: POST /api/documents (file, subject_id)
    API->>API: Check origin and request size, authenticate owner
    API->>DB: Rate limit · delete old events, count recent uploads, insert event
    API->>API: Validate file and compute content hash
    API->>DB: INSERT file_cleanup intent and commit
    API->>DB: Begin write transaction · SELECT owned subject and matching document hash
    alt Duplicate in the same subject
        API->>DB: DELETE file_cleanup intent and commit
        API-->>UI: 202 with existing document ID and status
    else New note
        API->>DB: SELECT count of owned documents
        API->>F: Write original to local disk or private Supabase Storage
        API->>DB: INSERT documents row with queued status
        opt PostgreSQL
            API->>DB: SELECT enqueue_document(document_id)
            DB->>DB: Lock and verify document, replace any old job, send PGMQ message, save queue_message_id
        end
        API->>DB: DELETE file_cleanup intent and commit
        API-->>UI: 202 with document ID and queued status
    end

    Note over UI,DB: GET /api/workspace after upload and every 1.8 seconds while processing · see refresh details below
    Note over DB,W: The worker claims eligible jobs independently of the HTTP response.
    alt PostgreSQL and PGMQ
        W->>DB: SELECT next_document_job() · PGMQ read with a visibility timeout
        W->>DB: For valid payload, SELECT status, lease_until and queue_message_id
        Note over DB,W: finish_document_job deletes stale jobs and archives malformed jobs.<br/>touch_document_job defers jobs with an active lease.
        W->>DB: For an eligible delivery, begin write transaction and SELECT claimable document
    else SQLite
        W->>DB: Begin write transaction · UPDATE expired jobs at attempt limit to failed
        W->>DB: SELECT oldest queued or reclaimable document
    end
    opt Worker claims a document
        W->>DB: UPDATE status to processing, increment attempts, set token and lease · commit
        Note over DB,W: Every 30 seconds during processing, UPDATE lease using the job token.<br/>For PGMQ, also call touch_document_job to extend visibility.
        W->>F: Read original bytes
        W->>W: Verify content hash, extract pages, split text within each page
        opt Configured embeddings
            opt Gemini or OpenAI
                W->>DB: SELECT saved embedding credentials for the owner
            end
            W->>E: Embed chunks in batches
            E-->>W: Chunk vectors
        end
        alt Indexing succeeds
            W->>DB: Begin write transaction · SELECT document by owner, status and job token
            opt Worker still owns the job
                W->>DB: DELETE old chunks and pages
                W->>DB: INSERT pages and chunks with page numbers and optional vectors
                Note over DB: PostgreSQL generates the keyword vector and a trigger fills the pgvector column.
                W->>DB: UPDATE document to ready with page count, chunk count and embedding model<br/>Clear the token and lease, then commit
            end
        else Indexing fails
            W->>DB: UPDATE matching job to failed with error, clear token and lease
        end
        opt PGMQ delivery
            alt Normal return
                W->>DB: SELECT document status and queue_message_id
                Note over DB,W: finish_document_job deletes completed or stale jobs.<br/>UPDATE clears the matching queue ID. Otherwise touch_document_job defers the job.
            else Ingestion failure or exhausted deliveries
                Note over DB,W: touch_document_job defers retryable jobs with backoff.<br/>At the limit, finish_document_job archives the job and UPDATE marks the document failed.
            end
        end
    end
```

## 2. Ask a question and open a citation

```mermaid
sequenceDiagram
    participant UI as React / Next.js
    participant API as FastAPI and credentials.py
    participant DB as SQLite or PostgreSQL
    participant R as search.py
    participant E as Embedding service
    participant M as Generation model

    UI->>API: POST /api/chat (question, subject, conversation, provider, key source)
    API->>API: Check request and authenticate owner
    API->>DB: Rate limit · delete old events, count recent questions, insert event
    opt Saved key lookup for remote provider, unless Demo was selected
        API->>DB: SELECT ciphertext and model from provider_credentials
    end
    opt Existing conversation
        API->>DB: SELECT owned conversation, verify subject scope
        API->>DB: SELECT six most recent messages
    end
    opt Subject selected
        API->>DB: SELECT subject by ID and owner
    end
    API->>R: retrieve() with question and scope<br/>Some follow-ups include the previous user question
    alt Overview request
        R->>DB: SELECT scoped chunks joined to ready documents
        Note over DB,R: PostgreSQL samples up to six chunks using row_number.<br/>SQLite loads scoped rows and samples across documents in Python.
    else Regular question
        alt SQLite
            R->>DB: SELECT scoped chunks, document names, embedding models and vectors
        else PostgreSQL with embeddings configured
            R->>DB: SELECT whether compatible indexed vectors exist in scope
        end
        opt Compatible indexed vectors exist
            opt Gemini or OpenAI embeddings
                R->>DB: SELECT saved embedding credentials for the owner
            end
            R->>E: Embed the search query
            E-->>R: Query vector
        end
        alt SQLite
            R->>R: Rank with BM25 and optional cosine similarity, prioritize matching lists
        else PostgreSQL
            R->>DB: SELECT up to 40 keyword candidates with full-text search
            opt Query vector available
                R->>DB: SET LOCAL hnsw.iterative_scan, then SELECT up to 40 pgvector candidates
            end
            R->>R: Combine candidate ranks
            opt Matching IDs
                R->>DB: SELECT chunk text and document metadata for up to six selected IDs
                R->>R: Prioritize matching lists
            end
        end
    end
    R-->>API: Up to six chunks scoped to owner, ready status and optional subject

    alt No passages found
        API->>API: Build insufficient-evidence reply
    else Evidence mode
        API->>API: Select an excerpt from the best chunk and attach a source marker
    else Model answer
        opt Demo key selected by provider resolution
            API->>DB: Begin write transaction · UPSERT daily demo_usage under quota, RETURNING count
        end
        API->>M: generate() sends question, history and source passages labeled S1, S2, and so on
        M-->>API: JSON with answer, source_ids and insufficient
        API->>API: Check that citation markers match returned IDs and that the IDs were supplied
        opt Invalid or missing citations
            API->>API: Quote a matching list with its source, or return insufficient evidence
        end
    end

    API->>DB: Begin write transaction
    loop Each cited chunk
        API->>DB: SELECT chunk joined to its owned, ready document
    end
    Note over API,DB: If a cited chunk fails this check, return 409 and roll back.
    opt New conversation
        API->>DB: INSERT conversation with subject scope
    end
    API->>DB: INSERT user message
    API->>DB: INSERT assistant message with source JSON, provider, model and latency · commit
    API-->>UI: Conversation ID and answer with source IDs, document IDs, pages and excerpts
    Note over UI,DB: The UI renders citation buttons and refreshes the workspace.
    opt User opens a citation
        UI->>API: GET /api/documents/{id}/pages
        API->>API: Authenticate owner
        API->>DB: SELECT document by ID and owner
        API->>DB: SELECT page and text ordered by page
        API-->>UI: Document metadata and extracted pages
        UI->>UI: Open the cited page with the source excerpt
    end
```

## Shared database calls and related actions

| When | Calls |
| --- | --- |
| API authentication | Local mode looks up the cookie hash with `SELECT id FROM workspaces`. Supabase mode verifies the bearer JWT using signing keys, fetched from Supabase when needed. The database adapter sets the API role and owner context for PostgreSQL. |
| Database connections and write transactions | SQLite enables foreign keys on each connection and uses `BEGIN IMMEDIATE` for explicit write transactions. PostgreSQL sets the API or worker role, search path, and `app.owner_id` on each connection. The adapter translates `BEGIN IMMEDIATE` into a transaction-scoped advisory lock keyed by owner or the worker identity. |
| Workspace bootstrap and refresh | `GET /api/workspace` authenticates the owner and initializes a workspace and General subject if needed. Local mode inserts both when creating the cookie session. Supabase mode attempts an idempotent workspace insert and adds General only on a new insert. It then selects subjects, documents joined to subjects, the 50 latest conversations, provider credential metadata, and current-day demo usage. |
| Abandoned upload cleanup | The worker separately selects a due `file_cleanup` row, claims it by updating its retry time, and deletes any stored original. On success it deletes the intent row. On storage failure it updates attempts and retry time. |
| Retry or reindex a note | `POST /api/documents/{id}/retry` authenticates, runs the upload rate limit, updates an owned failed or ready document to queued with reset lease and attempts, and calls `enqueue_document()` on PostgreSQL. The original stays in storage for the next worker attempt. |
| Reopen a saved conversation | `GET /api/conversations/{id}` authenticates, selects the owned conversation and selects its messages in chronological order, including saved source JSON. |
| Download the original from the viewer | `GET /api/documents/{id}/file` authenticates and selects the owned document. Local mode serves the disk file. Supabase mode requests a short-lived signed URL and redirects the browser to it. |
| Record performance | Requests for upload, workspace and chat and the worker's indexing attempts can write to a separate local SQLite `performance.db`. The write creates the samples table and index if needed, inserts a timing sample, and trims old samples. The dashboard's `GET /api/performance` reads up to 200 samples, then queries queued or processing documents and aggregates assistant latency by provider. |

The citation check verifies source IDs. To assess whether a claim is supported by the passage, open its citation and read the excerpt in context.

## Files to read

| Area | Code |
| --- | --- |
| Upload form, status polling, chat and citations | [Workspace UI](apps/web/src/app/page.tsx), [API client](apps/web/src/lib/api.ts), [Next.js API rewrite](apps/web/next.config.ts) |
| HTTP endpoints and write transactions | [FastAPI routes](apps/api/app/main.py), [authentication](apps/api/app/auth.py), [credentials and usage](apps/api/app/credentials.py) |
| File storage, job processing and indexing | [Storage adapter](apps/api/app/storage.py), [worker](apps/api/app/worker.py), [page extraction and chunking](apps/api/app/ingestion.py) |
| Search, embeddings and generation | [Search](apps/api/app/search.py), [local ranking](apps/api/app/retrieval.py), [AI providers](apps/api/app/providers.py) |
| Database setup and queue SQL | [Database adapter and SQLite schema](apps/api/app/db.py), [PostgreSQL schema](apps/api/migrations/001_core.sql), [PGMQ functions](apps/api/migrations/002_queue.sql), [credential schema](apps/api/migrations/003_provider_keys.sql), [performance database](apps/api/app/performance.py) |
| Runnable backend example | [Upload-to-citation workflow test](apps/api/tests/test_workflow.py) |
