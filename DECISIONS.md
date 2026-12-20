# DECISIONS.md — Technical and architectural decisions

Records important choices: what was decided, what else was considered, and why. Only decisions that were **actually made** go in the "Decided" section. Ideas waiting for approval stay under "Open questions".

## Template

```markdown
## D-001: <short title>
- **Date:** YYYY-MM-DD
- **Status:** Decided / Superseded by D-0xx
- **Context:** what problem needed a choice
- **Options considered:** A, B, C (with short pros/cons)
- **Decision:** what we chose
- **Reasons:** why
- **Consequences:** what this means for the project (trade-offs, follow-up work)
```

---

## Decided

## D-001: Keep project memory in four Markdown files (extended to five by D-014)
- **Date:** 2026-12-17
- **Status:** Decided (requested by the user)
- **Context:** The project is built step by step over many sessions; plan, rules, problems and choices need to survive between sessions.
- **Options considered:** (A) four Markdown files in the repo root; (B) an external tracker / doc; (C) no written record.
- **Decision:** A — `PLAN.md`, `CLAUDE.md`, `CHALLENGES.md`, `DECISIONS.md`.
- **Reasons:** Versioned with the code, readable by both the user and Claude, `CLAUDE.md` is loaded automatically by Claude Code.
- **Consequences:** These files must be updated as part of every task.

## D-002: The project must cost nothing
- **Date:** 2026-12-17
- **Status:** Decided (user's requirement)
- **Context:** The user does not want to pay for any service and has no API keys yet. Laptop: integrated graphics, 16 GB RAM.
- **Options considered:** paid APIs; free tiers / free keys; fully local models.
- **Decision:** Use only free tools, free tiers and free API keys that need no payment card.
- **Reasons:** User's budget.
- **Consequences:** Free tiers have rate limits, so the code needs retries with waiting, caching, and per-run limits. Free plans can change, so external services are wrapped behind one small module each so they can be swapped.

## D-003: Python for the agent and RAG backend
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** Need a language for the agent, tools and knowledge base.
- **Options considered:** Python (largest AI/RAG ecosystem, most learning material); TypeScript/Node.js (great for web, smaller AI ecosystem).
- **Decision:** Python (3.14.5, already installed).
- **Reasons:** Most agent and RAG examples use Python, so what the user learns transfers directly.
- **Consequences:** Python 3.14 is recent; library compatibility must be checked during Phase 0 setup before relying on it.

## D-004: Google Gemini free tier as the main LLM, Groq free tier as backup
- **Date:** 2026-12-17
- **Status:** Decided; Groq never needed (final review, 2026-12-18): the backup became a second Gemini model (D-022) with retries and quota tracking (D-020, D-034), which was enough. `GROQ_API_KEY` stays empty and unused.
- **Context:** Need an LLM for planning, reading, analysis, report writing and Q&A, at zero cost.
- **Options considered:** Claude / OpenAI (paid); Gemini free tier; Groq free tier (open models such as Llama); local model via Ollama.
- **Decision:** Gemini free tier as main model; Groq free tier as optional fallback.
- **Reasons:** Free and capable. A local model is impractical on a laptop without a dedicated GPU: slow on CPU and weak at multi-step agent work.
- **Consequences:** All LLM calls go through one LLM client module so the provider can be switched. Free-tier data may be used by the provider to improve its products, so the agent must not be used with private information.

## D-005: Tavily free plan for web search
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** The agent needs to search the web from code.
- **Options considered:** Tavily (built for AI agents, free plan); Brave Search API / Serper; unofficial DuckDuckGo library (no key, unreliable).
- **Decision:** Tavily.
- **Reasons:** Reliable, free monthly allowance, designed for agents.
- **Consequences:** We will still write our own page-fetch-and-clean tool so the user learns how it works. Search calls are limited per research run to stay within the free allowance.

## D-006: Local sentence-transformers model for embeddings
- **Date:** 2026-12-17
- **Status:** Decided; the model (all-MiniLM-L6-v2) is unchanged, but since D-078 it runs with ONNX Runtime, and sentence-transformers was removed (D-079)
- **Context:** RAG needs embeddings to find text by meaning.
- **Options considered:** local sentence-transformers model; paid embedding APIs.
- **Decision:** Local sentence-transformers model (specific model chosen in Phase 4).
- **Reasons:** Free, offline, small enough to run on CPU with 16 GB RAM.
- **Consequences:** One-time model download; embedding is slower than an API but has no limits.

## D-007: ChromaDB as the knowledge base (vector database)
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** Need to store chunks, embeddings and source metadata, and search them by similarity.
- **Options considered:** ChromaDB; LanceDB / FAISS; Qdrant / Pinecone.
- **Decision:** ChromaDB, stored in a local folder.
- **Reasons:** Free, local, no server or account, simplest API for learning.
- **Consequences:** Knowledge base lives on the laptop; it persists between runs.

## D-008: Plain Python, no agent framework
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** Could use LangChain / LangGraph / LlamaIndex or write the agent loop and RAG ourselves.
- **Options considered:** plain code; LangChain / LangGraph / LlamaIndex.
- **Decision:** Plain Python.
- **Reasons:** The user is learning; writing the loop and RAG pipeline directly shows how they actually work.
- **Consequences:** Slightly more code to write; frameworks can be explored later as a comparison.

## D-009: Command line first, then a React frontend with a FastAPI backend
- **Date:** 2026-12-17
- **Status:** Decided (user chose React over Streamlit)
- **Context:** Need an interface for starting research, reading reports and asking follow-up questions.
- **Options considered:** Streamlit (Python only, quick, basic look); React + FastAPI (two languages, more code, fully custom, closer to real products).
- **Decision:** Build a command-line interface first (Phases 1–5) to test the agent. In Phase 6, add a FastAPI server that exposes the agent as an API, and a React app that talks to it.
- **Reasons:** The user wants React. Keeping the agent independent of the UI means the UI can be added later without rewriting the agent.
- **Consequences:** Agent code must not depend on any UI. Phase 6 needs: API design, live progress updates from backend to browser, and CORS setup. Node.js 22 is already installed. React tooling details (e.g. build tool, styling library) will be decided in Phase 6.

## D-010: Local git only until the project is final
- **Date:** 2026-12-17
- **Status:** Decided (user's choice)
- **Context:** Need version history; question of whether to publish to GitHub now.
- **Options considered:** local git only; local git + GitHub from the start.
- **Decision:** Use local git and commit after each task. Push to GitHub only at the end, when the user says the project is final.
- **Reasons:** User's preference.
- **Consequences:** No remote is added. Work exists only on this laptop until then, so the folder should not be deleted.
- **Update (2026-12-17):** The user confirmed this is their friend Ram's project. It must never be pushed to the user's own GitHub account. At the end, ask which account and repository to push to.

## D-011: Fallback to Python 3.12 if 3.14 is incompatible
- **Date:** 2026-12-17
- **Status:** Decided (user approved); never needed: Python 3.14 worked with every library (tested 2026-12-17), so 3.12 was not installed.
- **Context:** Python 3.14 is recent; ChromaDB or sentence-transformers may not support it yet.
- **Options considered:** wait for library support; switch libraries; install Python 3.12 alongside 3.14 for this project.
- **Decision:** If needed, install Python 3.12 alongside 3.14 and use it for this project's virtual environment. Tell the user before installing.
- **Reasons:** Keeps the chosen stack; does not affect the user's existing Python.
- **Consequences:** Only triggered if a real incompatibility is found in Phase 0 (would also be logged in `CHALLENGES.md`).
- **Update (2026-12-17):** Tested — Python 3.14.5 works with chromadb 1.5.9, sentence-transformers 6.3.0 and torch 2.16.0+cpu. Fallback not needed; we stay on 3.14.

## D-012: Default research size
- **Date:** 2026-12-17
- **Status:** Decided (user accepted the proposed default). Since D-076 the size can also be changed in `settings.toml` (`[research] questions`, `pages_per_question`).
- **Context:** More sources give better reports but are slower and use more free-tier quota.
- **Options considered:** small (~5 pages), medium (10–15 pages), large (30+ pages).
- **Decision:** About 5 sub-questions and 10–15 pages per topic, set in config so it can be tuned.
- **Reasons:** Good balance of report quality, speed (~2–5 minutes) and free-tier limits.
- **Consequences:** Values live in the config file, not hard-coded.

## D-013: English only for now
- **Date:** 2026-12-17
- **Status:** Decided (user's choice)
- **Context:** Reports and answers could support Hindi or other languages.
- **Options considered:** English only; English + Hindi.
- **Decision:** English only. Hindi may be added later only if the user asks.
- **Reasons:** Keeps the first version simpler.
- **Consequences:** Prompts and tests target English.

## D-014: Add EXPLAIN.md as a fifth project document
- **Date:** 2026-12-17
- **Status:** Decided (requested by the user)
- **Context:** The user is learning and wants one place that explains the project, the code and every phase.
- **Options considered:** explanations in chat only; code comments only; a dedicated learning document.
- **Decision:** Maintain `EXPLAIN.md`, updated after every task.
- **Reasons:** Chat history is hard to revisit; a single document can be read in order like a course.
- **Consequences:** Every task's workflow includes updating `EXPLAIN.md`.

## D-015: Install the CPU-only build of PyTorch
- **Date:** 2026-12-17
- **Status:** Superseded by D-079: PyTorch was removed (2026-12-18)
- **Context:** sentence-transformers needs PyTorch. PyTorch has GPU (CUDA) builds, which are much larger, and CPU-only builds. The laptop has no NVIDIA GPU.
- **Options considered:** default PyTorch install; CPU-only build from PyTorch's CPU package index.
- **Decision:** Install `torch` from `https://download.pytorch.org/whl/cpu`.
- **Reasons:** A GPU build would be a large download with no benefit on this laptop.
- **Consequences:** The setup instructions and dependency file must point `torch` at the CPU index. Embedding runs on the CPU, which the test showed is fast enough (4 sentences in 0.04 s).

## D-016: Project folder structure
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** Need a layout that keeps each part of the agent separate and leaves room for the React app.
- **Options considered:** (A) one package `research_agent/` at the project root with one sub-package per stage; (B) the "src layout" (`src/research_agent/`), which needs the package installed with `pip install -e .`; (C) loose `.py` files in the root.
- **Decision:** A — `research_agent/` with sub-packages `tools`, `agent`, `report`, `knowledge`, `qa`, `api`; plus `tests/`, `reports/`, `data/` (runtime, git-ignored) and later `frontend/`.
- **Reasons:** One folder per pipeline stage is easy to navigate and explain. Root-level package runs with `python -m research_agent` without an install step, which is simpler for learning. Loose files would get messy as the project grows.
- **Consequences:** Commands are run from the project root. `api/` depends on the agent, never the reverse.

## D-017: venv + pinned requirements.txt for dependencies
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** Need an isolated environment and a repeatable list of libraries.
- **Options considered:** built-in `venv` + `pip` + `requirements.txt`; Poetry; uv; conda.
- **Decision:** `venv` in `.venv/` with a `requirements.txt` that pins exact tested versions (`==`). Add libraries only in the phase that needs them.
- **Reasons:** Built into Python, no extra tools to install or learn, and the most common setup in tutorials. Pinning keeps behaviour identical across machines.
- **Consequences:** Upgrading a library is a deliberate edit to `requirements.txt` followed by re-running the tests.

## D-018: Gemini model: `gemini-3.8-flash`, fallback `gemini-2.5-flash`
- **Date:** 2026-12-17
- **Status:** Superseded by D-022 (models swapped)
- **Context:** Our free key can see 29 models, but a real test showed only some work for new users (CHALLENGES C-004).
- **Options considered:** `gemini-2.5-flash` (fast and reliable today, but older and likely to be retired for new users like 2.5-pro/flash-lite); `gemini-3.8-flash` (newest, recommended by Google, but slow/busy at times); "pro" models (not available to new free users).
- **Decision:** Main `gemini-3.8-flash`, fallback `gemini-2.5-flash`. Both names live only in `research_agent/config.py`.
- **Reasons:** Newest recommended model for quality and longevity; the fallback covers busy periods.
- **Consequences:** The Phase 1 LLM client needs retry + fallback. Google's error message also recommends its newer "Interactions API"; we keep the `google-genai` `generate_content` call, which works, and will ask before switching APIs.

## D-019: `config.py` for settings and `scripts/` for small runnable tools
- **Date:** 2026-12-17
- **Status:** Decided (adds to D-016)
- **Context:** The Hello LLM task needed a place for settings (paths, model names, keys) and a place for a runnable learning script that is not part of the agent.
- **Options considered:** settings hard-coded in each file; a `config.py` module; a YAML/TOML settings file. Script inside `research_agent/` vs a separate `scripts/` folder.
- **Decision:** `research_agent/config.py` holds settings as plain Python constants plus `get_api_key()`. Small tools live in `scripts/` and run with `python -m scripts.<name>` from the project root.
- **Reasons:** Plain Python is the simplest to read and needs no extra library; a settings file can come later if needed (Phase 8). Keeping scripts out of the package keeps the agent code clean.
- **Consequences:** Other modules import settings from `research_agent.config`. Running scripts as `python scripts/x.py` will not work (the package would not be found); use `-m`.

## D-020: Write our own retry/fallback loop in the LLM client
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** Free-tier Gemini often returns 503/429/504 or hangs (C-004, C-005). Calls need retries, backoff and a fallback model.
- **Options considered:** (A) the `google-genai` built-in `HttpRetryOptions` (off by default); (B) the `tenacity` retry library; (C) our own short loop.
- **Decision:** C — `research_agent/llm.py`: try each model up to `LLM_ATTEMPTS_PER_MODEL` times with exponential backoff (2 s, 4 s, ...); 404 skips to the next model; 400/401/403 stop at once; network errors and timeouts count as retryable. The built-in retry stays off so calls are not retried twice.
- **Reasons:** The built-in option cannot switch models; a ~40-line loop is easy to read and teaches how retries work (D-008: plain code).
- **Consequences:** All Gemini calls must go through `LLMClient`. Tests inject a fake Gemini and a fake `sleep`, so retry logic is tested instantly and offline.

## D-021: Mark tests that call real APIs as `live`, skipped by default
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** Real API tests are slow (minutes on a busy free tier), need keys, and use quota.
- **Options considered:** always run them; never write them; mark and skip by default.
- **Decision:** `@pytest.mark.live`; `pytest.ini` runs `-m "not live"` by default. Run live tests with `pytest -m live`.
- **Reasons:** Normal test runs stay fast, offline and free; live checks are still available on demand.
- **Consequences:** Every test that touches the internet or an API key must carry the `live` mark.

## D-022: Main model `gemini-2.5-flash`, fallback `gemini-3.8-flash` (replaces D-018)
- **Date:** 2026-12-17
- **Status:** Decided (user approved the swap)
- **Context:** With D-018's order, the main model `gemini-3.8-flash` took 77 s or timed out (504) on the free tier, making one call take up to 363 s (CHALLENGES C-005).
- **Options considered:** keep D-018 and lower the timeout; swap the models; drop 3.8-flash entirely.
- **Decision:** Swap: main `gemini-2.5-flash`, fallback `gemini-3.8-flash`.
- **Reasons:** Measured ~1 s per call vs 77+ s. An agent makes dozens of calls per run, so speed matters more than having the newest model.
- **Consequences:** If Google retires 2.5-flash for new users (as it did 2.5-pro), calls get 404 and the client skips straight to 3.8-flash automatically. Re-check model speed if runs become slow.
- **Verification:** after the swap, live test 1.9 s (was 197 s); Hello LLM 0.9 s, first attempt (was 363 s, 4 attempts).

## D-023: Web search returns snippets only; Tavily "basic" depth, 5 results
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** Tavily can also return full page text (`include_raw_content`) and an AI-written answer (`include_answer`), and offers "basic" (1 credit) or "advanced" (2 credits) search.
- **Options considered:** let Tavily return full pages and answers; return only title/URL/snippet and fetch pages ourselves.
- **Decision:** `WebSearch.search()` returns `SearchResult(title, url, snippet, score)` only, sorted by score, de-duplicated by URL. Depth "basic", 5 results per query (both in `config.py`). One retry on network errors/timeouts; invalid key, usage limit and bad requests stop at once.
- **Reasons:** Keeps search cheap on the free plan; reading pages is our own fetcher's job (D-005), so you learn how it works; Tavily's ready-made answer would skip the agent's own reasoning.
- **Consequences:** The agent needs the page fetcher (next task) to read full content. Search results can be low-quality sites, so source quality must be judged later (Phase 2/3).

## D-024: trafilatura + requests for the page fetcher
- **Date:** 2026-12-17
- **Status:** Decided (user chose trafilatura)
- **Context:** The agent needs the main article text of each web page, without menus, ads, scripts and footers.
- **Options considered:** trafilatura (purpose-built main-text extractor, also finds title and date); BeautifulSoup (general HTML parser; we would write our own clutter rules); trafilatura's own downloader vs `requests`.
- **Decision:** Download with `requests` (our own timeout, size limit, content-type check, clear HTTP errors, generic user agent), then extract with `trafilatura.bare_extraction` (title, date, text; no comments; tables kept).
- **Reasons:** trafilatura handles messy real sites far better than hand-written rules; doing the download ourselves keeps control over limits and error messages.
- **Consequences:** Pages under 30 words count as "no article". Text is capped at 20,000 characters (`FETCH_MAX_CHARS`). Non-HTML (e.g. PDF) is rejected for now. `requests`, `trafilatura` and `httpx2` (already used directly by our code) are now pinned in `requirements.txt`.

## D-025: pypdf for reading PDFs
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** The best primary sources (e.g. DeepSeek's R1 paper on arXiv) are often PDFs, which the fetcher rejected.
- **Options considered:** `pypdf` (pure Python, BSD licence, simple); `PyMuPDF` (faster, better layout, but AGPL licence with sharing obligations); `pdfplumber` (good for tables, slower, more dependencies).
- **Decision:** `pypdf`. The fetcher detects PDFs by `Content-Type: application/pdf`, or by the file starting with `%PDF` when the server does not say. PDFs get their own size limit (`FETCH_MAX_PDF_BYTES`, 25 MB); pages are read only until `FETCH_MAX_CHARS` is reached. Words split across lines ("intelli-\ngence") are re-joined.
- **Reasons:** Pure Python installs anywhere (no build problems on Python 3.14); permissive licence; it read both DeepSeek papers correctly in under 1 s.
- **Consequences:** Scanned PDFs (images, no text layer) give "no readable text"; reading them would need OCR, not planned. A rare real hyphen at a line end gets joined too.

## D-026: Skip non-English pages, detected with py3langid
- **Date:** 2026-12-17
- **Status:** Decided (user chose "skip")
- **Context:** Many sources on topics like DeepSeek are in Chinese. Reports are English only (D-013), and the planned local embedding model is built for English.
- **Options considered:** skip non-English pages; keep them and have Gemini translate (more sources, but extra LLM calls/quota and a mixed-language knowledge base). Detectors: `py3langid` (small, offline, BSD); `langdetect`; `lingua` (accurate but large).
- **Decision:** Skip. `PageFetcher` detects the language of the first 3,000 characters with `py3langid`, stores it as `Page.language`, and raises `FetchError("Page is in language 'zh', skipped ...")` unless it is in `FETCH_ALLOWED_LANGUAGES` (`("en",)`; `None` allows all). The language check runs **before** the word-count check, and only when there are at least 100 characters to judge.
- **Reasons:** Simple, free, offline, fast; keeps the knowledge base consistent with the English embedding model.
- **Consequences:** Some primary sources in other languages are missed. Adding Hindi or translation later means changing one setting plus the embedding model choice.

## D-027: Structured JSON output (pydantic schemas) for LLM steps that return data
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** The planner must return a list of sub-questions the code can loop over, not free text.
- **Options considered:** (A) ask for free text and split lines ourselves; (B) ask for JSON in the prompt and `json.loads` it; (C) Gemini's structured output: pass a pydantic model as `response_schema`, Gemini must reply with JSON of exactly that shape, pydantic validates it.
- **Decision:** C. `LLMClient.generate(..., response_schema=Model)` sets `response_mime_type="application/json"` and `response_schema`; callers parse with `Model.model_validate_json(answer.text)` and still clean the result (trim, de-duplicate, cap the count).
- **Reasons:** Most reliable: the model is constrained to valid JSON; pydantic gives clear errors if anything is off; the same class documents the data shape in code.
- **Consequences:** `pydantic` is now pinned. Later steps that need data back (notes, source ratings, report sections) will use the same pattern. Invalid replies raise a clear error (`PlanError` for the planner).

## D-028: Research loop design — fixed recipe first, failures never stop the run
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** Need to turn a plan into sourced notes. Many things fail on the open web (blocked sites, 404s, other languages, JavaScript-only pages, LLM errors).
- **Options considered:** (A) fixed recipe: for each sub-question search → read top pages → take notes; (B) a fully LLM-driven loop where the model picks every next action (tool calling) from the start.
- **Decision:** A for now (`Researcher` in `research_agent/agent/researcher.py`): go down the search results best-first until `RESEARCH_PAGES_PER_QUESTION` (3) pages gave notes. Notes are taken per page with structured output (`relevant` + `notes`), temperature 0, "use only the source text". Every failure is recorded in `QuestionFindings.skipped` and the loop continues. Pages are cached per run (downloaded once even if found for two questions) and failed URLs are not retried. A `progress` callback reports each step.
- **Reasons:** Easier to understand, test and debug; predictable cost (≈1 search per question, 1 LLM call per page). Letting the agent decide when it knows enough is the next Phase 2 task, built on top of this.
- **Consequences:** Notes are faithful to each source — including its mistakes — so checking sources against each other is needed later (Phase 3). First real run: 15 sources, ~80 notes, 100 s, 5 Tavily credits, 16 Gemini calls, no rate-limit errors.

## D-029: The agent decides when it knows enough — reflection, plus hard limits in code
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** With a fixed recipe (D-028) the agent always reads 3 pages and stops, even when those pages are weak or contradict each other. A real research agent should look at what it found and decide whether to keep searching.
- **Options considered:** (A) keep the fixed recipe; (B) a "reflection" step after each search round: the LLM judges the notes and either says "enough" or gives a new search query; (C) full tool-calling, where the LLM chooses every action (search, read, stop) itself.
- **Decision:** B. After each round the LLM returns `{missing, enough, next_search_query}` (structured output). Limits enforced in code, not the prompt: at most `RESEARCH_MAX_ROUNDS_PER_QUESTION` (3) rounds; at least `RESEARCH_MIN_SOURCES_PER_QUESTION` (2) sources before "enough" is accepted (C-008); a whole-run `Budget` of `RESEARCH_MAX_SEARCHES` (12) searches and `RESEARCH_MAX_LLM_CALLS` (45) LLM calls; a repeated or empty query stops the question. Each question records its `queries` and `stop_reason`.
- **Reasons:** B adds real agent behaviour (observe → decide → act) while staying easy to follow and test, and cost stays predictable. C is more flexible but harder to debug and to bound; it can come later if needed.
- **Consequences:** One extra LLM call per round. Measured: full DeepSeek run 15 sources, 5 searches, 20 LLM calls (+1 plan), 82 s — broad questions were answered in one round; a narrow, disputed question (R1 training cost) triggered a follow-up search that found the official figure. Worst case per run: 12 Tavily credits, 45 + 1 Gemini calls.

## D-030: Track sources with numbers, and save every run as a JSON file
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** Every fact in a report must carry its source (CLAUDE.md). The report (Phase 3) needs a stable number per source to cite (`[3]`), and a run costs quota and time, so it should not be lost when the script ends.
- **Options considered:** (A) keep results only in memory; (B) save each run as a JSON file; (C) save runs in a database (SQLite, or ChromaDB right away).
- **Decision:** B. `ResearchResult.sources` builds a numbered source list (first-used order, each URL once, with title, kind, published date, fetch time, which questions used it, note count). Each page records `fetched_at` (UTC) when downloaded. `research_agent/agent/run_store.py` saves a run to `data/runs/<local time>_<topic-slug>.json` (git-ignored) with a `format` version number, and loads it back. `scripts.research --show FILE` prints a saved run.
- **Reasons:** JSON is plain text, readable in any editor, needs no new library, and fits the data shape. Later steps (report, knowledge base) can be developed and re-run from a saved run without spending searches or LLM calls. A database is not needed yet; ChromaDB comes in Phase 4 for the knowledge base itself.
- **Consequences:** Source numbers are derived from the findings, not stored separately, so they can never get out of step with the notes. The file name uses local time (easy to recognise), the timestamps inside use UTC (unambiguous). If the file layout changes, `RUN_FORMAT_VERSION` must be bumped.

## D-031: Judge source quality with the LLM, in the same call as the notes
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** Search results are often SEO blogs and content farms; notes copy their mistakes faithfully (D-028). The agent needs to know how much to trust each page, and to look further when its sources are weak.
- **Options considered:** (A) a hand-made list of trusted/untrusted domains; (B) a separate LLM call per page to rate it; (C) let the LLM rate the page in the same call that takes its notes; (D) let the LLM choose which search results to read before downloading them.
- **Decision:** C. `_LLMNotes` gets `source_type` (official, academic, news, reference, blog, forum, other), `reliability` (high/medium/low, enforced as fixed choices with `Literal`) and a one-sentence `reliability_reason`, with precise definitions in the instructions (C-010). The rating is stored on `PageNotes` and `Source`, shown in the reflection prompt, and saved in run files (format 2; format-1 files still load). Rule in code: low-reliability pages keep their notes but do not count towards `RESEARCH_MIN_SOURCES_PER_QUESTION`.
- **Reasons:** No extra LLM calls (the page is being read anyway); works for any topic, unlike a domain list; the reason sentence makes each rating checkable. D would save downloads but adds a call per round and judges only from titles and snippets.
- **Consequences:** Ratings are judgements, not facts — the report must present them as such. The agent now searches more: full DeepSeek run 27 sources, 9 searches, 36 LLM calls (+1 plan), 216 s, with 4 of 5 questions doing a follow-up search for stronger sources. That is close to the 45-call budget; bigger topics may hit it (the budget then stops the run safely).

## D-032: Logging with Python's `logging` module, one file per run
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** The progress lines on screen are short and disappear when the window closes. To debug an agent (why was it slow? why did it stop? what did the LLM decide?) we need a detailed record of every step, kept after the run.
- **Options considered:** (A) more `print` calls; (B) Python's built-in `logging` module writing a text file per run; (C) structured JSON logs or a tracing tool (e.g. LangSmith, OpenTelemetry).
- **Decision:** B. Each module creates `logger = logging.getLogger(__name__)` and only writes records; `research_agent/logging_setup.py` has `setup_logging(topic)`, which a program calls once to send everything under `research_agent` to `logs/<local time>_<topic>.log` (git-ignored) at DEBUG level. Logged: the plan; each LLM call (purpose, model, tokens in/out, seconds, attempts, every failed try); each search (query, result count, URLs with scores); each fetch (words, language, truncation, redirect, time, or why it failed); every progress message; each reflection's full decision; each question's summary and skip reasons; a run summary with searches, LLM calls and token totals. A `SecretFilter` replaces API key values with `***` in every record, including tracebacks. Progress messages stay as they are (they are for the user; logs are for debugging).
- **Reasons:** Built into Python (no new dependency, free), standard in every Python project, and the user learns the normal way to do it. Plain text is easy to read in any editor. A tracing service would be another account and is not needed at this size.
- **Consequences:** A small run writes about 17 KB of log. The first real log already showed why a run was slow (Gemini 503 retries) and a waste to fix (C-011). Tests that call `setup_logging` must restore the global logger afterwards (a fixture in `tests/test_logging_setup.py` does this).

## D-033: Recognise bot-check pages with simple rules in the fetcher
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** "Are you a robot?" pages were accepted as real pages and cost a note-taking LLM call each (C-011).
- **Options considered:** (A) raise `FETCH_MIN_WORDS` so short pages are dropped; (B) let the LLM notice (it already does — "not relevant" — but only after spending a call); (C) simple rules in the fetcher: known titles, plus robot-check phrases on short pages; (D) a headless browser that passes the checks.
- **Decision:** C. `_BOT_CHECK_TITLES` (exact, lowercase match) and `_BOT_CHECK_PHRASES` (only on pages under `FETCH_BOT_CHECK_MAX_WORDS` = 300 words) in `fetch.py`; a match raises `FetchError`.
- **Reasons:** Free and instant, easy to read and extend. A would throw away good short pages (Sebastian Raschka's 155-word architecture page is a strong source). D would try to get around a site's wish to block bots — not appropriate (CLAUDE.md: respect websites), and heavy.
- **Consequences:** Rules only catch the bot-check pages we know; new ones may slip through, and the LLM still marks them "not relevant" (the old behaviour, just slower). A very short page that genuinely discusses CAPTCHAs would be skipped — an accepted trade-off.

## D-034: Smarter retries — cool-down pass, and skip models whose quota is used up
- **Date:** 2026-12-17
- **Status:** Decided (extends D-020)
- **Context:** In the 3-topic test, 6 of about 95 pages were lost when gemini-2.5-flash was busy (503) and the fallback gemini-3.8-flash was out of its 20-requests-per-day free quota (429) (C-013). Logs showed the busy spells were short.
- **Options considered:** (A) just longer waits between tries; (B) a cool-down and a second pass over the models when all of them are busy; (C) read the retry delay in a 429 and skip models whose daily quota is used up; (D) retry failed pages later, at the researcher level.
- **Decision:** B + C in `LLMClient`, plus a clean stop: `LLM_PASSES = 2`, `LLM_COOLDOWN_SECONDS = 20`, `LLM_MAX_RATE_LIMIT_WAIT_SECONDS = 60` (a 429 asking for a longer wait marks the model out of quota until then; a shorter one is waited out). When every model is out of quota: `LLMQuotaError(LLMError)`, and the researcher stops LLM calls and searches for the rest of the run.
- **Reasons:** Matches the measurements (short busy spells, a daily — not per-minute — fallback limit). Keeps all retry logic in one place (D-020), so every LLM step benefits. A alone would also keep waiting on a model that is out for 18 hours; D is more complex and B already covers it.
- **Consequences:** A call that fails on both passes now takes about 20 s longer before giving up. Each `LLMClient` remembers exhausted models only for its own lifetime (the planner and researcher each create one; the cost is one wasted try). The free tier has **per-model daily request limits** (gemini-3.8-flash: 20/day); the main model's limit is not known yet — it can be checked at aistudio.google.com/rate-limit.

## D-035: Combine notes with the LLM, check its citations with code
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** Phase 3, first step. A sub-question has 18–46 notes, page by page, with many repeats. The report needs a short, ordered list of facts, each with its sources.
- **Options considered:** (A) no merging — put every note in the report; (B) merge in code, e.g. by text similarity; (C) the LLM merges the notes of one sub-question into key points that list their source numbers, and code checks the citations.
- **Decision:** C. One LLM call per sub-question (`synthesize_question`, structured output `_LLMSynthesis`, at most `SYNTHESIS_MAX_POINTS = 10` points, temperature 0.2). Every note in the prompt starts with its source number, e.g. `[3]`. The code then keeps only citations to sources that gave notes for *that* sub-question, drops a point left with no valid source, and marks a point `weak` if all its sources are rated low.
- **Reasons:** A is far too long and repetitive. B can't tell that "founded by Liang Wenfeng in 2023" and "Liang Wenfeng started it in July 2023" are the same fact, or order points by importance; the LLM can. The LLM can also cite wrongly, so "every fact carries its source" (CLAUDE.md) is enforced by code, not trusted to the prompt (the same idea as C-008).
- **Consequences:** About 1 Gemini call per sub-question and no searches; it runs on saved runs (`scripts.synthesize`). The code can check that a cited source *exists for the question*, not that it really *says* the fact; that is the job of the later "every claim has a source" check. A failed call leaves a section empty (recorded in `problems`), never crashes.

## D-036: Detect contradictions in the same call as the key points
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** Phase 3. Sources sometimes give different facts about the same thing (e.g. Nvidia's one-day drop: "70%" vs "16.5%"). The report must not silently pick one.
- **Options considered:** (A) a separate LLM call per sub-question just for contradictions; (B) add a `contradictions` list to the existing synthesis call (D-035); (C) one extra call over the whole run, comparing all key points across sub-questions; (D) compare numbers in code.
- **Decision:** B. Each contradiction has a `subject`, two or more `claims` (each with its own source numbers, checked like key points) and an `explanation` that must come from the notes or be empty. The code drops a contradiction unless at least two versions have valid sources and at least two different sources disagree; a version backed only by low sources is marked weak. The prompt lists what is NOT a contradiction (rounding, extra detail, values that changed over time, caution).
- **Reasons:** The LLM already reads every note of the question in that call, so B costs no extra Gemini calls (free-tier limits). D can't tell which numbers are about the same thing. C would also catch contradictions across sub-questions, but needs another large call; we can add it later if needed.
- **Consequences:** Contradictions are only found *within* one sub-question. Detection is an LLM judgement and varied between two runs on the same data (one found 0, the other 1). Explanations are not checked by code (C-014).

## D-037: How the report is built
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** Phase 3. Turn the key points and contradictions (D-035, D-036) into a readable Markdown report.
- **Options considered:** (A) one big LLM call that writes the whole report from all notes; (B) code assembles the report from the checked key points, and one extra LLM call writes only the summary and open questions; for the source list, (i) keep the run's numbers, (ii) list only cited sources, renumbered in order of first citation.
- **Decision:** B and (ii). `write_report()` = synthesis per sub-question (a failed section is retried once after `REPORT_RETRY_WAIT_SECONDS = 30`) + one overview call (`_LLMOverview`: summary sentences with source ids + open questions; also retried once). Summary sentences are checked like key points and may only cite sources that key points cite. `render_markdown()` builds: title and disclaimer line, Summary, one numbered section per sub-question (uncertain points marked, "⚠️ Sources disagree" quote boxes), Open questions, Sources (title shortened to 100 characters, URL, type, reliability, PDF, published and read dates).
- **Reasons:** A would mean a very long prompt and a long free-text answer whose citations are hard to check — exactly what D-035 avoids. With B, every sentence in the report has passed a code check. Renumbering avoids gaps like [1][2][5] (the run has sources nobody cites) and makes the list read naturally.
- **Consequences:** About one Gemini call per sub-question + 1 (≈6 for a 5-question run), no searches. The report's [n] numbers differ from the run file's numbers (the mapping is `report_numbering()`). The summary is the only part written across sections, so it is the most "creative" part; it is still limited to cited key points.

## D-038: Clickable citations — link to the source list, not straight to the page
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** Phase 3. The report's `[n]` citations were plain text.
- **Options considered:** (A) `[n]` links straight to the source's web page; (B) `[n]` jumps to entry n in the report's source list, whose title links to the page; (C) Markdown footnotes (`[^1]`).
- **Decision:** B. A citation is written `[[3]](#source-3)` (shown as **[3]**); each source entry starts with an empty HTML anchor `<a id="source-3"></a>` and its title is a link `[Title](<url>)`, followed by the website name (e.g. `reuters.com`), type, reliability and dates.
- **Reasons:** B shows the reader *what* the source is (title, website, reliability rating) before they leave the report; with A they'd only see a URL. C isn't supported by every Markdown viewer and renumbers by itself, which would fight our own numbering (D-037). The `<url>` form allows URLs with spaces or brackets; square brackets in titles are escaped so they can't break the link.
- **Consequences:** The raw Markdown is harder to read in a plain text editor (`[[3]](#source-3)` instead of `[3]`); viewers (GitHub, VS Code preview, the later React UI) show it nicely. A test checks every link has exactly one matching anchor.

## D-039: Where and how reports are saved
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** Phase 3. Reports were only printed.
- **Options considered:** file name from (a) the topic and time when the report is written, or (b) the run file's name; on an existing file: overwrite, or add a number; reports in git: tracked, or ignored.
- **Decision:** `save_report(markdown, topic, folder=REPORTS_DIR, name=None)`. The report script passes the run file's name, so `data/runs/X.json` → `reports/X.md` (without a name: time + topic, like run files). An existing report is never overwritten: `X-2.md`, `X-3.md`… Generated reports are git-ignored (`reports/*.md`); the folder stays via `reports/.gitkeep`.
- **Reasons:** The same name makes it obvious which run a report came from (useful when re-writing a report from the same research). Never overwriting keeps earlier versions to compare. Reports are research *output* — like the saved runs in `data/` — and would fill Ram's repository with web-derived text; the code that makes them is what belongs in git.
- **Consequences:** To share a report, copy the file. If the user wants reports in git later, remove one line from `.gitignore`.

## D-040: Check claims against their sources with a free number check
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** Last Phase 3 task, "every claim has a source". Code already guarantees every fact cites a source used for its question (D-035), but not that the source says it.
- **Options considered:** (A) an LLM "judge" call per section: does each cited source support each point?; (B) a code check of numbers: every number in a fact must appear in the notes of the sources it cites; (C) A and B.
- **Decision:** B (`research_agent/report/verify.py`). Numbers are normalised ("128,000" = "128K" = 128000; "5.60" = "5.6"); whole numbers below 10 are skipped ("V3", "6 models" vs "six models"). A fact with a missing number is **marked** "check: … not found in the cited sources", not deleted. Key points, contradiction versions and summary sentences are all checked; the report header states how many facts with numbers were checked and how many are marked.
- **Reasons:** Wrong numbers are the most harmful report errors and the easiest to check exactly. B costs no Gemini calls (the free daily limit was reached the same day, C-016), is deterministic and testable. A would add ~5 calls per report and is itself an LLM judgement; it can be added later.
- **Consequences:** Only numbers are checked, not names or wording. The check compares with the *notes* (not the full page), and asks whether a number appears in the cited sources' notes, not whether it belongs to the same thing (6 of 218 planted errors slipped through that way). Marked facts may occasionally be false alarms; none were seen on 336 real notes.

## D-041: The knowledge base stores full-text chunks AND notes
- **Date:** 2026-12-17
- **Status:** Decided (the user chose option C)
- **Context:** Phase 4. RAG answers follow-up questions from stored pieces of text, so what is stored limits what can be answered. Runs kept only the notes (941 notes from 137 pages in 8 runs); page text was used for note-taking and thrown away, and cut at 20,000 characters.
- **Options considered:** (A) only the notes — simple, works with old runs, but limited to the ≤8 facts per page chosen for the original sub-questions, and one step away from the source; (B) only the full page text, chunked — classic RAG, original wording, but old runs have no text and full pages add noise; (C) both, each labelled with its type and source.
- **Decision:** C. Details chosen with it (defaults stated to the user): pages keep up to 100,000 characters (`FETCH_MAX_CHARS`, was 20,000); note-taking still sends only the first 20,000 to Gemini (`NOTES_MAX_CHARS`), so quota use is unchanged. Page text is saved separately from runs: one JSON file per page in `data/pages/`, named by a hash of its URL (`page_store.py`), saved by `scripts.research` after each run. The 8 older runs are not re-downloaded for now; the user will be asked.
- **Reasons:** Chunks answer detailed follow-ups in the source's own words; notes are short, clear and work immediately with older runs. Separate page files keep run files small, store a page used by several runs once, and need no change to the run format.
- **Consequences:** More text to embed and store (Wikipedia's DeepSeek page: 29,841 characters, kept whole now; the R1 paper: 100,000, still cut). Chunks and notes can repeat each other; retrieval may return both. A saved page holds the latest download.

## D-042: Chunk pages by sentences, sized in the embedding model's tokens
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** The knowledge base stores chunks of each page's full text (D-041). Embeddings of whole pages are a blurry average, and the embedding model (all-MiniLM-L6-v2) reads at most 256 tokens and ignores the rest, so pages must be cut into small pieces.
- **Options considered:** (A) fixed-size pieces of N characters or words, cut anywhere; (B) whole sentences packed up to a size limit, with overlap; (C) "semantic" chunking: cut where the topic changes (needs embeddings of every sentence, more code and time); (D) a library splitter (e.g. LangChain's) — against D-008 (plain code).
- **Decision:** B, in `research_agent/knowledge/chunking.py`. Sentences are found with a regular expression (with exceptions for abbreviations like "U.S.", "Dr.", "Inc."); chunks hold whole sentences up to **250 tokens** measured with the model's own tokenizer (not words: C-017), and each starts with the last sentences of the previous chunk, up to **50 tokens** of overlap. A single sentence longer than the limit is cut by words. Settings: `EMBEDDING_MODEL`, `CHUNK_MAX_TOKENS`, `CHUNK_OVERLAP_TOKENS` in config.
- **Reasons:** Whole sentences keep each chunk readable for the LLM in Phase 5 and keep facts intact; overlap protects a fact on a boundary; counting tokens guarantees the model sees the whole chunk. Simple, fast (a 15,000-word paper in 0.1 s), and testable without the model by passing a word counter.
- **Consequences:** ~20% more chunks than with 180 words (377 vs 302 for 4 pages), each about 125–150 words. The sentence splitter is a heuristic: unusual abbreviations or text without punctuation (code, tables) can be split oddly; such pieces are still kept within the size limit.

## D-043: One Embedder class around the local model; normalised vectors
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** Chunks and notes must be turned into embeddings (Phase 4). The model was chosen in D-006 and tested in Phase 0 (all-MiniLM-L6-v2, 384 numbers, CPU).
- **Options considered:** (A) call `SentenceTransformer` directly wherever needed; (B) let ChromaDB embed automatically with its built-in embedding function; (C) our own small `Embedder` class used by the knowledge base.
- **Decision:** C (`research_agent/knowledge/embeddings.py`): the model is loaded on first use (~4 s), texts are embedded in batches of 32 (`EMBEDDING_BATCH_SIZE`), vectors are **normalised** to length 1, and texts longer than the model's window are logged as a warning (C-017). `similarity(a, b)` is the dot product.
- **Reasons:** One place that knows the model name and its limits, like `LLMClient` for Gemini. Unlike B, you can see and test what happens (the user is learning how RAG works), and the same embedder can embed questions later. Normalised vectors make cosine similarity a plain dot product, and every embedding is comparable. A fake model can be passed in, so tests run offline in milliseconds.
- **Consequences:** The model takes ~4 s to load the first time in each program run. Changing the model later means re-embedding everything stored (vectors from different models can't be compared).

## D-044: One ChromaDB collection for chunks and notes, with content-based ids
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** Chunks and notes (D-041) with their embeddings (D-043) must be stored so Phase 5 can search them. ChromaDB was chosen in D-007.
- **Options considered:** (A) two collections, one for chunks and one for notes; (B) one collection, the type stored as a label; (C) one collection per research run or topic.
- **Decision:** B. One collection `research` in `data/knowledge/` (`KnowledgeBase` in `research_agent/knowledge/store.py`), cosine distance, our own embeddings (`embedding_function=None`). Labels per item: type, url, title, topic, run, question (notes), chunk_index (chunks), published_date, fetched_at, kind, source_type, reliability. Ids are made from content: a note's from its URL + text, a chunk's from its URL + position. `add_run` uses "upsert" (insert or update), deletes a page's old chunks before adding new ones, and stores a note repeated within a run once. Pages without saved text give notes only. `scripts/knowledge.py add --all | stats`.
- **Reasons:** One search can return the best of both kinds, and a label filter (`type`, `reliability`, `topic`) can still narrow it; follow-up questions may span runs, so C would need many searches. Content-based ids make adding a run repeatable: running it twice changes nothing (tested live: 941 notes both times).
- **Consequences:** The same fact from two different URLs is still stored twice (next task). A note's labels (run, question) are those of the last run that stored it. Old runs from before D-031 have no reliability ("unknown").

## D-045: Store exact copies once (with all their URLs); keep near-duplicates
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** Phase 4 task "avoid storing duplicates". Same URL + same text was already one item (D-044). Open: the same text from different URLs. Measured on the 941 stored notes: 1 exact copy (blog.python.org / python.org), 25 pairs from different URLs with similarity ≥ 0.95, 115 pairs ≥ 0.90 — but similar is not the same: "DeepSeek **V3** supports a context length of 128,000 tokens" vs "DeepSeek **R1** supports …" scored **0.978**, and R1's vs V3's benchmark scores 0.907.
- **Options considered:** (A) drop near-duplicates above a similarity threshold when storing; (B) store exact copies once, keep near-duplicates; (C) store everything, handle duplicates only when searching.
- **Decision:** B. A text is an exact copy if it is equal after ignoring case, spaces and punctuation (`text_key`, a hash). The first item keeps the text; each copy's URL is added to its `other_urls` label (space-separated), within a run and across runs. A copy stored under its own id before this change is deleted when its run is added again. Near-duplicates (different wording) are stored as they are; crowding in search results will be handled in the retrieval task.
- **Reasons:** A would delete different facts (the 0.978 pair) and hide contradictions such as "$5.6M" vs "$5.58M" (0.927). Exact copies carry no new information (syndicated articles, repeated site boilerplate), but where they appeared does: keeping every URL keeps the corroboration for citations.
- **Consequences:** Reworded copies of the same fact from different sources stay separate items (they are also separate confirmations). If a page whose chunk was the "first" of a copy is re-added and changed, that chunk's other URLs are lost until the other page's run is re-added.

## D-046: Retrieval = one search over notes and chunks, top 8, scores returned
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** Phase 4 retrieval: a question must return the stored items that can answer it, for Phase 5 to answer from.
- **Options considered:** (A) search notes and chunks separately and combine; (B) one search over both, filterable by label; (C) add a minimum-score cut-off now.
- **Decision:** B: `KnowledgeBase.search(question, k=RETRIEVAL_TOP_K (8), where=None)` embeds the question with the same local model, asks ChromaDB for the k closest items, and returns `SearchHit`s best first with score (= 1 − cosine distance), type, url, other_urls (`hit.urls`), title and all labels. `where` is a ChromaDB label filter (e.g. `{"type": "note"}`). No cut-off yet.
- **Reasons:** Simplest version that works; the scores let Phase 5 decide when the knowledge base "doesn't know" — the live test shows a clear gap (answerable questions 0.6–0.9, an unrelated question 0.14–0.19), but one example is not enough to fix a threshold. Separate searches (A) can be added if notes keep winning over chunks.
- **Consequences:** Results can be crowded by near-duplicates and can confuse similar names (C-019); both are separate PLAN tasks. Reliability is returned but not yet used for ranking.

## D-047: Group near-duplicate search results; never across different names or numbers
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** Several sources stating the same fact fill the top 8 of a search (5 near-duplicate pairs for the free-threaded Python question), pushing out other information. But similarity alone can't decide "same fact": DeepSeek V3 vs R1 notes scored 0.978 (D-045, C-019).
- **Options considered:** (A) drop results above a similarity threshold to a better result; (B) maximal marginal relevance (MMR: trade relevance against similarity to picked results with a weight); (C) group: a result counts as a near-duplicate only if similarity ≥ threshold AND the same "key terms" (numbers and names with digits or capitals), and it is attached to the better result instead of dropped.
- **Decision:** C. `search` fetches k × 3 candidates, picks best first, and attaches near-duplicates to `hit.similar`. Key terms: numbers normalised with their unit ("$5.60M" → "5.6m", "128,000" → "128000") and words with a digit or in capitals, lower-cased ("V3", "gpt-4o", "pep"). Threshold 0.90 (`NEAR_DUPLICATE_SIMILARITY`), factor 3 (`RETRIEVAL_CANDIDATES_FACTOR`). `group_duplicates=False` turns it off; the script shows grouped facts with "+ same fact".
- **Reasons:** Nothing is lost — the grouped results stay attached, so an answer can say "confirmed by 3 sources". The key-terms rule protects exactly the cases measured as dangerous (V3/R1, $5.6M/$5.58M). Simpler to explain and test than MMR's weight.
- **Consequences:** A near-duplicate can add a nuance ("GIL removed" vs "GIL disabled rather than completely removed" were grouped), so Phase 5 should give Gemini the attached texts too, not only the first. Names without digits or capitals ("Liang" vs "Kim") are not key terms. "128K" and "128,000" count as different numbers (not grouped — the safe side).

## D-048: Measure retrieval on known questions; add a small bonus for the question's names and numbers
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** Last Phase 4 task. Retrieval had only been judged on a few examples, and C-019 (V3 vs R1) was open.
- **Options considered:** (A) keep judging by eye; (B) a fixed question set with known answers, measured with hit@k and MRR; and for C-019: (1) nothing, (2) a full keyword search engine (BM25) combined with the embeddings, (3) a small score bonus for results containing the question's key terms (the `key_terms` of D-047).
- **Decision:** B with (3). `research_agent/knowledge/eval_questions.json`: 23 answerable questions over all 8 saved runs (gold = words a correct result must contain, alternatives allowed; worded like a user, not copied from the notes; tricky name/number questions marked) and 4 unanswerable ones. `evaluation.py` + `python -m scripts.eval_retrieval` report place per question, hit@1/3/8, MRR and the best similarity for unanswerable questions. Bonus: `score = similarity + KEY_TERM_BONUS (0.15) × share of the question's key terms found in the text`; `SearchHit.similarity` keeps the pure similarity for an "I don't know" cut-off.
- **Reasons:** Numbers make changes comparable (no more "looks better"). The bonus is a few lines and targets exactly the measured weakness. Tried 0.03–0.3: from 0.15 on MRR 0.72 → 0.76 and hit@3 74% → 83% (V3 cost 5 → 2, COVID spike protein 4 → 1, 16:8 2 → 1); one question got worse by one place (companies of the COVID vaccines 1 → 2, because "COVID" in capitals counts as a key term). BM25 is more machinery than 23 questions can justify.
- **Consequences:** The question set is small and written by the same agent that tuned the bonus, so the gain may be smaller on real questions. It only fits the 8 runs saved on 2026-12-17; new runs need new questions. Capitalised common words (COVID, EV) get the bonus too. The eval needs the real knowledge base (not an offline test).

## D-049: Download the pages of older runs again to add their chunks
- **Date:** 2026-12-17
- **Status:** Decided (the user chose to re-download first)
- **Context:** The 8 runs saved before D-041 had notes but no page text, so the knowledge base had no chunks from them.
- **Options considered:** (A) leave them notes-only; (B) download their pages again now; (C) redo the research runs (costs Tavily credits and ~30 Gemini calls each).
- **Decision:** B. `fetch_missing_pages(urls)` in `page_store.py` (command `python -m scripts.knowledge fetch-pages --all`) downloads every source URL of the runs whose text isn't saved, one at a time with a 1 s pause (`REFETCH_WAIT_SECONDS`), skips and reports failures, and files each page under the address the run knows (`save_page(..., url=)`), even if it now redirects elsewhere. Then `add --all` adds the chunks.
- **Reasons:** Free (no Gemini, no Tavily), 6 minutes for 136 pages. Chunks give follow-up questions the pages' own words — measured: hit@1 65% → 74%, MRR 0.76 → 0.80.
- **Consequences:** A page today may differ from the one the notes were taken from; the chunk's `fetched_at` shows when its text was downloaded (2026-12-17 ~23:05), the note's when it was read. 1 page (a robot-check page now) has notes only. In the question set, "What protects the mRNA inside the vaccine?" now also accepts "lnp": that answer ("The LNPs protect the mRNA…") only appeared after adding chunks, and the gold change was made after seeing it — stated here openly.

## D-050: Keep 2 of the top places for notes
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** C-020: after adding 2,318 chunks, long general chunks pushed the short note naming the COVID vaccine makers out of the top 8.
- **Options considered:** (A) leave it; (B) don't store chunks that look like reference lists (~32 of 2,318); (C) reserve some of the k places for notes; (D) score notes higher in general.
- **Decision:** C with 2 places (`RETRIEVAL_MIN_NOTES = 2`, `search(..., min_notes=)`). Search runs a second, notes-only ChromaDB query, then `reserve_note_places()` makes sure at least 2 of the k results are notes: the best notes not already shown (picked, attached, or a near-duplicate) fill a free place or replace the lowest-ranked chunks. Results stay sorted by score; never more than k.
- **Reasons:** Measured on the 23 questions — 0 places: hit@8 96%; 1: no change; **2: hit@8 100%, MRR 0.80, nothing worse**; 3–4: the LNP answer (a chunk) fell out. B, simulated by hiding reference-like chunks, changed nothing. D would undo the gains chunks brought (MRR 0.76 → 0.80). Notes are short, checked single facts — worth a guaranteed place.
- **Consequences:** Phase 5's 8 results are at least 2 notes and up to 6 chunks. A note may be shown below a chunk with a higher score — order is still by score. One extra query per search (~20 ms). The vaccine answer is only 8th: a small set of 23 questions, tuned by the same agent, so this may not hold for every question.

## D-051: Answer follow-up questions from numbered passages, with code-checked citations
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** Phase 5, first task: answer a question from the knowledge base, using only what was retrieved, with sources.
- **Options considered:** (A) give Gemini the retrieved texts and let it write free text with [n] markers; (B) structured output: a list of sentences, each with the numbers of the passages that state it, checked by code — the same pattern as the report (D-035); (C) no LLM: just show the retrieved texts.
- **Decision:** B. `answer_question(question)` in `research_agent/qa/answer.py`: `kb.search()` (8 results) → numbered passages, each result followed by its attached near-duplicates (`hit.similar`, as D-047 asked), max 16, each labelled with site, source type, reliability and date → 1 Gemini call (temperature 0.2, schema `sentences[{text, passage_ids}], missing`) → code removes citations to passages that don't exist, drops sentences with none, marks numbers not found in the cited passages (verify.py, D-040), and numbers the cited sources [1], [2]… in order of first use. Rules for Gemini: only the passages, no outside knowledge; beware similar names (V3 vs R1); say when passages disagree; low-reliability facts worded as claims; no sentences if the passages don't answer. Script: `python -m scripts.ask "…" [--topic …] [--passages]`.
- **Reasons:** A would give citations code can't check; C isn't an answer. B reuses patterns that already work, and "every fact carries its source" stays enforced by code. Passages (not sources) are numbered for Gemini because one source can give several passages.
- **Consequences:** 1 Gemini call per question. Whether a sentence really says what its passage says is not checked (only numbers are). "I don't know" is only the LLM returning no sentences for now — a score cut-off without a Gemini call is the next task.

## D-052: "I don't know": a similarity cut-off for off-topic questions, Gemini for near-topic ones
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** Phase 5, second task. The answer must say "I don't know from the saved research" when the knowledge base can't answer.
- **Measured first** (real knowledge base, best similarity per question): off-topic questions 0.19–0.25; passages that contain a known answer ≥ 0.52; questions **near** the research but not answered by it ("Who is the CEO of OpenAI?", "What is new in Python 3.15?", "How do flu vaccines work?") 0.46–0.72 — the same range as answerable ones.
- **Options considered:** (A) only Gemini decides (costs a call for every off-topic question); (B) only a score cut-off (can't tell near-topic from answerable — the ranges overlap); (C) both.
- **Decision:** C. `QA_MIN_SIMILARITY = 0.40` (between 0.25 and 0.52): passages below it are not shown to Gemini; if none is left, the answer is "I don't know from the saved research. Nothing in it is about this question (closest match: …)" with **no Gemini call** (`reason = nothing_relevant`). Otherwise Gemini answers and returns no sentences when the passages don't answer (`not_in_passages`, with what is missing). A Gemini failure is shown as "Could not answer right now" (`failed`) — not as "I don't know".
- **Reasons:** The cut-off is free and certain for clearly unrelated questions; only Gemini can tell "about DeepSeek's CEO" from "about OpenAI's CEO". Measured: 6/6 off-topic questions get "I don't know" with no call; all 23 known answers stay among the passages.
- **Consequences:** The near-topic path depends on Gemini following the rule — not yet checked live (quota used up). 0.40 was set on this knowledge base and model; a new embedding model means measuring again.

## D-053: Offer a small new research run when the saved research has no answer
- **Date:** 2026-12-17
- **Status:** Decided
- **Context:** Phase 5, third task: if the knowledge base lacks the answer, offer to research it.
- **Options considered:** (A) only tell the user to run `scripts.research` themselves; (B) offer it in `scripts.ask` and, if accepted, research, store and answer again; (C) research automatically without asking.
- **Decision:** B. `should_offer_research(answer)` is True for "I don't know" (`nothing_relevant`, `not_in_passages`) but not after a Gemini failure. `scripts.ask` then asks "Research it on the web now? (cost…) [y/N]" — default **No**; `--research` says yes without asking, `--no-research` never offers; with no keyboard (run from another program) it only prints a tip. Size: `QA_RESEARCH_QUESTIONS = 3`, `QA_RESEARCH_PAGES = 2` (about 3–9 Tavily searches, 15–30 Gemini calls). The whole chain — plan → research → save run → save pages → add to knowledge base — is now one function, `research_topic()` in `research_agent/agent/pipeline.py`, used by both scripts; `scripts.research` therefore also adds every run to the knowledge base now (`--no-kb` to skip).
- **Reasons:** Research spends free-tier quota (Tavily credits, Gemini's 500/day), so the user decides each time (C would spend quota on every typo). One shared function keeps the scripts — and the future web app (Phase 6) — from doing the steps differently; the agent code stays independent of the UI. The plan comes first, so a quota failure stops before any Tavily search.
- **Consequences:** A new run's topic is the question itself. The research step still uses Gemini for every page, so with the quota used up the offer fails at planning (clear message, nothing saved).

## D-054: Conversation memory by rewriting follow-ups into standalone questions
- **Date:** 2026-12-18
- **Status:** Decided
- **Context:** Phase 5, fourth task: follow-ups like "How much did it cost to train?" must be understood in the context of earlier questions.
- **Measured first** (14 follow-up pairs over the 8 saved runs, stored as `follow_ups` in `eval_questions.json`): searching with the follow-up alone — hit@8 93%, MRR 0.63 (better than expected: the knowledge base has only 8 topics, but "it" found R1's cost above V3's); previous question + follow-up — hit@8 100%, MRR 0.67; a perfect standalone rewrite — hit@8 100%, MRR 0.73. And search is only half of it: Gemini, given "it" and passages about both V3 and R1, can't know which one is meant.
- **Options considered:** (A) search with previous + follow-up, and show the history to the answering call (free, but a change of subject drags the old topic along); (B) rewrite the follow-up with one Gemini call into a standalone question, then answer it as usual ("question condensing", a standard RAG technique); (C) send the whole chat history to the answering call.
- **Decision:** B with A as fallback. `Conversation.ask()` (`research_agent/qa/conversation.py`): the first question is answered as is; each follow-up is rewritten (temperature 0, schema `standalone_question`; sees the last `QA_HISTORY_TURNS = 3` turns, each answer cut to 400 characters) — rules: replace "it/they/there…" with what they refer to, don't answer, don't add facts, return a complete or new-subject question unchanged. If the rewrite fails or is empty: "<follow-up> (follow-up to: <previous question>)". The answer shows "(understood as: …)" whenever it differs from what was typed. `scripts.ask --chat` keeps asking; "research it now?" researches the understood question.
- **Reasons:** The answering step stays exactly as checked before (one standalone question + passages); the user sees how the question was understood, so a bad rewrite is visible. 1 extra Gemini call per follow-up is small next to the 500/day. C would grow the prompt every turn and let earlier answers leak into new ones without passages.
- **Consequences:** The memory lives only as long as the chat (in the program's memory, not saved). Whether Gemini's rewrites are as good as the "perfect rewrite" is not measured yet (needs quota; the 14 pairs can measure it).

## D-055: A rule-based orchestrator: research or answer?
- **Date:** 2026-12-18
- **Status:** Decided
- **Context:** Phase 5, last task: decide automatically whether an input is a new topic (research it and write a report) or a question (answer from the saved research).
- **Options considered:** (A) a Gemini call that classifies every input (flexible, but 1 call per input and can't be checked offline); (B) free rules plus the knowledge base's similarity; (C) always answer first and only offer research on "I don't know" (already exists, D-053 — but "Tell me everything about X" deserves a full research and report, not a 3×2 run).
- **Decision:** B, with C still behind it. `decide(text)` in `research_agent/agent/orchestrator.py`: (1) research wording at the start ("research …", "investigate …", "tell me everything about …", "write a report on …") → research; (2) question wording ("…?", who/what/how…, "and …", "explain …", "tell me about …") → answer; (3) a bare topic → answer if the saved research covers it, else research. For (3) a **separate cut-off, `ROUTE_TOPIC_MIN_SIMILARITY = 0.65`**: measured on the real knowledge base, the 6 researched topics score 0.68–0.83, while near-but-not-researched topics (coffee 0.43, Tesla 0.44, CRISPR 0.48, OpenAI 0.56, flu vaccines 0.62, Python 3.15 0.64) would have passed Q&A's 0.40. The research path `research_and_report()` = `research_topic()` (D-053) + `write_report` + `save_report` (same name as the run). `scripts.ask` routes every input; research always asks first (default No; declining answers from the saved research instead). Bare topics skip the follow-up rewrite (new subject), and the free rewrite fallback now only attaches the previous question when the input refers back ("it", "they", "and …").
- **Reasons:** Free and instant, explains itself ("asks for research ('tell me everything')"), testable offline. Mistakes are cheap to recover from: a wrong "research" is a question you decline; a wrong "answer" ends in "I don't know" + the research offer.
- **Consequences:** Rules only know the phrasings they list; the 36 labelled inputs were written together with the rules, so they specify the behaviour rather than measure it. 0.65 was set on 16 topics — another embedding model or many more topics means measuring again. "Large language models" (0.66) counts as covered (the DeepSeek research is about LLMs).

## D-056: One command-line entry point inside the package
- **Date:** 2026-12-18
- **Status:** Decided
- **Context:** Phase 6a: a proper command line instead of several learning scripts.
- **Options considered:** (A) keep the scripts in `scripts/`; (B) `research_agent/cli.py` with subcommands, run as `python -m research_agent …` (via `research_agent/__main__.py`) and a tiny `agent.cmd` shortcut in the project root; (C) package the project (`pyproject.toml`, `pip install -e .`) to get a real `agent` command anywhere.
- **Decision:** B. `.\agent research "topic"` = research + knowledge base + report (`research_and_report`, D-055); `.\agent ask "question"` (and `--chat`, `--passages`, `--topic`, `--research` / `--no-research`) routes every input as before (D-053–D-055). The code that lived in `scripts/ask.py` moved into `cli.py`; `scripts/ask.py` is now a 3-line wrapper so older notes still work. `scripts.research` (prints every note, `--show`) and the other learning scripts stay as they are. All output goes through a `say` function and all questions to the user through `ask_user`, so tests replace both.
- **Reasons:** B needs no packaging step and no change to how the project is installed (C would change the setup — an architectural change to ask about first, and not needed yet). The CLI only calls into the agent; the agent never imports `cli.py`, so the FastAPI server (6b) can call the same functions.
- **Consequences:** `.\agent` works from the project root in PowerShell and cmd (on Windows). Exit code 1 when nothing was answered or researched. Stdout is switched to UTF-8 so ⚠️ and non-English characters print on the Windows console.

## D-057: Progress events built on the existing progress messages
- **Date:** 2026-12-18
- **Status:** Decided
- **Context:** Phase 6a: show which step the agent is on; Phase 6b will stream the same progress to the browser.
- **Options considered:** (A) keep plain text lines; (B) rewrite every `progress(...)` call in the researcher and report writer to send structured events; (C) keep the text messages and add a `ProgressTracker` — a drop-in `progress` function that turns them into events: "[2/5] …" is the next step, anything else a detail; stages ("plan", "research", "store", "report") are announced by the pipeline and the orchestrator with `start_stage()`.
- **Decision:** C. `research_agent/progress.py`: `ProgressEvent(kind, stage, stage_number, stages, message, step, steps, elapsed)` with `to_dict()`; `ProgressTracker(listener, stages)`; `start_stage(progress, stage, steps, message)` (with a plain function it just passes the message on, so `scripts.research` and the tests behave as before). The CLI's `ProgressPrinter` shows `[2/4 Researching] Question 2/5: … 38s` with details indented.
- **Reasons:** No change to the researcher or report writer, their 100+ tests or the log lines; one small module gives both the CLI and the future web server structured progress. B would touch many call sites for the same result.
- **Consequences:** The step pattern "[i/n] …" is now a contract between the agent's messages and the tracker — a message in another format shows up as a detail, not a step. Elapsed time is per run.

## D-058: Past research is found from the file names — no index
- **Date:** 2026-12-18
- **Status:** Decided
- **Context:** Phase 6a: list past topics and reports, and open one.
- **Options considered:** (A) a separate index file (or database table) updated after every run; (B) read the folders: every `data/runs/<name>.json` is one research, and its reports are `reports/<name>.md`, `<name>-2.md`… (they share the name since D-039).
- **Decision:** B. `research_agent/agent/history.py`: `list_research()` → `PastResearch(number, name, topic, when, questions, sources, run_file, reports)`, newest first (number 1 = newest); `find_research(choice)` by number or by words of the topic. CLI: `.\agent list`, `.\agent show <choice>` (newest report), `--write` to write a new report from the saved run.
- **Reasons:** Nothing can get out of step — the files *are* the record. Reading 8 run files takes well under a second; an index would only pay off with hundreds of runs.
- **Consequences:** Numbers change when a new run is added (1 is always the newest) — the topic words are the stable way to pick one. A broken run file is skipped and logged. Renaming a run file by hand breaks its pairing with its reports.

## D-059: Research from the web server runs as a background job
- **Date:** 2026-12-18
- **Status:** Decided
- **Context:** Phase 6b: the React app must start research. A run takes 2–6 minutes; a web request should answer in seconds.
- **Options considered:** (A) the request waits for the whole run (browser time-outs, nothing to show meanwhile); (B) a job queue library (Celery, RQ) with a separate worker and Redis (more installs and processes); (C) a small in-memory `JobManager`: the request starts the run in a background thread and returns the job at once; the browser asks for its status and progress by id.
- **Decision:** C. `research_agent/api/jobs.py` + `api/app.py`: `POST /api/research` → 202 with the job; `GET /api/research/{id}?since=N` → status (queued/running/done/failed), progress events (the D-057 events, only the new ones with `since`) and a result summary (run name, sources, notes/chunks added, report name, summary sentences); `GET /api/research`; `GET /api/health`. **One job at a time** (409 Busy otherwise), because every run spends the free quota. A failing job is marked "failed" with its error; the server keeps running. The server listens on 127.0.0.1 only (this computer). `.\agent serve` starts it with uvicorn. New packages (project venv): fastapi 0.168.2, uvicorn 0.58.0, httpx 0.29.0 (for tests).
- **Reasons:** Nothing extra to install or run; enough for one user on one laptop. The job's events are exactly what the next task streams to the browser.
- **Consequences:** Jobs live in memory: restarting the server forgets them (the runs and reports themselves are saved files, listed by D-058). A run can't be cancelled yet. Not built for several users.

## D-060: Live progress with Server-Sent Events
- **Date:** 2026-12-18
- **Status:** Decided
- **Context:** Phase 6b: the browser should see each progress event the moment it happens, not by asking every few seconds.
- **Options considered:** (A) polling: the browser calls `GET /api/research/{id}?since=N` every second (already works, but adds delay and many requests); (B) WebSockets (two-way connection; more code on both sides, and we only need server → browser); (C) Server-Sent Events (SSE): one long HTTP response where the server writes a short text message per event; browsers have it built in (`new EventSource(url)`) and reconnect by themselves.
- **Decision:** C. `GET /api/research/{id}/events` returns `text/event-stream`: one `progress` message per ProgressEvent (D-057) with `id` = its number, then one `end` message with the job (status, error, result). The server checks the job every 0.5 s (`poll_seconds`) and sends what's new; it stops after the end or after an hour. A browser that reconnects sends `Last-Event-ID` and gets only the events after it (`?since=N` does the same by hand). Polling (A) stays available.
- **Reasons:** One-way is all we need; built into browsers, including automatic reconnects; plain HTTP, so FastAPI's `StreamingResponse` is enough.
- **Consequences:** Each open stream holds one server thread while it waits — fine for one user. Up to 0.5 s delay per event.

## D-061: Asking from the web: conversations by id, research only offered
- **Date:** 2026-12-18
- **Status:** Decided
- **Context:** Phase 6b: the browser asks questions and follow-ups; the command line asks "Research it?" before spending quota, but a web request can't stop and wait for a yes.
- **Options considered:** for memory: (A) the browser sends the whole chat history each time; (B) the server keeps a `Conversation` (D-054) per id. For research: (C) the ask endpoint starts research itself; (D) the answer only *says* which research could be started, and the browser starts it with `POST /api/research` after the user clicks.
- **Decision:** B and D. `POST /api/ask {question, conversation_id?, topic?}` (`research_agent/api/chat.py`, `ChatStore`): a new or unknown id starts a new conversation; the reply carries its `conversation_id` for the next question; the newest 50 conversations are kept in memory. The reply is the `Answer` as JSON (`sentences` with `source_ids`, `sources`, `passages`, `missing`, `reason`, `asked` / `question`, `problems`, `answered`) plus `route` (the orchestrator's decision, D-055) and `offer`: `{"kind": "new_topic"}` (a full run) when the input looks like a new topic, `{"kind": "missing_answer"}` (3 × 2) when the saved research can't answer (D-053), else null — each with the topic, sizes and reason, ready to send to `/api/research`. The question is still answered from the saved research either way.
- **Reasons:** B keeps requests small and reuses the tested conversation code. D keeps the rule "research always needs the user's yes" — the click is the yes.
- **Consequences:** Conversations are forgotten when the server restarts. The first question after a start takes ~10 s while the embedding model loads.

## D-062: Read-only library endpoints, with file names checked
- **Date:** 2026-12-18
- **Status:** Decided
- **Context:** Phase 6b: the React sidebar needs past research, and the report view a saved report.
- **Decision:** `research_agent/api/library.py`, on top of `history.list_research()` (D-058): `GET /api/topics` (newest first: name, topic, time, counts, report names), `GET /api/topics/{name}` (+ sub-questions and the numbered source list, D-030), `GET /api/reports/{name}` (the Markdown and the research it belongs to). The browser renders the Markdown (the `[n]` links and source anchors are already in it, D-038). Writing a new report from the web is left out for now (`.\agent show N --write` does it).
- **Security:** a name from the browser could try to reach other files ("../.env" = the API keys). `safe_file()` only accepts plain names (letters, digits, `_ . -`, no "..") of files that exist directly in the runs or reports folder; everything else is 404. Tested with encoded `../` and `..\` names.
- **Reasons:** No new storage; the same files the command line shows. Sending Markdown keeps one report format for the CLI, the files and the web.
- **Consequences:** The React app needs a Markdown renderer (Phase 6c).

## D-063: CORS: only the React app's address may call the server
- **Date:** 2026-12-18
- **Status:** Decided
- **Context:** During development the React app runs on its own small server (another port), so the browser treats the agent's server as a different site and hides its answers unless the server allows that page (CORS).
- **Options considered:** (A) allow every origin (`*`) — simplest, but then any website you visit could call your agent and spend your quota; (B) allow only the React app's address(es); (C) a proxy in the React dev server so the browser sees one site (decided with the React tooling; CORS is still needed for other setups).
- **Decision:** B. FastAPI's `CORSMiddleware` with `config.API_ALLOWED_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]` (Vite's default port — the React tooling is still the user's choice in 6c, so this may change), methods GET and POST, headers Content-Type and Last-Event-ID (used by the event stream). `create_app(allowed_origins=…)` for tests.
- **Reasons:** The server spends free quota; even on 127.0.0.1, a page from any website open in your browser could otherwise reach it.
- **Consequences:** Opening the React app on another address/port needs that address added to the list.

## D-064: An end-to-end API test, and measuring test coverage
- **Date:** 2026-12-18
- **Status:** Decided
- **Context:** Phase 6b's last task, "Tests for the API". Each endpoint already had tests with fakes; nothing tested the endpoints *together* on the real agent code, and "what is untested" was a guess.
- **Decision:** (1) `tests/test_api_journey.py`: one test walks the browser's whole journey — start research, read its event stream, find it in the topic list, open its sources and report, ask a question and a follow-up — through the real job runner, pipeline, run/page files, knowledge base (ChromaDB in memory), report writer, history and Q&A; only planning, web research, Gemini and the embedding model are fakes. (2) The `coverage` tool (dev only, pinned in requirements.txt) measures which lines the tests run: `python -m coverage run -m pytest` then `python -m coverage report -m`.
- **Reasons:** Pieces can each pass their own tests and still not fit together; the journey test checks the fit. Coverage turned "probably tested" into a list: the real research runner and the shared knowledge base (app.py, 11 lines) had no test; now `research_agent/api` is at 100% of lines.
- **Consequences:** 100% of lines run is not "100% correct" — it only shows nothing is completely untested. The journey test found one behaviour worth knowing: two pages with identical text give one chunk (D-045), as designed.

## D-065: React tooling: Vite + TypeScript + Tailwind CSS
- **Date:** 2026-12-18
- **Status:** Decided (the user's choice)
- **Context:** Phase 6c, first task: how to build the React app in `frontend/` (D-009 left the tooling for this phase).
- **Options considered:**
  - Build tool: **Vite** (standard, fast, small; port 5173, which the server already allows, D-063) vs Next.js (its own server and routing — mostly duplicates FastAPI).
  - Language: **TypeScript** (JavaScript with type hints, like our Python type hints; catches wrong field names from the API before the page runs) vs JavaScript (shorter, mistakes only at run time).
  - Styling: plain CSS (recommended by Claude: nothing extra to learn) vs **Tailwind CSS** (styles as short class names in the markup; fast to build, busier markup, one more tool) vs a component library (MUI: polished parts, bigger, its own conventions).
- **Decision:** Vite + TypeScript + Tailwind CSS — the user chose Tailwind over Claude's recommendation of plain CSS. Reports are Markdown (D-062), so they will be rendered with **react-markdown** (the common, free choice; no further decision needed unless it causes trouble). Versions current on npm on 2026-12-18: create-vite 9.4.1, vite 8.4.4, react 19.3.1, typescript 7.0.2, tailwindcss 4.3.5 with the @tailwindcss/vite plugin, react-markdown 10.1.0 — the exact installed versions get pinned by `package-lock.json` when the project is created.
- **Reasons:** All free and widely used; Vite + TypeScript is today's default React setup; Tailwind was the user's preference.
- **Consequences:** The `frontend/` folder gets its own `package.json` and `node_modules/` (git-ignored). EXPLAIN.md will explain Tailwind class names as they appear. The React dev server runs on port 5173 next to `.\agent serve` on 8000.

## D-066: The React project's setup
- **Date:** 2026-12-18
- **Status:** Decided
- **Context:** Phase 6c: create `frontend/` with the tools of D-065.
- **Decision:** Vite's official `react-ts` template (create-vite 9.4.1), with Tailwind added through its Vite plugin (`@tailwindcss/vite`, one `@import "tailwindcss";` line). The template's demo page and images were removed. Installed: react 19.3.1, vite 8.4.4, typescript 7.0.2, tailwindcss 4.3.5, plus the template's linter oxlint 1.98.0 — exact versions pinned in `frontend/package-lock.json` (committed; `node_modules/` and `dist/` are git-ignored). All server calls go through `src/api.ts` (`request()`, typed answers, `ApiError` with a readable message — like `llm.py` on the Python side). The API address defaults to `http://127.0.0.1:8000`, changeable with `VITE_API_URL` in `frontend/.env.local`. The dev server is fixed to port 5173 (`strictPort`), because the API only allows that address (D-063). CORS rather than a Vite proxy (D-063 option C): it already works, and the same setup works for a built app.
- **Reasons:** The official template is the smallest correct start; one module for server calls keeps the pages simple and the API in one place.
- **Consequences:** Two servers during development: `.\agent serve` (8000) and `npm run dev` (5173). `.claude/launch.json` lists both so the Claude app's browser pane can start them.

## D-067: The research page: a hook for the job, pure logic tested with Vitest
- **Date:** 2026-12-18
- **Status:** Decided
- **Context:** Phase 6c: enter a topic and watch the research live.
- **Decision:**
  - Components in `frontend/src/components/`: `ResearchPage` (puts it together), `ResearchForm`, `ResearchProgress`, `ResearchResult`.
  - `src/useResearchJob.ts`, a React *hook* (a reusable piece of state + behaviour): starts the job and, while it runs, keeps an `EventSource` open on `/api/research/{id}/events?since=N`, where N = the events the start answer already contained (without it the first event showed twice — found in the browser test). The browser's EventSource reconnects by itself with Last-Event-ID (D-060).
  - `src/progress.ts`: pure functions that turn events into a timeline (steps with their details) and a summary (stage x of 4, "Question 2 of 5", a rough percentage: equal parts per stage, split by steps). Pure logic gets unit tests: **Vitest 5.1.2** (the test runner made for Vite; dev only), `npm test`.
  - The form shows a rough quota estimate from the agent's limits (1–3 searches per question, at most 12; ≈ 1 Gemini call per page + 2 per question + 1).
- **Reasons:** Pages stay simple when the "how" lives in a hook and in pure functions; pure functions are easy to test without a browser. Vitest uses Vite's own setup, so nothing extra to configure.
- **Consequences:** The page doesn't yet find a running job again after a reload (planned for the "loading, error and empty states" task). The percentage is a guide, not a time estimate.

## D-068: Rendering reports safely in the browser
- **Date:** 2026-12-18
- **Status:** Decided
- **Context:** Reports are Markdown (D-038) with a small piece of HTML, `<a id="source-n"></a>`, as the target of each citation. They contain text from web pages (titles, facts), so they must be treated as untrusted in a web page.
- **Options:**
  - A. react-markdown alone: safe by default, but it drops all HTML, so citations would have nowhere to jump.
  - B. Allow the HTML (rehype-raw) without cleaning: a page title like `<img onerror=…>` could run code in the app (an XSS attack).
  - C. **rehype-raw + rehype-sanitize** (chosen): read the HTML, then keep only safe tags and attributes. Sanitize also renames ids to `user-content-…` (so a web page's text can't clash with the app's own ids, "DOM clobbering"; GitHub does the same); the citation click handler adds that prefix.
  - D. Change the Python report format: it already works in VS Code and GitHub, so no.
- **Decision:** C, with react-markdown 10.1.0, rehype-raw 7.0.0, rehype-sanitize 6.0.0, and @tailwindcss/typography 0.5.20 for the text styling (`prose`). Citation clicks jump instantly (smooth scrolling stalled in a background browser tab during testing) and highlight the source for 1.5 s; web links open in a new tab with `rel="noopener noreferrer"`. Navigation is plain React state (which report is open), no router yet: the browser's Back button and page addresses come with the sidebar task if needed.
- **Reasons:** The same rule as `safe_file()` on the server: anything that came from outside is cleaned before use. Tested with a planted `<script>`, `onerror` and `javascript:` link.
- **Consequences:** Two small libraries more; reports look the same as in VS Code.

## D-069: The chat page, and research offered from the chat
- **Date:** 2026-12-18
- **Status:** Decided
- **Context:** Phase 6c: ask follow-up questions in the browser (`POST /api/ask`, D-061), including the "research it?" offer, which in the browser can only be a button.
- **Decision:**
  - Two tabs, **Research** and **Ask**, in the header. Both pages stay mounted and are only hidden, so a chat and a running job keep their state when switching. Still no router (D-068).
  - `ChatPage` keeps the messages and the server's `conversation_id` (sent with every next question, so follow-ups are rewritten with context); "New conversation" forgets it.
  - `ChatReply` shows one reply: sentences with `[n]` links to that message's own source list (ids `m3-source-2`, so several answers on one page never clash), "check" marks, and the same "I don't know" / "Could not answer right now" wording as the command line (`src/chat.ts`, unit-tested).
  - The server's research offer becomes a **Research "topic"** button showing its size and "uses free quota". The click is the yes the CLI asks for. The research job (`useResearchJob`) moved from `ResearchPage` up into `App`, so the chat can start it; the app then switches to the Research tab to show the progress.
- **Reasons:** Research must never start without the user's yes (golden rule); a visible button with the cost is that yes. Keeping state in `App` is the standard React way to share it between pages ("lifting state up").
- **Consequences:** Chats are lost on a page reload (the server forgets them on restart anyway, D-061).

## D-070: A sidebar for saved research, and what a click opens
- **Date:** 2026-12-18
- **Status:** Decided
- **Context:** Phase 6c: past topics and reports. The research tab ended in a long list, and older report versions couldn't be opened.
- **Decision:** A left sidebar (16rem wide, stays in view while scrolling on wide screens) lists every saved research; on phones it is folded behind a "Saved research (n)" button. A click opens a topic page (`TopicView`): every report newest first, sub-questions and the source list. A report opens over its topic, so Back returns to the topic; the tabs (Research, Ask) close both. Still plain React state, no router: the browser's own Back button and page addresses (links to a report) are not supported yet; adding a router (React Router) later is possible without changing the components.
- **Reasons:** One place to find everything already researched, on every page. A router is a new library and concept; nothing needs shareable addresses yet.
- **Consequences:** Reports can't be written from the browser yet (no API endpoint for it); the topic page shows the command instead.

## D-071: How the web app behaves when things go wrong
- **Date:** 2026-12-18
- **Status:** Decided
- **Context:** Phase 6c's last task. Earlier tests found: a page reload forgot a running research; the busy message showed a raw "409:"; nothing said when the server stopped.
- **Decision:**
  - **Readable errors:** `errorMessage(status, data)` in `api.ts` turns server answers into sentences; the status code stays on `ApiError.status` for code that needs it.
  - **One research at a time, visibly:** when the page opens, it asks the server for its jobs (`GET /api/research`) and follows one that's still running (from event 0, so the whole history shows). A refused start (409) also switches to the running research.
  - **Server problems:** a broken live stream shows "Trying again…" (the browser's EventSource retries by itself); if the restarted server no longer knows the job (the stream answers 404 and the browser gives up), the job is shown as stopped with "Lost contact with this research…". Separately, after the first connection, `App` checks `/api/health` every 15 s: when it fails, a red line says so, but the page keeps everything it shows (instead of switching to "Not connected", which would throw away a chat); when the server is back, the saved-research list reloads.
  - **Empty knowledge base:** a hint on both tabs.
- **Reasons:** The user should always know what the agent is doing, and never lose a chat because of a short server hiccup. A research job can't survive a server restart (jobs live in memory, D-059); saying so plainly is better than a spinner that never ends.
- **Consequences:** A 15-second health check is a tiny local request, no quota. Jobs are still lost when the server restarts (making them survive would need storing them on disk; not planned).

## D-072: Code, not Gemini, writes how many sources a claim has
- **Date:** 2026-12-18
- **Status:** Decided
- **Context:** C-022: answers and key points said "According to one source" while citing three, or "low reliability sources" for sources with mixed ratings.
- **Options:** (a) a stricter prompt rule; (b) code rewrites the count from the real citations; (c) code writes the whole "According to …" part itself and Gemini never does.
- **Decision:** (b) `match_source_count()` in `report/wording.py`, applied to every answer sentence (`qa/answer.py`) and key point (`report/synthesis.py`) after the citations are checked.
- **Reasons:** (a) was tried and made it worse (Gemini began naming reliability levels); the count is a fact the code knows exactly. (c) would change every sentence's wording and the report's tone; (b) only corrects the one part that can be wrong.
- **Consequences:** Gemini's other phrasings ("Other sources state …") are left alone; they don't name a number, so they can't be wrong about it.

## D-073: How answer accuracy is measured
- **Date:** 2026-12-18
- **Status:** Decided
- **Context:** Phase 7 asks for questions with known answers to measure accuracy. The retrieval evaluation (D-048) only checks that the right passage is *found*.
- **Options:** (a) gold words in the answer (free to check, strict); (b) a second LLM grades each answer ("LLM as judge": handles paraphrases, but costs a call per question and can itself be wrong); (c) a person grades by hand.
- **Decision:** (a), reusing the 23 questions and their gold words from `eval_questions.json`, with two checks per answer: *correct* (the answer states the gold fact) and *grounded* (the passages it cites contain it, so it isn't right by luck or from Gemini's own memory). Plus three groups the agent should refuse: 3 near-topic questions (`near_topic`, new) and the 4 far-off ones. Gemini failures are counted apart, so a busy day doesn't look like wrong answers.
- **Reasons:** Free to score, the same every time, and easy to follow. The gold words already accept different spellings ("5.576" or "5.6m").
- **Consequences:** A right answer worded very differently would count as a miss; the misses list prints the answer so a person can check. 23 + 7 questions are a small set, written by me: good for catching a change that makes things worse, not a proof of accuracy in general. A full run costs about 26 Gemini calls.

## D-074: Recording usage in a ledger, and checking the quota before research
- **Date:** 2026-12-18
- **Status:** Decided
- **Context:** Phase 7 asks to measure and limit cost. Each run already had limits (12 searches, 45 research calls, D-029), but nothing counted the planning and report calls or the tokens for a whole run, and nothing knew how much of the day's 500 free Gemini calls was left. On 2026-12-17 that ended with reports whose sections could not be written (C-016).
- **Options:** (a) read the counts back from the log files; (b) count in memory inside each run; (c) a small ledger file: one JSON line per real call.
- **Decision:** (c) `data/usage.jsonl`, written by `LLMClient` and `WebSearch` after each successful real call (with fake clients nothing is written). A run's cost = the ledger lines since it started. Before research, `check_quota()` compares what is left today (Gemini, from midnight Pacific) and this month (searches) with the most the run can use, and raises `NotEnoughQuota` with a clear message if it doesn't fit. New command `.\agent usage`.
- **Reasons:** Logs are for people and change format; in-memory counts are lost between programs (command line, web server), while the free limits are per day across all of them. A ledger line is tiny and survives restarts. A new file adds to the data; no existing format changes.
- **Consequences:** Calls made outside this project (e.g. AI Studio) and calls before the ledger existed (before 2026-12-18 14:31 IST) are not counted, so "left today" is an estimate. The check uses the worst case for the run size, so a run can be refused while it might have fitted; fewer sub-questions or pages then help. The file grows by ~100 bytes per call; it can be deleted at any time (only the current day and month matter).

## D-075: Reusing pages saved by earlier runs (page cache)
- **Date:** 2026-12-18
- **Status:** Decided
- **Context:** Phase 7 asks that the same page isn't fetched twice. Within one run a page was already reused (Phase 2), but every new run downloaded everything again. The logs showed 105 of 375 successful downloads (28%) were pages downloaded before.
- **Options:** (a) a separate HTTP cache of raw downloads (e.g. the `requests-cache` package); (b) reuse the full page texts the agent already saves in `data/pages/` (D-041); (c) no cache.
- **Decision:** (b): before downloading, the researcher looks for a saved copy of the address and uses it if it was downloaded less than 7 days ago (`PAGE_CACHE_MAX_AGE_DAYS`). Older copies are downloaded fresh. Pages reached through a redirect are also filed under the address the search returned, so the lookup finds them.
- **Reasons:** No new package and no second copy of the same pages; the saved files already hold everything a run needs (text, title, date, language). 7 days keeps news reasonably fresh while still covering re-research of a topic in the same week.
- **Consequences:** Only pages that gave notes are saved, so a page that was read but not useful is downloaded again next time. A reused page keeps its first `fetched_at`, so citations say when the text was really read. Failed pages (blocked, non-English) are not remembered between runs: the logs showed no repeated failures. Tests with a fake fetcher never touch the real folder unless they pass `page_cache=`.

## D-076: Your own settings in settings.toml
- **Date:** 2026-12-18
- **Status:** Decided (the user's choice)
- **Context:** Phase 8 asks for a configuration file for models, limits and number of sources. All 74 settings live in `config.py`, with their reasons; changing one meant editing Python code.
- **Options:** (a) an optional `settings.toml`; (b) extra lines in `.env`; (c) keep editing `config.py`.
- **Decision:** (a), the user's choice. Only 16 settings worth changing can be set there (the rest are measured tuning that should change only with a new measurement), each with a type and an allowed range. `config.py` keeps every default and explanation; at import it reads `settings.toml` with the built-in `tomllib` and replaces the chosen values, so every module, including default arguments, sees them. `settings.example.toml` (committed) lists them all, commented out; `settings.toml` is git-ignored like `.env`.
- **Reasons:** TOML is made for settings and readable by people, and Python reads it without a new package. Keeps secrets (`.env`) and settings apart, and numbers stay numbers.
- **Consequences:** A typo or bad value stops the program with a clear message instead of being ignored. Tests point `RESEARCH_AGENT_SETTINGS` at a missing file, so they give the same results on every machine. The website no longer fixes its own research size limits: it reads them from `/api/health`.

## D-077: Setup problems stop early with one clear line
- **Date:** 2026-12-18
- **Status:** Decided
- **Context:** Phase 8 asks for clean error messages. Breaking things on purpose showed tracebacks for missing keys, 1.5 minutes of retries with no internet, a research run that kept going with a wrong search key, and a misleading message for a busy port.
- **Options:** (a) catch every exception at the top and print it; (b) name the problems a user can fix (setup errors) and stop at the first sign of them, with a message that says what to do; keep tracebacks in the log for real bugs.
- **Decision:** (b). `SetupError` (missing key, model can't be downloaded) becomes "Setup problem: …" in the command line and a 503 with the fix on the web server. A wrong Tavily key or no searches left (`SearchSetupError`) stops the research run; two connection failures in a row (`LLMConnectionError`) mean no internet, because both Gemini models are on the same servers. Research checks both keys before planning. `serve` checks the port first.
- **Reasons:** Catching everything would also hide real bugs behind friendly words. The problems above can only be fixed by the user, so retrying or continuing only wastes time and free quota; stopping early with the fix is kinder.
- **Consequences:** The rule "one failure never stops a run" now has a named exception: failures that will repeat on every call (setup errors). A timeout or a single failed search is still retried or skipped as before. A short internet drop longer than ~2 seconds now fails a call instead of being retried for minutes; running the command again is enough.

---

## D-078: Run the embedding model with ONNX Runtime instead of PyTorch
- **Date:** 2026-12-18
- **Status:** Decided (the user's choice)
- **Context:** C-027: every first question waited ~23 s, almost all of it importing PyTorch and sentence-transformers. The model itself loads in under 3 s.
- **Options:**
  - A. **ONNX Runtime**: the same model in the ONNX format, run with `onnxruntime` + `tokenizers` (already installed for ChromaDB). ~1 s to load; a one-time 90 MB download; we write the pooling step ourselves (~10 lines).
  - B. **Load PyTorch in the background** while the knowledge base opens and the user types. No new files, but a single `.\agent ask "…"` would still wait ~20 s.
  - C. Keep it as it was.
- **Decision:** A, with the **same model** (`all-MiniLM-L6-v2`), so the stored vectors stay valid. First proved on all 4,744 stored texts: identical vectors (similarity 1.000000) and identical token counts. Code: `research_agent/knowledge/local_model.py` (`load_embedding_model()`, `model_token_counter()`, `load_local_first()` moved there from `chunking.py`).
- **Consequences:**
  - The first question takes ~7 s instead of ~23 s; embedding is slightly faster too.
  - The agent no longer uses `torch`, `transformers` or `sentence-transformers`; they were removed the same day (D-079).
  - Changing to another model now means checking it has an ONNX file and uses mean pooling (`OnnxEmbeddingModel` refuses other pooling).

## D-079: Remove PyTorch, transformers and sentence-transformers
- **Date:** 2026-12-18
- **Status:** Decided (the user's choice)
- **Context:** After D-078 the agent no longer used them; only two live tests compared the ONNX results with them. They were most of the install (~1 GB).
- **Options:** keep them for the comparison tests, or save the comparison's expected results once and remove them.
- **Decision:** Remove them. First, the PyTorch vectors and token counts for 4 test sentences (one longer than the model's window) were saved in `tests/data/embedding_reference.json`; the live tests now compare with that file. Then `torch`, `sentence-transformers` and the 16 packages only they needed (`transformers`, `scikit-learn`, `scipy`, `sympy`, …) were uninstalled, worked out from what the remaining requirements need (ChromaDB still needs `httptools` and `watchfiles`, so they stay). The PyTorch download address (`--extra-index-url`, D-015) left `requirements.txt` too.
- **Consequences:**
  - The environment: 1.6 GB → 515 MB. A brand-new one built from `requirements.txt`: 514 MB, no PyTorch, all 502 tests and the 3 live model tests pass. The test run takes 11 s instead of 33 s.
  - A test fails if any agent code imports `torch`, `transformers` or `sentence_transformers` again.
  - Trying a different embedding model later needs an ONNX copy of it (and a new reference file); the old way is gone.

## D-080: Phase 9 — four changes before going public, in the user's order
- **Date:** 2026-12-18
- **Status:** Decided (the user's list and order); the plan waits for the user's OK before building
- **Context:** Before the GitHub push, the user asked for four changes: a day/night theme, deleting saved research, always showing what's happening plus faster research, and user accounts for a public website.
- **Decision:** a new Phase 9 in `PLAN.md`, in the user's order 9a → 9d, each part split into small tasks. The accounts come last because they change the architecture most (local, single user → public, many users). The rules the user set:
  - Theme: Light, Dark and Auto (follows the computer), remembered after reload, readable everywhere. (Changed by the user after task 9a.1 to one sun/moon button, D-082.)
  - Deleting: confirm first; remove the run, its report and its knowledge-base passages so Ask can't answer from it; keep what another saved research still uses.
  - Waiting on Gemini (503, 429) is always shown, with a countdown; speed comes only after measuring, inside the free per-minute limit, and report quality must stay the same (compared before and after).
  - Accounts: passwords only hashed; each user sees and deletes only their own research; the user's existing research stays theirs only; daily limits per user; free hosting without a card that keeps data; **never enable billing**.
  - The user decides every major choice (marked ❓ in `PLAN.md`); the GitHub push waits until Phase 9 is done and the user says the project is final.
- **Consequences:**
  - Accounts make one API key serve every user: 500 Gemini calls a day and 1,000 searches a month for the whole site, so per-user limits will be small (a research run uses ~20–50 calls).
  - A public site sends visitors' questions to Gemini's free tier, which Google may use to improve its products (D-004): users must be told.
  - Deleting safely needs a knowledge-base change (which researches use each passage), a data-format change the user decides first.

## D-081: The theme is a `dark` class on the page, set from the user's choice
- **Date:** 2026-12-18
- **Status:** Decided (task 9a.1); the three-button switch and the Light starting choice were replaced by D-082, the `dark` class approach stays
- **Context:** The user wants Light, Dark and Auto (D-080). Tailwind's `dark:` classes normally follow only the computer's setting, so a "Light" or "Dark" choice couldn't override it.
- **Options:**
  - A. Tailwind's default (the `prefers-color-scheme` media query): no code, but no Light/Dark choice.
  - B. **A `dark` class on `<html>`**: Tailwind is told (`@custom-variant dark` in `index.css`) to use it; a small module decides when to set it.
  - C. Separate CSS files per theme, or CSS variables for every colour: more control, but every component's colours would move out of its Tailwind classes.
- **Decision:** B. `theme.ts` holds the pure logic (`resolveTheme(choice, systemPrefersDark)`, `applyTheme(root, theme)`, which also sets `color-scheme` so scrollbars and form controls match); `useTheme()` applies it and, in Auto, listens for the computer's setting changing; `ThemeSwitch` is the three buttons in the header (`aria-pressed` marks the current one).
- **Consequences:** every component gets `dark:` classes next to its normal ones. Until all of them have them (task 9a.3), the starting choice is Light, because Auto on a computer set to dark would show a half-dark page.

## D-082: One sun/moon button instead of Light / Dark / Auto (the user's change)
- **Date:** 2026-12-18
- **Status:** Decided (the user's choice, after reviewing task 9a.1)
- **Context:** Task 9a.1 put three buttons (Light, Dark, Auto) in the header. The user preferred one small icon.
- **Decision (the user's specification):**
  - One button: a **sun** in light mode, a **half-moon** in dark mode; a click switches to the other theme.
  - Plain outline icons in the text colour, never yellow: near-black (`text-slate-900`) in light mode, light grey (`dark:text-slate-200`) in dark mode, so the moon stays visible on the dark background. Inline SVG drawn with `stroke="currentColor"`, so no icon library is needed.
  - Tooltip and accessible label: "Switch to dark mode" / "Switch to light mode".
  - No Auto button. A **first visit** starts with the computer's setting (and follows it while the user hasn't clicked); after a click, the choice is saved in `localStorage` (key `research-agent-theme`) and used after reload, whatever the computer says.
  - A few lines of script in `index.html` apply the saved or computer theme **before** the page draws, so a reload never flashes the wrong colours. They repeat the rule in `theme.ts` (`initialTheme`); a test checks both use the same key.
- **Consequences:** the "Light until task 3" starting choice of D-081 is gone: as the user asked, a first visit on a computer set to dark opens dark, which looks half-finished until the dark styles of task 9a.3. If the browser refuses storage (strict privacy settings), the button still works but the choice isn't remembered.

## D-083: One rule for every dark colour
- **Date:** 2026-12-18
- **Status:** Decided (task 9a.3)
- **Context:** The website used about 45 different colour classes in 10 components. Picking a dark colour for each by eye would give an uneven page and is easy to get wrong.
- **Decision:** every colour gets its dark partner by one rule:
  - Grey (slate) flips across the scale: white → `slate-900`, light greys → dark greys, dark text → light text (e.g. `text-slate-800` → `dark:text-slate-200`), and faint text stays slightly faint (`text-slate-500/600` → `dark:text-slate-400`).
  - Coloured boxes (errors red, warnings amber, notices blue, success green) keep their colour: a very dark, see-through background (`bg-red-50` → `dark:bg-red-950/40`), a dark border, and light text of the same colour (`text-red-800` → `dark:text-red-300`).
  - Solid buttons (blue, green, red with white text) stay the same: they're readable on both backgrounds.
  - Reports: Tailwind Typography's own dark version, `dark:prose-invert`.
  - The short highlight after clicking a citation: a dim yellow (`dark:bg-yellow-400/20`), because pale yellow behind light text can't be read. Both classes live in one place, `HIGHLIGHT_CLASSES` in `theme.ts`.
- **Checked by measuring, not by eye:** a small script in the browser computes the contrast of every visible text against its real background (the WCAG rule: at least 4.5 : 1, or 3 : 1 for large text). Disabled buttons are allowed to be faint.
- **Rule for later:** every new coloured element gets its `dark:` partner by the same rule (CLAUDE.md).

## D-084: Deleting research — check the other saved runs for shared passages
- **Date:** 2026-12-18
- **Status:** Decided (the user's choice; built in the next 9b task)
- **Context:** Deleting a research must remove its notes and passages from the knowledge base, so Ask can no longer answer from it, but keep anything another saved research still uses. Today each stored item has only one `run` label: a page's chunks carry the name of the *last* research that read the page (same id, overwritten), and an exact copy of a note is merged into the *first* research's item (D-045). So deleting "everything labelled with this run" could remove passages another research needs.
- **Measured:** of 236 pages read by the 16 saved runs, 1 was read by two runs (the two DeepSeek runs); of 1,616 distinct notes, none appear in two. Rare today, more likely with the page cache (D-075) and repeated topics.
- **Options:**
  - **A. Check the other runs at delete time (chosen).** Read the remaining run files and keep every page, passage and note one of them still uses. No change to stored data; the run files stay the single source of truth. A delete reads every run file (about a second for 16; slower with hundreds).
  - **B. Label every passage with all its researches.** Exact and fast at any size, but a data-format change: every add must keep the list right, and the ~5,000 stored items need a one-time relabel.
  - **C. Rebuild the knowledge base after each delete.** Simplest and always correct, but re-embeds ~5,000 texts (minutes) each time, and the agent can't answer meanwhile.
- **Reasons:** sharing is rare, the number of runs is small, and A needs no migration and no change to adding research: the least code that is always right.
- **Command and endpoint (task 9b.3):** `.\agent delete` refuses while the web server runs (port 8000 in use): ChromaDB keeps its search index in each program's memory, so the server would not see a delete made by another program; delete in the website instead, or stop the server. The server refuses (409) while a research job runs, because that job may be saving one of the pages being removed. CORS (D-063) now allows `DELETE`, still only from the React app's address.
- **Built (task 9b.2):** `delete_research()` in `agent/delete.py`, in a fixed order: knowledge base → saved pages → reports → run file (last, so a delete that fails half-way can be repeated). A note is removed if its text belongs to no remaining run; a passage if none of its pages was read by a remaining run. Kept items lose every trace of the deleted research: its run name and topic are replaced by a remaining run's, and pages only it read leave the item's URL list (C-029). If another run file can't be read, nothing is deleted.

## D-085: A "⋯" menu with Rename, Pin and Delete; names and pins in one JSON file
- **Date:** 2026-12-18
- **Status:** Decided (storage); building
- **Context:** The user replaced the trash icons (9b.4) with a "⋯" menu on each saved research (on hover; always on phones; keyboard reachable) offering Rename, Pin/Unpin and Delete. Renaming changes only the shown title; pinned research goes to the top under "Pinned". Both must be saved **on the server**, survive reloads and restarts, and later become each user's own (9d).
- **Options for where the server keeps names and pins:**
  1. **One small JSON file**, `data/library.json`: `{"<run name>": {"title": "…", "pinned": true}}`. Readable, nothing to install, written safely (temporary file, then swapped in). In 9d it can gain one level per user or move into the user database chosen then. Not built for many users writing at once (a 9d question anyway).
  2. Fields inside each run file: no extra file, but rewrites research files for a display change, and one shared research couldn't have a different name per user.
  3. A SQLite database: grows well into accounts, but more to set up now and best decided together with the 9d user database.
- **Choice:** Option 1 (the user's choice).
- **Built (server):** `research_agent/agent/labels.py` (`LabelStore`: `rename`, `set_pinned`, `forget`; `LabelFileError` for a broken file); `PATCH /api/topics/{name}` (`title` and/or `pinned`; 400 for a bad name, 409 for a broken file); `GET /api/topics` adds `title` and `pinned` and lists pinned research first (each group newest first). A broken file is never treated as empty, because the next save would wipe every name: changes are refused until it's fixed, and the list shows original titles meanwhile. Tests never use the real file (`tests/conftest.py` gives each its own).
- **The menu is a browser popover** (`popover="auto"` + `popoverTarget`), not a hand-made dropdown: the browser draws it above everything (the scrolling sidebar can't clip it), closes it on Escape and on a click elsewhere, and returns the focus to the "⋯" button. Our code only places it (`menuPosition()`), moves focus with the arrow keys (`nextIndex()`) and closes it if the page scrolls. "Hidden until hover" uses `@media (hover: hover)`, so it depends on the device having a mouse, not on the screen width: a touch laptop or tablet shows the "⋯" all the time.
- **Rules:** the run name stays the key everywhere (files, reports, knowledge base); a missing entry means "original title, not pinned"; deleting a research removes its entry; titles are trimmed, may not be empty, and have a length limit.

## D-086: Live wait messages travel through a "wait listener", and Ask streams lines of JSON
- **Date:** 2026-12-18 (task 9c.1)
- **Context:** when Gemini is busy or rate-limited, `LLMClient` waits (2–20 s, sometimes more) and tries again. Until now that wait was invisible: the research progress and the Ask tab just stood still. The user asked for a live message instead (D-080).
- **How a wait reaches the screen:**
  - `LLMClient` creates many times over (planner, note-taker, report writer, Q&A), so passing a "tell someone" function into every one of them would touch half the project. Instead `llm.py` has `report_waits(listener)`: inside that `with` block, every `LLMClient` wait calls the listener first with an `LLMWait` (reason, seconds, which try, when it ends). It is a `ContextVar`, a variable with its own value in each thread, so two jobs running at once each hear only their own waits.
  - Research: `research_topic` and `research_and_report` wrap their work in `show_waits(progress)`; a `ProgressTracker` turns each wait into a progress event of a new kind, `wait`, carrying the numbers for a countdown. The command line prints the same sentence.
  - Ask: one question is one request, so there was no channel for live news. Options: (A) **stream the answer**: with `"stream": true`, `/api/ask` sends one line of JSON per wait and then the reply ("NDJSON", one JSON object per line); (B) the page asks a second endpoint every second "any waits for my question?", which needs question ids and a store of waits; (C) Server-Sent Events like research, which in browsers only work for GET requests, while a question is a POST. **Chosen: A**, the smallest change: one request as before, read line by line. Without `"stream"` the endpoint answers exactly as before, so the command line and older pages are unaffected; the website also copes with a server from before this change.
- **The countdown** is counted in the browser from `until` (the time the next try starts), so it keeps ticking between messages and works after a reload.
- **Not chosen:** catching listener errors inside the LLM client (a broken listener is a bug and should show).

## D-087: Measure research time by wrapping the real functions, in a sandbox
- **Date:** 2026-12-18 (task 9c.3)
- **Context:** before making research faster (D-080), we need to know where its time goes, with numbers per part, from real runs.
- **Options:** (A) add timing code inside the agent's functions; (B) read the times the logs already contain; (C) during a measured run, temporarily *wrap* the real functions (Gemini calls, searches, downloads, knowledge-base add) with a stopwatch, the same trick tests use to replace them.
- **Choice:** C for new measurements (exact, and the agent's code stays free of timing code), plus B for earlier runs (free; old logs can't separate waiting from Gemini's work). The only change to the agent itself: each wait for Gemini is now also written to the log (`LLM waiting 2.0s: …`), so future logs separate it too.
- **A measured run is a sandbox:** run, pages and report go to a temporary folder and an in-memory knowledge base, so measuring never adds research to the user's library. The Gemini calls and searches are real and count towards the quota.
- **Waits are counted apart** from Gemini's own working time, because they need different cures (fewer requests at once vs. faster requests).

## D-088: Faster research: a sub-question's pages at once, 3 Gemini requests at a time, report sections at once
- **Date:** 2026-12-18 (task 9c.4, the user's choice)
- **Context:** a normal run takes ~8 minutes; 86 % is Gemini working or waiting (D-087). Everything runs one at a time, at ~7 Gemini requests a minute, while the free tier allows 15. Gemini spends no "thinking" tokens (checked with one call), so the gain must come from doing things at the same time.
- **Options:** (A) a sub-question's pages at once (~8 → ~5 min); (B) two sub-questions at once (~8 → ~4.5 min; progress of two questions mixed on screen, shared budget and source numbering need locks); (C) both (~3.5 min in theory; most complex, hits the per-minute limit and "busy" more often); (D) only small fixes (~10 %).
- **Choice:** **A**, with **at most 3 Gemini requests at once** (matches the default 3 pages per question) and the **report's sections at once** too.
- **Reasons:** most of the gain for the smallest change; progress stays question by question ("[2/5] …"), so the website, the log and the order of sources stay as readable as now; the reflection step ("enough?") still sees all of a round's pages.
- **One shared limiter** (to build): at most 3 requests in flight and at most 14 started in any minute, so the free limit of 15 is never crossed even when Google answers fast.
- **Quality check afterwards:** the same topics before and after: time, sources, citations, unverified numbers, and the answer evaluation (D-073).
- **How it was built (2026-12-18):**
  - `limiter.py`: one `RateLimiter` shared by every real `LLMClient` (a semaphore for "at most 3 inside", plus the start times of the last minute). A wait for the per-minute rule is announced like the other waits ("Keeping under Gemini's free limit…"). Fake clients in tests have no limiter unless they pass one.
  - `concurrency.py`: `run_at_once(function, items, at_once)` runs items in threads and returns the results **in the items' order**. Each thread gets a copy of the caller's context, so the wait listener (a ContextVar, D-086) still applies inside it.
  - The researcher reads the pages a sub-question still needs as one batch, never more than the run budget allows (`Budget` counts under a lock), and reads further results only if some failed. Progress lines name their page, because the lines of pages read together interleave.
  - The scripted tests (fakes that answer in a fixed order) run one at a time on purpose; separate tests run three at a time and check order, overlap and the exact budget.
- **Measured (2026-12-19):** on a fast afternoon (Gemini ~1 s per call) one page at a time took 175 s and parallel 190 s, with the same report quality; the per-minute limit was the ceiling both ways (C-033). Kept, because quality is the same and it should help on slow days; switching it off is one setting (`GEMINI_MAX_AT_ONCE = 1`).

## D-089: A time limit of 60 s per page's note-taking
- **Date:** 2026-12-19 (task 9c, the user's choice; fixes C-031)
- **Context:** since pages are read at the same time (D-088), a sub-question waits for its slowest page. A page's notes can take ~5 minutes on a busy day: each Gemini try may wait up to 120 s, with 3 tries per model and then the slower fallback model. In the first real run two pages took 120 s and 297 s, while first-try note calls take 1–13 s and most retried ones finish within 35 s.
- **Options:** (A) a total time limit per page; (B) only shorter timeouts in the settings; (C) reflect without the slowest page and add its notes later; (D) change nothing and compare speed on several runs.
- **Choice:** **A, with 60 s.** When a page's note-taking runs out of time, the page is skipped as "took too long" and the question carries on with its other pages; if that leaves too few sources, the reflection searches for more as usual.
- **How:** a *deadline* passed into the LLM client: no new try starts after it, and each try's waiting (timeout and pause) is cut to the time left. A thread can't be stopped from outside, so the call itself must notice the deadline.
- **Reasons:** a question can never wait more than about a minute for one page, whatever the cause; nothing else changes. Pros of the others: B is smaller but still allows ~3-minute pages and makes long answers fail everywhere; C keeps every page but decides "enough?" without all the notes; D leaves busy days slow.
- **Cost:** a page that would have answered after a minute is lost. 60 s keeps almost every page seen so far.
- **Built (2026-12-19):** `generate(..., time_limit=)` in the LLM client; a try with under 2 s left isn't started (`MIN_TRY_SECONDS`), so no request is sent that can't finish. Only note-taking uses it for now: the report and Ask keep their old behaviour. The limiter's own per-minute wait isn't cut (it is short and rare).

## D-090: Count failed Gemini tries towards the daily quota
- **Date:** 2026-12-19 (the user's choice; fixes C-032)
- **Context:** Google's daily limit ran out while our ledger said 193 of 500 were used. The ledger counted only answered calls; Google counts requests, and on busy days many tries fail.
- **Choice:** record every failed try that reached Google in the ledger, and compare *requests* (answered + failed) with the daily limit. Tries that couldn't connect are not counted (they never reached Google).
- **Alternatives:** keep counting answers only (simple, but "left today" is too high on busy days and research can start and run out half-way); estimate failed tries from the logs (indirect, and the logs aren't kept for that).
- **Cost:** none in quota; the ledger file grows by one line per failed try.

## D-091: A layout redesign and voice/image input, before user accounts
- **Date:** 2026-12-19 (the user's request, made during 9c)
- **Context:** after 9c the user asked for three more changes, in this order, before 9d: the ⋯ sidebar menu (rename, pin, delete; already built as 9b+, D-085), a layout redesign in the common chat-app style, and voice input plus image upload.
- **Choice:** planned as 9e (layout) and 9f (voice and image), built one task at a time with a stop after each, before 9d. Voice uses the browser's own speech recognition (free, no new API or quota); images are answered by the Gemini model we already use (1 call per question).
- **Still to decide (❓ in PLAN.md):** how an image question relates to the saved research.

## D-092: Voice input through the browser's own speech recognition
- **Date:** 2026-12-19 (9f; the method was the user's choice in their request)
- **Context:** the user asked for a microphone button: speak, the words appear in the box, edit, send; free, no new API, no quota; English only.
- **Options:** (a) the browser's Web Speech API (`SpeechRecognition`); (b) record audio and send it to Gemini to transcribe (uses quota, and a new upload path); (c) a local speech model (e.g. Whisper; large download, slow on this laptop's CPU).
- **Choice:** (a), as the user asked. The recogniser keeps listening through pauses (`continuous`), shows guesses live (`interimResults`) and keeps only the settled words; the text is added after whatever was typed. Plain code (`Listener` in `speech.ts`) wraps it so tests can drive a fake recogniser.
- **Trade-offs:** it isn't local: Chrome sends the audio to Google, Edge to Microsoft (said in the button's tooltip and README's Privacy section). Firefox has no speech recognition, so the button is hidden there. Accuracy depends on the browser's service.

## D-093: Image questions: an answer about the image, plus an offer to research it
- **Date:** 2026-12-19 (9f, the user's choice)
- **Context:** the user asked for photo upload in the input box, answered by the Gemini model we already use, 1 call per question, and asked to decide how image questions relate to the saved research.
- **Options:** (a) answer about the image only; (b) the image only picks a topic for a new research; (c) both: an answer about the image, and in the same call a suggested topic with a "Research it" button.
- **Choice:** (c), the user's choice. One Gemini call returns structured JSON: the answer and a short research topic (or none). Research starts only when the user clicks, as with the chat's offer (D-061).
- **Built (2026-12-19):** `qa/image.py`, `POST /api/ask-image` (the photo as base64 inside JSON: no upload package needed), the "+" button. An image question stands alone: it is not part of the chat's follow-up memory.
- **Rules that follow:** the image answer has no web sources, so it is shown as "from the image", not as a sourced fact (CLAUDE.md: every fact carries its source; this answer is about the user's own picture). Images: JPG, PNG or WebP, at most 5 MB, checked in the browser and again on the server; held only in memory while answering, never written to disk or logged, never committed.

## D-094: Accounts: username + password, SQLite, one knowledge base per user
- **Date:** 2026-12-19 (9d, the user's choices)
- **Context:** the public website needs accounts, and each user must see, ask about and delete only their own research (D-080).
- **Login, options:** (a) username + password; (b) email + password; (c) "sign in with Google/GitHub" (OAuth). **Choice: (a).** It collects no personal data and needs no outside service. Email would be stored without a use (no free email sending), and OAuth needs a registered app tied to a public address not chosen yet. Trade-off: no "forgot password" email; the site's owner resets a password with a command.
- **Passwords:** stored only as an **scrypt** hash with a random salt per user (Python's `hashlib.scrypt`, no new package; deliberately slow so guessing many passwords is expensive). Never stored or logged in plain text.
- **User database, options:** (a) a SQLite file; (b) a free hosted Postgres (Supabase, Neon); (c) a JSON file. **Choice: (a)**, `data/users.db`: built into Python, safe with several sign-ups at once, and on the same disk as the knowledge base, which needs a lasting disk anyway. A hosted database would add an account and a network trip without removing that need; a JSON file isn't safe for simultaneous writes.
- **Separation, options:** (a) one ChromaDB collection per user, plus per-user folders for runs, reports and pages; (b) one shared collection with an owner label on every item. **Choice: (a).** A search can't see another user's passages even if a filter is forgotten, and deleting stays inside one user's data. With (b), identical text gets one id (D-045), so two users' copies would collide. Trade-off: a page two users research is stored twice.
- **Built (2026-12-19):** `api/spaces.py` (`Spaces.get(user)` → `Space`: folders, `LabelStore`, a lazily opened knowledge base, `ChatStore`, research runner). The folder and collection names come from the user's number in `users.db`, never from browser input. One research at a time stays a server-wide rule (the free quota is shared); when another user's research is running, the message doesn't name its topic. Another user's research answers 404, exactly like one that doesn't exist, so nobody can learn what others saved.
- **The login cookie in development:** the website runs on `localhost:5173` and the server on `127.0.0.1:8000`. To the browser those are two different *sites*, and a `SameSite=Lax` cookie isn't sent between them. Options: (a) make the cookie `SameSite=None`, which needs HTTPS and lets other sites trigger requests that carry it; (b) send the token in a header instead, which page scripts could then read, and `EventSource` (the live progress) can't send headers; (c) let Vite pass `/api/...` on to the server (a *proxy*), so the browser sees one site. **Choice: (c)**: the cookie stays httpOnly and Lax. The public version will do the same by serving the built website from the agent's own server.

## D-095: Moving the research from before accounts, and the command line's account
- **Date:** 2026-12-20 (9d, the user's choices)
- **Context:** the 15 researches made before accounts (12 reports, 251 page texts, 5,464 knowledge-base items) live in the shared folders and the "research" collection, which no account sees.
- **Moving, options:** (a) copy into the account, check the copy, then move the old files to a backup folder and keep the old collection under another name; (b) the same, but delete the old copy once checked. **Choice: (a).** Nothing is lost if a problem shows up later; the cost is ~64 MB of extra disk until the backup is deleted by hand.
- **How:** `research_agent/claim.py` `claim_research()`; `.\agent users claim NAME` (asks first; refuses while the server runs, which keeps the knowledge base open). The knowledge-base items are copied with their saved embeddings: no re-embedding, no quota. Checked before anything changes: something to move, no different file with the same name in the account, an empty backup folder. Checked after copying: every file byte for byte and every item id, before the old copy is touched. An interrupted move can simply be run again (identical copies are skipped).
- **The command line, options:** (a) it works in one account named in settings.toml (`[command_line] user = "NAME"`); (b) it keeps the old shared folders, separate from the website. **Choice: (a)**: one library for the user, in the terminal and on the website. `use_account()` points the research folders and the knowledge-base collection in `config` at the account's, for that run of the program only (the way settings.toml changes settings). Without the setting, the command line uses the old shared folders as before.

## D-096: Daily limits per website user
- **Date:** 2026-12-20 (9d, the user's choices)
- **Context:** one free Gemini key (500 calls a day) and one Tavily key (1,000 searches a **month**) are shared by every user of the public site. A full research uses up to 52 Gemini calls and 12 searches, so the monthly searches allow only about 80 full researches for everyone together.
- **Sizes, options:** 2 research runs + 30 questions a day; 1 + 20; 3 + 50. **Choice: 2 + 30** (photo questions count as questions). Roomy enough to try the site properly; the site-wide quota check (D-074) still stops any research that would run past the shared quota.
- **The owner, options:** no limits for the owner's account, or the same limits for everyone. **Choice: no limits** for accounts listed in settings.toml `[limits] unlimited = ["name"]`. The command line has no per-user limits (it is the owner's).
- **How:** count *actions* (a research started, a question asked), not Gemini calls: easy to explain and to show ("2 more research runs today"). A day is Google's quota day, from midnight Pacific time. Counts live in `data/users.db` (table `daily_use`), checked and counted in one SQLite transaction (`BEGIN IMMEDIATE`) so requests at the same moment can't slip past the limit. A research refused because another one is running is given back. At the limit the server answers **429 Too Many Requests** with the time until more come. Settings: `limits.research_per_day`, `limits.questions_per_day`, `limits.unlimited` (the first list setting in settings.toml).

## D-097: Public hosting: the laptop plus a free tunnel
- **Date:** 2026-12-20 (9d, the user's choice)
- **Measured first** (on a copy of the data, no quota): the server uses about **310 MB** of memory after the first search (peak 340 MB; ~750 MB of address space reserved), and the data that must survive restarts is about **115 MB** (accounts, research, knowledge base).
- **Options checked** against each host's current terms (December 2026):
  - **Hugging Face Spaces** (the user asked to check it first: Docker Space on free CPU Basic, 2 vCPU / 16 GB, data in a free Storage Bucket): official docs say *"Gradio and Docker Spaces run on compute and require a paid plan to create: PRO for personal accounts"*; a free account may only host Gradio Spaces on ZeroGPU. So not possible without paying. (Also unproven: SQLite and ChromaDB on a bucket mounted over NFS/FUSE, where the docs say nothing about file locking.)
  - **Render free:** 512 MB memory (tight), sleeps after 15 min, and **no lasting disk**: every restart would wipe accounts and research. Some new accounts are asked for a card to verify.
  - **Koyeb, Oracle Cloud Always Free, Google Cloud, Fly.io:** need a card. Ruled out by the project's rules.
  - **PythonAnywhere free:** 512 MB disk (the project needs ~650 MB with its packages) and only allow-listed websites can be reached, so research can't fetch pages.
  - **The laptop + a tunnel:** the server keeps running here (16 GB RAM, the data stays where it is); a tunnel program connects out to a tunnel service, which gives the site a public HTTPS address without opening the router. Free options: ngrok's free plan (one fixed `*.ngrok-free.app` address, a free account, about 1 GB of traffic and 20k requests a month, a one-time warning page for visitors) or Cloudflare's quick tunnel (no account, a random address that changes at every start).
- **Choice: the laptop plus a tunnel.** It is the only option that is free, needs no card and keeps the data. **Downside:** the site is up only while the laptop is on and online. The tunnel service is picked in the deploy task.

## D-098: Ready for the public: one address, HTTPS-only cookies, privacy note
- **Date:** 2026-12-20 (9d)
- **One address:** the tunnel forwards one address to one port. So `.\agent serve` now also delivers the built website (`frontend/dist`, made by `npm run build`; `api/website.py`): every GET that isn't `/api/...` gets a file of the built website, or `index.html` (the app has one page). Same address for pages and API, so the browser needs no CORS and the cookie stays same-site. Files are only ever read from inside the website folder (`website_file()` refuses `../`). During development, Vite's dev server (port 5173) still works as before. *Alternative:* run Vite's preview server and proxy behind the tunnel — two programs to keep running for nothing.
- **HTTPS-only cookies:** a `Secure` cookie travels only over HTTPS. Behind the tunnel, the visitor's browser speaks HTTPS to the tunnel service, which passes the request on over plain HTTP and adds `X-Forwarded-Proto: https`. The cookie is `Secure` whenever that says https (or the `SESSION_COOKIE_SECURE` setting is on). On this computer over plain `http://127.0.0.1` the cookie stays usable. Trusting the header is safe: it can only make the cookie stricter. *Alternative:* always `Secure` — would break logging in at http://127.0.0.1:8000.
- **Safety headers:** `X-Frame-Options: DENY` (no other site may show ours in a frame, against tricking clicks), `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`.
- **Privacy note** on the login screen (folded, opens on click): what is stored, what goes to Gemini and Tavily, photos not saved, voice handled by the browser, the daily limits.

## D-099: Going online with ngrok; deleting accounts
- **Date:** 2026-12-20 (9d, the user's choices)
- **Tunnel, options:** ngrok's free plan (a fixed address, a free account, ~1 GB and 20,000 requests a month, a one-time warning page) or Cloudflare's quick tunnel (no account, a new random address at every start). **Choice: ngrok.** Its program (`ngrok.exe`, v3.39.16, signed by ngrok, Inc.) lives in the git-ignored `tools\ngrok\`; nothing installed system-wide. The user created the account and added the authtoken in their own terminal. Public address: a fixed `*.ngrok-free.dev` address.
- **Fitting the free plan:** every call from the website sends `ngrok-skip-browser-warning` (else ngrok's warning page would answer the website's own calls); the status check runs every 120 s and only while the page is visible (C-040). ngrok's warning page shows visitors the home connection's IP address: part of the free plan.
- **Deleting accounts, `.\agent users delete NAME [--yes]`:** removes the account's knowledge base, its folder, then the account with its sessions and daily counts (the account last, so a failed step can be run again). Refuses the command line's own account and while the server runs. Asked for by the user to remove the test accounts.
- **Account numbers are never reused** (`retired_ids` table): folders and knowledge bases are named after the number, and SQLite would otherwise give a deleted account's number to the next sign-up, who could then inherit anything a failed deletion left.

## D-100: The input box stays at the bottom under every page
- **Date:** 2026-12-20 (the user's request: "like Claude and ChatGPT")
- **What:** after a research finishes, under its report, and under a saved research or report opened from the sidebar, the input box sits at the bottom of the window (`BottomComposer`, the same box as at the bottom of the chat). Pages are at least as tall as the window, so the box is at the bottom even under a short page.
- **Which page shows** now follows what was last *sent* (a research or a question), not the Research | Ask switch. Otherwise flipping the switch under a report to type a question would make the report vanish before anything was asked. On the empty start screen the switch still picks the page (so Ask returns to an open conversation).
- **Changed the same day (C-042):** the box no longer floats over the page. The window itself doesn't scroll: beside the sidebar there is a scrolling area for the page (`#page-scroll`) and, below it, the box in its own strip (`BottomComposer`, drawn by App, not by the pages). Scrolling to the end stops at the top of the box, so it can never cover the research, a report or the chat (the user's wish: "the search bar can't overlap the research").

## D-101: The project is called Delvio
- **Date:** 2026-12-20 (the user's choice, before the README and the GitHub push)
- **What changes:** only the name people see: the browser tab title (`Delvio`), the sidebar, the phone bar, the login screen (name and tagline), the start screen (a small "Delvio – tagline" line above the heading), the server's API docs title and "website not built" page, the command line's help text, the README, and the docs' titles. Tagline: "Researches any topic and remembers what it learned." The name and tagline live in `frontend/src/brand.ts`.
- **Logo:** a simple white "D" on a blue rounded square (blue-600, the website's button colour), drawn by us as an SVG: `frontend/public/favicon.svg` (replacing Vite's default lightning logo) and the same drawing in `Logo.tsx`. No copied logos.
- **What does not change (the user's rule):** the Python package `research_agent`, the folders, the `.\agent` command, the data folders, `data/users.db`, and the ChromaDB collection names. Renaming them would break saved research and paths for nothing visible. Old history entries in these docs keep the old name.
- **GitHub repository:** `Delvio` on Ram's account, public (the user's choice, 2026-12-20).

## D-102: A space background in dark mode
- **Date:** 2026-12-20 (the user's request, inspired by a reference image; nothing copied from it)
- **What:** dark mode only. Behind everything (`SpaceBackground.tsx`, `position: fixed`, under the page, `pointer-events: none`, `aria-hidden`): a near-black page (#050505), a very faint 56 px grid fading towards the edges, one soft prism glow (a blurred conic gradient at 9% opacity, top right), and a `<canvas>` of tiny white particles drifting at 2–8 px a second, about 12% of them with a soft halo.
- **Light mode (❓ asked):** options were an inverted starfield (white page, grey particles) or keeping today's plain look. The user chose the plain look: light mode draws no background layer at all.
- **Why a canvas, and how light it is:** one canvas draws all particles in one go; DOM elements or CSS animations for each particle would cost far more. About one particle per 9,000 px², 40 to 160 (`starfield.ts`), drawn about 30 times a second, at most at 2× resolution; the halo is a small picture drawn once and reused, cheaper than canvas shadows. It stops in a hidden tab (`visibilitychange`) and stands still, drawn once, when the computer asks for reduced motion (`prefers-reduced-motion`).
- **Panels:** one shared `glass` style (`index.css`): very dark and slightly see-through (rgb 12 13 17 at 88%), a thin light border (white at 10%), a 12 px blur. The particles show around the panels and only as a faint blur behind them, never sharply under text. The page and the input box's strip are transparent in dark mode so the background shows.
- **Rejected:** a looping video or a big background image (heavier, can't pause cleanly, and would mean copying a look); a CSS-only starfield with hundreds of shadows (hard to animate cheaply, no reduced-motion control).

## D-103: Delvio's own logo and purple accent colours
- **Date:** 2026-12-20 (the user's request; the logo is the user's own design)
- **Logo:** the user's picture `frontend/public/delvio-logo.png` (a lowercase "d" with a lavender #E0A8FF → violet #9747EC gradient on a navy square) was redrawn as one SVG path in the picture's own 1080 × 1080 coordinates (a stem with rounded corners plus the left half of an oval ring), checked by drawing it on top of the original. An SVG stays sharp at every size; the picture would blur when shrunk or enlarged.
- **Background, as the user asked:** on the page (`Logo.tsx`: sidebar, login and start screen) the "d" has no square: it sits on the page's own background. Tab, phone and bookmark icons (`favicon.svg`, `favicon-32.png`, `apple-touch-icon.png`, `icon-192.png`, `icon-512.png`, `site.webmanifest`) put it on a near-black square (#050505, the dark page's colour); phone icons are full squares because phones round the corners themselves. The PNGs were drawn from the same SVG (the browser can't use an SVG for phone home screens).
- **Light mode:** the original lavender only reaches 1.9 : 1 on white, so on the light page the gradient runs #A665F0 → #7E2FD6 (CSS variables `--logo-from`, `--logo-to` in `index.css`, switched by the `dark` class).
- **Accent colours:** every blue Tailwind class became the violet class with the same shade number (e.g. `bg-blue-600` → `bg-violet-600`, white text 5.7 : 1), because Tailwind's shades are built to have similar lightness, so the contrast checked for blue stays about the same. The input box's dark focus border is violet-400. Measured, not assumed: 0 contrast problems on every screen in both themes; the one failure found (a grey "waiting" stage label, 4.35 : 1) was darkened to slate-600.
- **Rejected:** using the logo's exact #9747EC for buttons (4.7 : 1 with white is a pass but tight, and it would need custom colours everywhere instead of Tailwind's tested violet scale); keeping the navy square on the page (the user asked for the page's own background).

 — NOT decided)

Phase 9 (D-080), each asked with options and pros/cons when its task starts:

Waiting for the user, not for a decision now:
- **GitHub:** where to push, after Phase 9 and only when the user says the project is final (D-010). This is Ram's project: ask which account and repository; never the user's own.
- **Hindi or other languages:** only if the user asks (D-013).
