# CLAUDE.md — How to work on this project

## Project in one line
An AI research agent: give it a topic, it researches the web, writes a sourced report, and stores what it learned in a RAG knowledge base for follow-up questions. Full roadmap: `PLAN.md`.

## Tech stack (decided — see `DECISIONS.md`)
- **Backend:** Python 3.14, plain code (no LangChain / LlamaIndex).
- **LLM:** Google Gemini free tier: a main and a fallback Gemini model (D-022; Groq was planned as backup but never needed, D-004). All calls go through one LLM client module.
- **Search:** Tavily free plan, plus our own page fetcher.
- **Embeddings:** local all-MiniLM-L6-v2 model, run with ONNX Runtime (D-078; sentence-transformers/PyTorch removed, D-079). **Vector DB:** ChromaDB (local folder).
- **Interface:** CLI first; then FastAPI backend + React frontend in `frontend/` (React with **Vite + TypeScript + Tailwind CSS**, reports rendered with react-markdown — the user's choice, D-065).
- The agent code must never depend on the UI. The CLI and FastAPI only call into it.
- **Language of reports and answers:** English only for now (Hindi may be added later, only if the user asks).

## Phase 9 (planned, D-080): four changes before going public
Theme (9a) → delete research (9b, plus the ⋯ sidebar menu) → live wait messages, then faster research (9c) → layout redesign (9e) → voice input and image upload (9f) → user accounts and free public hosting (9d, last; D-091). Build only after the user's OK, one task at a time. Rules for this phase:
- Ask before every ❓ decision in `PLAN.md` (shared passages, parallel design, login method, user database, hosting), with options and pros/cons.
- **Never enable billing** on any hosting, API or cloud account, and never choose a service that needs a card.
- Passwords are stored only as a slow, salted hash: never plain text, never logged, never shown.
- Each user sees, asks about and deletes only their own research; every endpoint checks the owner, with tests that try to break it.
- Test deletion only on research made for the test, never on the user's real research.
- Speed changes must be measured before and after, with report quality compared.

## Folder structure (D-016)
- `research_agent/` — the Python package: `tools/` (P1), `agent/` (P2), `report/` (P3), `knowledge/` (P4), `qa/` (P5), `api/` (P6).
- `tests/` — pytest tests. `reports/` — saved reports. `data/` — runtime data, git-ignored. `frontend/` — React app (P6).
- `research_agent/config.py` — all settings (paths, model names) and `get_api_key()`. Import settings from here. The 16 settings in `settings_file.SETTINGS` can be changed in an optional, git-ignored `settings.toml` (template `settings.example.toml`, D-076); read at import, typos raise `SettingsError`; `.\agent settings`. Tests ignore it (`tests/conftest.py` sets `RESEARCH_AGENT_SETTINGS`). Adding a user setting: add it to `SETTINGS` and to `settings.example.toml` (a test checks they match).
- `research_agent/llm.py` — `LLMClient.generate()`: the ONLY place that calls Gemini (retries, fallback, timeouts; D-020; cool-down second pass and out-of-quota tracking, `LLMQuotaError`, `out_of_quota()`; D-034). Every 429 is logged with the quota Google names (C-016). Live waits (D-086): `with report_waits(listener):` passes every wait (`LLMWait`: reason, seconds, attempt, until, message) to the listener before sleeping; all waits go through `LLMClient._wait()`.
- `research_agent/tools/search.py` — `WebSearch.search(query)` → `list[SearchResult]` via Tavily (D-023). Each real search costs 1 free credit; keep live tests minimal.
- `research_agent/agent/planner.py` — `make_plan(topic)` → `ResearchPlan(topic, sub_questions=[SubQuestion(question, search_query)])` via structured JSON output (D-027). Pass `today=` and a fake `llm=` in tests.
- `research_agent/agent/researcher.py` — `Researcher(progress=print).research(plan)` → `ResearchResult` (findings per sub-question: pages with notes, queries, `skipped` reasons, `stop_reason`; D-028). After each search round the LLM reflects ("enough?") and may search again (max 3 rounds, min 2 sources, run budget in config; D-029). Each page is rated while taking notes (`source_type`, `reliability` high/medium/low; D-031); low pages don't count towards the minimum. Ratings are LLM judgements — hints, not facts. Never let one failure stop a run.
- `research_agent/agent/run_store.py` — `save_run(result)` → `data/runs/<time>_<topic>.json`, `load_run(path)` (D-030). `ResearchResult.sources` is the numbered source list ([1], [2]…) for citations; `source_id(url)`.
- `research_agent/agent/page_store.py` — `save_pages(researcher.pages_used(result))` → `data/pages/<url hash>.json` (full page text, up to 100,000 chars), `load_page(url)` (D-041). The knowledge base stores chunks of this text AND the notes (option C, the user's choice). Note-taking sends only the first 20,000 chars (`NOTES_MAX_CHARS`). Page cache (D-075): `Researcher` reuses a saved page younger than `PAGE_CACHE_MAX_AGE_DAYS` (7) via `load_fresh_page()` instead of downloading it; redirected pages are saved under both addresses. Only with the real fetcher by default; tests pass `page_cache=tmp_path`.
- `research_agent/knowledge/chunking.py` — `chunk_page(page)` / `chunk_text(text)` → `list[Chunk(text, index, size, word_count, url, title)]`: whole sentences, ≤ 250 tokens counted with the embedding model's tokenizer (`model_token_counter()`), 50 tokens overlap (D-042). Never size chunks in words (C-017). Tests pass `length=count_words`.
- `research_agent/knowledge/embeddings.py` — `Embedder().embed(texts)` → normalised 384-number vectors from the local model (loaded on first use, ~1 s with ONNX Runtime, from the local copy via `load_local_first()`, quietly; C-023; batches of 32; warns about texts over 256 tokens), `embed_one(text)`, `similarity(a, b)` (D-043). Tests pass `model=FakeModel(), count_tokens=count_words`. Changing the model means re-embedding everything.
- `research_agent/knowledge/local_model.py` — the embedding model's files and runtime (D-078, C-027): `load_embedding_model()` → `OnnxEmbeddingModel.encode(texts, batch_size)` (ONNX Runtime + `tokenizers`: tokenize, run, `mean_pool`, normalise), `model_token_counter()`, `model_folder()` (downloads `MODEL_FILES` once via `load_local_first()`). Never import torch/transformers/sentence-transformers: importing them cost ~23 s per start, and they were removed (D-079; a test checks). Live tests compare with saved PyTorch results in `tests/data/embedding_reference.json`.
- `research_agent/knowledge/store.py` — `KnowledgeBase().add_run(run, run_name)` stores every note and chunks of the run's saved pages in ChromaDB (`data/knowledge/`, collection `research`, cosine, our embeddings), with labels (type, url, title, topic, run, question, dates, source_type, reliability); content-based ids + upsert, so re-adding is safe (D-044). ChromaDB drops all metadata if a value is None: use `clean_metadata` (C-018). Tests: `chromadb.EphemeralClient()`, a fake embedder, `chunk_length=count_words`. Script: `python -m scripts.knowledge add --all | stats | fetch-pages --all` (no quota; `fetch-pages` downloads page texts runs lack, D-049). Exact copies on other URLs are stored once, their URLs in `other_urls` (`text_key` label); near-duplicates are kept — 0.98 similarity can still be a different fact (D-045). Retrieval: `kb.search(question, k=8, where=None)` → `SearchHit(text, score, type, url, title, other_urls, metadata)`, `.urls`; script `search "…" [--notes|--chunks]` (D-046). Known weakness: similar names (V3/R1) get mixed up (C-019). Near-duplicates (similarity ≥ 0.90 AND same `key_terms`: numbers and names like V3) are attached to the better hit as `hit.similar`, not dropped (D-047); Phase 5 should show those texts too. Ranking: `score` = `similarity` + 0.15 × share of the question's key terms in the text (D-048); use `hit.similarity` (pure) for an "I don't know" cut-off (unanswerable ≤ 0.25, answerable ≥ 0.58 on the eval set). At least 2 of the k results are notes (`min_notes`, D-050), so long chunks can't push every note out (C-020). Measure any retrieval change with `python -m scripts.eval_retrieval` (23 known questions in `knowledge/eval_questions.json`). Measure any answer change with `python -m scripts.eval_answers` (`qa/evaluation.py`, D-073; ~26 Gemini calls; `--limit 0` = only the "I don't know" questions): correct = gold words in the answer, grounded = also in the cited passages. Label a question unanswerable only after reading every passage (`--passages`), C-024.
- `research_agent/qa/answer.py` — `answer_question(question, kb=None, llm=None, k=8, where=None)` → `Answer(sentences=[AnswerSentence(text, source_ids, unverified)], sources=[AnswerSource], passages, missing, problems)`; `format_answer(answer)` (D-051). Retrieved results (+ attached near-duplicates) become numbered passages; 1 Gemini call; code checks citations and numbers. Script: `python -m scripts.ask "…" [--topic …] [--passages]` (`--passages` makes no Gemini call). Tests pass `kb=FakeKB`, `llm=FakeLLM`. "I don't know" (D-052): passages below `QA_MIN_SIMILARITY` (0.40) are left out; none left → `reason = nothing_relevant`, no Gemini call; Gemini returning no sentences → `not_in_passages`; a Gemini error → `failed` ("Could not answer right now", never "I don't know").
- `research_agent/qa/conversation.py` — `Conversation(kb, llm).ask(question)` → `Answer` with `.asked` (what was typed) and `.question` (standalone) (D-054): follow-ups are rewritten by 1 Gemini call seeing the last 3 turns; fallback "<q> (follow-up to: <previous>)". `scripts.ask --chat`. Follow-up test pairs: `follow_ups` in `knowledge/eval_questions.json`.
- `research_agent/agent/orchestrator.py` — `decide(text, kb)` → `Route(action="research"|"answer", reason, best_similarity, bare_topic)` (D-055): free rules (research wording / question wording / bare topic vs `ROUTE_TOPIC_MIN_SIMILARITY` 0.65); `research_and_report(topic)` = research + knowledge base + saved report. `scripts.ask` routes every input; research always needs the user's yes.
- `research_agent/agent/pipeline.py` — `research_topic(topic, questions, pages, progress, kb=None, store_in_kb=True)` → `ResearchOutcome(result, run_file, pages_saved, added)`: plan → research → save run → save pages → add to the knowledge base (D-053). Used by `scripts.research` (`--no-kb` to skip the knowledge base) and by `scripts.ask`'s offer to research a question the saved research can't answer (`should_offer_research`; `--research` / `--no-research`; 3 sub-questions × 2 pages). Tests pass `plan_maker=`, `researcher=`, `kb=` fakes.
- `research_agent/logging_setup.py` — `setup_logging(topic)` → `logs/<time>_<topic>.log` (D-032). Library modules only write records (`logger = logging.getLogger(__name__)`); programs call `setup_logging` once. A `SecretFilter` hides API keys. Read the latest log first when debugging a run.
- `scripts/research.py "topic" --questions N --pages N` — full end-to-end run (costs ~1 Tavily credit per question, 1 Gemini call per page), saves the run. `--show FILE` prints a saved run with no quota used — prefer it when working on later steps.
- `research_agent/report/synthesis.py` — `synthesize_run(run)` → `RunSynthesis(sections=[QuestionSynthesis(question, key_points=[KeyPoint(text, source_ids, weak)], contradictions=[Contradiction(subject, claims, explanation)], problems)])`; 1 Gemini call per sub-question; code checks the citations (D-035, D-036). Contradiction explanations are unchecked text (C-014). Try it on a saved run: `python -m scripts.synthesize data\runs\<file>.json` (no searches).
- `research_agent/report/writer.py` — `write_report(run)` → `Report` (synthesis per section with one retry, plus a cited summary and open questions; D-037); `render_markdown(report)` → Markdown with sources renumbered in order of first citation; `[n]` are links `[[n]](#source-n)` to anchors in the source list (D-038); every text from the web or the AI goes through `escape_markdown()` (C-021); `save_report(markdown, topic, name=run_stem)` → `reports/<run file name>.md`, never overwrites, git-ignored (D-039). Try it: `python -m scripts.report data\runs\<file>.json [--print]` (~1 Gemini call per sub-question + 1, no searches).
- `research_agent/report/wording.py` — `match_source_count(text, n)`: "according to … source(s)" always states the real number of cited sources; applied to answer sentences and key points (D-072, C-022).
- `research_agent/report/verify.py` — free number check (D-040): every number in a fact must appear in the notes of its cited sources; otherwise `KeyPoint.unverified` lists it and the report marks the fact "check".
- For LLM steps that must return data, use `LLMClient.generate(..., response_schema=PydanticModel)` and validate with `Model.model_validate_json`.
- `research_agent/tools/fetch.py` — `PageFetcher.fetch(url)` → `Page` with `kind` "html" (trafilatura, D-024) or "pdf" (pypdf, D-025) and `language`; non-English pages raise `FetchError` (D-026), and so do bot-check pages ("Client Challenge", "Just a moment..."; D-033). Raises `FetchError`; callers should skip failed pages, not crash. Page dates from trafilatura are not always reliable. Compare pages by `page_address(url)` (no `#fragment`, C-012).
- `research_agent/cli.py` — the command line (D-056): `.\agent research "topic"` (research + knowledge base + report), `.\agent ask "question"` / `--chat` / `--passages`. `.\agent list` / `.\agent show <number|words> [--write]` (D-058, `agent/history.py` `list_research()` pairs runs and reports by file name). `agent.cmd` = `.venv\Scripts\python.exe -m research_agent`. Output via `say`, questions via `ask_user` (tests pass fakes). The agent code never imports it.
- `research_agent/api/` — FastAPI server (D-059): `create_app(jobs=None)`; `JobManager(runner)` runs one research job at a time in a background thread. `POST /api/research`, `GET /api/research[/{id}?since=N]`, `GET /api/research/{id}/events` (Server-Sent Events, `Last-Event-ID`, D-060), `GET /api/health`. `POST /api/ask {question, conversation_id?, topic?}` → Answer JSON + `conversation_id`, `route`, `offer` (`api/chat.py` `ChatStore`, D-061); research is only offered, never started by `/api/ask`. `GET /api/topics`, `/api/topics/{name}`, `/api/reports/{name}` (`api/library.py`, D-062): file names from the browser go through `safe_file()` — never open a path built from request input without it. CORS: only `config.API_ALLOWED_ORIGINS` (React dev server, port 5173) may call it (D-063). Start: `.\agent serve` (127.0.0.1:8000, docs at /docs). Tests: `TestClient(create_app(JobManager(fake_runner, run_in_thread=False)))`. `POST /api/ask` with `"stream": true` answers in NDJSON lines: a `wait` line per wait for Gemini, then `reply` (or `error`) (`stream_answer()` in `api/chat.py`, D-086); the website's `askQuestion(question, id, onWait)` uses it, `WaitNotice` shows the countdown (`waitText()`, `currentWait()` in `progress.ts`, `useNow()`).
- `frontend/` — React + TypeScript (Vite) + Tailwind (D-065, D-066). `npm run dev` (port 5173, needs `.\agent serve` on 8000), `npm run build` (type check + build), `npm run lint`, `npm test` (Vitest, pure logic like `src/progress.ts`; D-067). Components in `src/components/`; Research and Ask tabs (both stay mounted); the research job (`useResearchJob`) lives in `App` so the chat's offer button can start it (D-069). Saved research in the `Sidebar` → `TopicView` → `ReportView` (plain state, no router; D-070). Layout (9e, D-091): a full-height `Sidebar` on the left (title, collapse button saved under `research-agent-sidebar`, "+ New research", Pinned / Recent, theme button and server status at the bottom), the page beside it: a centred `StartScreen` with one `Composer` (Research | Ask switch inside; rules in `composer.ts`: `shouldSend()`, `canSend()`); the conversation lives in App (`useChat`), like the research job. After sending: `ResearchPage` (progress, then the result, the log folded in `<details>`, and the report below) or `ChatPage` (messages, the `Composer` sticky at the bottom). Server errors go through `errorMessage()`; the page re-follows a running job after reload and checks `/api/health` every 15 s (D-071). Reports render through `ReportMarkdown` (react-markdown + rehype-raw + **rehype-sanitize**: report text comes from the web, never render it without sanitizing; D-068). `src/api.ts` is the only place that calls the server; keep its TypeScript types in step with the API's JSON. Packages pinned in `package-lock.json`. Theme (D-081, D-082): one sun/moon button (`ThemeSwitch`); `theme.ts` + `useTheme()` set a `dark` class on `<html>` (first visit: the computer's setting; after a click: saved in `localStorage` key `research-agent-theme`, also read by the script in `index.html` before the page draws); Tailwind's `dark:` classes follow it (`@custom-variant dark` in `index.css`). Give every new coloured element a `dark:` class too, by the rule in D-083 (greys flip, coloured boxes keep their colour, solid buttons stay).
- `research_agent/usage.py` — `UsageLedger` (`data/usage.jsonl`): `LLMClient` and `WebSearch` record every successful real call (fakes record nothing unless given `usage=`); `ledger.between(start)`, `.quota_day()`, `.month()`; `check_quota(questions, pages)` raises `NotEnoughQuota` before research would run out of the free quota (500 Gemini calls/day from midnight Pacific, 1,000 searches/month); `research_and_report(...).cost`; `.\agent usage` (D-074). Tests pass `UsageLedger(tmp_path / ...)`.
- `research_agent/agent/delete.py` — `delete_research(past, kb=None)` (D-084): removes a research's knowledge-base items (`KnowledgeBase.forget_run(name, deleted, remaining)` with `run_usage()`), saved pages, reports and run file (last), keeping what other saved runs use; kept items lose the deleted run's name, topic and pages only it read (C-029). Raises `DeleteError` (nothing removed) if a run file can't be read. `.\agent delete <number|words> [--yes]` (asks first; refuses while the server runs) and `DELETE /api/topics/{name}` (`safe_file()`; 409 while a research runs); `JobManager.busy()`. Website: the sidebar's "⋯" menu (`ResearchMenu`, a browser popover; `menuPosition()`, `nextIndex()` in `library.ts`) has Rename (`RenameBox`; `cleanTitle()`, `titleProblem()`; `updateTopic()` in `api.ts`, which also fills in the original title for an older server via `withShownName()`), Pin/Unpin (`sidebarGroups()`: "Pinned" then "Other research") and Delete; Delete opens `ConfirmDelete` (a `<dialog>`; Cancel focused); `deleteTopic()` in `api.ts`; `closeAfterDelete()`, `deletedMessage()`, `count()` (plurals) in `library.ts`.
- `research_agent/agent/labels.py` — shown names and pins (D-085): `LabelStore(path)` over `data/library.json` (`config.LIBRARY_FILE`; `rename`, `set_pinned`, `forget`; atomic write; `LabelFileError` if broken, never wiped). `PATCH /api/topics/{name}` `{title?, pinned?}`; topic JSON has `topic` (original), `title` (shown), `pinned`; pinned first. `delete_research` forgets the label. Tests get their own file (`tests/conftest.py`). Test deletion only on made-up research (`tests/test_delete.py`).
- `research_agent/progress.py` — `ProgressTracker(listener, stages)` is a drop-in `progress` function turning messages into `ProgressEvent`s (stage, "[i/n]" steps, details, elapsed; `to_dict()`); `start_stage(progress, stage, steps, message)` (D-057). Keep step messages in the form "[i/n] …". Waits for Gemini: event kind `wait` (with `wait` = `LLMWait.to_dict()`), `ProgressTracker.wait()`, `show_waits(progress)` (used by `research_topic` and `research_and_report`).
- `research_agent/timing.py` — where research time goes (D-087): `measure()` wraps the real Gemini, search, download and knowledge-base functions with a stopwatch (`Recorder`, waits counted apart); `breakdown_from_log(lines)` reads earlier runs' logs; `TimeBreakdown.table()`. Script: `python -m scripts.measure_research "topic" [--questions N --pages N]` (a real run in a sandbox: nothing added to the library, quota used; saved in `data/evals/*_timing.json`) or `--logs logs\*.log` (free); `--compare` makes one plan and researches it one page at a time, then in parallel, with time and report quality side by side (`data/evals/*_compare.json`, twice the quota). Every wait for Gemini is logged as `LLM waiting Xs: …`. Google counts failed tries towards the daily limit, so the ledger records them too (`"failed": ...`; `Usage.failed_tries`, `gemini_requests` used by the quota check; not for tries that couldn't connect; D-090, C-032).
- `research_agent/limiter.py` — `RateLimiter(at_once, per_minute)`; `GEMINI_LIMITER` (3 at once, 14 a minute; `config.GEMINI_MAX_AT_ONCE`, `GEMINI_MAX_PER_MINUTE`) is shared by every real `LLMClient` (`with self._slot():` around each request; a per-minute wait is announced as `PACING`). Fakes get none unless `limiter=` is passed (D-088).
- `research_agent/concurrency.py` — `run_at_once(function, items, at_once)`: threads, results in the items' order, the caller's context copied into each thread (so `report_waits` still works). Used by `Researcher` (a sub-question's pages at once, `at_once=`; `Budget.use_llm_call()` / `llm_calls_left()` under a lock) and `write_report(..., at_once=)` (sections at once). Tests with fakes that answer in a fixed order pass `at_once=1`; run the suite several times after changing threaded code (D-088). A sub-question waits for its slowest page, so each page's notes get a time limit: `LLMClient.generate(..., time_limit=)` raises `LLMTimeLimitError` (no try starts after the deadline; each try's timeout and wait are cut to the time left), `NOTES_TIME_LIMIT_SECONDS` = 60, the page is skipped as "took too long" (D-089, C-031). Tests: `tests/test_time_limit.py` (a stuck fake Gemini that moves a fake clock).
- `scripts/` — small runnable learning/maintenance tools, run with `.\.venv\Scripts\python.exe -m scripts.<name>`.
- Run commands from the project root.
- Gemini models (D-022): main `gemini-2.5-flash` (~1 s; free tier **500 requests per day**, counted as gemini-3.5-flash-lite, C-016), fallback `gemini-3.8-flash` (slow/overloaded on free tier; only 20 free requests per day, C-013). Limits reset at midnight Pacific. A full research run ≈ 30 calls, a report ≈ 6: keep live checks small. 2.5-pro and 2.5-flash-lite are not available to this key.

## About the user
- The user is **learning Agentic AI and RAG** and knows **basic Python** (functions, classes, pip, virtual environments).
- Explain in simple language. Define a term the first time it appears. Prefer a short example or analogy over theory.
- Claude writes the full, proper code. The user does not write code as exercises unless they ask.
- After writing code, explain: what it does, why it is built that way, and how it fits into the whole agent — in chat briefly, and in full in `EXPLAIN.md`.

## Golden rules
1. **Build step by step.** One task at a time from `PLAN.md`. Never build several tasks or phases at once.
2. **Stop after every task** and wait for the user to review before starting the next one.
3. **Ask before major architectural changes.** This includes: changing language, LLM provider, search API, vector DB, agent framework, folder structure, or data format. Propose options with pros/cons and wait for approval.
4. **Never invent progress.** Only mark a task `[x]` in `PLAN.md` after it was actually built and tested. Only record challenges that really happened and decisions that were really made.
5. **Test before marking complete.** Run the code or tests and report the real result, including failures.
6. **Keep the five docs updated** (see below) in the same step as the work they describe.
7. **Ask before installing anything system-wide** (e.g. another Python version). Project packages inside the virtual environment are fine.

## Workflow for each task
1. Pick the next unchecked task in `PLAN.md` (or the one the user asks for).
2. Briefly say what you will do and why, in plain words.
3. Implement the smallest working version.
4. Test it (run it, or write and run a test).
5. Explain the code to the user in simple language.
6. Update docs:
   - `PLAN.md`: tick the box only if tested; use `[~]` if partly done.
   - `EXPLAIN.md`: add what was built, how the code works, and the concepts behind it.
   - `CHALLENGES.md`: add any real problem hit (error, wrong design, surprising behaviour).
   - `DECISIONS.md`: add any real technical choice made, with alternatives and reasons.
7. Commit the work to local git with a clear message.
8. Stop and let the user review.

## Git
- **This project belongs to Ram (the user's friend), not to the user.** Never push it to the user's own GitHub account.
- Local git only. **Do not push to GitHub** and do not add a remote until the user says the project is final. Even then, ask which GitHub account and repository to use; never pick one yourself.
- Commits are authored with the git identity configured on this laptop (Ram Katara).
- Commit after each completed task. Never commit `.env` or the knowledge-base data folder.

## Coding standards
- Keep code simple and readable over clever. The user must be able to follow it.
- Small functions with one job each; clear names (`fetch_page`, `chunk_text`, not `proc2`).
- Short comments explaining **why**, plus a docstring on every public function.
- Type hints on function signatures.
- One module per responsibility (LLM client, search, fetch, agent, knowledge base, Q&A, interface).
- Configuration (model names, limits, top-k) in one config place, not scattered as magic numbers.
- Handle errors at the edges (network, API, parsing) with clear messages; do not hide errors silently. Problems only the user can fix are named errors (D-077): `config.SetupError` (`MissingAPIKeyError`, `ModelDownloadError`) → "Setup problem: …" in the CLI and 503 on the server; `SearchSetupError` (wrong Tavily key, no searches left) stops a research run; `LLMConnectionError` after `CONNECT_TRIES` (2) connection failures. Don't catch-all: real bugs keep their traceback.
- Always set limits on the agent loop (max steps, max sources, max tokens) to control cost and free-tier usage.
- Default research size: about 5 sub-questions and 10–15 pages per topic (configurable).
- Every fact in a report or answer must carry its source URL.

## Secrets and safety
- API keys live in `.env`, which is in `.gitignore`. Keep a `.env.example` with empty values.
- Never print, log or commit API keys. When showing an error from an API, replace the key with `***`.
- Load keys with an explicit path, e.g. `load_dotenv(PROJECT_ROOT / ".env")` (see CHALLENGES C-002).
- Keys present (2026-12-17): `GEMINI_API_KEY`, `TAVILY_API_KEY` — both verified working. `GROQ_API_KEY` empty for now.
- Validating the Tavily key costs 1 search credit; prefer free checks (e.g. Gemini model list) where possible.
- The user creates accounts and API keys themselves; Claude guides step by step but never handles passwords.
- Respect websites: reasonable timeouts, no aggressive scraping, identify with a generic user agent.

## Testing
- Run with `.\.venv\Scripts\python.exe -m pytest` from the project root (config in `pytest.ini`).
- Always use the project venv (`.venv`, Python 3.14). Dependencies are pinned in `requirements.txt`; add new ones there with the tested version.
- Unit tests for pure logic (chunking, parsing, citation formatting).
- Tests that call real APIs or the internet get `@pytest.mark.live`; they are skipped by default and run with `pytest -m live` (D-021).
- Offline tests replace external services with fakes passed into constructors (e.g. `LLMClient(client=fake, sleep=...)`).
- Report actual test output; never claim a test passed without running it.
- Coverage (D-064): `.\.venv\Scripts\python.exe -m coverage run --source=research_agent -m pytest -p no:cacheprovider -q` then `python -m coverage report -m`; delete `.coverage` afterwards (git-ignored). Coverage on 2026-12-18: 97% overall; the untested lines are mostly loading real models and clients (covered by live tests). `tests/test_api_journey.py` is the end-to-end web journey.

## Documentation files
| File | Purpose |
|------|---------|
| `PLAN.md` | Roadmap, phases, task checkboxes |
| `CLAUDE.md` | These working instructions |
| `EXPLAIN.md` | Learning guide: the project, every phase built, and how the code works, in simple language |
| `CHALLENGES.md` | Real problems: symptom, cause, solution, how it was verified |
| `DECISIONS.md` | Real technical decisions: context, options, choice, reasons |

## Environment notes
- OS: Windows 11. Shell: PowerShell / Git Bash.
- As of 2026-12-17: Python 3.14.5 is installed at `C:\Users\Gen 10\AppData\Local\Programs\Python\Python314\`; Node.js 22 is installed.
- On this machine plain `python` can resolve to the Microsoft Store shortcut. Use `py` (the Python launcher) or the project's virtual environment instead.
- Laptop: integrated graphics (no dedicated GPU), 16 GB RAM. Heavy local LLMs are not practical; small local models (e.g. embeddings) are fine.
- Python 3.14 is confirmed working with chromadb and onnxruntime (tested 2026-12-17/18). PyTorch is no longer used or installed (D-079).
- On Windows, ChromaDB keeps its files locked while Python runs: never delete a ChromaDB folder from the same process (see CHALLENGES C-001).

## Budget constraint
- **The project must cost nothing.** Only free tools, free tiers and free API keys (no card required).
- Never add a paid service or a dependency that needs payment without asking first.
- Design around free-tier rate limits: caching, retries with waiting, and small limits per research run.
