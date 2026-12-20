# CHALLENGES.md — Problems faced and how they were solved

This file records **real** challenges met while building the project. Nothing is added here in advance; an entry is written only after the problem actually happened.

## How to add an entry

Copy this template, give it the next number, and fill it in:

```markdown
## C-001: <short title>
- **Date:** YYYY-MM-DD
- **Phase / task:** <from PLAN.md>
- **Symptom:** what went wrong (error message, wrong output, slowness…)
- **Cause:** why it happened, explained simply
- **Solution:** what was changed
- **Verification:** how we confirmed it is fixed (test, command, output)
- **Lesson:** what to remember for next time
- **Status:** Open / Fixed
```

---

## Log

## C-001: ChromaDB folder cannot be deleted while Python is still running (Windows)
- **Date:** 2026-12-17
- **Phase / task:** Phase 0 — confirm Python 3.14 works with ChromaDB and sentence-transformers
- **Symptom:** The compatibility test found the correct answer, then crashed with `PermissionError: [WinError 32] The process cannot access the file because it is being used by another process: ...\data_level0.bin` when the temporary ChromaDB folder was deleted.
- **Cause:** ChromaDB keeps its data files open while the program runs. Windows does not allow deleting a file that is open (Linux and macOS do), and `del client` did not release the files.
- **Solution:** In the test, used `tempfile.TemporaryDirectory(ignore_cleanup_errors=True)` so the leftover temp folder does not fail the test.
- **Verification:** Re-ran the test: `RESULT: PASS`, exit code 0.
- **Lesson:** In our real tests (Phase 4 and 7), do not rely on deleting a ChromaDB folder inside the same Python process on Windows. Use pytest temp folders with tolerant cleanup, or reset the data through ChromaDB itself (e.g. delete the collection) instead of deleting files.
- **Status:** Fixed. The lesson was applied: the knowledge-base tests use an in-memory ChromaDB (`chromadb.EphemeralClient()`, D-044), and no code deletes a ChromaDB folder while it is open (final review, 2026-12-18).

## C-002: `load_dotenv()` crashed when the script was piped into Python
- **Date:** 2026-12-17
- **Phase / task:** Phase 0 — check the API keys load
- **Symptom:** `AssertionError` inside `dotenv/main.py` (`find_dotenv` → `assert frame.f_back is not None`) before the key check even ran.
- **Cause:** With no argument, `load_dotenv()` searches for `.env` starting from the folder of the script that called it. The check script was piped into Python through standard input, so there was no script file to start from.
- **Solution:** Pass the path explicitly: `load_dotenv(".env")`.
- **Verification:** Re-ran the check: the Gemini key was accepted (29 models listed).
- **Lesson:** Project code will always give `load_dotenv` an explicit path (built from the project root), so it works however the program is started.
- **Status:** Fixed

## C-003: Gemini key did not match the expected `AIza` prefix (false alarm)
- **Date:** 2026-12-17
- **Phase / task:** Phase 0 — check the API keys load
- **Symptom:** Our format check reported the Gemini key "does not start with 'AIza'" (53 characters).
- **Cause:** Our check assumed the older Google key format. Newer Gemini keys use a different format.
- **Solution:** Instead of trusting the prefix, asked Google directly by listing models with the key.
- **Verification:** Key accepted; 29 models available.
- **Lesson:** Validate API keys with a real (free) API call, not by guessing their format.
- **Status:** Fixed (no change needed to the key)

## C-004: Some Gemini models unavailable, and the newest ones are slow or busy
- **Date:** 2026-12-17
- **Phase / task:** Phase 0 — "Hello LLM"
- **Symptom:** Sending a one-word test prompt to five models:
  - `gemini-2.5-flash` → OK in 1.0 s
  - `gemini-2.5-flash-lite`, `gemini-2.5-pro` → `404 NOT_FOUND`: "no longer available to new users"
  - `gemini-3.5-flash`, `gemini-3.8-flash` → `503 UNAVAILABLE`: "experiencing high demand"; on retry `gemini-3.8-flash` answered in 12 s; the Hello LLM run took 24.8 s
- **Cause:** Google retires older models for new accounts, and free-tier requests to the newest models are served last when demand is high. The model list (29 models) shows models that exist, not which ones a new free key may use.
- **Solution:** Chose `gemini-3.8-flash` (Google's own recommendation in the 404 message) as the main model and `gemini-2.5-flash` as fallback, both in `config.py` (D-018).
- **Verification:** `scripts/hello_llm.py` got a correct reply from `gemini-3.8-flash` (exit code 0).
- **Lesson:** The Phase 1 LLM client must retry on 503 with waiting, fall back to the other model, and use timeouts. Test model availability with a real call, not the model list.
- **Status:** Fixed: retry + fallback built in Phase 1 (`research_agent/llm.py`, D-020); the speed problem continued in C-005, also fixed (models swapped, D-022).

## C-005: Main model `gemini-3.8-flash` is far too slow on the free tier
- **Date:** 2026-12-17
- **Phase / task:** Phase 1 — LLM client
- **Symptom:** A live example call took **363 s** and 4 attempts, finally answered by the fallback model. The live test took 197 s.
- **Cause (measured):** single calls with a 150 s timeout:
  - `gemini-3.8-flash`: 76.8 s OK; then 148.8 s → `504 DEADLINE_EXCEEDED` (Google gave up)
  - `gemini-2.5-flash`: 0.7 s and 1.1 s OK
  The main model is overloaded for free-tier users, so each attempt waited up to our 120 s timeout before failing. 3 attempts × ~120 s ≈ the 363 s we saw. The retry/fallback logic worked correctly; the model order makes it slow.
- **Solution so far:** `LLMResponse.failures` now records why each failed attempt failed, so slow calls can be diagnosed.
- **Fix (user approved, D-022):** swapped the models: main `gemini-2.5-flash`, fallback `gemini-3.8-flash`.
- **Verification:** offline tests 29 passed; live test 1.9 s (was 197 s); Hello LLM answered in 0.9 s on the first attempt (was 363 s, 4 attempts).
- **Lesson:** Measure real latency before choosing a model for an agent that makes dozens of calls; "newest" is not the same as "usable on the free tier".
- **Status:** Fixed

## C-006: Chinese pages would have been rejected as "no readable text" (caught in review)
- **Date:** 2026-12-17
- **Phase / task:** Phase 1 — skip non-English pages
- **Symptom:** Found while reviewing the first version of the language check, before running it: the word-count check (`len(text.split()) < 30`) ran first.
- **Cause:** Chinese and Japanese do not put spaces between words, so a long Chinese article splits into only a few "words" and would fail the 30-word check, giving the wrong reason ("No readable text") instead of "wrong language".
- **Solution:** Run the language check first (when there are at least 100 characters), then the word check.
- **Verification:** `test_chinese_page_is_not_mistaken_for_an_empty_page` passes; live, zh.wikipedia.org/wiki/DeepSeek is reported as "language 'zh', skipped".
- **Lesson:** "Words = text split on spaces" is an English-centric assumption. Character counts are a safer measure across languages.
- **Status:** Fixed

## C-007: Some pages have no text until JavaScript runs (e.g. Kaggle)
- **Date:** 2026-12-17
- **Phase / task:** Phase 2 — first full research run
- **Symptom:** `No readable text found (0 words): https://www.kaggle.com/discussions/general/561786`
- **Cause:** Some sites send an almost empty HTML page and fill in the content with JavaScript in the browser. Our fetcher downloads the HTML but does not run JavaScript, so there is no text to extract.
- **Solution:** None needed for now: the research loop records the failure and moves on to the next search result, so the question still got 3 pages. Running a headless browser would fix it but is slow and heavy.
- **Verification:** The run finished with 3 useful pages for that sub-question.
- **Lesson:** Design the loop to tolerate failing pages; there are always more results.
- **Status:** Accepted limitation

## C-008: The LLM said "enough information" too easily
- **Date:** 2026-12-17
- **Phase / task:** Phase 2 — letting the agent decide when it has enough information
- **Symptom:** Asked "How much did it cost to train DeepSeek R1?" with 1 page per round, the agent read one small blog with rough estimates ("$2–4.5 million") and decided `enough information` — even though the instructions said one weak source is not enough. In a full run, every question also stopped after the first round.
- **Cause:** LLMs lean towards saying "yes, done". The instruction said "Do not chase perfection", which pushed further that way, and the model gave its verdict (`enough`) before writing down what was missing.
- **Solution:** (1) A rule in code: a question needs at least `RESEARCH_MIN_SOURCES_PER_QUESTION` (2) sources; with fewer, the code overrides "enough" and searches again (using the LLM's query, or the question itself). (2) The JSON schema asks for `missing` *before* `enough`, so the model must list the gaps first. (3) Stricter wording: key facts that rest on one source, on estimates or on weak blogs are not enough; follow-up queries should look for stronger, official sources.
- **Verification:** Same question again: the agent wrote "the current source is an unofficial blog", searched `DeepSeek R1 technical report training cost`, and found the official figure — $294,000 for R1 according to the supplementary information of DeepSeek's Nature paper, plus $5.576M for the V3 base model. 4 new offline tests check the rule.
- **Lesson:** Put the rules that *must* hold in code; use the prompt for judgement. And make the model reason (list gaps) before it decides.
- **Status:** Fixed

## C-009: The reflection step did not know today's date
- **Date:** 2026-12-17
- **Phase / task:** Phase 2 — judging source quality (seen in a full live run)
- **Symptom:** While researching DeepSeek's releases, the reflection said the notes were not enough because "the dates and milestones extend into 2026 which implies future or speculative projections" — but today is 2026-12-17.
- **Cause:** An LLM only knows the world up to its training data. The planner's prompt included today's date (D-027), but the reflection prompt did not, so the model treated recent events as "future" claims.
- **Solution:** `build_reflection_prompt` now starts with "Today's date is …". `Researcher(today=...)` lets tests pass a fixed date (like the planner).
- **Verification:** New offline test checks the date is the first line of the reflection request. Not yet re-run in a full live run (the fix is one line of prompt text).
- **Lesson:** Every prompt that asks the LLM to judge time ("recent", "future", "outdated") needs today's date.
- **Status:** Fixed

## C-010: Source ratings were fooled by surface signals
- **Date:** 2026-12-17
- **Phase / task:** Phase 2 — judging source quality
- **Symptom:** In a full run, a community GitHub repository called `awesome-deepseekharness/deepseek-official-tracker` was rated "official, high" for one page and "blog, low" for another page of the same repository. A content site was rated "news, high" with the reason that it "provides a detailed and structured chronological overview".
- **Cause:** The LLM judged by surface signals: the word "official" in a name, and how detailed a page looks. Nothing in the instructions said what "official" really means, or that detail is not reliability.
- **Solution:** Three rules added to the note-taking instructions: "official" means published by the organisation itself on its own site or accounts (a page that only calls itself official, or a fan/clone/tracker site, is not); length and detail are not evidence of reliability; pages from the same website get the same rating.
- **Verification:** Re-rated the same pages (fresh download, one Gemini call each, no searches): the "official" tracker → reference/low ("an unofficial community tracker repository"); the two content sites → blog/medium; the Medium post stayed low (control); Wikipedia → reference/medium, which matches the rules.
- **Lesson:** LLM ratings are judgements, not facts. Define every category precisely, check real outputs one by one, and treat ratings as hints (one unknown site was still rated "high" and could not be verified).
- **Status:** Improved (accepted limitation: ratings remain LLM judgements)

## C-011: Bot-check pages cost an LLM call
- **Date:** 2026-12-17
- **Phase / task:** Phase 2 — logging (found by reading the first run log); fixed in the next task
- **Symptom:** The log showed `read HTML 46 words: Client Challenge` for a Scribd link, followed by a note-taking call that failed twice with 503 and then returned "not relevant" — about 8 seconds and one LLM call for nothing.
- **Cause:** Some sites answer automated downloads with a short "are you a robot?" page (e.g. "Client Challenge", Cloudflare's "Just a moment..."). It is valid HTML with more than `FETCH_MIN_WORDS` (30) words, so the fetcher accepted it as a page.
- **Solution:** `is_bot_check_page()` in `fetch.py` (D-033): a known bot-check title (exact match, lowercase), or a robot-check phrase ("verify you are human", "checking your browser", ...) on a page shorter than `FETCH_BOT_CHECK_MAX_WORDS` (300). The fetcher raises `FetchError` before any LLM call. A surprise along the way: trafilatura shortens titles by cutting off the site name after " | ", so Cloudflare's "Attention Required! | Cloudflare" arrives as "Attention Required!" — a first test failed, and the short form was added to the list.
- **Verification:** 12 new offline tests, including a long article about CAPTCHAs that must be kept and titles like "Access denied: why Italy blocked DeepSeek" that must not match. Live: the same Scribd URL is now skipped ("Bot-check page ('Client Challenge')"), while Wikipedia, Sebastian Raschka (155 words), Reuters via Yahoo, a 244-word glossary page and Emergent Mind are all kept.
- **Lesson:** Read the logs of real runs: they show waste that tests with fake pages never will. And check what a library does to your data (here: titles) before matching on it.
- **Status:** Fixed

## C-012: The same page counted as several sources (URL #fragments)
- **Date:** 2026-12-17
- **Phase / task:** Phase 2 — test on 3 sample topics ("What's new in Python 3.14?")
- **Symptom:** The source list had `docs.python.org/3/whatsnew/3.14.html`, the same URL with `#removed`, and the same URL with `#:~:text=The%20biggest%20changes...` as three separate sources.
- **Cause:** Search results sometimes link to a spot *inside* a page. The part after `#` (the "fragment") is only used by the browser to scroll; it is never sent to the server, so all three are the same page. We compared full URLs, so the agent downloaded the page again, took notes again, and — worse — one page could satisfy the "2 trusted sources" rule on its own.
- **Solution:** `page_address(url)` in `fetch.py` removes the fragment (`urllib.parse.urldefrag`). The fetcher uses it for `url` and `final_url`, and the research loop uses it before checking which pages it already has. Query strings (`?id=7`) are kept — they can change the page.
- **Verification:** 3 new offline tests (one with the exact Python-docs case). Live: fetching `.../3.14.html#:~:text=...` now gives `url` and `final_url` without the fragment.
- **Lesson:** "Same URL text" is not the same as "same page". Normalise before comparing. (A web.archive.org copy of the same page is still counted separately — it is a different address, and rare.)
- **Status:** Fixed

## C-013: The fallback model is out of quota when the main model is busy
- **Date:** 2026-12-17
- **Phase / task:** Phase 2 — found while testing on 3 topics; fixed in the next task
- **Symptom:** 6 pages lost across the 3 runs with `notes failed ...: All models failed`. The logs show gemini-2.5-flash failing with `503 UNAVAILABLE` (12, 13 and 33 failed tries in the three runs) and then gemini-3.8-flash failing with `429 RESOURCE_EXHAUSTED` (and once 503/504).
- **Cause:** Two things. (1) The free main model's busy spells were longer than our retry waits (2 s, then 4 s) — but short: after 5 of the 6 lost calls, the next call succeeded within 1–8 s (measured from the log timestamps). (2) The fallback's 429 said: "Generate content requests per day limit exceeded on Free Tier ... limit: 20, model: gemini-3.8-flash ... Please retry in 18h37m" — a **daily** limit of 20 requests, already used up. Every lost call wasted 3 tries plus waits on it.
- **Solution (D-034):** In `LLMClient`: read the retry delay from a 429 (`RetryInfo` in the error details); if it is longer than 60 s, mark the model as out of quota until then and skip it at once, in this and later calls; if it is short, wait as told and retry. If every model failed with temporary errors, wait 20 s (`LLM_COOLDOWN_SECONDS`) and go through the models once more (`LLM_PASSES = 2`). If every model is out of quota, raise `LLMQuotaError` (a kind of `LLMError`); the researcher then stops calling the LLM *and* stops searching for the rest of the run, keeping what it found. The research script now also handles an LLM error during planning (it used to crash with a traceback).
- **Verification:** 10 new offline tests with a fake busy Gemini and a fake clock (rescued on the second pass; still a clear error if busy on both passes; daily quota → fallback tried once and skipped in later calls; short rate limit → wait as told; all models out → `LLMQuotaError` with no further requests; model used again after its quota resets; the researcher stops searching once the quota is gone). Live: a call to the exhausted gemini-3.8-flash now fails after 0.6 s with "skipping it for 18h 34m", a second call sends no request at all, and the live LLM and planner tests pass. The second-pass rescue could not be forced live (Gemini is not busy on demand).
- **Lesson:** Read the full error, not only its code: "429" can mean "wait a few seconds" or "come back tomorrow", and the two need opposite handling. And measure before choosing waits — the logs showed busy spells are short.
- **Status:** Fixed

## C-014: The LLM invented a reason for a contradiction
- **Date:** 2026-12-17
- **Phase / task:** Phase 3 — detect contradictions between sources
- **Symptom:** On the intermittent-fasting run, the agent correctly flagged that one source gives a 91% higher risk of cardiovascular death for eating windows under 8 hours and two others give 135%. As the "possible reason" it wrote: "the 135% figure comes from a subsequent study analysis of a larger dataset". No note says that (checked against all notes of the run).
- **Cause:** The prompt allowed an explanation "only if the notes suggest one" and gave an example. That is a soft rule: the LLM filled the field with a plausible-sounding guess. The code checks the *sources* of every claim, but it cannot check free text.
- **Solution:** Stricter rule: the explanation must be a reason a note itself states (quoted or closely paraphrased); otherwise it MUST be empty — "never guess one". The script now prints it as "reason given in the notes (not checked)", so a reader knows it is unverified.
- **Verification:** Re-ran the same run twice: no invented explanation (the contradiction was shown without a reason). A test checks the rule is in the prompt. This is a prompt rule, so it lowers the risk but cannot guarantee it.
- **Lesson:** Every free-text field an LLM fills is a place it can make things up. Ask only for what can be checked, or label what can't.
- **Status:** Improved (cannot be fully guaranteed)

## C-015: "More precise" was flagged as a contradiction
- **Date:** 2026-12-17
- **Phase / task:** Phase 3 — Markdown report (first full report on the DeepSeek run)
- **Symptom:** The report showed two "Sources disagree" boxes that are not disagreements: "DeepSeek was spun off on July 17, 2023" vs "founded in July 2023", and High-Flyer "co-founded in 2015" vs "in June 2015".
- **Cause:** The prompt said "extra detail in one source" is not a contradiction, but the LLM did not apply that to dates: a more precise date looked like a different one.
- **Solution:** Added an explicit rule with examples: one version just being more precise ("2015" vs "June 2015", "July 2023" vs "July 17, 2023", "China" vs "Hangzhou, China") is not a contradiction — both can be true.
- **Verification:** Re-ran the same section twice: no contradictions flagged (6 and 7 key points). A test checks the rule is in the prompt. Like C-014, this is a prompt rule: it lowers the risk, it doesn't guarantee it.
- **Lesson:** General rules ("extra detail") are applied unevenly by an LLM; concrete examples of the exact mistake work better. Reading the real output is how we found it.
- **Status:** Improved

## C-016: The main model said "quota used up for 17 hours", then answered 3 minutes later
- **Date:** 2026-12-17
- **Phase / task:** Phase 3 — saving reports (live check)
- **Symptom:** While writing the Python 3.14 report, gemini-2.5-flash answered `429 RESOURCE_EXHAUSTED` with a retry delay of about 17h 41m; the fallback said the same. The client (D-034) marked both models out of quota, so 2 of 4 sections and the summary were not written (the report was still saved, saying so). About 3 minutes later a direct test call to gemini-2.5-flash worked normally.
- **Cause:** Found with the new logging, on the next 429 (same day, 19:59): `LLM gemini-2.5-flash quota details: GenerateRequestsPerDayPerProjectPerModel-FreeTier (limit 500, model gemini-3.5-flash-lite); retry delay: 17h 30m`. So our main model's free tier is a **daily limit of 500 requests**, counted under the name gemini-3.5-flash-lite, and it was used up after a day of development (about 190 logged successful calls, plus failed tries, which may also count, and unlogged test calls). Both models reset at the same time (midnight Pacific), which is why their delays matched. Still unexplained: why one call succeeded 3 minutes after the first refusal — most likely Google's counter is not exact at the limit.
- **Solution (so far):** Every 429 is now logged with the quota Google names (from the error's QuotaFailure details: quota id, limit, model) and the retry delay, e.g. `LLM gemini-3.8-flash quota details: GenerateRequestsPerDayPerProjectPerModel-FreeTier (limit 20, model gemini-3.8-flash); retry delay: 17h 35m`. `LLMClient.out_of_quota()` tells callers when every model is out, and the report writer then skips its 30 s retry waits (they can't help). The skip-for-hours logic itself (D-034) is unchanged until the logs show what really happened.
- **Verification:** 5 new offline tests (quota details read from a real-shaped error, several violations and missing fields, the log line, `out_of_quota()`, no retry waits in the report when the quota is gone). Live: a call to the exhausted gemini-3.8-flash logs the line above.
- **Lesson:** Log enough to explain a failure *the first time it happens*. "429" alone wasn't enough (see also C-013).
- **Seen again 2026-12-18 (live checks):** two 429s named `GenerateRequestsPerMinutePerProjectPerModel-FreeTier (limit 15)`: a **per-minute** limit of 15 requests, with a retry delay of 8–12 s. Both calls were retried and succeeded, as D-034 intends.
- **Status:** Explained (daily limit of 500); the logic of D-034 was right

## C-017: Chunks sized in words were too long for the embedding model
- **Date:** 2026-12-17
- **Symptom:** The first chunker cut pages into pieces of at most 180 words, assuming ~190 English words fit in the embedding model's 256-token window. Counting the real chunks of 4 pages (Wikipedia DeepSeek, the R1 paper, Python 3.14 "What's new", Wikipedia mRNA vaccine) with the model's own tokenizer: **223 of 302 chunks (74%) were longer than 256 tokens**, up to 864. The model would silently ignore everything past token 256, so the end of most chunks could never be found by a search.
- **Cause:** A wrong rule of thumb. On these real pages a word is **~1.8 tokens** on average, not ~1.3: the tokenizer splits technical words, numbers, citation marks like "[18]" and code into several pieces ("DeepSeek" → "deep", "##see", "##k").
- **Solution:** Measure in the model's tokens, not words. `chunk_text` takes a `length` function; by default `model_token_counter()`, which counts tokens with the embedding model's tokenizer (loaded once). Limits: 250 tokens per chunk (256 minus 2 special tokens, minus a small margin), 50 tokens overlap. Tests pass a simple word counter to stay fast and offline.
- **Verification:** Same 4 pages: 377 chunks, **largest 252 tokens including the 2 special tokens, 0 over 256**; each chunk's computed size equals the tokenizer's count of the finished chunk exactly. New test: the same text is cut differently with a different `length` function.
- **Lesson:** Check a limit with the tool that enforces it (here the model's tokenizer), not with an estimate. Same lesson as C-003 and the trafilatura title surprise (D-033).
- **Status:** Fixed

## C-018: ChromaDB silently drops all metadata of an item if one value is None
- **Date:** 2026-12-17
- **Symptom:** While checking the ChromaDB API before writing the knowledge base, an item stored with metadata `{"date": None}` came back with metadata `None`: not just the date, **every label of that item was gone**, with no error. Many of our pages have no published date (`published_date=None`), so their notes and chunks would have lost their URL, type and reliability, and could no longer be filtered or cited.
- **Cause:** ChromaDB 1.5.9 metadata values must be strings, numbers or booleans; a `None` value makes it drop the item's metadata instead of raising an error.
- **Solution:** `clean_metadata()` in `research_agent/knowledge/store.py` replaces every `None` with `""` before storing.
- **Verification:** A test stores a note from a page without a date and reads it back: all labels present, `published_date == ""`. Found before any real data was stored.
- **Lesson:** Try a new library's API with edge cases (empty, missing, None) before building on it; "silently drops" problems are the hardest to notice later.
- **Status:** Fixed

## C-019: Retrieval mixes up DeepSeek V3 and R1
- **Date:** 2026-12-17
- **Symptom:** First live test of `KnowledgeBase.search`: "How much did it cost to train DeepSeek **V3**?" returned three notes about **R1**'s training cost as the top 3 (0.83, 0.77, 0.74). The two notes that answer it ("DeepSeek-V3 … cost an estimated $5.576M") came only 7th and 8th (0.72, 0.71) — just inside the top 8.
- **Cause:** The same as found in D-045: embeddings capture topic and wording, and "V3" vs "R1" changes them very little (two notes differing only in the model name scored 0.978). The R1 notes are otherwise very close to the question ("cost … to train DeepSeek").
- **Solution:** A bonus for results containing the question's key terms (names and numbers such as "V3", D-048): score = similarity + 0.15 × (share of the question's key terms in the text). Fetching 3 × k candidates first lets lower results move up.
- **Verification:** On the 23-question set the V3 training-cost question moved from place **5 to 2**; overall MRR 0.72 → 0.76, hit@3 74% → 83%. Still 2nd, not 1st: a note mentioning "V3 and R1" ranks above it.
- **Lesson:** Meaning-based search is weak exactly where names or numbers make the difference; test retrieval with such questions on purpose.
- **Status:** Improved (not solved: 2nd place in retrieval). What matters for the user is fine: in the answer evaluation (D-073) the V3 cost question was answered correctly, with $5.576M and not R1's figure, in both full runs.

## C-020: Long general chunks crowd out a short, specific note
- **Date:** 2026-12-17
- **Symptom:** After adding 2,318 chunks of the 8 older runs, "Which companies made the mRNA COVID vaccines?" no longer found its answer in the top 8 (it was 1st with notes only). The top 8 were all chunks: history and introduction paragraphs and reference lists of academic pages ("Hum. Vaccines I…", "Available online: https://www.ema…"), scoring 0.78–0.82. The answer, a short note "Moderna and Pfizer-BioNTech created vaccines…", scored only 0.58.
- **Cause:** A chunk about mRNA vaccines in general (or a list of mRNA-vaccine paper titles) shares many words and the whole topic with the question; a one-line note naming the companies shares fewer. Embeddings reward topical closeness, not "contains the answer". A rough check found 32 of 2,318 chunks that look like reference lists (19 of them from the fasting run).
- **Solution:** Keep 2 of the 8 places for notes (D-050): search also asks ChromaDB for the best notes separately (they rarely make the 24 candidates among 2,318 chunks), and if fewer than 2 notes were picked, the best unshown notes replace the lowest-ranked chunks — never more than k results. Leaving out reference-list chunks was also measured (simulated): it changed nothing, so it was not built.
- **Verification:** 23 known questions: hit@8 96% → **100%**, MRR 0.80, no question worse; the vaccine-makers note is back, at place **8** (just inside). 1 note place changed nothing; 3 or 4 pushed the LNP chunk out. A bug found by an old test: with k=1 the first version returned 2 results — fixed, with tests that k is never exceeded.
- **Lesson:** More data isn't automatically better retrieval: measure after adding it (overall it helped here — MRR 0.76 → 0.80 — but one question was lost).
- **Status:** Fixed (answer at place 8 — only just)

## C-021: Code names in reports turn into bold text (`__annotate__` → **annotate**)
- **Date:** 2026-12-18
- **Symptom:** In the React report view, the Python 3.14 report shows "available through an **annotate** attribute". The report file says `__annotate__`.
- **Cause:** In Markdown, `__text__` means bold. The report writer (`render_markdown`, D-038) puts facts into Markdown as they are, without escaping Markdown's special characters (`_`, `*`, `` ` ``). This affects every Markdown viewer (VS Code's preview too), not only the React app. Found while testing the report view.
- **Solution:** `escape_markdown()` in `report/writer.py` puts a backslash before Markdown's special characters (`\ ` * _ [ ] < > ~`) in every text that came from the web or the AI: topic, summary, questions, key points, contradictions and their reasons, open questions, source titles. The agent's own formatting (headings, `[[n]](#source-n)` citations, the `<a id>` anchors, the italic notes) is left as Markdown. Ordinary punctuation (`-`, `.`, `$`, `%`) is not escaped, so the file stays readable. It also means a `<script>` in a fact is shown as text even in Markdown viewers without a sanitizer.
- **Verification:** 3 Python tests (escaping, every report part, source titles); a Vitest test renders the real Python 3.14 sentence, escaped by `escape_markdown()`, and the page shows `__annotate__` exactly, with no bold, and `<script>` as text. 424 Python and 11 frontend tests pass. Reports already saved keep the old text until written again (`.\agent show 3 --write`, after the Gemini quota reset).
- **Lesson:** Text going into a format (Markdown, HTML, SQL…) must be escaped for that format, just like text from a web request must be checked before it becomes a file path.
- **Status:** Fixed (new reports). Live-checked 2026-12-18: the rewritten Python 3.14 report stores `\_\_annotate\_\_`, shown as `__annotate__`.

## C-022: Answers say "According to one source" but cite several
- **Date:** 2026-12-18
- **Symptom:** In the live checks, the Eiffel Tower answer said *"According to one source, the Eiffel Tower was built between 1887 and 1889… [1][2][3]"*: one source in words, three in the citations. The B cells answer had the same pattern ("According to one source… [1]" is fine, but "According to some sources… [3][4]" mixes counts too).
- **Cause:** The Q&A prompt (D-051) asks Gemini to word claims from weak sources carefully ("According to…"). Gemini picks the wording; code only checks the citation numbers, not whether the words match them.
- **Solution:** `match_source_count(text, n)` in `report/wording.py` (D-072) rewrites "according to [the] [one/some/several/other…] [low/medium/high reliability] source(s)" to the real number of cited sources ("According to three sources, …"), in every answer sentence and report key point. "According to another source" is kept when exactly one source is cited. The rest of the sentence is untouched.
- **A first attempt failed:** asking for the right count in the prompt made Gemini write *"According to low reliability sources, … [1]…[9]"* (9 sources with mixed ratings, including the official site) and *"According to medium reliability sources, … [8]"* (one source, plural). It did the same once more with the original prompt, so the reliability word is also replaced by the true count. The prompt is back to its original wording.
- **Verification:** 5 tests on the real sentences (`tests/test_wording.py`), plus one each for answers and key points; 438 tests pass. Live: Eiffel Tower → "According to three sources, … [1][2][3]"; B cells → "one source … [1]", "two sources … [2][3]", "three sources … [3][4][5]", "another source" with one citation.
- **Lesson:** When a fact can be computed (how many sources are cited), let code write it; a prompt rule only makes the right words likelier.
- **Status:** Fixed

## C-023: Hugging Face messages appear in the command line's output
- **Date:** 2026-12-18
- **Symptom:** During the live checks, `.\agent ask` and `.\agent research` printed lines from the embedding library between the agent's own lines: *"Warning: You are sending unauthenticated requests to the HF Hub…"*, *"Loading weights: 100%…"*, and with offline mode *"Could not reach the Hub…"*.
- **Cause:** sentence-transformers checks the Hugging Face website for a newer model version each time it loads, and prints a progress bar. The model is already downloaded, so neither is needed.
- **Solution:** `load_local_first()` in `knowledge/chunking.py` loads the embedding model and its tokenizer with `local_files_only=True`, so there is no website check (and no warning). Only if the model isn't downloaded yet does it download it, once. `quiet_model_library()` turns off the libraries' progress bars and notices. The agent's own log still says "loading embedding model …".
- **Verification:** a test checks both paths (local copy found → no download; missing → downloaded once). Live, without any environment setting: `.\agent ask "…"` prints only the agent's lines (log file, question, answer, sources).
- **Status:** Fixed

## C-024: "Unanswerable" test questions that the research could answer
- **Date:** 2026-12-18
- **Symptom:** In the first answer evaluation, the agent "failed" a near-topic question: asked "How much did it cost to train GPT-4?", it answered *"According to one source, … approximately $100 million plus."* The replacement question, "How many employees does DeepSeek have?", failed the same way: *"approximately 270 researchers and engineers"*.
- **Cause:** Both answers were right: the saved DeepSeek research has a note comparing R1's cost with "an estimated $100 million plus for GPT-4", and a note about "approximately 270 researchers and engineers". The mistake was mine: I had checked the passages by searching for a few keywords ("employee", "staff"), not by reading them.
- **Solution:** a question is only labelled unanswerable after reading **every** passage the agent would see (`.\agent ask "…" --passages`, free). The third candidate, "What was DeepSeek's revenue in 2025?", passed that check: the passages mention a valuation and funding rounds, but no revenue. That also makes it a fair trap, and the agent answered "I don't know".
- **Lesson:** An evaluation set can be wrong too. When the agent "fails", check the test before the agent.
- **Status:** Fixed

## C-025: A research run's cost missed calls made in its first second
- **Date:** 2026-12-18
- **Symptom:** A new test of the cost of a run (Phase 7, D-074) counted 0 Gemini calls although one had been recorded at the start of the run.
- **Cause:** The usage ledger stores times to the whole second (`09:01:13`), but the run's start time had microseconds (`09:01:13.4`). A call in the run's first second looked *earlier* than the start, so it was left out.
- **Solution:** Compare whole seconds: the start time is rounded down before comparing (`UsageLedger.between`).
- **Verification:** The test passes; a live 2×2 research reported 16 Gemini calls, the same as its log, purpose by purpose.
- **Lesson:** When comparing times stored with different precision, round both to the coarser one.
- **Status:** Fixed

## C-026: The website asked for more sub-questions than the server allowed
- **Date:** 2026-12-18
- **Symptom:** Found while testing `settings.toml` (D-076) in the browser: with `questions = 2`, the website's form still offered (and by default sent) 5 sub-questions and 3 pages; the server, which allows at most the configured number, would refuse the research with a 422 error.
- **Cause:** The website had the limits written into its own code (`MAX_QUESTIONS = 5`, `MAX_PAGES = 3`), copied from `config.py` when it was built. Once the limits could change, the two copies disagreed.
- **Solution:** `/api/health` now sends `max_questions` and `max_pages`; the form uses them (and its old numbers only until the server has answered).
- **Verification:** In the browser with 2 and 2 in `settings.toml`: the form offered 1–2 of each, and the quota estimate followed.
- **Lesson:** A number written down in two places will one day disagree. Let one side ask the other.
- **Status:** Fixed

## C-027: The first question after starting takes about 30 seconds
- **Date:** 2026-12-18
- **Symptom:** The first `.\agent ask` (or the first question after `.\agent serve` starts) waits about 30 seconds before searching; later questions take a fraction of a second. Noticed again while checking error messages: the log showed 28 s between choosing "answer" and loading the embedding model.
- **Cause (measured):** `import sentence_transformers` alone took **26.4 s** on this laptop: it loads PyTorch and many other libraries. Opening the knowledge base took 6.0 s, loading the model 2.7 s; a search after that takes 0.27 s.
- **Cause, measured more closely:** it was slow on every start, not only the first after a reboot (two runs in a row: 27 s and 26 s). PyTorch took 7–9 s, `transformers` 6 s, and sentence-transformers' own extras 11 s (training tools, quantisation, scikit-learn), none of which the agent uses: it only turns text into vectors.
- **Solution (the user chose ONNX Runtime, D-078):** run the **same model** with ONNX Runtime and the `tokenizers` library, both already installed because ChromaDB uses them. The model's authors publish an ONNX copy of it (`onnx/model.onnx`, 90.4 MB, downloaded once). New module `research_agent/knowledge/local_model.py` does the four steps sentence-transformers did for us: tokenize, run the model, average the token vectors (mean pooling), scale to length 1. Token counting for chunks (C-017) uses the same tokenizer file.
- **Verification:**
  - **Same vectors:** all 4,744 texts in the knowledge base embedded again with ONNX: similarity to the stored (PyTorch) vector 1.000000 for every one, so nothing had to be re-embedded. Token counts: identical for all 4,744 texts.
  - **Same retrieval:** the 23-question evaluation gives exactly the same numbers with ONNX and with PyTorch (hit@1 74%, hit@8 100%, MRR 0.80).
  - **Faster:** `.\agent ask "Who founded DeepSeek?" --passages` took 24.0 s and 22.6 s before, **7.2 s and 6.4 s** after; a full answer with Gemini 9.8 s. Embedding 600 texts: 10.7 s with ONNX vs 12.7 s with PyTorch.
  - A live test checks that answering a question no longer imports `torch` at all. 501 tests pass.
  - Afterwards PyTorch and sentence-transformers were removed altogether (D-079): the environment went from 1.6 GB to 515 MB.
- **Lesson:** measure *what* is slow before choosing a fix. Here the model was fast (2.7 s); the library around it was the slow part.
- **Status:** Fixed


## C-028: A new test file was silently ignored by git
- **Date:** 2026-12-18
- **Symptom:** After saving `tests/data/embedding_reference.json` (D-079), `git status` did not list it as a new file.
- **Cause:** `.gitignore` had the rule `data/`, meant for the project's runtime folder (knowledge base, pages, runs). Without a leading `/`, a rule matches a folder of that name **anywhere**, so `tests/data/` was hidden too. Committed like that, a fresh copy of the project would have lacked the file, and its tests would fail.
- **Solution:** the rule is now `/data/` (only the root folder). A first try put a comment on the same line, which git does not allow: the whole line became the pattern, and the real `data/` folder showed up as untracked for a moment. Caught by `git status` before committing; the comment now has its own line.
- **Verification:** `git check-ignore` reports `data/usage.jsonl` ignored and `tests/data/embedding_reference.json` not ignored; nothing from `data/` is in the commit.
- **Lesson:** read `git status` after adding files and after changing `.gitignore`: an ignore rule fails silently in both directions.
- **Status:** Fixed

## C-029: A kept passage could still cite a page of the deleted research
- **Date:** 2026-12-18 (task 9b.2)
- **Symptom:** a delete test: after deleting "Coffee", one passage was kept (correctly: "Tea" had a page with exactly the same text), but it still showed coffee.com as its source and Coffee's page title. Ask would have cited a page from a research you had deleted.
- **Cause:** an exact copy is stored once, under the URL of the first page it was found on, with the other pages in `other_urls` (D-045). Keeping the item kept its first URL too.
- **Solution:** a kept item drops every page only the deleted research read from its URL list, puts a page a remaining research read first (that becomes the cited source) and takes that page's title (`_without_run` in `store.py`).
- **Verified:** tests for a shared exact note and for shared pages check the kept item's URL, title, run and topic.
- **Status:** Fixed. (The test data had hidden it at first: the test helper gave every page identical text, so everything was "shared". The delete tests now give each page its own text.)

## C-030: The website's dev server kept an empty copy of a new file
- **Date:** 2026-12-18 (task 9c.1)
- **Symptom:** after the countdown was added, your website on port 5173 showed a blank page; the browser console said the module `useNow.ts` "does not provide an export named 'useNow'", although the file on disk was correct and `npm run build` worked.
- **Cause:** the file had been rewritten with a shell command that first empties the file and then writes it. Vite's file watcher noticed the change while the file was still empty, served that empty version, and on Windows missed the second write.
- **Solution:** rewrite the file once more (copy and move it back), so the watcher sees a complete file; then reload the page.
- **Verified:** Vite then served the real code and the page showed all 15 researches again; the leftover console errors were from the earlier page load.
- **Status:** Fixed. If your website ever shows a blank page after files change, reload it; if that doesn't help, restart `npm run dev`.

## C-031: One stuck page holds up its whole sub-question
- **Symptom:** the first real run with pages read at the same time (2 sub-questions × 3 pages, 2026-12-18 22:46, a sandbox) took **567 s**, slower per question than the 474 s, 4-question run of one-at-a-time research.
- **Cause:** not the parallel code: the pages did overlap, and no per-minute limit was hit. Google was very busy (19 failed tries, mostly "503 UNAVAILABLE"). Two note calls got stuck: one fell back to the slower second model and took **120 s**; one took **297 s** (7 tries, two of them 2-minute timeouts on the fallback model). Every other note call took 1–13 s. With pages read at the same time, a sub-question's reflection waits for **all** of its pages, so the one stuck page held up the whole question. One at a time, the same stuck call would have cost the same ~5 minutes, so it was no faster that way either.
- **What it shows:** reading at the same time can't hide a single call that takes minutes. Possible fixes: a time limit per page (give up on that page, keep the others), or a shorter timeout for the fallback model.
- **Solution (D-089, the user's choice):** each page's note-taking gets 60 s in total, all tries included; a page that runs out of time is skipped and its question carries on with its other pages.
- **Verified:** with a fake Gemini that gets stuck and a fake clock: a try only gets the time that is left, no wait runs past the deadline, the slow fallback model gets only the remaining seconds, and the researcher keeps the other pages. Not yet seen on a real stuck page; the before/after comparison will show it.
- **Status:** Fixed in code (2026-12-19); to be confirmed on real runs.

## C-032: Google's daily limit ran out while our count said 193 of 500
- **Symptom:** the before/after comparison (2026-12-19 01:19 IST) stopped after a few pages in both runs: "The free Gemini quota is used up for every model". Google's 429 named the daily limit (`GenerateRequestsPerDayPerProjectPerModel-FreeTier`, limit 500 for the main model and 20 for the fallback, resetting in 12 h), while `.\agent usage` said only 193 of 500 calls were used.
- **Cause (most likely, not proven):** our usage ledger records only **successful** calls (D-074), but Google counts **requests**. Every failed try ("503 busy", timeouts, 429s) is a request too, and the logs since the day before hold 184 failed tries. The last two days were very busy at Google, so many tries failed. Pages read at the same time may add to it: three requests at once meet a busy Gemini three times.
- **What it means:** `check_quota` can let a research start that will run out half-way, and "left today" is too high on busy days.
- **Solution (2026-12-19, the user's OK):** the LLM client now records every failed try in the ledger (`"failed": "503 UNAVAILABLE"`), except a try that never reached Google (no connection). `Usage` counts them apart (`failed_tries`, no tokens) and `gemini_requests` = answered calls + failed tries; the quota check and `.\agent usage` use requests.
- **Verified:** 3 new tests (failed tries counted apart; they use up the daily quota; the client records a 503 and a timeout but not a missing connection). 603 tests pass, 3 runs in a row. Failed tries from before the fix are not in the ledger, so today's count is still too low until the reset.
- **Status:** Fixed. Still not counted: calls made outside this program, and whether Google counts every kind of failure isn't documented; this is our best reading of its behaviour.

## C-033: Reading pages at the same time wasn't faster on a fast day
- **Symptom:** the before/after comparison (2026-12-19 14:01 IST, one plan researched both ways) took 175 s one page at a time and 190 s three at a time. D-088 expected about 8 → 5 minutes.
- **Cause:** that afternoon Gemini answered a note call in **~1 s** (two days earlier: ~11 s). At that speed even one-at-a-time research sends close to 15 requests a minute, the free tier's limit, so there was no room to send more. In the parallel run, **19 of its 21 waits** were our own limiter keeping under 15 a minute. The research stage was only a little faster (134 s vs 143 s); the rest of the difference was the knowledge-base step (48 s vs 21 s), which isn't parallel code and varies with the laptop's load.
- **What it shows:** parallel work helps only when Gemini is slow (then a minute holds few requests); when it is fast, Google's per-minute limit is the ceiling for any design. Two days of measuring gave both kinds of day.
- **Status:** Recorded, not a bug. Parallel reading is kept (same quality, a 60 s limit per page, and it should help on slow days). A comparison on a slow day hasn't been done.

## C-034: Opening the phone sidebar didn't move the keyboard focus into it
- **Symptom:** in the browser check of the ☰ panel (9e), opening it left the focus on the page behind it, although the code asks the close button for the focus.
- **Cause:** the panel's `visibility` was animated together with its slide. At the start of a transition the value is still the old one, `hidden`, and the browser refuses to focus an element inside a hidden one.
- **Solution:** only closing animates the visibility (the panel turns hidden after it has slid away); opening switches it to visible at once (`transition-[translate]` while open, `transition-[translate,visibility]` while closed).
- **Verified:** in the browser, opening puts the focus on "Close the sidebar", Escape puts it back on ☰, and Tab skips the closed panel. A second oddity in the same check was not a bug: while the browser pane is hidden it draws no frames, so the slide-out never finished until a screenshot forced one.

## C-035: Keyboard users had to pass every saved research to reach the input box
- **Symptom:** in the final 9e check, Tab from the top of the page went through the collapse button, New research, and then two stops for each of the 15 saved researches, about 33 presses before the input box.
- **Cause:** the new layout puts the full-height sidebar first in the page, and a long list in it.
- **Solution:** a "Skip to the main area" link as the very first Tab stop, hidden until it has the focus (`sr-only focus:not-sr-only`); it jumps to `<main id="main" tabIndex={-1}>`, so the next Tab is the input box.
- **Verified:** in the browser: Tab shows the link at the top left, Enter, then Tab reaches the topic box, Research, Ask, Sub-questions, Pages.

## C-036: A test saved its made-up research into the real data folder
- **Symptom:** while building per-user folders (9d), `test_research_then_read_then_ask` failed, and 5 made-up run files ("Is coffee healthy?") plus 2 page files (`site0.com`, `site1.com`, text "Full text.") appeared in the real `data/runs/` and `data/pages/`.
- **Cause:** `research_and_report` now passes folders on to `research_topic`, and I wrote `runs_dir=runs_dir or config.RUNS_DIR`. That always passed the real folder, which overrode the temporary folder the test had set as `research_topic`'s default. The tests' settings fixture didn't cover `RUNS_DIR`, `PAGES_DIR` or `REPORTS_DIR`, so nothing stopped it.
- **Solution:** only folders that were actually given are passed on (`research_and_report`, `save_report`). A safety net in `tests/conftest.py` now points `RUNS_DIR`, `PAGES_DIR`, `REPORTS_DIR`, `USERS_DATA_DIR` and `KNOWLEDGE_DIR` at each test's temporary folder. The 7 stray files were checked (topic, URLs and text all the test's own) and removed; the 15 real runs were untouched.
- **Verified:** after the fix, a marker file was made before each full test run, and no file in `data/` or `reports/` is newer than it (670 tests).

## C-037: A test put its made-up backup in the real data folder
- **Symptom:** the first run of the new `tests/test_claim.py` failed 6 tests with "the backup folder ...\data\backup-before-accounts already has files", and that real folder held 7 made-up files (Frogs, Toads, their pages and a library.json).
- **Cause:** the new setting `CLAIM_BACKUP_DIR` wasn't in the tests' safety net in `conftest.py` (made for C-036), so the first test moved its made-up research into the real backup folder; every later test then found it full. The same kind of slip as C-036: a new folder setting that the net didn't know about.
- **Solution:** the 7 files were checked (all the test's own) and removed with the empty folders; `CLAIM_BACKUP_DIR` is now redirected; and a new test, `tests/test_test_safety.py`, fails whenever any path setting inside `data/` or `reports/` isn't redirected for tests (or knowingly listed as left alone), so a third new setting can't slip through.
- **Verified:** the real 15 runs, 251 pages and 12 reports were counted before and after; with a marker file made before the run, no file in `data/` or `reports/` changed during the full test run (683 tests).

## C-038: A short last chat message stayed hidden behind the input box
- **Symptom:** in the daily-limit check, the fourth question's refusal ("You have used today's 3 questions…") was on the page but couldn't be seen: the sticky input box covered it, and the chat didn't scroll.
- **Cause:** the chat scrolled with `scrollIntoView({block: 'end'})` on a marker after the last message. The marker was already inside the window, just behind the sticky input box, so the browser saw nothing to scroll. Any short last message could hide this way (the layout redesign, 9e, made the box sticky).
- **Solution:** scroll the page to its very bottom instead (`window.scrollTo(... scrollHeight)`), where the sticky box sits below the last message.
- **Verified:** in the browser (pane on screen, so smooth scrolling runs): after the refusal, its bottom edge was 56 px above the input box.

## C-039: A stopped server showed as "the server had a problem (error 502)"
- **Symptom:** with `.\agent serve` stopped, the website said "The agent's server had a problem (error 502). The newest file in logs/ has the details." — pointing at logs that have nothing to say.
- **Cause:** since the website goes through Vite's proxy (D-094), a stopped server no longer makes the browser's call fail; Vite answers 502 Bad Gateway itself.
- **Solution:** `errorMessage()` treats 502 and 504 (which our server never sends) as "Can't reach the agent's server. Is it running? Start it with .\agent serve".
- **Verified:** unit test; and on the real website with the server stopped, the page shows the new message.

## C-040: The website's status check would have used up the tunnel's monthly requests
- **Symptom:** found while reading ngrok's free-plan terms before going online: 20,000 HTTP requests a month in total. The website asked `/api/health` every 15 s: 240 requests an hour per open tab, so one tab left open would use the whole month in about 3½ days, after which ngrok answers every request with an error until the next month.
- **Cause:** the 15 s check (D-071) was designed for a local server, where requests cost nothing.
- **Solution:** check every 120 s, only while the page is visible, and once when it becomes visible again (30 an hour per visible tab). Research progress already uses one long stream, not repeated requests.
- **Verified:** type check, lint and website tests; on the public address the page connected and stayed connected.

## C-041: A research looked stuck at "Saving to the knowledge base" with a frozen clock
- **Symptom:** the user's research "tell me the best points about the indian government" on the public site showed "Stage 3 of 4: Saving to the knowledge base" with the clock standing at 1 min 47 s "for a long time".
- **Cause:** nothing was stuck. The log shows the knowledge-base step took 1 min 50 s (07:33:35-07:35:25): it embedded 534 texts (121 notes, 413 page chunks) on the laptop's processor, right after the server restarted (the model loaded first). That step sent no progress message at all, and the page's clock showed the time of the *last message*, so both stood still.
- **Solution:** `KnowledgeBase.add_run(..., progress=)` embeds and stores 64 texts at a time and reports "[i/n] 128 of 534 passages added to the knowledge base" after each batch; the step's first message says it can take a minute or two. The website's clock counts on from the last message while the job runs (`liveElapsed()` in `progress.ts`, measured with the page's own clock).
- **Verified:** a test for the batch messages; website tests for the clock; in the browser, a fake research with a 15 s silent step showed 1, 3, 5, 7, 10, 11 s instead of a frozen number.

## C-042: The input box covered the end of the research
- **Symptom:** after a finished research, scrolling to the end of the report slid the last sources under the input box at the bottom; the user wanted the page to stop at the top of the box instead ("the search bar can't overlap the research").
- **Cause:** the box was *sticky*: it stayed at the bottom of the window while the whole window scrolled underneath it. Whatever scrolled past its top edge was hidden behind it, and a spacer under the page only helps at the very end.
- **Solution:** the window no longer scrolls. Beside the sidebar the page has its own scrolling area (`#page-scroll`, `overflow-y-auto`), and the box sits in a strip below that area (`BottomComposer`, drawn once by App). The page now ends at the box's top edge. The sidebar no longer needs to be sticky (it is simply full height), the chat scrolls its newest message into view inside the area (instantly: a smooth scroll can stall in a background tab), and a report opened from the sidebar scrolls the area back to its top.
- **Verified:** in the browser on a test server (made-up users, fake research), window 1200 × 560: the scrolling area ended exactly where the box's strip began (384 px) after a research, in a long chat and on a saved research; the window itself never scrolled; the newest chat question was visible right above the box. On a phone (375 × 812): the ☰ bar, the area and the strip line up (40 / 49–588 / 588–812), nothing sticks out. 99 website tests pass (one new: the strip is neither sticky nor fixed).

## C-043: The dark "glass" panels stayed white
- **Symptom:** after adding the dark-mode `glass` style (D-102), the login card was still white in dark mode.
- **Cause:** Tailwind v4 puts all its classes in CSS *layers* and orders them itself. The light-mode `bg-white` on the same element came after the custom `glass` utility and had the same specificity, so it won, even in dark mode.
- **Solution:** `glass` is plain CSS outside Tailwind's layers (`.dark .glass { … }` in `index.css`); un-layered CSS always beats layered CSS, so it wins only in dark mode, and light mode keeps `bg-white`. Because it would also beat the input box's blue focus border, that border got its own rule (`.dark .glass.glass-focus:focus-within`).
- **Verified:** in the browser the login card, sidebar and input box measure rgba(12, 13, 17, 0.88) with a 12 px blur in dark mode, the input box's border turns blue (rgb 96 165 250) while typing, and in light mode the sidebar is white again with no blur.

