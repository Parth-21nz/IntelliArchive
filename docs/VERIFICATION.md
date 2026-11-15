# Verification of the local MVP

Verified on Windows with Python 3.12.8, Node.js 22.12.0, and the locked Next.js 16.4.6 dependency tree.

- Production frontend build: passed, including TypeScript validation.
- Backend tests: **52 passed**. This includes a real two-page PDF with a citation to page 2, deletion during worker processing, expired-lease recovery, owner isolation, saved chats, provider/embedding contract tests, model-aware thinking settings, bounded transient retries, scoped deduplication, and semantic-query/index compatibility checks.
- Local launch: API and web returned HTTP 200 with the combined launcher; the worker processed the sample notes.
- Browser workflow: loaded sample notes, asked a question, opened a page citation, revisited saved history, and checked desktop/mobile navigation. Primary text was enlarged and the closed mobile navigation removed from keyboard focus.
- Live Gemini diagnostic (November 16, 2026): the configured key listed the selected model successfully. A generation request returned HTTP 503 `UNAVAILABLE` with a high-demand message. A subsequent check through the app's adapter returned a valid, cited answer using only public diagnostic text. No private documents were sent by that diagnostic. Other vendors retain mocked contract coverage only; this small Gemini check does not certify general answer quality, throughput, or future availability.
- The subsequent browser check exposed a separate proxy failure: Next.js's default 30-second rewrite timeout reset a slow chat connection. The configured proxy budget is now 300 seconds so it covers the backend's bounded attempt window.
- A full public-notes diagnostic using Gemini 3.5 Flash-Lite returned a valid cited answer in **2.45 seconds**. It is now the initial Gemini default. This is one measured diagnostic, not a latency benchmark or evidence that it matches 3.8's quality on complex questions.
- Final browser verification with the configured Flash-Lite model returned the deadlock answer and a valid source citation in **2.6 seconds**. The running local services were restarted with that model, low-thinking configuration, transient retry handling, and the corrected proxy timeout. The preview workspace's older notes correctly display keyword-only search until reindexed; the other workspace's three documents already have Gemini embeddings.

## Retrieval smoke evaluation

Run the provided script to reproduce the current results:

```powershell
.\.venv\Scripts\python.exe apps\api\evals\run.py --output artifacts\retrieval-report.json
```

On the included 15 synthetic questions, keyword retrieval found the labeled passage within the top 3 results for **12 of 12 answerable questions**. It returned no passage for **2 of 3 unsupported questions**.

The remaining unsupported question shares an ordinary word with the notes, producing a lexical false positive. This is useful evidence of the baseline's limit: matching words does not establish answerability. A configured language model must assess whether the retrieved passage supports the question; evidence mode explicitly returns the closest passage without claiming to explain the topic.

These are small, development-time smoke results on authored examples. They do not measure held-out retrieval quality, semantic citation support, generation correctness, real-world abstention, model costs, or production latency. Do not report the 12/12 result as a general accuracy claim. Stage 6 describes the evaluation needed for that.

The code does not implement public account authentication, pgvector indexing, cloud storage, OCR, true token streaming, or a public deployment. Those remain explicit later milestones in the build guide.
