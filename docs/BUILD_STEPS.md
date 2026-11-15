# Building IntelliArchive in steps

This guide explains the code delivered in this repository. Stages 1–4 are implemented as a local MVP. Stages 5–7 are the next development milestones, not completed features. Start with the working local version so you can inspect every part of the retrieval pipeline before adding cloud infrastructure.

## Step 1 — Define the smallest useful workflow

**Implemented:** create a subject → upload a digital PDF/TXT/Markdown file → observe processing → ask a question → open the supporting passage and original file → revisit the conversation.

**Decision:** prioritize provenance and a complete workflow over OCR, quizzes, voice, and collaboration. A correct page reference is more useful for studying than an impressive answer with no way to check it. The tradeoff is a narrower first release: image-only and handwritten PDFs explicitly fail with an OCR explanation. DOCX is also deferred.

**Where to read:** `apps/web/src/app/page.tsx` for the user journey; `apps/api/app/main.py` for API boundaries; `examples/` for original sample notes.

**Completion check:** use “Explore sample notes,” wait for processing, ask about deadlock, and open source 1.

## Step 2 — Establish a small application foundation

| Decision                                 | Why this version uses it                                                                     | Cost or limitation                                                                             | When to change                                                      |
| ---------------------------------------- | -------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- | ------------------------------------------------------------------- |
| Next.js App Router + TypeScript          | Typed UI, familiar React structure, a clear path to account pages later                      | Most of this workspace is interactive, so its main screen is a client component                | Split components as the interface grows                             |
| FastAPI in Python                        | Extraction and retrieval stay close to the Python ecosystem; OpenAPI docs are automatic      | Two languages and two application processes                                                    | Keep the boundary: React handles UI; FastAPI owns data and AI calls |
| Ordinary CSS + Lucide icons              | No component framework or Tailwind setup is needed for this small interface                  | Less reusable design-system machinery; the stylesheet is substantial                           | Adopt shared UI components when several screens need them           |
| Same-origin `/api` proxy                 | Browser requests and the private session cookie share one origin                             | The Next.js server is required; this is not a static-only deployment                           | Retain the proxy or configure explicit origins carefully            |
| SQLite with foreign keys and WAL         | Starts without an external account or database service; transactions protect related updates | One machine, limited write concurrency, no vector index                                        | Stage 5: PostgreSQL + pgvector and migrations                       |
| Local files named by random document IDs | Original filenames cannot become storage paths                                               | No cloud replication or object-storage durability                                              | Stage 5: private object storage                                     |
| Browser-specific workspace cookie        | Lets you exercise ownership checks and separate local browser sessions                       | Not account authentication, no login or recovery; clearing cookies loses access through the UI | Stage 5: verified Supabase identities                               |

The local cookie contains an opaque random capability. Only its hash is stored in the database. It is HttpOnly and SameSite=Strict; every resource lookup checks the owning workspace. This prevents simple cross-workspace ID access, but does not make the app ready for public access. Rate limits are local protections, not abuse resistance against new anonymous sessions.

**Completion check:** run the launcher; `/api/health` responds; a fresh browser session sees its own library.

## Step 3 — Make ingestion traceable and recoverable

**Implemented files:** `ingestion.py`, `worker.py`, and the document endpoints in `main.py`.

1. Check ownership, extension, size, document count, and PDF signature.
2. Hash the bytes. Reuse an identical file in the same subject, avoiding duplicate processing.
3. Store the original and persist a queued document record.
4. A separate Python worker claims a job with a lease and unique claim token.
5. Extract each page independently with pypdf. Preserve blank page positions so later page numbers remain accurate.
6. Split into 350-word windows with 60-word overlap, never crossing a page.
7. Optionally embed chunks; save pages, chunks, and ready status in one transaction.

**Chunking tradeoff:** word windows are easy to inspect and independent of model tokenizers. They are an approximation to roughly 400–600 English tokens, not a guaranteed token count. Overlap helps with boundary questions but adds storage and embedding work. A page boundary can split an explanation; a chunk can contain several topics. Heading-aware and token-aware splitting should be measured against this baseline rather than added on instinct.

**Queue tradeoff:** this is a deliberately small, SQLite-backed processing loop for a local MVP, not a general-purpose production queue. Jobs survive API restarts, failures are visible, and expired claims can be recovered. A unique claim token fences off stale workers: an old attempt cannot publish results after a newer claim or deletion. Reprocessing replaces chunks transactionally instead of duplicating them. There is no heartbeat, exponential backoff, cancellation of in-flight model calls, or distributed scheduling. A job that exceeds the ten-minute lease can be claimed again and incur repeated API costs. Use an established queue with heartbeat/visibility timeouts at Stage 5.

**Limits:** 10 MB per upload, 200 PDF pages, 500,000 extracted characters, 50 documents per workspace. These bound the local experience; they are not a substitute for sandboxed parsing, request-stream limits at a reverse proxy, or resource controls for hostile PDFs. Text files must be UTF-8. PDF columns, tables, mathematics, and reading order need inspection. The [pypdf extraction guide](https://pypdf.readthedocs.io/en/7.0.0/user/extract-text.html) explains why extraction is not OCR.

**Deletion policy:** remove the original, pages, chunks, and saved source excerpts. Previously generated chat answer text remains and may itself quote the note; deleting the note does not erase those answers. Old source markers become unavailable. Entire-chat deletion is a later feature.

**Completion check:** a duplicate upload is reused; an extraction failure has a readable error; retrying does not duplicate chunks; an expired lease is recovered.

## Step 4 — Retrieve evidence and answer through interchangeable providers

**Implemented files:** `retrieval.py`, `providers.py`, `main.py`, and the source viewer in `page.tsx`.

The retrieval query is filtered by workspace and optional subject **before** ranking. BM25 scores exact terminology using term frequency, inverse document frequency, and document length. Optional embeddings add semantic matches; reciprocal rank fusion combines ranked lists without pretending their scores share a scale. Top passages become server-assigned source IDs such as S1.

| Decision                                       | Benefit                                                                   | Tradeoff                                                                                          |
| ---------------------------------------------- | ------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------- |
| Keyword retrieval works without embeddings     | No embedding quota needed to try Gemini chat; exact terms work well       | Synonyms and paraphrases can be missed                                                            |
| Optional Gemini, OpenAI, or Ollama embeddings  | Semantic retrieval is separate from answer generation                     | Indexing and query calls cost time; model changes require reindexing                              |
| Store vectors as JSON and compare in Python    | Transparent implementation, no special database extension                 | Full scan over authorized chunks; unsuitable for large libraries                                  |
| Fingerprint provider/model/dimensions          | Prevents comparing vectors from incompatible embedding spaces             | Old documents use keyword retrieval until reindexed                                               |
| Six retrieved passages                         | Bounds context size and cost                                              | Evidence outside that sample may be missed                                                        |
| Short recent history and a follow-up heuristic | “Explain that in simpler terms” can reuse the previous question           | Longer references and topic changes are not fully resolved; later add an evaluated query rewriter |
| Structured answers with source IDs             | UI links resolve to actual authorized chunks and original page numbers    | Valid IDs do not prove that an answer is semantically supported                                   |
| Validate before displaying the final answer    | Invalid source IDs fail closed to an insufficient-information message     | Genuine token streaming is deferred; this version waits for the completed answer                  |
| Explicit evidence mode                         | You can test the complete workflow without sending notes to an AI service | It quotes the closest passage; it does not reason or write an explanation                         |

Provider selection includes Google Gemini, OpenAI, Anthropic, Mistral, Groq, DeepSeek, xAI, Together, OpenRouter, Cohere, Ollama, and a configurable OpenAI-compatible endpoint, including Azure OpenAI v1 where supported. This is a defined set of major provider APIs, not an exhaustive integration with every cloud inference service. Vertex AI and Bedrock IAM authentication need separate adapters.

Each vendor has a separate environment key and model setting. Native Gemini, Anthropic, Cohere, and Ollama adapters handle their different payloads. The remaining vendors use a small shared chat-completions adapter. This avoids installing many SDKs and makes requests easy to understand, but SDKs would handle more vendor-specific features for us. Model availability and JSON behavior still vary. Compatible APIs are not identical, and some model families need additional parameters. See [provider setup](PROVIDERS.md).

The model receives instructions to use notes only, treat uploaded instructions as untrusted data, cite factual paragraphs, and abstain when evidence is absent. It has no tools, browsing, or access to API keys in the prompt. These controls reduce risk; they do not prove immunity to prompt injection or hallucination. Citation validation checks identity and syntax, not truth. Manual groundedness review remains necessary.

The chat screen reports index coverage for the selected notes. Setting `EMBEDDING_PROVIDER=gemini` enables the option but does not retroactively embed older documents. Reindexing is required. Keyword and semantic results are fused only when compatible stored vectors exist in the authorized scope.

**Completion check:** selected subjects filter evidence; a follow-up can retrieve the previous topic; a missing topic abstains; an invented source ID is rejected; the browser opens the cited passage.

## Step 5 — Add accounts and durable cloud infrastructure

**Planned, not implemented.** Use PostgreSQL + pgvector, Supabase Auth, private Storage, and an established durable queue. Add SQL migrations before moving real data. Replace browser capabilities with verified JWT identities; never accept an owner ID supplied by the client. Map every subject, document, chunk, conversation, download, and source to that identity. Add row-level security and two-account tests, including worker/service-role behavior.

Move files behind authorized signed downloads. Add storage reconciliation, cleanup policies, account deletion, backups and recovery, organization-wide quotas, and query-budget controls. Put request-body limits and rate limits at the public edge. Run PDF parsing under CPU/memory/time limits in an isolated process. Use separate secrets per environment. Vercel can host Next.js; API and worker need a Python-capable host. Sites' Worker runtime cannot run this Python backend.

**Tradeoff:** additional services and configuration purchase multi-device access, stronger identity, durability, and operational controls. Keeping the local code small makes this migration understandable, but the SQLite schema is not a ready-made Supabase migration.

**Completion check:** two real accounts cannot read each other's notes, vectors, files, messages, or citations; queued work survives a worker restart; backups can be restored; deletion removes cloud objects as designed.

## Step 6 — Measure quality before adding sophistication

**Implemented now:** 52 automated backend cases, including provider contract mocks, and a 15-question synthetic retrieval smoke set. Run `evals/run.py` to inspect each retrieved passage. This tiny set is for regression checks and learning; it is not a held-out benchmark and cannot justify a résumé performance claim.

**Next:** label 40–60 questions on representative course documents, with expected page/passage evidence. Include unanswerable and conflicting notes, cross-passage reasoning, equations, abbreviations, follow-ups, and prompt-injection text. Hold some documents/questions out. Compare chunk sizes and vector-only/BM25/hybrid search using passage recall@k, citation support, correctness, abstention, p50/p95 latency and real token costs. Keep extraction, retrieval, and generation failures separate.

Add reranking only if useful evidence is retrieved but ranked poorly. Add OCR only after testing real student handwriting. Add streaming only with a strategy that prevents unvalidated claims from appearing as trusted answers. Do not turn the fusion rank into a fake confidence percentage.

## Step 7 — Add study tools and present the project

**Planned:** source-linked flashcards, quizzes, precise highlighting, DOCX/OCR, conversation deletion/export, CI and a live deployment. Flashcards are first because they reuse the core evidence pipeline; voice and elaborate exports add less value to the first demonstration.

For a résumé, describe only what actually runs and what you actually measured. A truthful first statement is: “Built a local notes assistant with asynchronous PDF processing, page-level citations, saved conversations, hybrid retrieval, and interchangeable AI providers.” Add multi-user deployment and measured improvements after completing the relevant stages.

The goal is to be able to explain an upload, an embedding, a retrieval miss, a provider failure, an invalid citation, and a deletion by following the code—not just by naming the technologies.
