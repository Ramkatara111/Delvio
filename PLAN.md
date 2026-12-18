# PLAN.md — AI Research Agent

> **Status:** Phases 0–7 complete. Phase 8 done except the GitHub push, which waits until Phase 9 is done and the user says the project is final. Phase 9 (four changes before going public) planned 2026-12-18, waiting for the user's OK.
> **Last updated:** 2026-12-18

## 1. What we are building

An AI research agent you can give a topic or question, for example *"Tell me everything about DeepSeek."* It will:

1. **Plan:** break the topic into smaller research questions.
2. **Search:** look up each question on the internet.
3. **Read:** fetch the pages it finds and pull out the useful text.
4. **Analyse:** compare sources, spot agreements and contradictions, judge reliability.
5. **Report:** write a detailed Markdown report with explanations and a link for every claim.
6. **Remember (RAG):** save everything it read in a knowledge base, so you can ask follow-up questions later and get answers grounded in that saved material, with citations.

**Goal:** an agent that can research, understand, remember and explain complex topics.

## 2. Key ideas, in simple words

- **LLM (Large Language Model):** the "brain" (e.g. Claude) that reads text and writes text.
- **Agent:** an LLM running in a loop. It decides what to do next, uses **tools** (search, fetch a page), looks at the result, and repeats until the job is done.
- **Tool:** a normal function the LLM is allowed to call, like `web_search("DeepSeek R1 training cost")`.
- **RAG (Retrieval-Augmented Generation):** before answering, we *retrieve* the most relevant saved text and give it to the LLM, so the answer is based on real sources and not only on the model's memory.
- **Embedding:** a list of numbers that represents the meaning of a piece of text. Texts with similar meaning get similar numbers.
- **Vector database:** a store that keeps text plus its embedding, and can quickly find "the chunks most similar in meaning to this question".
- **Chunking:** cutting long pages into smaller pieces (e.g. ~500 words) so retrieval can find the exact relevant part.

## 3. High-level architecture (proposed)

```
            ┌──────────────┐
 You ──────▶│  Interface   │  CLI first; later React app ⇄ FastAPI server
            └──────┬───────┘
                   │ topic / question
            ┌──────▼───────┐
            │ Orchestrator │  decides: new research or follow-up?
            └──┬────────┬──┘
   research    │        │   follow-up question
     ┌─────────▼──┐   ┌─▼──────────────┐
     │  Research  │   │   RAG Q&A      │
     │   Agent    │   │ retrieve → LLM │
     └─┬───┬───┬──┘   └──────▲─────────┘
       │   │   │             │
  plan  search  fetch+clean  │
       │   │   │             │
     ┌─▼───▼───▼──┐   ┌──────┴─────────┐
     │  Analyse   │──▶│ Knowledge base │  chunks + embeddings + source URLs
     │  & Report  │   │ (vector DB)    │
     └─────┬──────┘   └────────────────┘
           ▼
     reports/<topic>.md
```

### Tech stack (all free — see `DECISIONS.md` D-002 to D-009)

| Part | Choice |
|---|---|
| Language | Python 3.14 (backend), JavaScript/React (frontend, Phase 6) |
| LLM | Google Gemini free tier: `gemini-2.5-flash`, a second Gemini model as backup (Groq planned but never needed, D-004) |
| Web search | Tavily free plan + our own page fetcher |
| Embeddings | Local all-MiniLM-L6-v2 model (CPU), run with ONNX Runtime since D-078 |
| Knowledge base | ChromaDB (local folder) |
| Agent framework | None — plain Python |
| Interface | CLI first, then FastAPI + React |

## 4. Phases and tasks

Legend: `[ ]` not started · `[~]` in progress · `[x]` done and tested

### Phase 0 — Planning and setup
- [x] Create `PLAN.md`, `CLAUDE.md`, `CHALLENGES.md`, `DECISIONS.md`
- [x] Create `EXPLAIN.md` learning guide (updated after every task)
- [x] Agree on working preferences (local git only, English only, research size, stop after each task)
- [x] Agree on the tech stack (language, LLM provider, search API, vector DB) — see `DECISIONS.md`
- [x] Create free Gemini and Tavily accounts and API keys (you do this; Groq optional — not created yet)
- [x] Initialise local git repository and `.gitignore` (no GitHub until the project is final)
- [x] Confirm Python 3.14 works with ChromaDB and sentence-transformers (fallback: Python 3.12, see D-011) — works, fallback not needed
- [x] Create project folder structure
- [x] Set up virtual environment / package manager and dependency file
- [x] Set up `.env` for API keys (never committed) and a `.env.example`
- [x] "Hello LLM" script: send one prompt to the LLM and print the reply (`scripts/hello_llm.py`, plus `research_agent/config.py`)

**Phase 0 complete (2026-12-17).**

### Phase 1 — Core building blocks (tools)
- [x] LLM client wrapper (one place to call the model, handle errors and retries; on 503 "high demand" retry, then fall back to `GEMINI_FALLBACK_MODEL` — see CHALLENGES C-004) — `research_agent/llm.py`
- [x] Decide main/fallback model order — swapped: main `gemini-2.5-flash`, fallback `gemini-3.8-flash` (D-022)
- [x] Web search tool: query → list of `{title, url, snippet}` — `research_agent/tools/search.py`
- [x] Page fetch tool: URL → clean readable text (strip menus, ads, scripts) — `research_agent/tools/fetch.py` (trafilatura)
- [x] Handle failures: timeouts, blocked sites, PDFs, non-English pages — timeouts, HTTP errors (403/404/429/5xx), huge pages, empty pages, PDFs (pypdf, D-025) and non-English pages (skipped, py3langid, D-026)
- [x] Unit tests for each tool — `test_llm.py` (10), `test_search.py` (13), `test_fetch.py` (37), including 1–2 `live` tests each

**Phase 1 complete (2026-12-17).**

### Phase 2 — The research agent (agentic loop)
- [x] Planner: topic → list of sub-questions (e.g. history, technology, products, controversies, latest news) — `research_agent/agent/planner.py`, structured JSON output (D-027)
- [x] Agent loop: for each sub-question, search → choose best results → fetch → take notes — `research_agent/agent/researcher.py`, `scripts/research.py` (first full run: 15 sources, 100 s)
- [x] Let the agent decide when it has enough information (with a max step / cost limit) — reflection after each search round, at least 2 sources per question, budget of 12 searches and 45 LLM calls per run (D-029, C-008)
- [x] Track every source used (URL, title, date fetched) — numbered source list per run (`ResearchResult.sources`), fetch time on every page, runs saved as JSON in `data/runs/` (`research_agent/agent/run_store.py`, D-030)
- [x] Judge source quality: prefer primary/official sources and established outlets over SEO blogs — each page rated (source type + high/medium/low reliability + reason) in the same LLM call as its notes; ratings shown to the reflection step; low-reliability pages don't count towards the 2-source minimum (D-031, C-010)
- [x] Logging so you can see each step the agent takes — `research_agent/logging_setup.py`: one detailed log file per run in `logs/` (every LLM call with tokens/time/retries, every search with URLs, every fetch, every decision with its reasoning, a run summary with token totals); API keys hidden by a filter (D-032)
- [x] Skip bot-check pages ("Client Challenge", "Just a moment...") in the fetcher instead of spending an LLM call on them (C-011, found by reading a log) — `is_bot_check_page()` in `fetch.py`: known titles, or robot-check phrases on pages under 300 words (D-033)
- [x] Test on 3 sample topics — mRNA vaccines, intermittent fasting, Python 3.14 (2026-12-17): all completed within budget; found and fixed duplicate sources from `#fragment` URLs (C-012); results in EXPLAIN.md
- [x] Make LLM calls survive busy periods (C-013): a cool-down (20 s) and a second pass when every model is busy; a model whose daily free quota is used up (429 with a long retry delay) is skipped until it resets; when every model is out of quota the run stops cleanly (`LLMQuotaError`) without wasting searches (D-034)

**Phase 2 complete (2026-12-17).**

### Phase 3 — Analysis and report generation
- [x] Combine notes per sub-question — `synthesize_run()`: the LLM merges each question's notes into ≤10 key points citing source numbers; the code removes invalid citations, drops points with no valid source and flags points backed only by low-reliability sources (D-035)
- [x] When writing the report, retry a section whose synthesis failed — and the summary — once after 30 s (live: rescued a busy section)
- [x] Detect contradictions between sources and flag them — found in the same LLM call as the key points; code checks each version has its own valid source and that at least two sources disagree (D-036). Live: Nvidia's one-day drop ("70%" in a low blog vs 16.5–17% in news), fasting heart risk (91% vs 135%). Limits: detection varies between runs; contradictions across *different* sub-questions are not checked (the R1-vs-V3 "$5.6M" mix-up from the first run is not caught); explanations are not checked by code (C-014)
- [x] Generate a structured Markdown report: summary, sections, key facts, open questions, sources — `write_report()` + `render_markdown()`: a cited summary and open questions from one extra LLM call over the key points (citations checked by code), one section per sub-question with uncertain points and "Sources disagree" boxes, only cited sources listed and renumbered 1, 2, 3… (D-037)
- [x] Inline citations like `[1]` linking to the source list — each `[n]` is a Markdown link to an anchor in the source list, and each source title links to the page (D-038); checked in a browser
- [x] Save reports to `reports/` — `save_report()`: `reports/<run file name>.md` so a report pairs with its run; never overwrites (adds `-2`, `-3`); generated reports are git-ignored like saved runs (D-039)
- [x] Log the full details of a 429 (which quota and limit, retry delay) and skip report retries when the quota is used up (C-016; the cause of the original puzzle is still unknown, now diagnosable)
- [x] Check: every claim in the report has a source — code already guarantees a valid citation (D-035); new free number check: every number in a fact must appear in the notes of its cited sources, else the fact is marked "check" (D-040). On all 8 saved runs: 336 real notes with numbers, 0 false alarms; 212 of 218 planted wrong numbers caught

**Phase 3 complete (2026-12-17).**

### Phase 4 — Knowledge base (the "R" in RAG)
- [x] Decide whether the knowledge base stores the full page text — **option C: both full-text chunks and notes**, each labelled with its type and source (user's choice, D-041). Research runs now keep up to 100,000 characters per page (note-taking still reads the first 20,000) and save each page's full text in `data/pages/`
- [x] Older runs (8 saved before D-041) have notes only: re-download their pages to add full text? — the user said yes. `python -m scripts.knowledge fetch-pages --all` (D-049): 135 of 136 pages saved in 6 min (1 robot-check page skipped); the knowledge base now holds 940 notes + 2,318 chunks (33 MB). Retrieval: hit@1 65% → 74%, MRR 0.76 → 0.80, hit@8 96% (unchanged). New open problem: long general chunks can crowd out a short specific note (C-020)
- [x] Fix C-020: keep 2 of the 8 places for notes (D-050) — hit@8 96% → 100%, MRR 0.80, no question worse
- [x] Chunk fetched pages into pieces with overlap — `knowledge/chunking.py`: whole sentences, at most 250 tokens counted with the embedding model's own tokenizer, 50 tokens overlap (D-042). Counting words first was badly wrong: 74% of chunks were over the model's 256-token window (C-017). On 4 real pages: 377 chunks, all ≤ 252 tokens
- [x] Create embeddings for each chunk — `knowledge/embeddings.py`: `Embedder.embed(texts)` with the local all-MiniLM-L6-v2 (384 numbers, normalised, batches of 32, warns about texts over the 256-token window; D-043). On the CPU: 377 real chunks in ~11 s, 941 notes in ~4 s. First look at meaning: notes matched 5 test questions better than raw chunks (0.77–0.87 vs 0.58–0.76)
- [x] Store chunks and notes + embeddings + metadata (type chunk/note, URL, title, topic, date, reliability) in a vector DB — `knowledge/store.py`: `KnowledgeBase.add_run(run)` into ChromaDB in `data/knowledge/` (cosine distance, our own embeddings; ids from content, so adding a run twice stores nothing twice; a page's chunks are replaced as a whole; D-044). `python -m scripts.knowledge add --all | stats`. Live: all 941 notes of the 8 saved runs stored (9 MB); a test with 5 re-downloaded pages added 46 chunks
- [x] Avoid storing duplicates (same URL / same text) — same URL: content-based ids (D-044); same text on another URL (ignoring case and punctuation): stored once, the item lists every URL in `other_urls` (D-045). Near-duplicates are kept on purpose: "DeepSeek V3 supports 128K tokens" vs "DeepSeek R1 …" are 0.98 similar but different facts. Live: 1 exact copy among the 941 notes merged → 940
- [x] (retrieval) Keep near-duplicate results from crowding out others in the top-k — `search` fetches 3×k candidates and attaches a result to a better one (`hit.similar`) only if similarity ≥ 0.90 AND both have the same numbers and names like "V3" (`key_terms`; D-047). Live: the free-threaded question got 2 new results in the top 8 (3 grouped); the founders' 2 sources became 1 result; V3 and R1 notes are never grouped
- [x] Retrieval function: question → top-k most relevant chunks — `KnowledgeBase.search(question, k=8, where=None)` → `SearchHit`s (text, score, type, url, other_urls, labels), best first (D-046); `python -m scripts.knowledge search "…" [--notes|--chunks]`. Live on 940 notes: ~20 ms per question; answerable questions score 0.6–0.9, an unrelated one ("capital of Australia") 0.14–0.19. Found: the V3 training cost ranks #7–8 below R1 notes (C-019), and near-duplicates crowd the top 8 (5 pairs for one question)
- [x] Test retrieval quality on known questions — 23 questions with known answers + 4 unanswerable ones (`knowledge/eval_questions.json`), `python -m scripts.eval_retrieval` (D-048). Before: hit@1 61%, hit@3 74%, hit@8 96%, MRR 0.72. With a bonus for the question's names and numbers (0.15): hit@1 65%, hit@3 83%, hit@8 96%, MRR 0.76 (3 questions better, 1 one place worse). Unanswerable questions score ≤ 0.25, answerable ones ≥ 0.58

**Phase 4 complete (2026-12-17).**

### Phase 5 — Follow-up Q&A (the "AG" in RAG)
- [x] Q&A: question → retrieve chunks → LLM answers using only those chunks, with citations — `qa/answer.py`, `python -m scripts.ask "…"` (D-051). Built and tested offline (10 tests, fake Gemini); retrieval + passages checked on the real knowledge base. **Live answer not checked yet:** Gemini's daily quota was used up (resets ~13:30 IST 2026-12-18) **Live-checked 2026-12-18** after the quota reset: "How much did it cost to train DeepSeek V3?" → $5.576M and ~$5.6M with 2 sources, not R1's "$6 million"; "Who founded DeepSeek?" and "What do B cells do?" answered with citations.
- [x] Say "I don't know from the saved research" when the knowledge base has no answer — (D-052) passages below similarity 0.40 are left out; none left → "I don't know" with no Gemini call (checked live: 6/6 off-topic questions, 23/23 known answers kept). Related-but-unanswered questions ("CEO of OpenAI", "Python 3.15": scores 0.46–0.72, like answerable ones) rely on Gemini returning no sentences — tested offline only; **live check pending the quota reset** **Live-checked 2026-12-18** after the quota reset: "Who is the CEO of OpenAI?" and "What is new in Python 3.15?" → "I don't know… related but doesn't answer" with what is missing.
- [x] Option: if the knowledge base lacks the answer, offer to run new research — `scripts.ask` offers a small run (3 sub-questions × 2 pages) when the answer is "I don't know" (`--research` / `--no-research`); `research_topic()` (agent/pipeline.py) plans, researches, saves the run and pages, adds it to the knowledge base, then the question is answered again (D-053). `scripts.research` now also adds each run to the knowledge base (`--no-kb` to skip). Tested offline; live: the offer and a clean stop at planning when the quota is out (no Tavily credit spent). **A real research-then-answer run waits for the quota reset** **Live-checked 2026-12-18** after the quota reset: "When was the Eiffel Tower built and why?" --research → small research (2 search rounds), 59 notes + 141 chunks added, then a cited answer.
- [x] Conversation memory (remember earlier questions in the same chat) — `qa/conversation.py`, `scripts.ask --chat` (D-054): each follow-up is rewritten into a standalone question by 1 Gemini call that sees the last 3 turns, then answered as usual; if the rewrite fails, the previous question is carried along (free). Measured on 14 follow-ups (`follow_ups` in eval_questions.json): follow-up alone hit@8 93%, MRR 0.63; + previous question 100%, 0.67; perfect rewrite 100%, 0.73. Tested offline (7 tests) and the chat + fallback live; **real Gemini rewrites wait for the quota reset** **Live-checked 2026-12-18** after the quota reset: chat "What is DeepSeek V3?" → "How much did it cost to train?" (understood as …DeepSeek V3?, $5.576M) → "And who founded the company?" (understood as …DeepSeek?).
- [x] Orchestrator: decide automatically whether input is a new topic or a follow-up — `agent/orchestrator.py` `decide(text)` (D-055): free rules — research wording → research; question wording → answer; a bare topic → answer if the saved research covers it (similarity ≥ 0.65), else research. The research path (`research_and_report`) researches, stores and writes + saves the report; `scripts.ask` routes every input (research always asks first). 36 labelled inputs as tests (a specification, written with the rules); on the real knowledge base the 6 researched topics score 0.68–0.83 → answer, 10 others 0.22–0.64 → research. **A real research + report run through it waits for the quota reset** **Live-checked 2026-12-18** after the quota reset: "Tell me everything about coffee and health" --research → routed to research; 4 sub-questions, 21 sources, 35 Gemini calls, report saved in 3 min 17 s.

### Phase 6 — User interface
**6a. Command line**
- [x] Command-line interface: `research "topic"` and `ask "question"` — `research_agent/cli.py`, run as `.\agent research "…"` / `.\agent ask "…"` / `.\agent ask --chat` (`agent.cmd` = `python -m research_agent`, D-056). Tested: 10 offline tests; live in PowerShell: `ask` ("I don't know" with no Gemini call, `--passages`), `research` stops cleanly at planning while the quota is out. The Gemini-dependent paths are the Phase 5 ones still waiting for the quota reset
- [x] Show live progress (which step the agent is on) — `research_agent/progress.py` (D-057): a `ProgressTracker` turns the agent's progress messages into `ProgressEvent`s (stage 2 of 4, question 2 of 5, elapsed seconds; `to_dict()` for the web server); the pipeline and report announce their stages; `.\agent research` prints them. Tested: 6 offline tests + an offline demo with the real Researcher and fake tools; a live run waits for the quota reset like every Gemini step
- [x] List past topics and reports — `research_agent/agent/history.py` `list_research()` pairs each saved run with its reports by file name, newest first (D-058); `.\agent list`, `.\agent show <number | topic words>` prints the newest report, `--write` writes a new one (~1 Gemini call per sub-question + 1). Tested: 9 offline tests; live: lists the 8 saved runs, `show 3` / `show "python 3.14"` print the Python 3.14 report (`--write` waits for the quota reset)

**6b. FastAPI backend (Python web server)**
- [x] Endpoint to start a research run — `research_agent/api/app.py` + `api/jobs.py` (D-059): `POST /api/research {topic, questions, pages}` starts research + report as a background job (202, returns the job at once; 409 while another job runs); `GET /api/research/{id}?since=N` gives status, progress events and result; `GET /api/research` lists jobs; `GET /api/health`. Run with `.\agent serve` (127.0.0.1:8000, docs at /docs). Tested: 7 offline tests with a fake runner; live: the server answers, a job starts and ends "failed" with the quota error while the server keeps running (a successful job waits for the quota reset)
- [x] Live progress updates from server to browser (e.g. streaming events) — `GET /api/research/{id}/events` streams each progress event as Server-Sent Events, then an `end` event with the job's status and result; `Last-Event-ID` / `?since=N` resend only what was missed (D-060). Tested: 5 offline tests; live with a real uvicorn server and a slow fake job: events arrived one by one as they happened (0.3 s, 1.4 s … 5.4 s). A real research job waits for the quota reset
- [x] Endpoint to ask a follow-up question — `POST /api/ask {question, conversation_id?, topic?}` (`api/chat.py`, D-061): the answer as JSON (sentences with source ids, sources, passages, reason), chat memory per `conversation_id` (newest 50 kept), the orchestrator's route, and an `offer` of research the browser may start (never started here). Tested: 7 offline tests; live on the real knowledge base: off-topic → "I don't know" + small-research offer with no Gemini call; "Who founded DeepSeek?" → 9 passages, then the quota error; "Tell me everything about solar power" → full-research offer. **A real answer waits for the quota reset** **Live-checked 2026-12-18** after the quota reset: POST /api/ask "Who founded DeepSeek?" → cited answer; the follow-up with conversation_id was understood as "and where is DeepSeek based?". A real research job (heat pumps, 2×2) streamed live through /events and finished with its report in 84 s.
- [x] Endpoints to list topics and fetch saved reports — `GET /api/topics`, `GET /api/topics/{name}` (sub-questions + numbered sources), `GET /api/reports/{name}` (Markdown) in `api/library.py` (D-062), reusing D-058; names from the browser are checked (`safe_file`) so no file outside the folders can be read. Tested: 5 offline tests incl. unsafe names; live: 8 topics in 0.5 s, the Python 3.14 details (4 sub-questions, 22 sources) and report; `../.env`-style names → 404
- [x] Allow the React app to call the server (CORS) — FastAPI's `CORSMiddleware` allows only `config.API_ALLOWED_ORIGINS` (the React dev server, `http://localhost:5173` / `127.0.0.1:5173`, Vite's default — to adjust when the React tooling is decided), methods GET/POST, headers Content-Type/Last-Event-ID (D-063). Tested: 4 offline tests; live in a real browser: a page on 127.0.0.1:5173 read the topics and asked a question, the same page on 127.0.0.1:5174 was blocked by the browser
- [x] Tests for the API — 30 endpoint tests in `tests/test_api.py` (written with each endpoint) plus `tests/test_api_journey.py`: the whole browser journey (start research → event stream → topic list → sources and report → question + follow-up) on the real runner, pipeline, files, knowledge base (in-memory ChromaDB), report writer and Q&A, with only planning, web, Gemini and embeddings faked. Coverage measured with `coverage` (D-064): `research_agent/api` 100% of lines (was 96%: the real runner and the shared knowledge base were untested)

**6c. React frontend**
- [x] Decide React tooling (build tool, styling) — ask the user first — **the user chose Vite + TypeScript + Tailwind CSS** (D-065); Markdown with react-markdown. Current versions (npm, 2026-12-18): create-vite 9.4.1, vite 8.4.4, react 19.3.1, typescript 7.0.2, tailwindcss 4.3.5 (+ @tailwindcss/vite), react-markdown 10.1.0
- [x] Create the React project in a `frontend/` folder — Vite 8.4.4 `react-ts` template + Tailwind 4.3.5 (`@tailwindcss/vite`), versions pinned in `frontend/package-lock.json`; starter demo removed; `src/api.ts` (the only place that calls the server; typed answers, readable errors) and a first page that checks the server and lists the saved research. Tested: `npm run build` (TypeScript type check + build) and `npm run lint` clean; in the browser: "Not connected" with instructions while the server was off, then "server connected" and the 8 saved runs after Try again (CORS from localhost:5173 works). `.claude/launch.json` starts both dev servers
- [x] Research page: enter a topic, see live agent progress — `ResearchPage` (form with topic, sub-questions, pages and a quota estimate) → `POST /api/research`; `useResearchJob` follows the job's Server-Sent Events (`EventSource`, continuing after the events the start answer already had); `ResearchProgress` shows stage x of 4, the current question, a progress bar, stage chips and a timeline of steps with their details; `ResearchResult` shows the summary or why it stopped; the saved-research list refreshes when a job ends (D-067). Pure progress logic in `src/progress.ts` with 6 vitest unit tests (`npm test`). Browser checks: a slow fake job streamed live to the end (found and fixed a duplicated first event); a second start while one runs → the server's "still running" message; on the real server → "The research stopped: LLMQuotaError …". A successful real run waits for the quota reset
- [x] Report view: formatted Markdown with clickable source links — `ReportView` fetches `/api/reports/{name}`; `ReportMarkdown` renders it with react-markdown 10.1.0 + rehype-raw (reads the `<a id="source-n">` anchors) + rehype-sanitize (removes scripts, `onerror`, `javascript:` links; renames ids to `user-content-…`) and Tailwind's typography plugin (`prose`); a click on `[n]` jumps to source n and highlights it, web links open in a new tab (`noopener`). Opened from "Open report" in the topic list and "Open the report" after research; Back returns (the research page stays mounted, so a running job keeps its progress) (D-068). 4 new Vitest tests (citations, targets, new-tab links, dangerous HTML removed): 10 passing. Browser check on the real Python 3.14 report: formatted, `[2]` → source 2 highlighted, Back works. Found C-021 (`__annotate__` shown bold)
- [x] Fix C-021: escape Markdown characters in report facts (Python writer) — `escape_markdown()` for every web/AI text in `render_markdown` and source titles; 3 Python tests + 1 Vitest test with the real sentence; already-saved reports change only when written again
- [x] Chat page: ask follow-up questions, answers with citations — `ChatPage` (Ask tab): questions and replies, the `conversation_id` kept for follow-ups ("Understood as: …" when rewritten), "New conversation"; `ChatReply`: sentences with clickable `[n]` per message, "check" marks for unverified numbers, sources with rating (new tab, noopener), "I don't know" / "Could not answer right now" worded like the CLI (`src/chat.ts`), and a **Research "…"** button for the server's offer: the click is the user's yes; it switches to the Research tab and starts the job there. The job state moved up into `App`, and both tabs stay mounted, so a chat and a running job survive tab switches (D-069). 5 new Vitest tests (15 passing). Browser check on the real server: off-topic → "I don't know… similarity 0.19" + offer; "Who founded DeepSeek?" → "Could not answer right now" (quota); a follow-up stayed in the conversation (fallback rewrite shown); the offer button started research, which stopped on the quota at planning (no searches); the chat was still there after switching back. A real answer waits for the quota reset
- [x] Sidebar: past topics and reports — `Sidebar` lists every saved research (newest first; folded behind a "Saved research (8)" button on phones); a click opens `TopicView` (`GET /api/topics/{name}`): date and counts, every report newest first ("Latest report (version 2)", "Version 1 (older)"), or how to write one (`.\agent show N --write`), the sub-questions with their source counts, and the numbered source list with ratings. A report opens over its topic, and "Back to the research" returns to it. The old list under the research form was removed (D-070). 4 new Vitest tests (19 passing). Browser check at 1280×800 and phone size (375): found and fixed the long list pushing the page down, and the Research button sticking out of the form (`min-w-0`)
- [x] Loading, error and empty states — readable server errors (`errorMessage()`: "Only one research can run at a time. …", FastAPI's 422 checks as "topic: …", 5xx points to logs/); a research that runs while the page is reloaded is found again (`GET /api/research`) and followed from its first event; a refused second start shows the running research instead; a broken live stream shows "Trying again…", and a stream the restarted server no longer knows ends as "Lost contact with this research…"; a quiet server check every 15 s shows "server stopped answering" without clearing the page, and reloads the saved research when it's back; hints for an empty knowledge base on both tabs (D-071). 3 new Vitest tests (22 passing). Browser check with the slow fake job: reload mid-research, server stopped mid-research, server restarted, second start while one runs, empty knowledge base — all as intended (one fix: the "following it again" note stayed after the job ended)

### Phase 7 — Quality, testing and evaluation
- [x] Automated tests for tools, chunking, retrieval and Q&A — most were written with each task (424 tests); coverage measured the rest: tools, knowledge base and Q&A were at 95%. 7 new tests for the real gaps: the evaluation runner and its report (61% → 100%), a long sentence that can't fit next to the overlap, a filter ChromaDB rejects, an empty sentence from Gemini, a password-protected PDF, a long PDF that stops reading early. Now 98% for these modules, 97% overall, 431 passing. Left untested on purpose: loading the real embedding model and tokenizer, and creating real ChromaDB / Gemini / requests clients (slow or need keys; covered by the live tests and real runs)
- [x] Small evaluation set: questions with known answers to measure accuracy — `qa/evaluation.py` + `python -m scripts.eval_answers [--limit N]` (D-073): the 23 known questions of the retrieval set plus 3 near-topic and 4 far-off unanswerable ones, run through the real Q&A; an answer is *correct* if it states the gold fact and *grounded* if its cited passages contain it too; results saved in `data/evals/`. Live 2026-12-18 (~26 Gemini calls per run): answerable **23/23 correct and grounded** (twice), 0 sentences marked "check"; near-topic 3/3 and unanswerable 4/4 "I don't know". Two near-topic questions I first picked (GPT-4 training cost, DeepSeek's employees) turned out to be answered by the saved research, correctly (C-024)
- [x] Measure and limit cost (tokens, number of searches per run) — `research_agent/usage.py` (D-074): every real Gemini call (model, purpose, tokens) and web search is appended to `data/usage.jsonl`; fakes record nothing. Each research run reports its whole cost (plan + research + retries + report), e.g. "16 Gemini calls (37,628 tokens in, 3,816 out), 4 web searches", in the command line and the React result box. Before research starts, the pipeline checks today's Gemini calls (500/day, reset midnight Pacific) and this month's searches (1,000) against the most the run can use (`research_estimate`, from the existing per-run limits of 12 searches and 45 research calls), and refuses with a clear message instead of running out half-way. `.\agent usage` shows today and this month. 9 new tests (one caught a real bug: times stored to the second missed calls in a run's first second), 455 passing. Live: a 2×2 research reported 16 calls and 4 searches, matching the log purpose by purpose
- [x] Caching so the same page is not fetched twice (D-075) — within a run this already existed (Phase 2); now a page saved by an earlier run (`data/pages/`) is reused if it is younger than `PAGE_CACHE_MAX_AGE_DAYS` (7), and pages reached through a redirect are filed under both addresses (12% of saved pages). Measured in the logs: 105 of 375 successful downloads (28%) had downloaded the same page before, mostly while re-running the same topics. Live: a saved copy loads in 2 ms instead of a 2.7 s download, same text. A repeated electric-bike research reused 0 pages, because Gemini planned different searches that found different pages: the cache helps when the same pages come up again, not for every run. 6 new tests, 461 passing

### Phase 8 — Polish and documentation
- [x] `README.md` with setup and usage — what the agent does, requirements, setup in 5 steps (venv, libraries, keys, a Gemini check, the website), every command, the website, free limits, where data is saved, tests, and links to the other docs. Checked 2026-12-18: a brand-new environment built with exactly those steps installed cleanly and passed all 461 tests; the website's packages installed with `npm ci` (159 packages)
- [x] Configuration file (models, limits, number of sources) — optional `settings.toml` (the user's choice, D-076; template `settings.example.toml`, git-ignored like `.env`): 16 settings in 7 sections (Gemini models and daily limit, research size and limits, search, knowledge base, answers' small research, server port), each with a type and range; read with Python's built-in `tomllib` when config is imported. Typos and bad values stop the agent with a clear message ("unknown setting 'research.qestions'. Did you mean 'research.questions'?"). `.\agent settings` shows every value and which ones are yours. Tests never read your settings.toml (`tests/conftest.py`). Found and fixed: the website had fixed limits (5 sub-questions, 3 pages), so with smaller settings it would have asked for more than the server allows; `/api/health` now sends the limits and the form follows them (checked in the browser with 2 and 2). 17 new tests, 478 passing
- [x] Clean error messages for missing API keys, no internet, etc. — first broke each thing on purpose and recorded what happened, then fixed every unclear case (checked again for real afterwards): a missing key printed a traceback (now one line saying where to put it and where to get a free key; research checks both keys before spending anything); a wrong Tavily key let research continue, wasting Gemini calls and saving an empty run (now `SearchSetupError` stops the run at the first search; one failed search still doesn't); no internet retried for 81–110 s and then listed every attempt (now `LLMConnectionError` after 2 connection failures: research gives up in 18 s with "Check your internet connection"); a busy port said the server was running, then printed a Windows error (now a clear message with `--port`); a wrong Gemini key now says so; a first model download with no internet crashed (now `ModelDownloadError`). Missing keys and models are `SetupError`s: the command line prints "Setup problem: …" and the web server answers 503 with the fix, which the website shows. 14 new tests (Python) and 2 (website), 492 + 24 passing
- [x] Final review of `CHALLENGES.md`, `DECISIONS.md` and `EXPLAIN.md` — automatic checks (numbering, references, links, and every function, setting and script named exists in the code: all passed), then reading for outdated statements: moved the Phase 8 sections (they had landed after the Glossary), updated EXPLAIN's status, stack table and diagram (Groq was never used), marked five "waits for the quota" checks as done, updated the statuses of C-001, C-004, C-019, D-004, D-011, D-012 and the open questions, and recorded three real problems from today (C-025, C-026, and C-027 open: the first question takes ~30 s, 26 s of it importing the embedding library)
- [x] Fix C-027: the first question took ~23 s — measured: importing PyTorch/sentence-transformers, not the model; the same model now runs with ONNX Runtime (`knowledge/local_model.py`, the user's choice, D-078): identical vectors for all 4,744 stored texts, same retrieval numbers, first question 6–7 s
- [x] Remove PyTorch, transformers and sentence-transformers (the user's choice, D-079) — PyTorch's vectors saved as a test reference first; 18 unused packages removed; environment 1.6 GB → 515 MB; a fresh install from `requirements.txt` passes all 502 tests
- [ ] Push to GitHub — after Phase 9 (only when the user says the project is final; this is Ram's project, never push to the user's own account — ask which account and repository first)

### Phase 9 — Four changes before going public (planned 2026-12-18, D-080)
The user's list, in the user's order: each part builds on the one before, and the accounts change the architecture most, so they come last. Usual workflow: one task at a time, tested, docs updated, committed, then stop for review. **❓ = a decision the user makes first**, from options with pros and cons. Nothing is pushed to GitHub.

#### 9a. Day/night theme
- [x] Theme switch in the header — changed at the user's request (D-082) from three buttons (Light / Dark / Auto) to **one outline icon**: a sun in light mode, a half-moon in dark mode, near-black / light grey (never yellow); a click switches; tooltip and accessible label "Switch to dark mode" / "Switch to light mode". `theme.ts` (pure logic), `useTheme.ts`, `ThemeSwitch`; Tailwind's `dark:` classes driven by a `dark` class on `<html>` (D-081). Page shell and header styled; the rest is task 3
- [x] First visit: the computer's setting (light or dark), also when it changes while the page is open; after a click the choice is saved in the browser (`localStorage`) and used after reload, whatever the computer says. A small script in `index.html` sets the theme before the page draws (no flash). Checked in the browser: first visit with the computer light and dark, the saved choice after reload, a computer change ignored after a click; 12 theme tests (34 in the website)
- [x] Dark styles for every part: header, sidebar, Research form, progress log, Ask chat and sources, topic view, reports (links, tables, code, the citation highlight), error, warning and empty states — 118 `dark:` classes in 10 components, one rule for each colour (D-083); reports use Typography's `dark:prose-invert`. Checked in the browser with an automatic contrast check of every visible text: dark mode 0 faint texts on the main page, research view, report (with a sample table, code and quote) and Ask answer; light mode 0 too (two faint texts found and fixed: the quota hint and the sidebar dates). The live progress log and the red error boxes were not seen in dark mode yet (no research run): that is task 4
- [x] Check both themes in the browser at laptop and phone width, including that text is readable (contrast); tests for the theme logic — the live progress log, the green "finished" box, the red "server stopped" banner, the amber "trying again" box and the red "lost contact" box, using a fake slow research job on a separate test server and test copy of the website (no quota, your servers and data untouched): 0 faint texts in both themes. Phone width (375 px): the header didn't fit after the theme button was added (the status badge was cut off) → it now wraps onto two lines on phones, one line on a laptop; research view and report at phone width: 0 faint texts in both themes, no sideways scrolling. 12 theme tests (34 in the website)

#### 9b. Delete saved research
- [x] ❓ How to know **which researches use each passage** — decided (the user's choice, D-084): **check the other saved runs at delete time**; no change to how data is stored. Measured first: of 236 pages read by the 16 saved runs, 1 was read by two of them (the two DeepSeek runs); of 1,616 distinct notes, none appear in two
- [x] Delete in the agent: the run file, its reports, its notes and passages in the knowledge base, and its saved pages, **keeping** what another saved research still uses (D-084): `agent/delete.py` `delete_research(past)`, `KnowledgeBase.forget_run()`, `run_usage()`. Kept items lose every trace of the deleted research (its run name and topic, and pages only it read, C-029). The run file goes last, so a failed delete can be repeated; an unreadable other run stops the delete before anything is removed. 7 tests on made-up research (unshared, a shared page either way round, a shared exact note, a redirected page, an unreadable run, the last research); a read-only dry run on the 16 real runs: only the two DeepSeek runs share anything (1 page, kept). Nothing real was deleted
- [x] `.\agent delete <number|words>` (shows what will go, asks *"Are you sure? This cannot be undone."*, `--yes` skips the question; refuses while the web server runs, because the server keeps the knowledge base in its own memory and wouldn't see the delete) and `DELETE /api/topics/{name}` (name checked with `safe_file()`; 409 while a research is running or if a run file can't be read; CORS now allows DELETE, for the React app only). 17 tests on made-up research: yes / no / empty answers, `--yes`, server running, no match, unsafe names (`../.env`, `C:\x`…), research running, an unreadable run
- [x] Trash button on each saved research in the sidebar, with the confirmation *"Are you sure? This cannot be undone."* (a `<dialog>`: Cancel has the focus, Esc cancels, the server's reason is shown if it refuses); the list, the open research and the open report update, and a notice says what was removed and kept. Checked in the browser against a separate test server holding only made-up research: Esc deleted nothing; deleting "TEST: frogs" closed its open report, removed it from the list and kept the page "TEST: toads" shares; dark mode and phone width. Plurals fixed on the way ("1 source", not "1 sources"). 5 new website tests (39)
- [x] Live check on a small research made for the test (never on your real research), through the running server like the website: two small researches ("How tall is the Burj Khalifa?", "Burj Khalifa height in metres"; 1 sub-question × 2 pages, 18 Gemini calls, 4 searches) that shared 3 of their pages. Before: Ask answered 828 m, citing a page only the first had read. After deleting the first: Ask still answered from the second, that page was no longer cited, the 3 shared pages were kept. After deleting the second: Ask said "not in the passages" again (as before the test) and no Burj Khalifa file was left

#### 9b+. Sidebar menu: rename, pin, delete (the user's change, D-085)
Replaces the trash icons. Names and pins are saved **on the server**, so they survive reloads and restarts and later become each user's own (9d).
- [x] ❓ Where the server keeps the shown names and the pins — decided (the user's choice, D-085): **one small JSON file**, `data/library.json` (`{"<run name>": {"title": …, "pinned": true}}`), written safely (temporary file, then swapped in); the run files, reports and knowledge base are never renamed
- [x] Server: rename and pin/unpin a saved research (`PATCH /api/topics/{name}` with `title` and/or `pinned`; name checked with `safe_file()`; empty or over-120-character names refused; a broken `library.json` is reported, never wiped, and the list still shows original titles; a deleted research loses its name and pin); `GET /api/topics` gives `title` (shown name) next to `topic` (original) and `pinned`, pinned research first. 28 tests on made-up research, including unsafe names, a restart, and that run files, reports, pages and knowledge base stay byte-for-byte the same
- [x] The "⋯" menu (`ResearchMenu`, a browser popover): hidden until the mouse is over a research on screens with a mouse, always shown on touch screens; Tab reaches it (it appears, with a focus ring), Enter opens it, arrow keys move, Escape or a click elsewhere closes it and puts the focus back; opens under its button, kept inside the window (above it if no room below), closes if the page scrolls. Delete works as before; the trash icons are gone; Rename and Pin show greyed out until their tasks. Checked in the browser on made-up research (mouse, keyboard only, phone width, dark mode); 3 new website tests (42)
- [ ] Rename in the sidebar: edit in place, Enter saves, Escape cancels, empty names refused; the new name shows everywhere the title does and stays after reload and server restart
- [ ] Pin: pinned research at the top under a small "Pinned" heading with a pin icon; Unpin moves it back; stays after reload and server restart
- [ ] Browser check (light, dark, phone width, keyboard only), on made-up research

#### 9c. Always show what is happening, then faster research
- [ ] Live wait messages: when Gemini answers **503** (busy) or **429** (too many requests), the wait becomes a progress event, e.g. *"Gemini is busy, waiting… retrying in 20 s (try 2 of 3)"*, with a countdown: in the Research progress, the command line and the Ask tab. Never a frozen screen
- [ ] Tests with a fake busy Gemini; a live check
- [ ] Measure where a research run's time goes (planning, searching, downloading, Gemini notes, reflection, waiting on limits, report), with numbers per step from real runs
- [ ] ❓ A parallel design (several pages and/or sub-questions at the same time) that stays inside Gemini's free per-minute limit (15 requests/min): options, pros and cons, expected gain. Honest note: at 15 calls a minute, a ~50-call run needs at least ~3–4 minutes of Gemini time whatever we do, so the measurement decides how much there is to gain
- [ ] Build the chosen design, with one shared limiter so the agent never sends more calls per minute than allowed
- [ ] Before/after comparison on the same topics: time, number of sources, report checks (citations, unverified numbers) and the answer evaluation (D-073). Quality must stay the same

#### 9d. User accounts, for a public website
- [ ] ❓ The login method (e.g. email + password, or "sign in with Google/GitHub")
- [ ] ❓ Where users and their data are stored, and how each user's knowledge base is kept separate
- [ ] Sign up, log in, log out: passwords stored only as a slow, salted **hash** (never plain text, never logged); sessions that expire; tests
- [ ] Every research, report, chat and knowledge-base passage belongs to one user, and every endpoint checks it: a user sees, asks about and deletes **only their own**. Tests that try to read or delete another user's research and must fail
- [ ] Your existing saved research is moved to your account, and stays yours only
- [ ] Daily limits per user (research runs, questions), sized so all users **together** stay inside the shared free quota (one key for the whole site: 500 Gemini calls/day, 1,000 searches/month); a clear message when a user reaches theirs
- [ ] ❓ Free hosting with no card, never billing: it must run Python with enough memory (measured first), reach the web, and keep data between restarts; checked against each host's current terms. Honest note: free hosts with all three are rare, so a trade-off may be needed
- [ ] Ready for the public: API keys only on the server, HTTPS, the real address in CORS, a short privacy note (questions go to Gemini's free tier, which Google may use to improve its products, D-004)
- [ ] Deploy, then test the whole journey on the public address with two test accounts
- [ ] Update README: using and running the public version

### Future ideas (not planned yet)
- [ ] Scheduled re-research to keep topics up to date
- [ ] Export reports to PDF
- [ ] Hindi (or other language) reports and answers
- [ ] Multiple specialised agents (searcher, critic, writer)
- [ ] Support for uploading your own documents into the knowledge base

## 5. Definition of done (whole project)

- You type a topic and get a sourced, detailed report saved to disk.
- You ask follow-up questions and get answers with citations from the saved research.
- Knowledge persists after closing and reopening the program.
- Core parts have passing tests.
- You understand how each part works.
