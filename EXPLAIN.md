# EXPLAIN.md — Learning guide to Delvio, the AI research agent

This file explains the whole project in simple language: what we are building, the ideas behind it, the tools we chose, and — phase by phase — the code we actually wrote and how it works.

It is updated after every completed task. Sections for phases that are not built yet say so; nothing here describes code that does not exist.

> **Current status (2026-12-20):** Phases 0–9 built and the public site tested (you logged in through the public address); the project is final and goes to GitHub. The project is now called **Delvio** (D-101). It researches topics, writes sourced reports, stores what it learned, and answers follow-up questions, from the command line and from a React website with user accounts, which can be put online from this laptop through a free tunnel. 715 Python and 99 website tests pass.

---

## Contents
1. [What we are building](#1-what-we-are-building)
2. [Core concepts](#2-core-concepts)
3. [The tech stack and why](#3-the-tech-stack-and-why)
4. [How all the parts fit together](#4-how-all-the-parts-fit-together)
5. [Phase-by-phase build log](#5-phase-by-phase-build-log)
6. [Glossary](#6-glossary)

---

## 1. What we are building

You type a topic, for example **"Tell me everything about DeepSeek"**. The agent then works on its own:

1. **Plans** — splits the topic into smaller questions: *What is DeepSeek? Who founded it? What models has it released? How were they trained? What controversies exist?*
2. **Searches** the web for each question.
3. **Reads** the best pages and keeps the useful parts.
4. **Analyses** — compares sources, notices where they agree or disagree.
5. **Writes a report** in Markdown, with a numbered source link for every claim.
6. **Remembers** everything it read in a knowledge base on your laptop.

Later you can ask **follow-up questions** ("How much did training R1 cost?") and the agent answers from what it already collected, citing the sources — without searching the web again.

---

## 2. Core concepts

### 2.1 What is an LLM?
A **Large Language Model** is a program trained on huge amounts of text. You give it text (a *prompt*) and it gives back text. It can summarise, answer, plan and write. Our LLM is **Google Gemini**.

Limitations that shape our design:
- It only knows what it saw during training, so it can be **out of date**.
- It can **make things up** confidently ("hallucinate").
- It can only read a limited amount of text at once (its **context window**).

Our agent fixes the first two by giving the LLM **fresh, real sources** to work from.

### 2.2 What is an AI agent?
A normal chatbot answers once. An **agent** works in a **loop**: it decides an action, does it, looks at the result, and decides the next action — until the goal is reached.

```
goal: "research DeepSeek"
loop:
    LLM thinks: "I should search for 'DeepSeek founder'"
    → run the search tool
    → give the results back to the LLM
    LLM thinks: "This page looks useful, read it"
    → run the fetch tool
    → give the page text back to the LLM
    ...
    LLM thinks: "I have enough" → stop and write the report
```

The pieces of an agent:
- **The LLM** — makes decisions.
- **Tools** — normal Python functions the LLM is allowed to ask us to run (search, fetch a page).
- **The loop** — our Python code that runs tools and feeds results back.
- **Limits** — max steps / max pages, so it cannot run forever or use up the free quota.

Key idea: **the LLM never runs code itself.** It only *asks* ("please call `web_search` with this query"), and our code does it.

### 2.3 What is RAG?
**Retrieval-Augmented Generation** = *find relevant text first, then let the LLM answer using it.*

Analogy: an open-book exam. Instead of answering from memory, you first look up the right pages in your notes, then write the answer from them.

Two halves:

**Storing (indexing)** — done after research:
```
web page → split into chunks → turn each chunk into an embedding → save in ChromaDB
```

**Answering (retrieval + generation)** — done for each follow-up question:
```
question → embedding → find the most similar chunks in ChromaDB
        → give question + those chunks to the LLM → answer with citations
```

### 2.4 What is an embedding?
A list of numbers (e.g. 384 numbers) that represents the **meaning** of a piece of text. Texts with similar meaning get similar numbers, even with different words:

- "DeepSeek's founder" and "who started DeepSeek" → very close
- "DeepSeek's founder" and "banana bread recipe" → far apart

That lets us search by **meaning**, not just matching keywords.

### 2.5 What is chunking?
Web pages are long. We cut them into smaller pieces (**chunks**), e.g. a few hundred words each, with a small overlap so sentences at the edges are not lost. Then retrieval can return the exact paragraph that answers a question instead of a whole page.

### 2.6 What is a vector database?
A database built to store embeddings ("vectors") and quickly answer: *"which stored chunks are most similar to this one?"* Ours is **ChromaDB**. Next to each chunk we also store **metadata**: source URL, page title, topic, date — that is how answers can cite their sources.

---

## 3. The tech stack and why

Everything is **free** (decision D-002). Full reasoning is in `DECISIONS.md`.

| Part | Choice | Why |
|---|---|---|
| Language | **Python 3.14** | Most AI/RAG learning material uses Python |
| LLM (main) | **Google Gemini, free tier** | Capable and free |
| LLM (backup) | **A second Gemini model** | Used when the main one is busy or out of quota (D-022). Groq was planned as a backup but never needed (D-004) |
| Web search | **Tavily, free plan** | Search API built for AI agents |
| Page reading | **Our own fetcher** | So you learn how pages are downloaded and cleaned |
| Embeddings | **sentence-transformers** (local) | Free, runs on your laptop's CPU |
| Knowledge base | **ChromaDB** (local folder) | Free, no server, simple |
| Framework | **None — plain Python** | You see every step of the agent and RAG |
| Interface | **CLI → FastAPI → React** | Simple first, then a real web app |
| Website tools | **Vite + TypeScript + Tailwind CSS** | Your choice (D-065): fast development server, type-checked code, styling with small classes |
| Settings | **`config.py` + optional `settings.toml`** | Every default with its reason in one file; the ones you may change in a small text file (D-076) |

Why not run the LLM on your laptop? Without a dedicated graphics card, local LLMs run on the CPU: slow, and small models are weak at multi-step planning. A free cloud API is faster and smarter. Embedding models are tiny, so those *do* run locally.

### What is an API key?
A secret code that identifies your program to a service (Gemini, Tavily). It is free to get, but must be kept private: it goes in a `.env` file that is never committed to git or shared.

---

## 4. How all the parts fit together

```
React website  ⇄  FastAPI  ⇄  Research Agent (plain Python)
                                 ├─ Gemini         → thinking & writing
                                 ├─ Tavily         → web search
                                 ├─ Page fetcher   → read pages
                                 └─ RAG
                                     ├─ sentence-transformers → embeddings
                                     └─ ChromaDB              → memory
```

A design rule we follow: **the agent does not know about the interface.** The command line and the React app are just two "remote controls" for the same agent. That is why we can build the agent first and add React later without rewriting it.

---

## 5. Phase-by-phase build log

Each entry is written only after the task is built and tested.

### Phase 0 — Planning and setup
- **Done:** project documents (`PLAN.md`, `CLAUDE.md`, `CHALLENGES.md`, `DECISIONS.md`, this file) and tech stack choice.

#### Task: Local git repository and `.gitignore` (done 2026-12-17)

**What is git?** A tool that saves snapshots of your project over time. Each snapshot is a **commit**, with a message saying what changed. If something breaks later, we can compare with, or go back to, an earlier commit. It is like "save points" in a game.

**What we did:**
1. `git init -b main` — turned the folder into a git repository. Git keeps its history in a hidden `.git` folder. `-b main` names the main line of history ("branch") `main`.
2. Created `.gitignore` — a list of patterns for files git must **never** save.
3. Made the first commit with the five project documents.

**Why `.gitignore` matters here.** The most important line is `.env`: that file will hold your API keys. If it were committed and later pushed to GitHub, anyone could copy your keys. The file groups the rules:

| Pattern | What it keeps out | Why |
|---|---|---|
| `.env`, `.env.*` (but `!.env.example`) | Secret keys | Security. The `!` means "except": the empty template *is* saved, so others know which keys are needed |
| `.venv/`, `__pycache__/` | Python packages and compiled files | Large, and rebuilt automatically |
| `data/`, `logs/` | Knowledge base, page cache, logs | Generated when the agent runs; can be big |
| `node_modules/`, `frontend/dist/` | React packages and builds (Phase 6) | Huge, rebuilt by `npm install` |
| `.vscode/`, `Thumbs.db`, ... | Editor and Windows clutter | Not part of the project |

**How we tested it.** `git check-ignore` asks git "would you ignore this path?". Results: `.env`, `.env.local`, `.venv/`, `data/`, `__pycache__/`, `node_modules/`, `logs/` → ignored; `.env.example` and a normal code file → tracked. We also confirmed there is no GitHub remote (local only, decision D-010).

**Useful commands for you:**
- `git status` — what changed since the last commit
- `git log --oneline` — list of commits

#### Task: Check that Python 3.14 works with ChromaDB and sentence-transformers (done 2026-12-17)

**Why check first?** Python 3.14 is new. Libraries with compiled parts (ChromaDB, PyTorch) must publish a separate build for every Python version, so a new version can be unsupported for a while. Finding that out *before* writing code saves pain later.

**What we did:**
1. Made a **throwaway virtual environment** (outside the project) so the test could not mess up the project.
2. Installed **PyTorch (CPU-only build)**, then **ChromaDB** and **sentence-transformers**. PyTorch is the maths engine that sentence-transformers runs on. We chose the CPU build because your laptop has no NVIDIA graphics card (decision D-015).
3. Ran a **mini RAG round trip** — the same idea the real agent will use in Phase 4–5:
   - Four sentences (about DeepSeek, banana bread, the Eiffel Tower, Python) were turned into embeddings with the small model `all-MiniLM-L6-v2`.
   - They were stored in ChromaDB.
   - We asked **"Who started DeepSeek?"** and asked ChromaDB for the closest sentence.

**Result:**
```
python 3.14.5 | chromadb 1.5.9 | sentence-transformers 6.3.0 | torch 2.16.0+cpu
embedded 4 docs, 384 numbers each, in 0.04s
question:  Who started DeepSeek?
top match: DeepSeek is a Chinese AI company founded by Liang Wenfeng in 2023.
RESULT: PASS
```

**What this shows you about RAG:** the question says "started", the sentence says "founded". There is no shared keyword, yet the right sentence won, because the embeddings capture *meaning*. Each sentence became a list of **384 numbers**, and ChromaDB found the stored list closest to the question's list.

**Speed on your laptop:** loading the model took ~18 s the first time (it downloaded ~90 MB) and ~2 s afterwards. Embedding 4 sentences took 0.04 s. So local embeddings are easily fast enough.

**A problem we hit (see `CHALLENGES.md` C-001):** the test crashed *after* passing, while deleting its temporary database folder. On Windows, a file that a program has open cannot be deleted, and ChromaDB keeps its files open. We fixed the test and noted the lesson for later tests.

**Harmless warnings you may see later:**
- *"unauthenticated requests to the HF Hub"* — Hugging Face (where the model is downloaded from) suggests a free account token for faster downloads. Not needed for us.
- *"your machine does not support symlinks"* — the model cache uses a bit more disk space on Windows. No effect on results.

The downloaded model is kept in `C:\Users\Gen 10\.cache\huggingface\`, so the project will not need to download it again.

#### Task: Project folder structure (done 2026-12-17)

**The layout:**
```
ai-agent/
├── research_agent/        ← all our Python code lives in this "package"
│   ├── __init__.py
│   ├── tools/             Phase 1: web search + page fetching
│   ├── agent/             Phase 2: planner + agent loop
│   ├── report/            Phase 3: analysis + report writing
│   ├── knowledge/         Phase 4: chunking, embeddings, ChromaDB
│   ├── qa/                Phase 5: follow-up questions with RAG
│   └── api/               Phase 6: FastAPI server for React
├── tests/                 automated tests (pytest)
├── reports/               finished research reports (.md) are saved here
├── data/                  (created later, not in git) ChromaDB + page cache
├── frontend/              (Phase 6) the React app
└── PLAN.md, CLAUDE.md, ...
```

**What is a package?** In Python, a folder becomes a *package* (something you can `import`) when it contains a file named `__init__.py`. That file can be empty; ours each hold a short **docstring** (a description in triple quotes) saying what the folder is for and which phase builds it. So `research_agent/knowledge/` can later be used as `from research_agent.knowledge import ...`.

**Why split the code into these folders?** Each folder has **one job**, matching one stage of the agent. When something goes wrong with search you look in `tools/`; with answers, in `qa/`. It also matches the pipeline in section 4: tools → agent → report → knowledge → qa → api.

**The important rule:** `api/` (and later the React app) may use the agent, but the agent must **never** import from `api/`. That keeps the agent usable from the command line, from tests, and from the website alike.

**Small details:**
- `reports/.gitkeep` — git does not save empty folders, so this empty file keeps `reports/` in the repository.
- `data/` is not created yet; the code will create it when needed, and `.gitignore` already keeps it out of git.
- The folders contain **no logic yet**, only descriptions. Code is added task by task.

**How we tested it:** imported all 8 packages with Python 3.14 and printed each one's description. All printed `OK`.

#### Task: Virtual environment, dependency file and first tests (done 2026-12-17)

**What is a virtual environment?** A private folder of Python libraries for *one* project. Without it, every project on your laptop would share one big pile of libraries, and upgrading one library for project A could break project B. Ours is the `.venv/` folder (git-ignored, because it can be rebuilt from `requirements.txt`).

To use it, call its own Python:
```powershell
.\.venv\Scripts\python.exe some_script.py
```
or "activate" it once per terminal, after which `python` means the project's Python:
```powershell
.\.venv\Scripts\Activate.ps1
```

**`requirements.txt` — the shopping list.** It lists every library the project needs, so anyone (or any new laptop) can rebuild the environment with one command:
```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

| Library | Used for | Phase |
|---|---|---|
| `google-genai` 3.11.1 | Talking to Gemini (the LLM) | 0–1 |
| `tavily-python` 0.8.5 | Web search | 1 |
| `torch` 2.16.0+cpu | Maths engine behind embeddings (CPU build) | 4 |
| `sentence-transformers` 6.3.0 | Turning text into embeddings | 4 |
| `chromadb` 1.5.9 | The knowledge base | 4 |
| `python-dotenv` 1.2.4 | Reading API keys from `.env` | 0 |
| `pytest` 9.2.0 | Running automated tests | all |

Two details:
- **`==` pins exact versions.** Libraries change; pinning the versions we tested means the code behaves the same tomorrow and on Ram's laptop.
- **`--extra-index-url ...pytorch.org/whl/cpu`** tells pip where to find the small CPU-only PyTorch (D-015).

Libraries for later phases (FastAPI, a page-cleaning library, Groq) are added when we build those phases.

**`pytest.ini` — test settings.** Tells pytest to look for tests in `tests/` and to put the project root on the import path, so tests can `import research_agent`.

**`tests/test_setup.py` — our first tests.** A *smoke test* is a quick "does it even switch on?" check. It verifies:
- all 7 project packages import and have a description,
- all 6 libraries are installed,
- PyTorch is the CPU build.

`@pytest.mark.parametrize` runs the same test function once per item in a list, so 3 test functions become 14 test cases.

Run the tests yourself:
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

**Result:** `14 passed, 1 warning in 56.85s`. The run is slow mostly because importing PyTorch takes time. The warning comes from inside ChromaDB (it uses a Python function scheduled for removal in Python 3.16); it does not affect us on 3.14.

#### Task: API keys and the `.env` file (done 2026-12-17)

**Two files:**
- **`.env`** — holds your real keys. Git ignores it (checked: it never shows up in `git status`). Never share it or paste its contents anywhere.
- **`.env.example`** — the same list of names with empty values. It *is* in git, so anyone setting up the project knows which keys they need.

```
GEMINI_API_KEY=...   main LLM (Google AI Studio)
TAVILY_API_KEY=...   web search (Tavily)
GROQ_API_KEY=        backup LLM, optional, empty for now
```

**Why a `.env` file instead of writing keys in the code?** Code gets committed and shared; secrets must not. Keeping keys in a separate ignored file means the code can be published safely. The library `python-dotenv` reads `.env` and puts each line into the program's *environment variables*, where the code reads them with `os.environ["GEMINI_API_KEY"]`.

**How we checked the keys without ever showing them:**
1. **Format check:** each key is present, has no spaces or quotes. Only the length was printed.
2. **Gemini — real check, free:** asked Google to *list its models* using the key. Listing does not generate text, so it uses no quota. Result: accepted, 29 models available (including `gemini-2.5-flash`, `gemini-2.5-pro` and newer `gemini-3.x` models).
3. **Tavily — real check, 1 credit:** searched "DeepSeek AI company" with 2 results. Result: accepted, returned Wikipedia and a company profile page.

**Problems we hit (see `CHALLENGES.md`):**
- **C-002:** `load_dotenv()` crashed because the check script was piped into Python, so there was no script file to search from. Fix: tell it exactly where the file is, `load_dotenv(".env")`.
- **C-003:** the format check warned that the Gemini key did not start with `AIza`. That was the old Google format; newer keys look different. The real API call proved the key works. Lesson: test a key by using it, not by guessing its shape.

**Good habit we followed:** if an API error message happened to contain the key, our check replaced it with `***` before printing.

#### Task: "Hello LLM" — the first real call to Gemini (done 2026-12-17)

Two new files: a settings file the whole project will use, and a small script that talks to Gemini.

##### `research_agent/config.py` — all settings in one place
```python
PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"
load_dotenv(ENV_FILE)

GEMINI_MODEL = "gemini-3.8-flash"
GEMINI_FALLBACK_MODEL = "gemini-2.5-flash"

def get_api_key(name: str) -> str: ...
```
- **`Path(__file__)`** is the location of `config.py` itself. `.parent.parent` goes up two folders (`research_agent/` → project root). Every path is built from there, so the program finds `.env` and `reports/` no matter which folder you start it from.
- **`load_dotenv(ENV_FILE)`** reads your keys from `.env` once, when `config` is first imported. We give it the exact path (lesson from C-002).
- **Model names** are written here and nowhere else. Switching models = editing one line.
- **`get_api_key(name)`** returns the key, or raises `MissingAPIKeyError` with a message telling you exactly which line to add to `.env`. A clear message now beats a confusing "401 unauthorized" from Google later. `.strip()` removes accidental spaces from copy-pasting.

##### `scripts/hello_llm.py` — send one prompt, print the reply
The core is three lines:
```python
client = genai.Client(api_key=config.get_api_key("GEMINI_API_KEY"))
response = client.models.generate_content(model=model, contents=prompt)
return response.text
```
1. Create a **client** — an object that knows your key and how to talk to Google's servers.
2. **`generate_content`** sends the prompt to the model over the internet and waits for the answer.
3. **`response.text`** is the reply. The response also has `usage_metadata`: how many **tokens** were used.

**What is a token?** LLMs read text in small pieces called tokens — roughly ¾ of a word each. "Hello world" ≈ 2–3 tokens. Free tiers limit tokens per minute and per day, so the script prints them. Our test used 16 tokens for the prompt and 39 for the reply.

**Error handling.** If the key is missing, you get the setup message. If the API fails (busy, network down), the error is printed with the key replaced by `***`, and the script exits with code `1` (meaning "failed") instead of crashing with a long traceback.

**Why `python -m scripts.hello_llm`?** The `-m` flag runs a file *as a module* from the project root, so `from research_agent import config` works. Running `python scripts/hello_llm.py` would look for `research_agent` inside `scripts/` and fail.

Try it yourself (each run uses a few hundred tokens of your free quota at most):
```powershell
.\.venv\Scripts\python.exe -m scripts.hello_llm
.\.venv\Scripts\python.exe -m scripts.hello_llm "What is RAG in one sentence?"
```

**The real run:**
```
[model]  gemini-3.8-flash
[prompt] In two short sentences, explain what an AI agent is to a beginner.
[tokens] prompt: 16, reply: 39
[time]   24.8s

An AI agent is a smart computer program that works on its own to achieve a specific goal.
Instead of just answering questions, it can actively make decisions and take actions to
complete tasks for you.
```

##### Choosing the model (C-004, D-018)
Before writing the script we sent "Reply with one word: ready" to five models:

| Model | Result |
|---|---|
| `gemini-2.5-flash` | ✅ 1.0 s |
| `gemini-2.5-flash-lite`, `gemini-2.5-pro` | ❌ 404 — no longer available to new users |
| `gemini-3.5-flash`, `gemini-3.8-flash` | ⚠️ 503 "high demand", then 3.8-flash answered in 12 s on retry |

So a model being *listed* does not mean you may *use* it. We chose `gemini-3.8-flash` (Google's recommendation) with `gemini-2.5-flash` as the fallback. Slowness and "busy" errors are normal for free tiers; the Phase 1 LLM client will retry automatically and switch to the fallback.

##### New tests: `tests/test_config.py`
Six tests check that `PROJECT_ROOT` really is the project folder, that model names are set, and that `get_api_key` strips spaces and raises a helpful error for a missing/empty key. They use **`monkeypatch`**, a pytest helper that sets a *fake* environment variable for one test only, so the tests never touch your real keys or use any quota.

**Result:** `20 passed` (14 setup + 6 config).

---

**Phase 0 is complete.** We have: version control, a clean folder layout, an isolated Python environment, pinned libraries, working tests, safe API keys, a settings file, and proof that the LLM answers.

### Phase 1 — Core tools (LLM client, search, page fetcher)

#### Task: The LLM client — `research_agent/llm.py` (done 2026-12-17)

**Why we need it.** In Phase 0 we learned that free-tier Gemini is unreliable: models can be busy (503), rate-limited (429), slow, or unavailable (404). The agent will make *dozens* of LLM calls per research run; if any one crashes the whole run, the agent is useless. So every call goes through one class that deals with these problems in one place.

**How to use it:**
```python
from research_agent.llm import LLMClient

llm = LLMClient()
answer = llm.generate("What is RAG?", system="Answer in one sentence for a beginner.")
print(answer.text)       # the reply
print(answer.model)      # which model answered
print(answer.failures)   # what went wrong before it worked (if anything)
```
- **`system`** — a *system instruction*: standing rules for the model ("You are a careful research assistant. Cite sources."). The agent will use this a lot.
- **`temperature`** — how random the answer is. 0 = focused and repeatable (good for extracting facts); higher = more creative.

**The decision tree for every call:**
```
for each model in [main, fallback]:
    try up to 3 times:
        call Gemini
        ✅ success                       → return the answer
        ⏳ 429 / 500 / 502 / 503 / 504   → wait (2 s, then 4 s), try again
        🌐 network error or timeout     → wait, try again
        🚫 404 model not available       → skip to the next model right away
        ⛔ 400 / 401 / 403 bad key/request → stop now with a clear error
all failed → raise LLMError listing every failure
```

**Key ideas in the code:**
- **Retryable vs. non-retryable errors.** A busy server may be free in 4 seconds — worth retrying. An invalid key will be invalid forever — retrying just wastes time. The code sorts HTTP status codes into these groups (`RETRYABLE_STATUS_CODES`, `SKIP_MODEL_STATUS_CODES`).
- **Exponential backoff.** Each wait doubles: `retry_base_delay * 2 ** (attempt - 1)` → 2 s, 4 s, 8 s. Waiting longer each time gives an overloaded server room to recover, instead of hammering it.
- **Fallback model.** If the main model keeps failing, try the second one.
- **Timeout.** A single call is abandoned after `LLM_TIMEOUT_SECONDS` (120 s) so the program never hangs forever.
- **`LLMResponse`** — a `@dataclass`, which is a simple class that just holds named values (text, model, tokens, seconds, attempts, failures). Easier to use than the library's complex response object.
- **`raise ... from error`** keeps the original error attached, so the full story is visible when debugging.

New settings in `config.py`: `LLM_ATTEMPTS_PER_MODEL = 3`, `LLM_RETRY_BASE_DELAY = 2.0`, `LLM_TIMEOUT_SECONDS = 120.0`.

**Why our own loop and not the library's retry option?** (D-020) The Gemini library has a retry setting (off by default), but it cannot switch to another model, and writing the loop ourselves shows exactly how retries work.

##### Testing without the internet: fakes and dependency injection
How do you test "the server is busy twice, then works" when you can't control Google's servers? You **replace Gemini with a fake**.

`LLMClient(client=..., sleep=...)` accepts the Gemini client and the `sleep` function as arguments. Real code leaves them out (so the real ones are used); tests pass in:
- **`FakeGemini`** — follows a script, e.g. `[503 error, 503 error, ok("finally")]`, and records which model each call asked for.
- **`sleeps.append`** instead of `time.sleep` — records how long the client *wanted* to wait, without actually waiting.

This technique is called **dependency injection**: give an object the things it depends on, instead of letting it create them itself. It makes the 9 retry tests run in under 1 second, offline, using zero quota. They check: first-try success, retries with 2 s → 4 s waits, 429 and timeouts retried, fallback after 3 failures, 404 skipping straight to fallback, 400/403 stopping at once, and the "all failed" message.

##### Live tests (D-021)
One test, `test_live_gemini_answers`, talks to the real Gemini. It carries `@pytest.mark.live`, and `pytest.ini` skips live tests by default so normal runs stay fast and free. Run it on purpose with:
```powershell
.\.venv\Scripts\python.exe -m pytest -m live
```

**Results:** offline `29 passed, 1 deselected` (the deselected one is the live test). Live: passed, but took 197 s — see below.

##### What the live run taught us (C-005)
A real example took **363 seconds** and 4 attempts before the *fallback* model answered. We measured single calls:

| Model | Time |
|---|---|
| `gemini-3.8-flash` (main) | 76.8 s; then 148.8 s → `504 DEADLINE_EXCEEDED` |
| `gemini-2.5-flash` (fallback) | 0.7 s, 1.1 s |

So the client **worked as designed** — it retried, fell back and got an answer — but the main model is overloaded on the free tier, and each failed try waited up to 120 s. We now record each failure in `answer.failures`, which is how we could explain the 363 s.

##### The fix: swap the models (D-022)
You approved swapping them: **main `gemini-2.5-flash`, fallback `gemini-3.8-flash`**. Only two lines in `config.py` changed — this is the payoff of keeping settings in one place. Results after the swap:

| Check | Before | After |
|---|---|---|
| Live test | 197 s | **1.9 s** |
| Hello LLM example | 363 s, 4 attempts | **0.9 s, 1 attempt** |

If Google ever retires 2.5-flash for new users, calls will get a 404 and the client skips straight to 3.8-flash — no code change needed.

**Lesson:** for an agent that makes many calls, a fast reliable model beats the newest one. Always *measure* before choosing.

`scripts/hello_llm.py` now uses `LLMClient`, so it shows retries, which model answered, tokens and time.

#### Task: Web search tool — `research_agent/tools/search.py` (done 2026-12-17)

**What it does.** This is the agent's first **tool**: give it a query, get back the best web results.
```python
from research_agent.tools.search import WebSearch

for r in WebSearch().search("DeepSeek R1 model training cost"):
    print(r.score, r.title, r.url)
    print(r.snippet)
```

Each result is a `SearchResult` dataclass:

| Field | Meaning |
|---|---|
| `title` | the page title |
| `url` | the link (later used as the citation) |
| `snippet` | a short piece of the page's text picked by Tavily |
| `score` | Tavily's relevance score from 0 to 1 |

**What the code does, step by step:**
1. **Clean the query** — remove extra spaces; an empty query is rejected *before* spending a credit.
2. **Call Tavily** with settings from `config.py`: 5 results, depth `"basic"` (1 credit; `"advanced"` costs 2).
3. **Handle errors** — the same thinking as the LLM client, simpler:
   - network problem or timeout → wait 2 s and try **once** more;
   - invalid key → "check TAVILY_API_KEY in .env";
   - monthly limit used up → a clear message to wait for next month's credits;
   - bad request → stop and show Tavily's message.
4. **Clean the results** (`_parse_results`) — skip results with no URL, drop **duplicate URLs**, use the URL as title if the title is missing, and **sort best first**.

**Why only snippets, not full pages?** (D-023) Tavily *can* return whole pages and even a ready-made answer, but that would hide the interesting part — the agent's own reading and reasoning. Our page fetcher (next task) will read pages, and you'll see exactly how.

**A small new idea — "private" helper methods.** Methods starting with `_` (like `_call_tavily`, `_parse_results`) are a Python convention meaning *internal: other code should call `search()`, not these.* Splitting `search()` into small helpers keeps each piece short and testable.

**Tests (`tests/test_search.py`).** Same fake-client technique as the LLM client: `FakeTavily` returns scripted results or raises scripted errors. 12 offline tests check sorting, settings sent, duplicates, missing fields, empty results, empty query, retry on timeout/connection error, giving up after the retry, and the three permanent errors. Result: **12 passed in 0.22 s**. Live test (1 credit): **passed in 1.9 s**.

**A real search — and a lesson about source quality:**
```
1. [0.85] DeepSeek R1 Training Cost Breakdown: Insider Analysis ...   4idiotz.com
2. [0.84] DeepSeek R1 Model Training Cost Exposed: $294,000 ...      aimasterly.com
3. [0.84] DeepSeek R1: $294K training cost, ultra-low inference ... lucasgraphic.com
```
All three are small blogs, not DeepSeek's own paper or major news sites. They agree on ~$294K, but a good researcher checks *who* is saying it. A high search score means "relevant", **not** "trustworthy". We added a Phase 2 task: judge source quality and prefer primary/official sources.

#### Task: Page fetcher — `research_agent/tools/fetch.py` (done 2026-12-17)

**What it does.** Search gives us links; this tool *reads* them. It downloads a page and keeps only the article text.
```python
from research_agent.tools.fetch import PageFetcher

page = PageFetcher().fetch("https://en.wikipedia.org/wiki/DeepSeek")
print(page.title, page.word_count, page.published_date)
print(page.text[:500])
```

**Why cleaning is needed.** A web page's HTML is mostly *not* the article: menus, ads, cookie banners, scripts, "related posts", footers. Feeding all that to the LLM would waste tokens (free quota!) and confuse it. Our sample test page shows the idea:

| In the HTML | Kept? |
|---|---|
| `<nav>Home \| News \| Login</nav>` | ❌ |
| `<div class="ad">BUY NOW</div>` | ❌ |
| `<article>` paragraphs about DeepSeek | ✅ |
| `<footer>Copyright… Cookie settings</footer>` | ❌ |
| `<script>trackVisitor();</script>` | ❌ |

**Two steps, two libraries (D-024):**
1. **Download — `requests`.** We control the details ourselves:
   - **timeout** (20 s) so one slow site can't freeze the agent;
   - **size limit** (5 MB): with `stream=True` the page arrives in pieces, and we stop if it gets too big;
   - **content-type check**: only HTML; a PDF is refused (for now) with a clear message;
   - **HTTP status codes** turned into plain English: 403/429 → "the site blocks automated access", 404 → "page not found";
   - a **User-Agent** header — the "name tag" every browser sends. Ours honestly says `ResearchAgent/0.1; learning project` and contains no personal information.
2. **Extract — `trafilatura`.** `bare_extraction()` finds the main text, plus the title and publish date. We ask it to keep tables (often full of facts) and skip reader comments.

Then we check the result: fewer than **30 words** means "no real article" (error); more than **20,000 characters** is cut off and `truncated=True` is set.

**The `Page` dataclass** holds: `url`, `final_url` (the address after redirects — the right one to cite), `title`, `text`, `published_date`, `word_count`, `truncated`.

**Errors.** Everything that can go wrong becomes a `FetchError` with a readable message. When the agent reads 10–15 pages, some *will* fail; the agent should skip those and keep going, not crash.

**Tests (`tests/test_fetch.py`).** The network is faked (`FakeSession` / `FakeResponse`), but **trafilatura runs for real** on our sample HTML, so the cleaning itself is tested offline. 19 tests cover: clutter removed, title/date found, redirects, truncation, timeout and streaming settings, bad addresses, HTTP 403/404/429/500, PDF refused, huge page stopped, empty page refused, missing content-type, and network errors.

A new Python idea in the fake: `__enter__` / `__exit__` let an object be used in a `with` block, like the real response. `with` guarantees the connection is closed afterwards, even if an error happens.

**Result:** all **63** offline tests pass. Live test (Wikipedia): passed.

**Real pages** (no API credits needed — it's just downloading):

| Page | Result |
|---|---|
| Wikipedia "DeepSeek" | ✅ 1.0 s, ~3,000 words, **truncated** |
| 4idiotz.com blog | ✅ 6.1 s, 1,518 words |
| aimasterly.com blog | ✅ 3.1 s, 2,879 words |
| lucasgraphic.com blog | ✅ 1.5 s, 150 words |
| arxiv.org R1 paper (PDF) | ❌ "Not an HTML page (application/pdf)" |

**Three lessons:**
1. **The best source was a PDF.** DeepSeek's own R1 paper is the primary source on its training — and we can't read it yet. PDF support is next.
2. **Truncation loses information.** Wikipedia's article is longer than 20,000 characters. Fine for reading, but for the knowledge base (Phase 4) we may want the full text — added to the plan.
3. **Page dates can mislead.** Wikipedia came back with `2024-11-26`, probably an edit date, not when the facts are from. The agent should treat dates as hints.

`requests`, `trafilatura` and `httpx2` are now pinned in `requirements.txt` because our own code uses them directly.

#### Task: Reading PDFs (done 2026-12-17)

**Why.** The last task showed that the most reliable source on DeepSeek R1 — DeepSeek's own research paper — is a PDF, and the fetcher refused it. Research papers, reports and official documents are very often PDFs.

**What is different about a PDF?** An HTML page describes *structure* (paragraphs, headings). A PDF describes *positions on a printed page*: "draw these letters at x=40, y=800". So text comes out line by line, and a word split by the printer's line break stays split: `intelli-` / `gence`. There is no menu or ad clutter to remove, but there is this line-break mess to fix.

**How the fetcher decides what it downloaded:**

| Server says (`Content-Type`) | We treat it as | Size limit |
|---|---|---|
| `text/html` | HTML → trafilatura | 5 MB |
| `application/pdf` | PDF → pypdf | 25 MB |
| nothing / `application/octet-stream` | look at the first bytes: `%PDF` → PDF, else HTML | 25 MB |
| anything else (image, zip, video) | refused: "Unsupported file type" | – |

Every PDF file starts with the characters `%PDF` — a **"magic number"**, a fixed signature that identifies the file type no matter what the server claims.

**Reading the PDF (`_extract_pdf`) with `pypdf` (D-025):**
1. Open the downloaded bytes with `PdfReader(io.BytesIO(data))`. `BytesIO` makes bytes in memory behave like a file, so nothing is written to disk.
2. If the PDF is locked, try an empty password (many "encrypted" PDFs only restrict printing); otherwise give up with a clear message.
3. Read pages one by one, **stopping early** once we have more text than we keep. The R1 paper has 86 pages; we only need the first ~8 to fill 20,000 characters, so this saves time.
4. Clean the text (`_clean_pdf_text`) with **regular expressions** — patterns for finding text:
   - `([a-z])-\n([a-z])` → join `intelli-` + newline + `gence` into `intelligence`;
   - many spaces → one space; many blank lines → one.
5. **Title:** from the PDF's built-in metadata, unless it is junk like "Untitled" or "Microsoft Word - draft.docx"; then the first line of text.
6. **Date:** PDF metadata stores dates like `D:20250122093000Z`; we turn that into `2025-01-22`.

**Shared checks (`_make_page`).** HTML and PDF now go through the same final step: at least 30 words (for a PDF the error adds "it may be a scanned image without a text layer"), cut to 20,000 characters, build the `Page`. `Page` has a new field, **`kind`**: `"html"` or `"pdf"`.

**Testing PDFs offline: building a PDF by hand.** The tests need sample PDFs, so `make_pdf()` in `tests/test_fetch.py` writes a tiny but real PDF from scratch. A PDF is a list of numbered **objects** — catalog, page list, page, font, text content, info (title/date) — followed by an **xref table** that records the byte position where each object starts, so a reader can jump straight to it. 10 new tests check: text, title and date extraction; hyphen joining; first-line title fallback; PDF detected without a content type; the separate size limit; nearly-empty PDF; a broken PDF; and refusing images/zips/videos.

**Result:** **74** offline tests pass. Live (real downloads, no credits):

| PDF | Time | Result |
|---|---|---|
| DeepSeek-R1 paper (arXiv, 5.0 MB, 86 pages) | 0.8 s | ✅ correct title, 2,840 words kept, truncated |
| DeepSeek-V3 Technical Report (arXiv) | 0.3 s | ✅ correct title, 3,734 words kept, date 2025-02-19 |

The abstract came out clean: "artificial intelli-gence" was joined to "intelligence", while the real hyphens in "chain-of-thought" (mid-line) were kept.

**Limits to know:** scanned PDFs (photos of pages) have no text to read — that would need OCR (reading text from images), which we are not adding. And a real hyphen that happens to fall at a line end gets joined too; rare and harmless for our purpose.

#### Task: Skipping non-English pages (done 2026-12-17)

**Why.** You chose "English only" (D-013), and when asked, chose to **skip** other languages rather than translate them (D-026). Two reasons: reports are in English, and the local embedding model we plan for the knowledge base is built for English, so Chinese text would be found poorly by RAG later.

**How a computer guesses a language.** `py3langid` learned which **letter patterns** are typical for about 100 languages — e.g. "th", "ing", "the " are very English; "eau", "ent " lean French; Chinese characters are a giveaway. It scores the text against each language and returns the best match as a 2-letter **ISO 639-1 code**: `en`, `zh` (Chinese), `fr` (French), `hi` (Hindi)... It runs offline; the first call takes ~0.5 s to load, then each check is instant.

```python
from research_agent.tools.fetch import detect_language
detect_language("DeepSeek is a Chinese AI company.")    # "en"
detect_language("深度求索是一家中国人工智能公司。")          # "zh"
```
We look at only the first 3,000 characters — plenty to decide, and fast. A few foreign words don't flip the result: an English article containing "深度求索" is still `en`.

**In the fetcher.** After extracting the text, `_make_page` now:
1. detects the language (if there are at least 100 characters to judge);
2. if it is not in `FETCH_ALLOWED_LANGUAGES` (currently `("en",)`), raises `FetchError("Page is in language 'zh', skipped (allowed: en)")`;
3. then does the 30-word check, truncation, etc.

`Page` gained a **`language`** field. Setting `FETCH_ALLOWED_LANGUAGES = None` in `config.py` accepts every language — so adding Hindi later is a one-line change (plus a multilingual embedding model).

**A bug caught before it happened (C-006).** The first version checked "at least 30 words" *before* the language. But we count words with `text.split()`, which splits on spaces — and **Chinese doesn't use spaces between words**. A long Chinese article would count as ~3 "words" and be rejected as "No readable text", the wrong reason. Fix: check the language first. A test (`test_chinese_page_is_not_mistaken_for_an_empty_page`) now guards this. Lesson: "a word = text between spaces" is an English-centric assumption.

**Tests.** 6 new offline tests (py3langid runs for real on sample text): English recorded as `en`; Chinese and French skipped; the Chinese-vs-empty bug; `None` allows all languages; an English article with a Chinese name is kept. **81 offline tests pass.**

**Live:**

| Page | Result |
|---|---|
| zh.wikipedia.org/wiki/DeepSeek | ⏭️ skipped: language 'zh' |
| fr.wikipedia.org/wiki/DeepSeek | ⏭️ skipped: language 'fr' |
| en.wikipedia.org/wiki/DeepSeek | ✅ kept, `en`, 2,986 words |
| arXiv R1 paper (PDF) | ✅ kept, `en`, 2,840 words |

---

**Phase 1 is complete.** The agent now has its three core building blocks, each with its own tests:

| Tool | What it does | Tests |
|---|---|---|
| `llm.py` — `LLMClient` | talks to Gemini; retries, backoff, fallback model | 10 |
| `tools/search.py` — `WebSearch` | finds pages with Tavily | 13 |
| `tools/fetch.py` — `PageFetcher` | reads HTML pages and PDFs, skips non-English | 37 |

Next, Phase 2 connects them: the **agent loop** that plans sub-questions, searches, reads and takes notes.

### Phase 2 — The research agent loop

#### Task: The planner — `research_agent/agent/planner.py` (done 2026-12-17)

**Why plan first?** "Tell me everything about DeepSeek" is too broad to type into a search engine — you'd get a random mix of pages. A good human researcher first writes down the questions to answer, then researches each one. The planner makes the LLM do that first step. This is a classic agent pattern called **plan-and-execute**: think about the steps, then do them.

```python
from research_agent.agent.planner import make_plan

plan = make_plan("Tell me everything about DeepSeek")
for sq in plan.sub_questions:
    print(sq.question, "->", sq.search_query)
```

**The real output (4.2 s):**
```
1. What is DeepSeek and who founded the company?
   search: DeepSeek company background and founder
2. How do DeepSeek models work and what are their technical innovations?
   search: DeepSeek model architecture technical innovations
3. What are the key milestones and recent developments in DeepSeek's AI releases?
   search: DeepSeek recent model releases and updates
4. What is the economic and market impact of DeepSeek on the global AI industry?
   search: DeepSeek economic impact AI industry market
5. What criticisms, security concerns, or controversies surround DeepSeek?
   search: DeepSeek criticisms controversies security concerns
```
For a **narrow** question, "How much did it cost to train DeepSeek-R1?", it made 4 questions that all stay on cost — official figure, hardware/GPU hours, independent verification, and the role of the earlier V3 model. That is the rule "if the user asks a narrow question, stay on it" working.

Each sub-question has two parts: the **question** (what we want to know — used later when taking notes and writing the report) and the **search_query** (short keywords that work well in a search engine).

##### New idea: structured output (D-027)
LLMs normally reply with free text. Code can't loop over free text reliably ("Sure! Here are five questions: 1) ..."). So we give Gemini a **schema** — a description of the exact JSON shape we want — and Gemini *must* answer in that shape:
```json
{"sub_questions": [
  {"question": "What is DeepSeek and who founded it?", "search_query": "DeepSeek company founder"},
  ...
]}
```

We describe the shape with **pydantic**, a popular library for describing and checking data:
```python
class SubQuestion(BaseModel):
    question: str
    search_query: str

class _LLMPlan(BaseModel):
    sub_questions: list[SubQuestion]
```
- `LLMClient.generate(..., response_schema=_LLMPlan)` — new option in the LLM client: asks Gemini for JSON in exactly this shape.
- `_LLMPlan.model_validate_json(answer.text)` — pydantic reads the JSON and checks it: every item must have both fields, as text. If not, we raise a clear `PlanError` instead of crashing later with a confusing error.
- `Field(description=...)` text is sent to Gemini as part of the schema, so it also guides the model.

##### The prompt: system instruction + message
- The **system instruction** (`SYSTEM_INSTRUCTION`) holds the standing rules: each sub-question covers a different aspect; cover background, how it works, recent developments, impact, and criticisms/controversies; stay narrow for narrow questions; short search queries; English.
- The **message** (`build_prompt`) holds this request: today's date, the topic, and "at most 5 sub-questions".

**Why today's date?** An LLM only knows the world up to its training cut-off and does not know what day it is. Without the date, "recent developments" might mean two years ago.

**Temperature 0.3** (`PLAN_TEMPERATURE`) — low randomness: we want sensible, focused questions, not creative ones.

##### Never fully trust the LLM — clean its answer
`_clean()` tidies the list even though the LLM usually follows the rules: trims extra spaces, removes blank and duplicate questions (ignoring case and spacing), uses the question as the search query if the query is empty, and keeps at most 5. Code that depends on an LLM should always check what came back.

##### Tests (`tests/test_planner.py`)
A `FakeLLM` returns scripted JSON, so 10 tests run offline in about a second: plan built from JSON; the request includes the schema, the rules, the topic, the limit and today's date; extra questions cut to 5; duplicates/blanks removed; empty search query falls back; empty topic rejected *before* calling the LLM; three kinds of bad replies (not JSON, wrong shape, missing field) give `PlanError`; an empty list gives `PlanError`. Two new LLM-client tests check that `response_schema` switches on JSON mode. Live test: passed in 4.9 s. **94 offline tests pass.**

#### Task: The research loop — `research_agent/agent/researcher.py` (done 2026-12-17)

**What it does.** This connects everything built so far. For each sub-question from the planner:
```
search (Tavily)  →  read the best pages (fetcher)  →  take notes (Gemini)
```
…keeping the page's URL with every note, so the report can cite it later.

```python
from research_agent.agent.planner import make_plan
from research_agent.agent.researcher import Researcher

result = Researcher(progress=print).research(make_plan("DeepSeek"))
for f in result.findings:
    print(f.sub_question.question)
    for page in f.pages:
        print("  ", page.url, page.notes)
```

Or from PowerShell, with the new script:
```powershell
.\.venv\Scripts\python.exe -m scripts.research "Tell me everything about DeepSeek"
.\.venv\Scripts\python.exe -m scripts.research "DeepSeek" --questions 2 --pages 2   # small, cheap test run
```

##### How one sub-question is researched (`research_question`)
1. **Search** with the sub-question's `search_query` → up to 5 results, best first.
2. **Go down the results** until 3 pages (`RESEARCH_PAGES_PER_QUESTION`) gave useful notes:
   - **fetch** the page; if it fails (blocked, 404, Chinese, empty) → note *why* in `skipped`, try the next result;
   - **take notes** with Gemini; if the page isn't relevant → `skipped`, try the next.
3. Return a `QuestionFindings`: the sub-question, the pages with notes, and the skipped list.

**Key design rule: one failure never stops the run.** On the open web *something always fails*. A failed search skips only that sub-question; a failed page or LLM call skips only that page. In the real run below, 5 pages failed and the agent still got 3 good pages for every question.

**Two small efficiency tricks:**
- **Page cache:** if two sub-questions find the same URL, it is downloaded once; notes are taken separately for each question.
- **Failed-URL memory:** a blocked page is not retried for a later question.

##### Taking notes (`_take_notes`)
For each page, Gemini gets the question plus the page text, and returns structured JSON (same technique as the planner):
```json
{"relevant": true, "notes": ["DeepSeek was founded in July 2023 by Liang Wenfeng, who also serves as the company's CEO.", "..."]}
```
The **rules** in `NOTES_SYSTEM_INSTRUCTION` matter a lot:
- **use ONLY the source text** — no outside knowledge. This is what makes every note traceable to a URL, and it is the core idea behind citations and RAG;
- each note is a **self-contained sentence** ("DeepSeek was founded…", not "It was founded…") — important later, because notes get mixed together and stored in the knowledge base on their own;
- keep **specifics** (names, numbers, dates);
- mark **claims and estimates** ("reportedly", "according to…");
- if nothing helps → `"relevant": false`.

**Temperature 0** (`NOTES_TEMPERATURE`): note-taking should copy facts, not be creative.

##### Data shapes
| Class | Holds |
|---|---|
| `PageNotes` | url, title, kind (html/pdf), published_date, notes |
| `QuestionFindings` | the sub-question, its `pages`, and `skipped` reasons |
| `ResearchResult` | topic, all findings, and `source_urls` (every source, no repeats) |

`@dataclass` with `field(default_factory=list)` gives each object its *own* empty list (a plain `= []` default would be shared between objects — a classic Python trap).

**`progress` callback.** `Researcher(progress=print)` calls the function you give it with a short message at each step. The script passes `print`; later the CLI and the React app will pass their own function to show live progress. The agent itself doesn't care *how* progress is shown — same idea as "the agent never depends on the UI".

##### Tests (`tests/test_researcher.py`)
All three tools are fakes: `FakeSearch`, `FakeFetcher`, and a `FakeLLM` that decides by URL (`useless` → not relevant, `llm-error` → LLMError, `bad-json` → broken JSON). 11 tests: notes keep their source, stops after enough pages, failed page → next result, irrelevant page skipped, LLM failure and bad JSON recorded but not fatal, search failure skips only that question, page found twice is downloaded once, broken page not retried, the notes request contains question/source/rules/temperature 0, and progress messages. **105 offline tests pass.**

##### The first real run: "Tell me everything about DeepSeek"
**15 sources, about 80 notes, 100 seconds**; 5 Tavily credits and 16 Gemini calls, no rate-limit errors. Pages skipped along the way, each handled correctly:

| Skipped | Why |
|---|---|
| kaggle.com discussion | 0 words — content only appears after JavaScript runs (C-007) |
| cloud.baidu.com article | Chinese, skipped |
| chat-deep.ai (twice) | HTTP 404 |
| ranksecure.ca | HTTP 403, blocks automated access |

A sample of the notes (each with its source URL in the output):
```
## What is DeepSeek and who founded the company?
   Source: https://en.wikipedia.org/wiki/DeepSeek
   - DeepSeek was founded in July 2023 by Liang Wenfeng, who also serves as the company's CEO.
   - DeepSeek was originally spun off from High-Flyer, a Chinese hedge fund that owns and funds the company.

## What are the main criticisms, controversies, or limitations facing DeepSeek?
   Source: https://www.securityinfowatch.com/...
   - Researchers at Cisco and the University of Pennsylvania found that DeepSeek-R1 failed 100% of 50 standard jailbreak tests.
```

##### What the run teaches us — notes are faithful, *sources* can be wrong
The notes copy each source accurately — including the source's mistakes:
- A company-profile site says DeepSeek was "founded by Liang Wenfeng **and Kim Benzie**". No other source mentions a second founder.
- One article says **R1** was trained for $5.6 million; two others give ~$5.6M as the cost of **V3**, and the search in Phase 1 found ~$294K reported for R1.
- An educational blog describes DeepSeek in generic terms ("Reinforcement Learning with Human Feedback", "tokenizer similar to BPE") that more technical sources (Sebastian Raschka's architecture gallery) describe much more precisely.

That is *exactly* why the next steps exist: judge source quality (Phase 2) and **detect contradictions between sources** (Phase 3) before writing the report. A researcher who repeats every source uncritically isn't a good researcher — and neither is an agent.

#### Task: The agent decides when it knows enough (done 2026-12-17)

**From recipe to agent.** Until now the loop was a fixed recipe: search once, read 3 pages, move on. Now, after every search round, the agent **looks at its own notes and decides what to do next**:

```
search → read pages → take notes → REFLECT: "is this question answered?"
                                     ├─ yes                → next sub-question
                                     └─ no, X is missing   → search again with a new query
```

This **observe → decide → act** cycle is the heart of what people mean by an *agent*. The decision step is often called **reflection** (the model reflects on its own progress).

##### The reflection step (`_reflect`)
The LLM gets the question, all notes so far (numbered by source, with URLs) and the queries already used, and answers in JSON:
```json
{"missing": "The exact cost is not officially confirmed by DeepSeek, and the current source is an unofficial blog",
 "enough": false,
 "next_search_query": "DeepSeek R1 technical report training cost"}
```
Its rules (`REFLECTION_SYSTEM_INSTRUCTION`): not enough if something important is missing, if key facts rest on **one source, estimates or weak blogs**, or if sources contradict each other; a follow-up query should look for **stronger, official sources** (the paper, the company's announcement, major news).

**Why `missing` comes before `enough`.** The model writes JSON from top to bottom, one token after another. If `enough` came first, it would give its verdict *before* thinking about gaps, and then explain it afterwards. Putting `missing` first forces "think first, then decide" — a small trick with a real effect.

##### Limits — an agent must always stop
An agent that decides for itself could, in principle, keep searching forever and use up the free quota. So there are **hard limits in code** (all in `config.py`):

| Limit | Value | What happens |
|---|---|---|
| `RESEARCH_MAX_ROUNDS_PER_QUESTION` | 3 | at most 1 planned + 2 follow-up searches per question |
| `RESEARCH_MIN_SOURCES_PER_QUESTION` | 2 | "enough" from fewer than 2 sources is overridden |
| `RESEARCH_MAX_SEARCHES` | 12 | whole-run Tavily budget |
| `RESEARCH_MAX_LLM_CALLS` | 45 | whole-run Gemini budget (notes + reflections) |

Plus: an empty or repeated query stops the question (no endless loop of the same search). The `Budget` class counts searches and LLM calls; it is reset at the start of each run. Every question records `queries` (all searches used) and `stop_reason` (`enough information`, `reached 3 search rounds`, `search budget used up`, `no new search query`, `reflection failed`), so you can always see *why* the agent stopped.

##### A real problem: the LLM said "enough" too easily (C-008)
The first version only asked the LLM. On "How much did it cost to train DeepSeek R1?" (1 page per round) it read one small blog with rough estimates and said **enough** — breaking its own instructions. LLMs tend to say "yes, done".

The fix has three parts: the **2-source rule in code** (prompt rules are suggestions; code rules always hold), `missing` before `enough`, and stricter wording. Same question, after the fix:
```
   read HTML 1518 words: DeepSeek R1 Training Cost Breakdown ...      (a blog)
   took 1 notes
   decided: missing The exact cost is not officially confirmed by DeepSeek, and the current source is an unofficial blog
   follow-up search 1: 'DeepSeek R1 technical report training cost'
   read HTML 2733 words: DeepSeek R1: Reasoning Model Benchmarks & How to Use
   took 5 notes
   decided: enough information
```
…and the new source cites the official figure: **$294,000** for R1 (147K H800 GPU hours, from the supplementary information of DeepSeek's September 2025 Nature paper), with **$5.576M** for the V3 base model it was built on. That also explains the "$5.6M for R1" mix-up from the first run.

**Lesson:** rules that *must* hold go in code; the prompt is for judgement.

##### Full run with reflection
"Tell me everything about DeepSeek": **15 sources, 5 searches, 20 LLM calls (+1 for the plan), 82 s**. All 5 broad questions were judged answered after one round of 3 sources — follow-ups happen when sources are few or weak, as in the R1 example. The reflection costs one extra Gemini call per round.

Two honest limits remain: the reflection does **not** yet notice small contradictions (the "Kim Benzie" co-founder from one profile site passed again), and it doesn't rate source quality page by page. Those are the next tasks: judge source quality (Phase 2) and detect contradictions (Phase 3).

##### Tests
17 new offline tests (28 for the researcher in total): stops when the LLM says enough; searches again with the LLM's new query; a follow-up round doesn't re-read pages already noted; stops at 3 rounds even if the LLM wants more; stops on an empty or repeated query; a failed or malformed reflection keeps the notes and stops the question; the search budget and the LLM budget stop the run safely; the budget is fresh for each run; the reflection request contains the notes, sources and used queries; and the C-008 rules (override with too few sources, fall back to the question as a query, accept "enough" once 2 sources exist, `missing` before `enough`). **122 offline tests pass.**

#### Task: Track every source used (done 2026-12-17)

**Why.** A research report is only as trustworthy as its sources. Every fact must be traceable to *which* page it came from, *what* that page is, and *when* we read it (web pages change). The report in Phase 3 will cite facts like this: "R1 scored 79.8 on AIME 2024 [2]", with a numbered source list at the end. This task builds that numbered list, and saves each run so it is never lost.

##### 1. When was the page read? (`Page.fetched_at`)
Every `Page` now gets a timestamp when it is downloaded, e.g. `2026-12-17T12:30:16+00:00` — the same idea as "accessed on" in a school bibliography. It is in **UTC** (the `+00:00`), so it means the same thing on any computer. The note-taking step copies it into `PageNotes.fetched_at`.

`field(default_factory=now_utc_iso)` means "call this function each time a `Page` is created" — so the stamp is the moment that page was made, not the moment the program started.

##### 2. The numbered source list (`ResearchResult.sources`)
The run walks through all findings in order and gives each new URL the next number:
```
[1] OpenAI o3 vs DeepSeek r1: Which Reasoning Model is Best?
    https://blog.promptlayer.com/openai-o3-vs-deepseek-r1-an-analysis-of-reasoning-models/
    HTML, published 2025-01-28, read 2026-12-17T12:30:16+00:00, 8 notes, used for question(s) [1]
```
- A page used for two sub-questions appears **once**, with `questions=[1, 2]` — one number per source, as in any bibliography.
- `result.source_id(url)` gives a URL's number; the script uses it to tag each note: `- DeepSeek-R1 supports a context length of up to 128,000 tokens ... [2]`.
- The list is **computed** from the findings each time (a `@property`), never stored separately — so it can never disagree with the notes.

##### 3. Saving a run (`research_agent/agent/run_store.py`)
A run costs searches, LLM calls and a minute or two. Now the script saves it automatically:
```
Saved to: ...\ai-agent\data\runs\20261217-180050_what-is-deepseek-r1.json
```
- **Format: JSON**, plain text you can open in any editor (about 10 KB for 5 sources). `run_to_dict` turns the Python objects into dicts and lists; `run_from_dict` rebuilds them. The test `save → load → compare` checks that nothing gets lost on the way.
- The file has a `"format": 1` field. If we ever change the layout, we bump the number, and old files give a clear error instead of loading wrongly.
- **File name:** local time + a "slug" of the topic (lowercase, words joined by `-`, no characters Windows forbids such as `:` or `?`).
- `data/` is git-ignored — research results stay on your laptop.
- Errors at the edge: a missing file, broken JSON, a wrong format or a missing field each raise `RunFileError` with a clear message.

**Show a saved run again** — instantly, with **no quota used**:
```powershell
.\.venv\Scripts\python.exe -m scripts.research --show data\runs\20261217-180050_what-is-deepseek-r1.json
```
This will be very useful in Phase 3: we can write and re-run the report step many times on the *same* saved research, without searching again.

##### Tests
`tests/test_run_store.py` (6 tests): save then load gives an identical run (including non-English text in the topic), the file is readable JSON with a source list, file names are readable and Windows-safe, and four kinds of bad file give `RunFileError`. Plus 2 researcher tests (sources numbered once in first-used order, with questions and note counts; fetch time kept) and 1 fetch test. **131 offline tests pass.**

##### Live check
"What is DeepSeek-R1?" with 2 questions × 2 pages: 5 sources, 3 searches, 8 LLM calls (+1 plan), 43 s, saved as 10.4 KB of JSON; `--show` printed it back in about 1 second.

The run also shows again why the next task matters:
- one source gives R1 a **published date of 2024-05-07** — eight months before R1 existed (page dates from websites are hints, not facts);
- the "**$5.6 million**" training cost for R1 appears again, from a news-style blog (the official figure is $294K for R1 on top of $5.576M for the V3 base model);
- one blog lists oddly exact "reward weights" (0.4 / 0.3 / 0.2 / 0.1) that appear in no technical source.

Now that every note has a numbered, dated source, the next step is to **judge how much to trust each source**.

#### Task: Judge source quality (done 2026-12-17)

**Why.** Search engines rank pages by *relevance*, not *truth*. For DeepSeek, the top results were often SEO blogs and content farms, and our notes copied their mistakes faithfully. A good researcher asks of every source: *who published this, and why should I believe it?* Now the agent asks that too.

##### Rating each page — for free
The page is already being read by Gemini to take notes, so we ask it to rate the source **in the same call** (no extra calls, no extra quota). The note-taking JSON now starts with:
```json
{"source_type": "blog",
 "reliability": "low",
 "reliability_reason": "The source is a personal Medium blog post with sensationalized claims and lacks rigorous editorial oversight or primary citations.",
 "relevant": true,
 "notes": ["..."]}
```
- **`source_type`**: official, academic, news, reference, blog, forum, other.
- **`reliability`**: high (official/primary, peer-reviewed, established news), medium (reference works like Wikipedia, specialist publications, technical blogs with a named author and sources), low (content farms, anonymous or promotional pages, vague or unsourced claims, forums).
- **`reliability_reason`**: one sentence, so *you* can check every rating.

**`Literal` — fixed choices.** In the pydantic model, `reliability: Literal["high", "medium", "low"]` means only those three words are allowed. Gemini receives this as an "enum" in the schema, and if a reply ever contains anything else (say `"very good"`), validation fails and the page is recorded as a failed note — never a crash.

##### How the ratings change what the agent does
1. **The reflection step sees them:** `[Source 2] ... (https://...) - blog, reliability low`. Its rules say key facts on low-reliability sources are not enough, so it searches for stronger ones.
2. **A rule in code:** low-reliability pages keep their notes, but **don't count** towards the 2-source minimum (`trusted_sources()`). Two weak blogs = zero trusted sources = search again.
3. **They are saved** with every source (run file format 2; old format-1 files still load, with `unknown` ratings), and printed in the source list. The report will use them in Phase 3.

##### The full live run
"Tell me everything about DeepSeek": **27 sources, 9 searches, 36 LLM calls (+1 plan), 216 s.** 4 of the 5 questions now did a follow-up search because their first sources were weak, for example:
```
   read HTML 699 words: DeepSeek AI's Shocking Impact on Global Markets & AI🔥
   took 5 notes (blog, reliability low)
   ...
   decided: missing The claims about Nvidia dropping 70% in a single day are factually exaggerated/unreliable ...
   follow-up search 1: 'Nvidia stock market crash DeepSeek January 2025'
```
— the agent spotted an exaggerated claim in a low-rated blog and went looking for real financial news.

The cost: more searches and calls. 36 of the 45-call budget were used; a bigger topic could reach the limit, and the budget would then stop the run safely.

##### Two real problems found by reading every rating
**C-009 — the reflection didn't know today's date.** It called 2026 release dates "future or speculative projections". The LLM only knows the world up to its training data; the planner was told today's date, the reflection wasn't. Fixed: the reflection prompt now starts with `Today's date is 2026-12-17.`

**C-010 — ratings fooled by surface signals.** A community GitHub repo named `deepseek-official-tracker` was rated **official, high** (because of its name!), while another page of the *same* repo got low. A content site got "news, high" because it was "detailed and structured". Three rules were added: *official* means published by the organisation itself; detail is not reliability; same website → same rating. Re-rating the same pages:

| Page | Before | After |
|---|---|---|
| community "official" tracker (GitHub) | official / high | reference / **low** |
| scriptbyai.com timeline | news / high | blog / medium |
| deepseek-usa.ai comparison | news / medium | blog / medium |
| Wikipedia | reference / high | reference / medium (matches the rules) |
| Medium post (control) | blog / low | blog / low |

**Lesson:** an LLM's rating is a *judgement*, not a fact. Define each category precisely, read the real outputs, and treat ratings as hints — the report will say "according to a low-reliability source" rather than hide or blindly trust anything.

##### Tests
8 new offline tests (139 in total): ratings stored on notes and sources; the request asks for a rating with the right fields first; an invalid rating value is a failed note, not a crash; low-reliability pages don't count towards the minimum (the agent keeps searching up to 3 rounds); the reflection request shows each rating; today's date is the first line of the reflection; the anti-surface-signal rules are in the instructions; old run files still load. **139 offline tests pass.**

#### Task: Logging — see every step the agent takes (done 2026-12-17)

**Progress vs. logs.** The agent already prints short progress lines ("took 8 notes"). Those are for the person watching, and they vanish when the window closes. A **log** is different: a detailed, permanent record of *everything*, for whoever needs to understand a run afterwards — like a flight recorder ("black box") in an aeroplane. When an agent does something odd, the log is how you find out why.

##### How Python's `logging` works (the 3 ideas you need)
1. **Loggers write records.** Each module has one line at the top:
   ```python
   logger = logging.getLogger(__name__)   # e.g. "research_agent.tools.fetch"
   ```
   and then writes records like `logger.debug("fetched %s: %d words", url, words)`.
2. **Levels say how important a record is:** `DEBUG` (fine detail) < `INFO` (normal steps) < `WARNING` (something went wrong but we recovered, e.g. a retry) < `ERROR` (something failed).
3. **Handlers decide where records go** (a file, the screen…). Library code never sets handlers — only the *program* does, once, at start-up. That's why the agent code still doesn't care whether it runs from a script, a CLI or a web server.

Logger names form a tree: `research_agent.llm` and `research_agent.tools.fetch` are both children of `research_agent`. `setup_logging` puts one file handler on `research_agent`, so records from every module of ours arrive in one file — and records from other libraries don't.

**Why `logger.debug("... %s", url)` and not an f-string?** The `%s` values are only filled in if the record is actually written — a small saving, and the standard style.

##### What gets logged
| Module | What it records |
|---|---|
| `planner` | the plan: every sub-question and its search query |
| `llm` | every call: purpose (`_LLMNotes`, `_LLMReflection`, …), model, tokens in/out, seconds, attempts; every failed try as a WARNING |
| `search` | query, number of results, time, every URL with its score |
| `fetch` | words, language, truncation, redirects, time — or why it failed |
| `researcher` | every progress message, each source's rating reason, each reflection's full decision, a summary per question (sources, trusted sources, queries, stop reason, skip reasons) and a run summary |

The run summary now includes **tokens**, counted by the `Budget`: free tiers limit tokens per minute and per day, so it's worth seeing how many a run uses.

##### Keeping keys out of logs (`SecretFilter`)
A log file is exactly where secrets leak by accident — an error message from a library might contain an API key. `SecretFilter` is attached to the log file handler: before any record is written, it replaces every API key value from the environment with `***` (in the message *and* in error tracebacks). Values shorter than 8 characters are ignored, so normal words are never hidden. After the live run, a check confirmed: neither real key appears in the log.

##### Using it
```powershell
.\.venv\Scripts\python.exe -m scripts.research "What is DeepSeek-V3?" --questions 2 --pages 2
```
prints `Log file: ...\logs\20261217-181704_what-is-deepseek-v3.log` at the start and end. Open it in any editor. A few real lines:
```
18:17:36 DEBUG   research_agent.agent.researcher:    reflection: enough=True missing='' next_query='' (2 sources, 1 trusted)
18:17:36 INFO    research_agent.agent.researcher: decided: missing only 1 trusted source(s); need 2
18:17:46 WARNING research_agent.llm: LLM gemini-2.5-flash try 1 failed: 503 UNAVAILABLE
18:17:49 WARNING research_agent.llm: LLM gemini-2.5-flash try 2 failed: 503 UNAVAILABLE
18:17:54 DEBUG   research_agent.llm: LLM call (_LLMNotes) ok: model=gemini-2.5-flash tokens in=634 out=66 time=8.2s attempts=3
18:19:03 INFO    research_agent.agent.researcher: research run finished: 4/12 searches, 13/45 LLM calls, 24111 tokens in, 2645 tokens out
```

##### What the first real log taught us
The run took 120 s for 8 sources. The log showed why, in a minute:
- **Gemini's free tier was busy:** 6 tries failed with `503 UNAVAILABLE` and were retried automatically; some calls took 8–12 s. Not our code.
- **The code rule worked:** the LLM said "enough" with 2 sources of which only 1 was trusted, and the code overrode it (the first line above).
- **A real waste (C-011):** a Scribd link returned a 46-word page titled **"Client Challenge"** — a "are you a robot?" page, not an article. It passed the 30-word minimum, so the agent spent a Gemini call (with 2 retries) to learn it was "not relevant". This is now a small task in PLAN.md: recognise bot-check pages in the fetcher.
- When the code overrides "enough" and the LLM gave no query, the fallback query is the whole sub-question — a long search, but it worked (Tavily found relevant pages).

**Lesson:** tests with fake pages can't show you real-world waste. Logs of real runs can.

##### Tests
`tests/test_logging_setup.py` (9 tests): keys hidden in messages, arguments and tracebacks; short values not hidden; a real log file never contains a fake key set in the environment; log file names; only our records reach the file, at the right levels; each run gets its own file; the researcher logs progress, rating reasons, a per-question summary and a run summary with token totals; the LLM client logs retries and tokens. Logging settings are global for the whole program, so an `autouse` fixture restores them after each test (and closes the file, since Windows locks open files — C-001). **148 offline tests pass.**

#### Task: Skip bot-check pages (done 2026-12-17)

**The problem (found in a log, C-011).** Some websites answer programs like ours with an *"are you a robot?"* page instead of the article — Scribd returned a 46-word page titled **"Client Challenge"**. It passed our 30-word minimum, so the agent paid a Gemini call (plus two retries) to learn it was "not relevant".

**The fix: recognise them in the fetcher, before any LLM call.** `is_bot_check_page(title, text)` in `fetch.py` says yes if:
1. the title is a **known bot-check title** — `client challenge`, `just a moment...`, `attention required!`, `robot check`, `access denied`, … (compared in lowercase, and the *whole* title must match), **or**
2. the page is **short** (under 300 words, `FETCH_BOT_CHECK_MAX_WORDS`) **and** contains a robot-check phrase — "verify you are human", "checking your browser", "enable JavaScript and cookies to continue", "captcha", …

The fetcher then raises `FetchError("Bot-check page ('Client Challenge'), the site wants a human visitor: ...")`, and the research loop simply moves to the next search result, as with any failed page.

**Why the two careful details?**
- **Exact title match:** a news article titled *"Access denied: why Italy blocked DeepSeek"* contains the words "access denied" but is a real article. Only a page whose whole title *is* "Access Denied" is a bot check.
- **Phrases only on short pages:** an article about AI solving CAPTCHAs will contain "captcha" and "verify you are human" many times. Real bot-check pages are always short; real articles are usually long.

Why not just raise the minimum word count? Because good sources can be short: Sebastian Raschka's DeepSeek-V3 architecture page is 155 words and full of facts.

**A small surprise: trafilatura edits titles.** The first test run failed for Cloudflare's page *"Attention Required! | Cloudflare"*. Checking showed that trafilatura removes the site name after `" | "` from titles (it does the same to *"DeepSeek explained | TechSite"* → *"DeepSeek explained"*). So the shortened form `attention required!` was added. **Lesson:** look at what a library does to your data before you write rules about it.

**Also respectful:** we *skip* these pages; we don't try to trick the site. If a site doesn't want bots, that's its choice (CLAUDE.md: respect websites).

##### Tests and live check
12 new offline tests: 5 known titles, 3 phrases on short pages, a long CAPTCHA article that must be kept, titles that only *contain* the words, the normal article, and the shortened Cloudflare title. **160 offline tests pass.**

Live (downloads only, no quota): the real Scribd link is now skipped as `Bot-check page ('Client Challenge')`; Wikipedia, Raschka (155 words), Reuters via Yahoo (392), a 244-word glossary page and Emergent Mind are all kept.

#### Task: Test on 3 sample topics (done 2026-12-17)

**Why.** Every test so far used DeepSeek. An agent can look good on one topic and fail on another, so we ran it on three very different ones, then read the saved runs and logs.

| Topic | What it tests |
|---|---|
| "How do mRNA vaccines work?" | settled science with many trustworthy sources (health agencies, journals) |
| "Is intermittent fasting effective for weight loss?" | a contested health topic full of SEO blogs and mixed evidence |
| "What's new in Python 3.14?" | a recent technical topic with official documentation, and 2025–2026 dates |

##### Results
| | mRNA vaccines | Intermittent fasting | Python 3.14 |
|---|---|---|---|
| Sub-questions | 5 | 4 | 4 |
| Sources (high / medium / low) | 18 (4 / 9 / 5) | 21 (4 / 8 / 9) | 22* (8 / 4 / 10) |
| Searches / LLM calls (of 12 / 45) | 7 / 28 | 7 / 28 | 9 / 34 |
| Tokens in / out | 78,056 / 5,763 | 78,258 / 6,635 | 75,748 / 5,881 |
| Time | 5 min 52 s | 4 min 42 s | 5 min 52 s |
| Gemini tries that failed (retried) | 12 | 13 | 33 |
| Pages lost to "All models failed" | 2 | 1 | 3 |

\* 3 of these were the same page — see C-012 below.

**What went well**
- All three runs finished, within budget, with no crashes — failures (403, 404, German and Chinese pages, empty Facebook/YouTube pages) were skipped as designed.
- **mRNA:** the question on vaccine stability got 3 *high* academic sources (Nature, MDPI journals) in one round.
- **Python 3.14:** when the first results were blogs, the agent wrote its own follow-up queries like `site:docs.python.org/3/whatsnew/3.14.html removed deprecated` and found the **official documentation** — exactly the behaviour we hoped the reliability ratings would cause.
- **Intermittent fasting:** 9 of 21 sources were rated low (SEO health blogs) — the ratings keep them clearly marked, and follow-up searches went looking for clinical studies.
- **The date fix works live (C-009):** the Python topic is full of 2025–2026 dates, and the reflection never called them "future" again.

**What the test found**
1. **One page counted as three sources (C-012, fixed now).** `docs.python.org/3/whatsnew/3.14.html`, `...#removed` and `...#:~:text=...` were treated as different pages. The part after `#` is a "fragment": it only tells the browser where to scroll and is never sent to the server. Worse than the duplicates: one page could satisfy the "2 trusted sources" rule on its own. Fix: `page_address(url)` removes the fragment before pages are compared, downloaded or cited.
2. **Pages lost when Gemini is busy (C-013, open → new task).** The logs show the main model failing with `503 UNAVAILABLE` (up to 33 times in one run) and the fallback model answering `429 RESOURCE_EXHAUSTED` — its smaller free quota was already used up. So the fallback can't help, and 6 of about 95 pages were lost. Most of the run time also went into these retries. This needs a design change (longer waits or a second pass), so it is the next task.
3. **Health topics are dominated by SEO blogs** (17 of 21 sources were blogs). Tavily's basic search ranks them highly; the agent mostly compensates with low ratings and follow-up searches, but only 1 academic source was found. An idea for later: encourage `site:` queries towards authoritative domains (`nih.gov`, journals), as the agent did by itself for Python.
4. **Ratings are sensible but not perfect:** e.g. MedlinePlus (from the US National Library of Medicine) was rated "reference, medium", where "official, high" would fit better; `blog.python.org` was "official" for one post and "blog" for another. Ratings remain hints (C-010).
5. When the code overrides "enough" and the LLM gave no new query, the fallback query is the whole sub-question — long, but it worked.

**Cost picture:** a full run on a normal topic uses about 7–9 searches, 28–34 Gemini calls and ~75–80k tokens. With Tavily's free 1,000 searches a month that is roughly 100+ research runs a month.

##### Tests
3 new offline tests for C-012 (fragments removed; the exact Python-docs case counts as one source and is downloaded once). **163 offline tests pass.**

#### Task: Survive busy periods and used-up quotas (done 2026-12-17)

**The problem (C-013).** In the 3-topic test, 6 pages were lost: the main model (`gemini-2.5-flash`) said **503 — busy**, the fallback (`gemini-3.8-flash`) said **429 — RESOURCE_EXHAUSTED**, and after 6 failed tries in about 12 seconds the client gave up.

**First, measure.** Two questions before changing anything:
1. *How long are the busy spells?* The log timestamps answer it: after 5 of the 6 lost calls, the **next** Gemini call succeeded within **1–8 seconds**. We were simply giving up a little too early.
2. *What does the fallback's 429 really say?* Reading the full error (not just the code):
   ```
   Quota exceeded ... Generate content requests per day limit exceeded on Free Tier ...
   limit: 20, model: gemini-3.8-flash ... Please retry in 18h37m11s
   ```
   A **daily** limit of 20 requests, already used up. Retrying it during a run is pointless — yet every lost call spent 3 tries and two waits on it.

**Lesson: "429" can mean "wait a few seconds" or "come back tomorrow".** The two need opposite handling, so the code must read the error's details.

##### The fix, in `LLMClient.generate()`
1. **Read the retry delay from a 429.** Gemini includes it as `RetryInfo` (e.g. `"retryDelay": "67031s"`); `retry_delay_seconds()` reads it.
   - **Short (≤ 60 s):** a per-minute limit — wait exactly that long, then retry.
   - **Long (> 60 s):** the quota is used up — **mark the model "out of quota" until then** and skip it immediately, in this call *and all later calls* of this client. `describe_duration()` turns 67031 s into "18h 37m" for the log.
2. **Cool-down and a second pass.** If *every* model failed with temporary errors (503, 504, network), wait **20 s** (`LLM_COOLDOWN_SECONDS`) and go through the models once more (`LLM_PASSES = 2`) — instead of losing the page.
3. **Stop cleanly when everything is out of quota.** A new error type, `LLMQuotaError`, is a *subclass* of `LLMError` — so every `except LLMError` in the project still catches it, while the researcher can catch it specially. When it does, it stops calling the LLM **and stops searching** for the rest of the run (a search costs a Tavily credit, and without the LLM its pages can't be read). Everything found so far is kept; the remaining questions get `stop_reason = "Gemini free quota used up"`.

The research script also handles an LLM failure during **planning** now — it used to crash with a long traceback.

**Subclass, in one sentence:** `class LLMQuotaError(LLMError)` means "an `LLMQuotaError` *is an* `LLMError`, just a more specific kind" — like "a sparrow is a bird".

##### Tests (with a fake busy Gemini and a fake clock)
10 new tests: a call rescued on the second pass after the 20 s cool-down; still a clear error when busy on both passes; a daily-quota 429 → the fallback is tried **once** and skipped in later calls; a short rate limit → wait as told; a 429 without retry info → normal backoff; all models out → `LLMQuotaError` with **no further requests**; a model is used again once its quota resets (the fake clock moves an hour ahead); reading retry delays; formatting durations; and the researcher stopping searches once the quota is gone. Older tests keep `passes=1` so they still test exactly what they tested before. **173 offline tests pass.**

##### Live check
The fallback really was out of quota, which made a perfect live test:
```
LLM gemini-3.8-flash try 1 failed: 429 RESOURCE_EXHAUSTED
LLM gemini-3.8-flash: free quota used up, skipping it for 18h 34m
LLMQuotaError after 0.6s: The free Gemini quota is used up for every model (resets: gemini-3.8-flash in 18h 34m). Try again later.
second call: LLMQuotaError after 0.00s (no request sent)
```
— before, that was 3 tries and ~6 s of waiting, every time. The live LLM and planner tests pass. The second-pass rescue can't be forced live (Gemini isn't busy on demand), so it is verified by the offline tests.

**Something to know about the free tier:** each model has its own **daily request limit** (the fallback: 20 per day). A full research run makes about 30–35 Gemini calls. The main model's daily limit isn't known yet; you can see your limits and usage at aistudio.google.com/rate-limit.

**Phase 2 is complete.** The agent plans, researches, rates its sources, decides when it knows enough, keeps a numbered and dated source list, saves every run, logs every step, and handles the free tiers' bad moments.

### Phase 3 — Analysis and report writing

**Goal of the phase:** turn the research notes into a readable report in which every fact carries its source. It is built in small steps: first combine the notes, then flag contradictions, then write and save the Markdown report.

#### Task: Combine notes per sub-question (done 2026-12-17)

**The problem.** After research, a sub-question has many separate notes, page by page: 18 to 46 per question in the DeepSeek run. Many say the same thing ("DeepSeek was founded in 2023 by Liang Wenfeng" came from 3 pages), and they are in reading order, not importance order. A report can't just paste them.

**The idea: the LLM writes, the code checks.** (Decision D-035.)
1. **The prompt numbers every note with its source:** the run's numbered source list (D-030) is reused, so a note from source 3 is shown as `[3] DeepSeek is funded by High-Flyer.` The prompt also lists each source's type and reliability rating.
2. **The LLM merges them into at most 10 key points**, most important first, in a fixed JSON shape (structured output, as in D-027):
   ```json
   {"key_points": [{"text": "DeepSeek was founded in July 2023 by Liang Wenfeng.", "source_ids": [1, 2, 3]}]}
   ```
   Its rules: only facts from the notes (no outside knowledge); the same fact from several sources = ONE point listing ALL of them; keep names, numbers and dates; facts that only come from low-reliability sources are worded as claims ("According to some sources, ..."); if notes disagree, state both versions.
3. **The code checks every citation** (`check_key_point`). The LLM can make mistakes, so the rule "every fact carries its source" is enforced in code, not left to the prompt:
   - a source number that doesn't exist, or that gave no notes for *this* question, is removed (and recorded in `problems`);
   - a point left with no valid source is **dropped**;
   - a point whose sources are all rated *low* is marked `weak`, so the report can show it as uncertain.

What the code *can't* check: whether source 3 really says that sentence. That is a later Phase 3 task ("every claim has a source").

**The code** — `research_agent/report/synthesis.py`:
- `build_synthesis_prompt()` builds the numbered prompt;
- `synthesize_question()` makes one LLM call for one sub-question and returns a `QuestionSynthesis` (question, `key_points`, `problems`). It never crashes: an LLM failure or broken JSON is written into `problems` and the section is left empty. A question with no notes makes no LLM call;
- `synthesize_run()` does it for every sub-question (one call each) and returns a `RunSynthesis`.

To try it on a saved run (no searches, ~1 Gemini call per sub-question):
```powershell
.\.venv\Scripts\python.exe -m scripts.synthesize data\runs\20261217-180909_tell-me-everything-about-deepseek.json
```

**Tests.** 12 offline tests with a fake LLM: the prompt numbers notes correctly (and a page used by two questions keeps one number); duplicate facts become one point with all sources; a citation to another question's source is removed; points with no valid source are dropped; low-only points are `weak`; text is tidied and the number of points is capped; LLM failures and broken JSON are recorded, not raised; a run makes one call per question with notes. **185 offline tests pass.**

**Live check on the saved "Tell me everything about DeepSeek" run** (174 notes, 27 sources):
- 4 of 5 sections done in 108 s: **30 key points from 128 notes**. The code had to remove **no** citations: Gemini cited correctly every time.
- Duplicates were merged as intended, e.g. the founding facts from 3 sources became one point citing `[1][2][3]`; V3's parameter count became one point citing 5 sources.
- Two market-impact points rested only on low-rated sources and were marked *weak*, and the LLM worded one as "According to some sources, ...".
- Differing figures were kept as ranges rather than one picked silently, e.g. Nvidia's one-day loss "$593 billion to $600 billion" and V3's training cost "$5.56 million to $5.8 million". Real contradiction handling is the next task.
- **Question 5 (controversies) failed:** Gemini was busy (503) on both passes, even after the 20 s cool-down (C-013's fix doesn't rescue every busy spell). Retrying that one question a minute later worked: 10 key points (bans in several countries, the exposed database found by Wiz, data stored in China, ...), all citations valid. So the report writer should retry a failed section once; that is now in PLAN.md.


#### Task: Detect contradictions between sources (done 2026-12-17)

**The problem.** Sources sometimes disagree. A careless report would pick one version (maybe the wrong one) and the reader would never know. A good report says: *"sources disagree: A says X [1], B says Y [2]"*.

**What counts as a contradiction?** Different, *incompatible* answers about the **same thing**: a different number, date, name, or yes/no. The prompt also lists what is **not** one, because otherwise the LLM flags everything:
- rounding ("$5.58M" vs "about $5.6M");
- one source giving extra detail;
- values that changed over time (a price in 2024 vs 2026);
- one source being more cautious than another.

**How it works (D-036).** No extra Gemini call: the synthesis call (previous task) already reads every note of the question, so its JSON answer simply gets a second list:
```json
"contradictions": [{
  "subject": "Nvidia's single-day stock drop in January 2025",
  "claims": [{"text": "Nvidia's stock plummeted 70% in a single day.", "source_ids": [16]},
             {"text": "Nvidia fell almost 17% on January 27, 2025.",    "source_ids": [20]}],
  "explanation": ""}]
```
The code checks it like the key points (`check_contradiction`): each version must keep at least one valid source for this question; there must be at least **two** versions, from at least **two different** sources (one page can't "contradict itself" here); a version backed only by low-reliability sources is marked *weak*. Anything that fails is dropped and written to `problems`.

**Live check** (two saved runs, 9 Gemini calls, no searches):
| Run | Flagged | Verdict |
|---|---|---|
| DeepSeek | Nvidia's one-day drop: **70%** (low-rated blog, *weak*) vs **16.5%** and **almost 17%** (news, high) | ✅ real, and the weak version is clearly marked |
| DeepSeek | Data stored "in China" (4 sources) vs "in China **and Russia**" (1 source) | ⚠️ borderline: the second adds a place rather than denying the first, but an unusual claim from one source is worth showing |
| Fasting | Eating window under 8 h: **91%** higher heart-death risk (a preliminary conference abstract) vs **135%** (two articles) | ✅ real |

**What I found by checking the output against the notes:**
1. **An invented reason (C-014).** For the fasting case, the first version wrote as the "possible reason": *"the 135% figure comes from a subsequent study analysis of a larger dataset"*. **No note says that.** The code checks *sources*, but can't check free text. Fix: the explanation must be a reason a note itself states, otherwise empty ("never guess one"), and the script labels it "reason given in the notes (not checked)". Two re-runs had no invented reason. **Lesson: every free-text field an LLM fills is a place it can make things up.**
2. **Results vary between runs.** Run twice on the same notes: once 0 contradictions, once the 91% vs 135% one. Detection is an LLM judgement, not a guarantee.
3. **The R1-vs-V3 "$5.6M" mix-up is not caught.** In the DeepSeek run, one note says *V3* cost ~$5.6M and another says *R1* cost ~$5.58M; others are in a different sub-question. From the notes alone these look like two different models, and spotting the mix-up needs knowing that R1 was built on V3 (with its own, much smaller extra cost). Contradictions are also only searched *within* one sub-question. A run-wide check could be added later (D-036, option C).

**Tests.** 6 new tests: a real contradiction is kept with each version's sources and the weak version marked; no contradictions is normal; a version with no valid source drops the contradiction; one source can't contradict itself; one version isn't enough; the prompt contains the "not a contradiction" and "never guess" rules. **191 offline tests pass.**

#### Task: Generate the Markdown report (done 2026-12-17)

**What you get.** One Markdown document per research run (Markdown is plain text with simple marks: `#` for headings, `-` for bullet points, `>` for a quote box; most editors and GitHub show it nicely formatted):
```
# Tell me everything about DeepSeek
*Research report · researched 2026-12-17 · 26 sources · written by an AI research agent ... check important facts*

## Summary
DeepSeek is a Chinese artificial intelligence company based in Hangzhou, founded in July 2023 by
Liang Wenfeng and spun off from the quantitative trading firm High-Flyer. [1][2][3] ...

## 1. What is DeepSeek and who are the key founders and figures behind it?
- DeepSeek is a Chinese artificial intelligence company ... founded in July 2023 by Liang Wenfeng. [1][2][3]
...
## 4. What has been the economic and market impact ...
- According to some sources, Microsoft scaled back ... [20] *(uncertain: only low-reliability sources)*

## 5. What controversies ...
> ⚠️ **Sources disagree: Server storage locations for user data**
> - DeepSeek stores all user data on servers in China. [22]
> - A technical review found that DeepSeek ... stores them on servers in China and Russia. [24]

## Open questions
- Do DeepSeek's data transfers involve servers located in Russia alongside China?

## Sources
1. DeepSeek (2023): Founder Liang Wenfeng — <https://corpdigest.com/...> (blog, reliability medium, published 2026-12-15, read 2026-12-17)
```

**How it is built (D-037)** — `research_agent/report/writer.py`:
1. **Sections:** each sub-question's notes become key points and contradictions (the two previous tasks; 1 Gemini call each). If a call failed (usually Gemini busy, C-013), it waits 30 s and **retries that section once**.
2. **Summary and open questions:** one more Gemini call reads **only the checked key points** (not the raw notes) and returns summary sentences, each with source numbers, plus questions the research couldn't answer well. The code checks the summary's citations exactly like the key points, and a summary sentence may only cite sources that some key point cites. So **every sentence in the report has passed a code check**. This call is also retried once.
3. **`render_markdown()`** puts it together. Two details:
   - **Renumbering.** The run numbers *every* source it read (27 in the DeepSeek run); some are never cited. Listing them all would give gaps like [1][2][5]. So the report lists **only cited sources, renumbered 1, 2, 3… in the order they first appear** (`report_numbering()`, a small dictionary "run number → report number").
   - **Honesty markers:** a disclaimer line under the title, *uncertain* points marked, contradictions in "⚠️ Sources disagree" boxes, a sentence when a section has no sources or couldn't be written, and each source's type, reliability and dates. Long titles are cut at 100 characters.

Why not one big "write the report" call? Because its citations would be free text that code can't check — exactly the risk D-035 avoids. Here the LLM writes small, structured pieces and code assembles them.

Try it (≈6 Gemini calls for a 5-question run, no searches):
```powershell
.\.venv\Scripts\python.exe -m scripts.report data\runs\20261217-180909_tell-me-everything-about-deepseek.json > report.md
```
Progress lines go to the screen; only the report goes into `report.md`. (Saving to `reports/` automatically is the next task.)

**Live check (DeepSeek run).** A 109-line report: 5 sections, 39 key points, 26 cited sources.
- **The retry worked:** section 4 failed (Gemini busy), was retried after 30 s and succeeded. In an earlier attempt the *summary* failed instead; it had no retry then, so I added the same retry for it.
- **A real problem found by reading the report (C-015):** section 1 showed two "Sources disagree" boxes that aren't disagreements: "spun off on July 17, 2023" vs "founded in July 2023", and "2015" vs "June 2015". One version is just *more precise*. I added that rule with these exact examples to the prompt; two re-runs of that section flagged nothing. Lesson: concrete examples of the mistake work better than a general rule.
- Weak points are marked (e.g. Microsoft scaling back data centres, from one low-rated source), and the open questions point at exactly those weak claims.
- Still visible: publication dates from pages are unreliable (Wikipedia shows "2024-11-26"), and one source's URL from the search results is odd (`https://git@github.com/...`). Both come from earlier steps; the report shows them as found.

**Tests.** 14 new offline tests: one call per question with notes plus one for the summary; summary citations checked; a failed section and a failed summary are retried once after the wait (and the report says so if they fail twice); the overview prompt marks uncertain points and contradictions; all parts appear in order; sources renumbered in order of first citation, uncited ones left out; weak points and contradictions marked; the source line format; long titles shortened. **205 offline tests pass.**

#### Task: Clickable citations (done 2026-12-17)

**What changed.** In the report, every `[n]` is now a **link**: click it and the page jumps to source n in the list at the bottom. There, the source's **title is a link to the web page**, followed by the website's name, its type, reliability rating and dates:

> …at a fraction of the cost of Western competitors. **[4]** **[5]**
> …
> 4. <u>Significance of DeepSeek R1 Model: Disruption, Trust, and the Future of AI</u> — build5nines.com (…, published 2025-01-28, read 2026-12-17)

**How it works in Markdown** (D-038). Two small pieces:
1. A **link** in Markdown is `[text](target)`. A target starting with `#` means "a place in this same page". So a citation is written `[[4]](#source-4)`: the text is `[4]` (with its brackets), the target is the place called `source-4`.
2. That place is an **anchor**: an empty HTML tag `<a id="source-4"></a>` at the start of source 4's line. Markdown allows small pieces of HTML; viewers jump to the element whose `id` matches.

`cite_links()` writes the links; `source_anchor(4)` gives `"source-4"`, so both sides always use the same name. The title link uses `[Title](<url>)`: the angle brackets allow URLs containing spaces or brackets, and any `[` `]` inside a title are escaped (`\[`) so they can't break the link.

**Why link to the source list and not straight to the page?** In the list the reader first sees *what* the source is: its title, website and reliability rating. From there one more click opens the page.

**Also:** sources from runs saved before rating existed (D-031) now show "not rated" instead of "unknown, reliability unknown".

**Tests.** Updated the expected Markdown, and added: a test that **every citation link has exactly one matching anchor** (no link points nowhere, no source is listed twice), and that brackets in titles are escaped and the website name is clean (`www.reuters.com` → `reuters.com`; the odd `git@github.com` URL → `github.com`). **207 offline tests pass.**

**Live check in a browser.** I wrote a real report from the saved "What is DeepSeek-R1?" run (3 Gemini calls), turned the Markdown into a web page and clicked a `[4]`:
- The first try, opening the file directly in the app's browser pane, didn't jump. The pane opens local files as a `data:` page, which ignores in-page links (the anchor itself was fine: scrolling to it by code worked).
- Served from a small local web server (`http://localhost`), clicking `[4]` **jumped to source 4** in the list; the 46 citation links had 0 broken targets. Lesson: test in conditions like the real ones.

#### Task: Save reports to `reports/` (done 2026-12-17)

**What changed.** The report script now **saves** the report instead of only printing it:
```powershell
.\.venv\Scripts\python.exe -m scripts.report data\runs\20261217-184516_what-s-new-in-python-3-14.json
...
Report saved: C:\Users\Gen 10\Downloads\ai-agent\reports\20261217-184516_what-s-new-in-python-3-14.md
```
Add `--print` to also see it on screen. Open the `.md` file in VS Code (Ctrl+Shift+V shows the preview, with clickable citations).

**How (D-039)** — `save_report()` in `writer.py`:
- **Name = the run's name.** `data/runs/X.json` → `reports/X.md`, so you always know which research a report came from.
- **Never overwrite.** Writing a second report from the same run gives `X-2.md`, then `X-3.md`: a `while path.exists()` loop tries the next number. Earlier versions stay for comparison.
- **UTF-8.** The file is written as UTF-8 so characters like ⚠️, “quotes” or 深度求索 survive (Windows' default encoding can't hold them all).
- **Not in git.** Reports are research *output*, like the saved runs in `data/`, so `.gitignore` now has `reports/*.md`. The folder itself stays (its `.gitkeep` file). To share a report, copy the file.

**Tests.** 4 new: the run's name is used; without a name it is time + topic; an existing report is never overwritten (`run.md`, `run-2.md`, `run-3.md`, and the first keeps its text); special characters survive. **211 offline tests pass.**

**Live check.** The Python 3.14 report was saved as `reports/20261217-184516_what-s-new-in-python-3-14.md` (7 KB), and `git check-ignore` confirms git ignores it. But the run also hit a **real problem (C-016, open):**
- Sections 1 and 2 were written; then gemini-2.5-flash answered **429 "retry in 17h 41m"**, and so did the fallback. The client (D-034) took that as "daily quota used up" and stopped calling Gemini, so sections 3–4 and the summary say they couldn't be written. The report was still saved, honestly marked.
- **Three minutes later, gemini-2.5-flash answered a test call normally.** Why? Unknown: the log only says "429 RESOURCE_EXHAUSTED", not *which* limit Google reported (per day, per minute, tokens). That is the real lesson: **log enough to explain a failure the first time it happens.** A PLAN task now covers logging the full quota details, and not wasting the 30 s report retries when the quota is gone.

#### Task: Log what a 429 really says (C-016) (done 2026-12-17)

**Why.** In the previous task gemini-2.5-flash said "429, retry in 17h 41m", yet answered normally 3 minutes later, and our log couldn't tell us why: it only said `429 RESOURCE_EXHAUSTED`. Google's error says much more. Inside it there is a **QuotaFailure** part naming the exact limit that was hit:
```
quotaId:    GenerateRequestsPerDayPerProjectPerModel-FreeTier   ← requests per DAY
quotaValue: 20                                                   ← the limit
model:      gemini-3.8-flash
```
(Other ids would say `...PerMinute...` or name a token count instead.)

**What changed** (`llm.py`):
- `quota_details(error)` pulls those fields out of the error (it copes with several limits at once, or missing fields), and every 429 now writes one extra log line:
  ```
  LLM gemini-3.8-flash quota details: GenerateRequestsPerDayPerProjectPerModel-FreeTier (limit 20, model gemini-3.8-flash); retry delay: 17h 35m
  ```
- `LLMClient.out_of_quota()` answers "is every model out of quota right now?". The report writer asks it before its 30 s retry waits: if the quota is gone, waiting can't help, so it says *"not retrying: Gemini's free quota is used up"* and moves on.

**What did NOT change:** the rule "a 429 with a long delay → skip that model until then" (D-034). Changing it after one unexplained event would be guessing; the next time it happens, the log will show which limit Google reported.

**Tests.** 5 new: details read from an error shaped like the real one; several violations and missing fields; the log line; `out_of_quota()` only true when *every* model is out; no retry waits in a report when the quota is gone. The fake 429 in the tests now carries the real QuotaFailure details. **216 offline tests pass.**

**Live check.** gemini-3.8-flash is still out of its daily quota, so one call (which costs nothing when refused) produced a real 429; the log line above is its output.

#### Task: Check that every claim has a source (done 2026-12-17)

**Two levels of "has a source".**
1. *Cites* a source: already guaranteed by code since the first Phase 3 task: every fact cites at least one source that gave notes for its question (D-035).
2. The source *says* it. That is what this task adds, for the part that matters most and can be checked exactly: **numbers**.

**Why numbers?** A wrong year, amount or percentage is the most harmful mistake a report can make, and numbers can be compared by code exactly, for free. Checking whether the *meaning* of a sentence matches would need another Gemini call per section (an "LLM judge"); with Gemini's free daily limit reached on the very same day (C-016), a free check was the better first step (D-040).

**How it works** — `research_agent/report/verify.py`:
1. `numbers_in(fact)` finds the numbers in a fact with a **regular expression** (a pattern for text: here "digits, maybe with commas and a decimal part"). It **normalises** them, so the same value always looks the same: `128,000` → `128000`, `5.60` → `5.6`. Whole numbers below 10 are skipped, because "V3", "R1" or "6 models" (when the notes say "six") would cause false alarms.
2. `note_numbers(notes)` collects the numbers in the notes of the cited sources, in every form a fact might use: `128K` counts as `128` *and* `128000`, and `2,788,000` also as `2788`.
3. A number in the fact that isn't among them is **unverified**. The fact gets a mark in the report:
   ```
   - It was founded in 2022 with 270 staff. [1][3] *(check: 270, 2022 not found in the cited sources)*
   ```
   and the header line says e.g. *"Number check: 9 facts contain numbers; 0 have a number that was not found…"*. The fact is **marked, not deleted**: the check can't read "six" as 6.

Key points, both sides of every "Sources disagree" box, and the summary sentences are all checked. Only the sources a fact *cites* count: a number found in some other source doesn't help (a test checks exactly that).

**Testing on real data (no Gemini needed).** I ran the check on the 941 real notes of all 8 saved runs:
- **336 notes contain numbers. Checked against their own source: 0 false alarms.** So the normalisation handles real formats ("$5.6M", "97.3%", "2,788,000", "₹30 lakh").
- I then **planted a wrong number** in each note (changing its first digit): **212 of 218 caught.** The 6 misses show the honest limit: the changed number already appeared *elsewhere* in that source's notes (e.g. "10%" was also mentioned for something else). The check asks "is this number in the cited source?", not "is it attached to the same thing?".

**Live report.** A new Python 3.14 report ran the check (9 facts with numbers, 0 marked), but only one section could be written: Gemini's quota ran out again, and this time the new logging (previous task) said exactly why:
```
LLM gemini-2.5-flash quota details: GenerateRequestsPerDayPerProjectPerModel-FreeTier (limit 500, model gemini-3.5-flash-lite); retry delay: 17h 30m
```
**Our main model's free tier allows 500 requests per day**, and a day of development used them up. That explains C-016. The report writer also skipped its pointless retries, as intended.

**Tests.** 10 new (7 for `verify.py`: finding and normalising numbers, small numbers ignored, trailing zeros, 128K vs 128,000, missing numbers sorted, "202" not matched inside "2023", only cited sources count; 3 in the report: marks, cited sources only, contradictions and summary checked). **226 offline tests pass.**

#### Phase 3 summary
From a saved run, `python -m scripts.report data\runs\<file>.json` writes `reports/<file>.md`:
| Step | Where | Gemini calls |
|---|---|---|
| Merge notes into key points + find contradictions | `synthesis.py` | 1 per sub-question |
| Check citations (valid source for the question) | `synthesis.py` | 0 |
| Retry a failed section once (unless the quota is gone) | `writer.py` | 0–1 per section |
| Summary + open questions, citations checked | `writer.py` | 1 |
| Number check against cited sources' notes | `verify.py` | 0 |
| Markdown with clickable, renumbered citations; saved | `writer.py` | 0 |

The idea running through the whole phase: **the LLM writes small, structured pieces; code checks them** (citations, contradictions, numbers) and assembles the report. Where code can't check (wording, explanations), the report says so.

### Phase 4 — Knowledge base (storing for RAG)

**Goal of the phase:** store what the agent read so that follow-up questions can be answered later from it — the "R" (retrieval) in RAG. Each stored piece of text gets an **embedding** (384 numbers capturing its meaning, made by the local model tested in Phase 0) and goes into **ChromaDB**. A question is embedded too, and the pieces with the closest numbers are fetched and given to Gemini to answer from (Phase 5).

#### Task: Decide what the knowledge base stores (done 2026-12-17)

**The decision (D-041, the user's choice: option C).** The answer can only be as good as the stored pieces, so this mattered:
| Option | Stores | Good | Bad |
|---|---|---|---|
| A | only the notes | simple; the 8 old runs work at once | follow-ups limited to the ≤8 facts per page picked for the *original* questions; Gemini's rewording |
| B | full page text, cut into chunks | everything the page said, in its own words | old runs have no text; more noise |
| **C** | **both**, each labelled `chunk` or `note` | detailed questions → chunks; overview questions → crisp notes; old runs usable via notes | more code, some repetition |

**What had to change for it.** Until now the full text of a page was used for note-taking and then **thrown away**, and cut at 20,000 characters. Now:
- **More text per page.** `FETCH_MAX_CHARS` went from 20,000 to **100,000** characters (~15,000 words). But note-taking still sends only the first 20,000 to Gemini (`NOTES_MAX_CHARS` in `build_notes_prompt`), so **Gemini tokens and quota use don't change**. Two limits for two jobs.
- **The text is saved.** `Researcher.pages_used(result)` returns the downloaded pages that gave notes (one per source), and the research script saves them with `page_store.save_pages()`: **one JSON file per page in `data/pages/`** (git-ignored, like runs).
- **The file name is a hash of the URL**, e.g. `3f2a9c0d1b7e4a56.json`. URLs contain characters Windows forbids in file names (`? : /`). A **hash** (here SHA-1) turns any text into a fixed-length "fingerprint": the same URL always gives the same name, different URLs (practically always) different names. So `load_page(url)` can find the file directly, and a page used by several runs is stored once.
- Page files are separate from run files, so runs stay small and their format didn't change.

**Tests.** 7 new: a page saves and loads back unchanged (with Chinese characters and symbols); a missing page gives `None`; the file name is safe and stable; the same page twice is one file holding the latest text; unknown fields in a file are ignored; `pages_used()` returns each page that gave notes once (not pages judged useless); the notes prompt sends only the start of a long page. **233 offline tests pass.**

**Live check** (no Gemini needed — the daily quota was used up):
| Page | Before | Now |
|---|---|---|
| Wikipedia, DeepSeek | cut at 20,000 chars | **29,841 chars, whole** (4,465 words) |
| DeepSeek-R1 paper (PDF, 86 pages) | cut at 20,000 | 100,000 chars (15,292 words), still cut |
Both saved (30 KB and 102 KB) and loaded back identical. A full research run that saves pages will be checked when the Gemini quota resets.

**Still open:** the 8 runs saved earlier have notes but no page text. Re-downloading their 137 pages would be free (no Gemini, no Tavily), but some pages may have changed — I'll ask before doing it.


#### Task: Cut pages into chunks (done 2026-12-17)

**Why cut at all?** An embedding squeezes the meaning of a text into 384 numbers. For a whole 4,000-word page those numbers become a blurry average of everything on it, so a question about one detail doesn't match well. A small piece stays "about" one thing. And there is a hard limit: our embedding model (`all-MiniLM-L6-v2`) reads **at most 256 tokens** and silently ignores the rest. A **chunk** is one such piece.

**How the chunker works** — `research_agent/knowledge/chunking.py` (decision D-042):
1. **Split into sentences.** A regular expression finds sentence ends: `.`, `!` or `?`, then a space, then something that can start a sentence (a capital letter, digit, quote). "$5.6" or "3.14" are no sentence end (no space after the dot), and neither is "U.S. Senate" or "Dr. Liang": a piece ending in a known abbreviation is joined to the next piece again.
2. **Pack whole sentences** into a chunk until the next sentence would make it longer than 250 tokens. A sentence is never cut in half, so every chunk reads as complete thoughts (important when Gemini reads it in Phase 5). Only a single sentence that is too long on its own is cut, word by word.
3. **Overlap.** Each new chunk starts with the last sentences of the previous one (up to 50 tokens). A fact that sits on the boundary is then whole in at least one chunk. Real example from the DeepSeek page:
   ```
   chunk 3 ends:   ... DeepSeek's models have been widely adopted through third-party AI platforms.
   chunk 4 starts: DeepSeek's models have been widely adopted through third-party AI platforms. A December 2025 study ...
   ```

**The problem testing found (C-017): words are not tokens.** My first version measured chunks in words (180 words, assuming ~190 words fit in 256 tokens). Then I counted the real chunks of 4 pages with the **model's own tokenizer** — the part of the model that cuts text into tokens:
- **74% of chunks were too long** (up to 864 tokens). The model would never have "seen" the end of most chunks.
- Real web text averages **~1.8 tokens per word**: technical words, numbers, citation marks "[18]" and code are split into several tokens (`DeepSeek` → `deep`, `##see`, `##k`).

**The fix: measure with the thing that has the limit.** `chunk_text` now takes a `length` function, "how long is this text?":
- by default `model_token_counter()`: counts tokens exactly like the embedding model does;
- the tests pass `count_words` instead, so they stay fast and need no model. (The same "pass the tool in" idea as the fake Gemini — dependency injection.)

**Live result** (4 real pages, 41,990 words, no quota used):
| Page | Words | Chunks | Tokens per chunk (avg / max) |
|---|---|---|---|
| Wikipedia, DeepSeek | 4,465 | 42 | 233 / 252 |
| DeepSeek-R1 paper (PDF) | 15,292 | 124 | 244 / 252 |
| Python 3.14 "What's new" | 14,201 | 137 | 239 / 252 |
| Wikipedia, mRNA vaccine | 8,032 | 74 | 232 / 252 |
**0 of 377 chunks over 256 tokens**, and the chunker's own size count matched the tokenizer exactly. Chunking the 15,000-word paper takes 0.1 s.

**Tests.** 13 new: sentence splitting (paragraphs, abbreviations, decimals), short and empty text, size limit with whole sentences, overlap, every sentence kept somewhere, no chunk that is only overlap, too-long sentence cut by words, invalid sizes refused, URL and title attached, and a different `length` function giving different chunks. **246 offline tests pass.**

#### Task: Create embeddings (done 2026-12-17)

**What an embedding is, once more.** The local model reads a text and outputs **384 numbers**. Think of them as the text's position on a "map of meaning" with 384 directions: texts about the same thing land close together, even with different words. We already saw it in Phase 0 ("Who started DeepSeek?" found "…founded by Liang Wenfeng").

**The code** — `research_agent/knowledge/embeddings.py` (decision D-043):
```python
embedder = Embedder()
vectors = embedder.embed(["DeepSeek was founded in 2023.", ...])   # one list of 384 numbers per text
question = embedder.embed_one("Who started DeepSeek?")
similarity(question, vectors[0])                                     # 1.0 = same meaning, ~0 = unrelated
```
- **Loaded on first use.** Loading the model takes ~4 s, so `Embedder()` doesn't load it until the first `embed`. (A test checks this with a model name that doesn't exist: creating the `Embedder` doesn't fail.)
- **Batches.** Texts go to the model 32 at a time: the computer does maths on many texts at once much faster than one by one.
- **Normalised.** Every vector is scaled to length 1. Then "how similar are two texts?" (the **cosine similarity**: do the two arrows point the same way?) is simply the sum of the numbers multiplied pair by pair — the **dot product**. 1.0 means the same direction, around 0 means unrelated.
- **The C-017 guard.** If a text is longer than the model's 256-token window, a warning is logged instead of the model silently cutting it. Live: embedding a whole Wikipedia page logged *"1 of 1 text(s) are longer than the model's 256-token window and will be cut"*.
- Like `LLMClient` for Gemini, this is the **one place** that knows the model; ChromaDB could embed automatically (it has a built-in option), but then you couldn't see or test this step.

**Live check on your laptop's CPU** (no quota):
- 377 real chunks in ~11 s (30 ms each); 941 short notes in ~4 s (5 ms each).
- Five questions, looking for the closest chunk and the closest note:
| Question | Best chunk | Best note |
|---|---|---|
| Who started the company behind DeepSeek? | 0.70 ✅ "…founded in July 2023 by Liang Wenfeng…" | 0.79 ✅ same fact |
| How do mRNA vaccines teach the body to fight a virus? | 0.76 ✅ the page's introduction | 0.81 ✅ |
| Can Python 3.14 run without the global interpreter lock? | 0.64 ❌ the *multiple interpreters* section | 0.86 ✅ "the GIL is disabled…" |
| How much did it cost to train DeepSeek R1? | 0.62 ❌ numbers from a figure in the R1 paper | 0.87 ✅ (a note from a source with the "$6 million" mix-up) |
| Which countries banned the DeepSeek app? | 0.58 ❌ military use | 0.77 ✅ "banned … in seven or more countries" |
**What this shows:** notes are short, clean, single facts, so their embeddings are sharp; raw chunks mix several things (and PDF figures produce number soup). This is exactly why we store **both** (D-041). Note the scale too: a good match is ~0.7–0.9, unrelated text is ~0. Retrieval quality will be measured properly in the last Phase 4 task.

**Tests.** 7 new, with a fake model that "embeds" a text by counting its letters: one vector per text in order, plain floats of length 1, no model call for an empty list, `embed_one` and `dimension`, similar texts score higher, the too-long warning, and lazy loading. **253 offline tests pass.**

#### Task: Store chunks and notes in ChromaDB (done 2026-12-17)

**What a vector database does.** It stores, for each item, the text, its embedding and some **metadata** (labels), and it can quickly answer "which stored embeddings are closest to this one?". Like a library where every book is shelved by *meaning*, with a card listing its author and date.

**The code** — `research_agent/knowledge/store.py` (decision D-044):
```python
kb = KnowledgeBase()                          # opens (or creates) data/knowledge/
added = kb.add_run(load_run("data/runs/....json"), run_name="....")
kb.counts()                                   # {"note": 941, "chunk": 0}
```
For one run, `add_run`:
1. makes an item for **every note** (label `type: "note"`, plus the sub-question it answered);
2. for every source page whose full text was saved (`data/pages/`), cuts it into chunks (previous task) and makes an item per chunk (`type: "chunk"`, plus its position);
3. gives every item the same labels: url, title, topic, run, dates, kind, **source type and reliability** — so Phase 5 can cite the source and prefer reliable ones;
4. embeds all texts (in batches) and stores them in **one collection** (ChromaDB's word for a table) called `research`.

**Three design points:**
- **Ids made from content.** A note's id is a fingerprint (hash) of its URL + text; a chunk's id is a fingerprint of its URL + its number. Storing uses **upsert** (= update if the id exists, insert if not). So adding the same run twice stores nothing twice — tested live: 941 notes, then again 941.
- **A page's chunks are replaced as a whole.** If a page is downloaded again and got shorter, its old chunks 30–40 would otherwise stay behind; so its old chunks are deleted before the new ones are added.
- **We embed, not ChromaDB.** ChromaDB could embed for us, but then you couldn't see or test that step; we pass our own embeddings and tell ChromaDB to measure **cosine distance** (= 1 − our similarity).

**A trap found before it hurt (C-018).** Trying ChromaDB first with odd values showed: if *one* label is `None` (e.g. a page with no published date), ChromaDB silently drops **all** labels of that item. `clean_metadata()` now stores `""` instead.

**Live:**
- `python -m scripts.knowledge add --all` stored **all 941 notes** of the 8 saved runs (8 s for the first, which loads the model; ~1 s for each other run). The database folder is 9 MB and git-ignored. Running it again: still 941.
- These 8 runs were saved before pages were kept, so they have **no chunks** yet ("27 page(s) without saved text"). To test chunks, I re-downloaded the 5 pages of the "What is DeepSeek-R1?" run into a temporary folder: **40 notes + 46 chunks** stored in 10 s, then the test folder was deleted.
- A first raw search ("What reinforcement learning algorithm was used to train R1?") returned 4 relevant notes; the one naming the algorithm (GRPO) came second. Proper retrieval comes two tasks later.

Try it (no quota):
```powershell
.\.venv\Scripts\python.exe -m scripts.knowledge stats
.\.venv\Scripts\python.exe -m scripts.knowledge add data\runs\<file>.json
```

**Tests.** 8 new, with an in-memory ChromaDB (a fresh collection per test) and a fake embedder: labels stored (and `None` → `""`), pages without text give notes only, saved pages are chunked and labelled, adding twice stores nothing twice, a shorter page leaves no old chunks, a repeated note is stored once, the stored embeddings are ours, ids depend on URL and text. **261 offline tests pass.**

#### Task: Avoid storing duplicates (done 2026-12-17)

**Two kinds of duplicate.**
- *Same URL, same text* (adding a run twice): already solved by content-based ids (previous task).
- *Same text from different URLs*: e.g. a news agency's article copied by other sites, or a cookie notice repeated on every page of a website.

**Measure first.** Before choosing, I compared all 941 stored notes with each other:
| | Pairs from different URLs |
|---|---|
| Exact copies (same words, ignoring case/punctuation) | **1** (blog.python.org and python.org, the JIT compiler sentence) |
| Similarity ≥ 0.95 | 25 — mostly the same fact in other words |
| Similarity ≥ 0.90 | 115 |

and found a warning in the "similar" group:
```
0.978  DeepSeek V3 supports a context length of 128,000 tokens.
       DeepSeek R1 supports a context length of 128,000 tokens.     <- a different model!
0.907  DeepSeek-R1 achieved 97.3 percent on MATH-500 ...
       DeepSeek-V3 achieved 90.2 percent on MATH-500 ...            <- different numbers
```
Embeddings capture the *topic and wording*; a changed model name or number moves them only a little. So "delete anything above 0.95" would **delete real, different facts** and hide contradictions.

**The decision (D-045).**
- **Exact copies are stored once.** Every text gets a `text_key` label: a hash of the text with case, spaces and punctuation ignored. If an item with the same key exists (from this run or an earlier one), the new copy isn't stored; instead its URL is added to that item's **`other_urls`** label. The fact is kept once, and the information "two sites say this" — corroboration, useful for citations — is kept too.
- **Near-duplicates are kept.** They are different sources confirming (or slightly contradicting) each other. If they crowd the top results of a search, that is handled in the retrieval task, where the question is known.

**One subtle case.** The JIT copy was already stored *twice* (under two ids) before this change. Re-adding its run would merge the URLs but leave the second, older item behind. So when a copy is dropped, any older item stored under its own id is deleted too (a test simulates exactly this).

**Live (no quota):** re-adding all 8 runs reported "1 exact copies stored once" for the Python run; the knowledge base went from 941 to **940 notes**, and the JIT sentence is now one item: url `blog.python.org/...`, other_urls `www.python.org/...`. Adding everything again: still 940.

**Tests.** 6 new: a copy (differing only in case and punctuation) on another URL is stored once with both URLs; a copy in a later run adds its URL to the stored item; re-adding keeps the collected URLs; similar but different facts are both kept; identical chunks of two pages are stored once; an old duplicate from before the change is cleaned up. **267 offline tests pass.**

#### Task: Retrieval — question → most relevant chunks and notes (done 2026-12-17)

**Retrieval** is the "R" in RAG: before the LLM answers a question, we fetch the stored pieces most likely to contain the answer. Phase 5 will give exactly these pieces to Gemini.

**The code** — `KnowledgeBase.search` in `research_agent/knowledge/store.py` (decision D-046):
```python
for hit in kb.search("Who founded DeepSeek?"):       # k=8 by default
    print(hit.score, hit.type, hit.urls, hit.text)
```
1. The question is embedded with the **same** local model as the stored texts (vectors from different models can't be compared).
2. ChromaDB returns the 8 stored items whose embeddings are closest (ChromaDB finds them fast with an index, without comparing with every item one by one).
3. Each result becomes a `SearchHit`: the text, a **score** (1 − ChromaDB's cosine distance = our similarity: 1.0 same meaning, ~0 unrelated), note or chunk, the URL(s), title and all labels (topic, reliability, dates…).
4. An optional filter `where` narrows the search by label, e.g. only notes, or only high-reliability sources.

Try it (no quota):
```powershell
.\.venv\Scripts\python.exe -m scripts.knowledge search "Who founded DeepSeek and when?"
.\.venv\Scripts\python.exe -m scripts.knowledge search "Python free-threaded build" --notes -k 5
```

**Live test on your knowledge base** (940 notes from 8 runs):
| Question | Scores (best..8th) | What came back |
|---|---|---|
| Who founded DeepSeek and when? | 0.77..0.65 | ✅ three sources agreeing: July 2023, Liang Wenfeng |
| Is intermittent fasting better than normal calorie restriction? | 0.91..0.75 | ✅ a study (rated high) saying "less benefit" first |
| What does the free-threaded build of Python 3.14 change? | 0.86..0.83 | ✅ but **5 near-duplicate pairs** in the top 8 |
| How many public charging stations does India have? | 0.72..0.61 | ✅ "6,800 slow and 4,100 fast charging points in 2022" 2nd |
| How much did it cost to train DeepSeek **V3**? | 0.83..0.71 | ⚠️ top 3 are about **R1**; the V3 answer is 7th–8th |
| What is the capital of Australia? | **0.19..0.14** | nothing relevant (correct: it was never researched) |

What this teaches:
- **Speed:** ~20 ms per question; the first search takes ~9 s because the model loads.
- **"I don't know" is visible in the scores:** relevant results score 0.6–0.9, an unrelated question 0.14–0.19. Phase 5 can use a cut-off between them (to be chosen on more examples).
- **Names and numbers are a weak spot (C-019):** "V3" and "R1" barely change an embedding, so R1's training-cost notes beat V3's. A known limitation of meaning-based search; the "test retrieval quality" task will measure and improve it (e.g. also rewarding exact word matches — "hybrid search").
- **Crowding:** several sources saying the same thing fill the top 8 (good for confidence, bad for variety) — the next task.

**Tests.** 6 new, with a fake embedder based on a few words, so the expected order is known: best first, labels and URLs on each hit, label filters, `k` limits the results, an empty knowledge base returns nothing, copies' extra URLs are included. **273 offline tests pass.**

#### Task: Keep near-duplicates from crowding the results (done 2026-12-17)

**The problem.** When five sources say "the free-threaded build is officially supported", all five can land in the top 8 — good for confidence, but the other information gets pushed out. The trap: a simple "skip anything too similar" rule would also skip "DeepSeek **V3** cost $5.6M" after "DeepSeek **R1** cost $5.6M" (0.978 similar — but a different fact).

**The rule (D-047): same meaning AND same key terms.** A result is a near-duplicate of a better one only if
1. their embeddings are very close (similarity ≥ 0.90), **and**
2. they contain the same **key terms** — the numbers and names that change what a sentence says:
```python
key_terms("DeepSeek V3 cost $5.6M to train.")    # {"v3", "5.6m"}
key_terms("DeepSeek R1 cost $5.60M to train.")   # {"r1", "5.6m"}   <- different: never grouped
key_terms("Founded in July 2023 by Liang Wenfeng.")  # {"2023"}
```
`key_terms` looks at each word: a number is normalised with its unit ("$5.60M" → "5.6m", "128,000" → "128000"); a word with a digit or written in capitals ("V3", "GPT-4o", "PEP") is a name.

**Grouped, not deleted.** `search` now fetches 3 × 8 = 24 candidates and picks the 8 results best first. A candidate that repeats an already picked result is **attached** to it (`hit.similar`) instead of taking a place. So the top 8 holds more *different* information, and each result still knows its supporting sources.

**Live, on your knowledge base:**
- *Free-threaded Python 3.14:* 3 near-duplicates grouped → **2 new results** in the top 8, e.g. "PEP 779 moved free-threaded Python from an experiment to a supported build".
- *Who founded DeepSeek:* "founded in July 2023 by Liang Wenfeng" + "founded in 2023 by Liang Wenfeng…" → one result with 2 sources; the freed place now shows "based in Hangzhou".
- *V3 training cost:* nothing grouped; both V3 notes stay in the top 8 (the key-terms rule worked).
- *Limit:* "the GIL is removed" and "the GIL is disabled rather than completely removed" were grouped — same meaning and numbers, but the second adds a nuance. It isn't lost (it's attached), so Phase 5 should show the attached texts to Gemini too.

See it in the script (grouped facts are printed with "+ same fact"):
```powershell
.\.venv\Scripts\python.exe -m scripts.knowledge search "What does the free-threaded build of Python 3.14 change?"
.\.venv\Scripts\python.exe -m scripts.knowledge search "..." --no-grouping      # the old behaviour, to compare
```

**Tests.** 5 new: key terms (numbers with units, names), the same fact in other words grouped (the two founder notes of the test data), similar texts with different names or numbers not grouped, grouping frees places for other information, different meaning never grouped. **278 offline tests pass.**

#### Task: Test retrieval quality on known questions (done 2026-12-17)

**Why measure?** Until now we judged retrieval by looking at a few examples. To know whether a change really helps, we need **numbers**: a fixed set of questions with known answers, measured before and after.

**The question set** — `research_agent/knowledge/eval_questions.json` (decision D-048):
- **23 questions** over all 8 saved runs, worded like a person would ask ("Who started DeepSeek?"), not copied from the notes. Each has a **gold** answer: words a correct result must contain, e.g. `["v3", "5.576"]` or `["v3", "5.6m"]` for V3's training cost. Tricky ones (names and numbers: V3 vs R1, "16:8", "PEP 779") are marked.
- **4 unanswerable questions** ("What is the capital of Australia?") — to see what the scores look like when the knowledge base *doesn't* know.

**What is measured** (`evaluation.py`, `python -m scripts.eval_retrieval`, no quota):
- **hit@k**: in how many questions is a correct result among the first k? hit@1 = "first result is right", hit@8 = "somewhere in what Phase 5 will read".
- **MRR** (mean reciprocal rank): the average of 1/place — 1st = 1, 2nd = 0.5, 4th = 0.25, not found = 0. One number that rewards being near the top.
- A grouped near-duplicate (`hit.similar`, previous task) counts too: it's attached to that result.

**Results before any change:**
| hit@1 | hit@3 | hit@8 | MRR |
|---|---|---|---|
| 61% | 74% | **96%** | 0.72 |
- 22 of 23 answers are in the top 8 — Phase 5 will see them. The miss: "Which carmaker **leads** India's electric car market?" vs the note "Tata Motors held the **largest share**" — same meaning, too different in wording.
- V3's training cost: only **5th** (C-019 confirmed with a number).
- **"I don't know" is measurable:** unanswerable questions score at most **0.25**; every answerable one at least **0.58**. A wide gap — Phase 5 can put its cut-off between.

**The experiment: a bonus for the question's names and numbers.** Embeddings barely notice "V3" vs "R1". So after the search, each result gets a bonus if it contains the question's **key terms** (from D-047: "V3", "16:8", "PEP", "2022"…):
```
score = similarity + 0.15 × (share of the question's key terms found in the result)
```
Tried with bonuses from 0.03 to 0.3; from 0.15 on:
| | hit@1 | hit@3 | hit@8 | MRR |
|---|---|---|---|---|
| without bonus | 61% | 74% | 96% | 0.72 |
| **bonus 0.15** | **65%** | **83%** | 96% | **0.76** |
Better: V3 training cost 5th → **2nd**, COVID spike protein 4th → **1st**, 16:8 schedule 2nd → **1st**. Worse: "Which companies made the mRNA COVID vaccines?" 1st → 2nd — "COVID" (in capitals) counts as a key term, so another COVID note got the bonus too. Three clear gains against one small loss: adopted.

**Two honest warnings.**
- The bonus changes the *ranking score*, so each result now carries both: `hit.score` (for ordering) and `hit.similarity` (pure meaning, for Phase 5's "I don't know" cut-off).
- 23 questions is a small set, written by the same agent that tuned the bonus — real questions may gain less. This is called **overfitting** (tuning to the test instead of the real thing); a new research topic would need new test questions.

**Tests.** 7 new: gold matching (right number but wrong model doesn't count), grouped near-duplicates count, hit@k and MRR maths, the question file is well-formed, key terms match only as whole terms ("v3" not in "V30"), the bonus lifts a result containing the question's key term, and without key terms the score equals the similarity. **285 offline tests pass.**

#### Task: Re-download the pages of the 8 older runs (done 2026-12-17)

**Why.** The 8 runs saved before we kept page text had only notes in the knowledge base — no chunks. Downloading their pages again is free (no Gemini, no Tavily).

**The code** — `fetch_missing_pages(urls)` in `research_agent/agent/page_store.py` (decision D-049), run with:
```powershell
.\.venv\Scripts\python.exe -m scripts.knowledge fetch-pages --all
.\.venv\Scripts\python.exe -m scripts.knowledge add --all        # then add their chunks
```
- It skips pages whose text is already saved, downloads the rest **one at a time with a 1-second pause** (polite to websites), and records failures instead of stopping.
- A page may have **moved** since the run (a redirect to a new address). It's still filed under the address the run knows, so the knowledge base can find it from the run's source list.
- Honest caveat: a page today may differ from the one the notes were taken from. Each chunk's `fetched_at` says when its text was downloaded.

**Live.** 135 of 136 pages saved in 6 minutes (2.5 MB); 1 skipped — a pmc.ncbi.nlm.nih.gov article now shows a robot check ("Checking your browser"). Adding the runs again gave **2,318 chunks** next to the 940 notes (knowledge base: 33 MB). The Python run reported "277 exact copies": that old run had the same python.org page under 3 addresses differing only after `#` (saved before the fragment fix, C-012), so every chunk came 3 times — and the exact-copy rule (D-045) stored each once. ✅

**Did the chunks help? Measured** (`scripts.eval_retrieval`, the 23 known questions):
| | hit@1 | hit@3 | hit@8 | MRR |
|---|---|---|---|---|
| notes only | 65% | 83% | 96% | 0.76 |
| **notes + chunks** | **74%** | 83% | 96% | **0.80** |
- **Gained:** "Which carmaker leads India's electric car market?" — missed before — is now **1st**: a chunk said it in words the notes didn't use. Two more questions moved to 1st.
- **Lost (C-020, open):** "Which companies made the mRNA COVID vaccines?" fell out of the top 8: long chunks about mRNA vaccines in general (history paragraphs, reference lists full of paper titles) look more "on topic" than the short note naming Moderna and Pfizer-BioNTech. More data isn't automatically better — which is why we measure.
- **A correction to the test, stated openly:** "What protects the mRNA inside the vaccine?" was first counted as missed, but result #8 said "The **LNPs** protect the mRNA…" — LNP is the abbreviation of lipid nanoparticle, so my gold answer was too strict. I added "lnp" as an accepted answer *after* seeing this result.
- Unanswerable questions still score at most 0.25 (answerable at least 0.60): the "I don't know" gap holds.

#### Task: Fix C-020 — keep places for notes (done 2026-12-17)

**The problem.** After the chunks were added, "Which companies made the mRNA COVID vaccines?" lost its answer: 8 long chunks about mRNA vaccines in general looked more "on topic" (0.78–0.82) than the short note "Moderna and Pfizer-BioNTech created vaccines…" (0.58). An embedding measures *how much a text is about the topic*, not *whether it answers the question*.

**Two ideas, measured before building** (`scripts.eval_retrieval`):
| Idea | hit@8 | MRR | Questions worse |
|---|---|---|---|
| nothing (before) | 96% | 0.80 | — |
| leave out chunks that look like reference lists | 96% | 0.80 | 0 — changed nothing |
| keep **1** place for notes | 96% | 0.80 | 0 |
| keep **2** places for notes | **100%** | **0.80** | **0** |
| keep 3 or 4 places | 96% | 0.80 | 1 (the LNP chunk fell out) |
So: 2 places, and the reference-list filter was *not* built — it would add code for no measured gain.

**How it works** (`search(..., min_notes=2)` and `reserve_note_places()` in `store.py`, decision D-050):
1. Search asks ChromaDB twice: the 24 best items of any kind, and separately the best notes. (Among 2,318 chunks, notes rarely make the first list — that was the problem.)
2. It picks the top 8 as before (bonus, grouping).
3. If fewer than 2 of them are notes, the best notes not already shown replace the **lowest-ranked chunks**. The list stays sorted by score.

Think of a panel of 8 speakers where 2 seats are reserved for the people who wrote the short summaries — so the long-winded speakers can't take every seat.

**A bug the old tests caught.** My first version, asked for `k=1`, returned **2** results: it added notes without checking the limit. An existing test (`[hit] = search(..., k=1)`) failed — that's why we keep old tests. Now a note fills a free place or replaces a chunk, never more than k; two new tests check exactly this.

**Honest limit:** the vaccine-makers note is back, but only at place **8** — just inside. 23 questions tuned by the same agent is a small test.

**Tests:** 7 new, **295 offline tests pass.**

#### Phase 4 summary
| Step | Where | Cost |
|---|---|---|
| Keep the full text of every page (up to 100,000 chars) | `page_store.py` | free |
| Cut pages into sentence chunks of ≤ 250 model tokens, 50 overlap | `chunking.py` | free |
| Embed chunks and notes (384 numbers each) | `embeddings.py` | free, local CPU |
| Store them with labels in ChromaDB; exact copies once with all their URLs | `store.py` | free, `data/knowledge/` |
| Search by meaning, group near-duplicates, bonus for names and numbers, 2 places for notes | `store.py` | ~20 ms per question |
| Measure on 23 known questions | `evaluation.py` | free |
The knowledge base holds 940 notes + 2,318 chunks from the 8 saved runs (retrieval: hit@8 100%, MRR 0.80; at least 2 notes per answer). Pages of new research runs are saved automatically, so their chunks can be added too (`python -m scripts.knowledge add <run>`).

### Phase 5 — Follow-up questions (the "AG" in RAG)

RAG = **R**etrieval-**A**ugmented **G**eneration. Phase 4 built the **R**: finding the right pieces of saved research. Phase 5 adds the **AG**: giving those pieces to Gemini so it writes an answer *from them* (augmented generation), like an open-book exam where the book is your own research.

#### Task: Q&A with citations (built 2026-12-17 — live check pending)

**How a question is answered** (`answer_question()` in `research_agent/qa/answer.py`, decision D-051):
1. **Retrieve:** `kb.search(question)` returns the 8 best notes and chunks (Phase 4).
2. **Number them as "passages".** Each result becomes `[1]`, `[2]`…, followed by any near-duplicates attached to it (Phase 4 grouped them; now Gemini sees every version, including the "disabled rather than removed" nuance). Each passage gets a label so Gemini can judge it:
   ```
   [4] note from "DeepSeek-V3: Innovations in LLM Architecture" (emergentmind.com, reference, reliability medium, published 2025-07-31)
   Full training of DeepSeek-V3 required 2.788M NVIDIA H800 GPU hours, which cost an estimated $5.576M.
   ```
3. **One Gemini call** with strict rules: use *only* the passages (no outside knowledge, even if Gemini knows the answer); keep names and numbers exact; watch out for similar names (V3 vs R1); say when sources disagree; word low-reliability facts as claims; return nothing if the passages don't answer. It answers in a fixed shape (structured output, as in Phase 2): a list of sentences, each with the numbers of the passages that state it.
4. **Code checks the answer** — the AI can make mistakes, so "every fact has a source" is enforced by code, as in the report:
   - a citation to a passage that doesn't exist is removed; a sentence left with no valid citation is dropped;
   - every number in a sentence must appear in the passages it cites, otherwise the sentence is marked "check" (the free number check from Phase 3).
5. **Sources numbered for the reader:** the cited passages' web pages become `[1]`, `[2]`… in order of first use, with title, website, type and reliability.

**Why passages and not "sources" for Gemini?** One web page can give several passages (a note and two chunks). Numbering passages lets Gemini point at the exact text; code then turns that into the page.

**Try it** (1 Gemini call per question; `--passages` shows what Gemini would get, with no call):
```powershell
.\.venv\Scripts\python.exe -m scripts.ask "How much did it cost to train DeepSeek V3?"
.\.venv\Scripts\python.exe -m scripts.ask "How much did it cost to train DeepSeek V3?" --passages
```

**What was checked.** 10 offline tests with a fake Gemini and a fake knowledge base: passages in order (near-duplicates included), labels in the prompt, sources renumbered in order of first use, made-up citations removed, uncited sentences dropped, wrong numbers marked, Gemini errors and bad replies give "no answer" instead of a crash, an empty knowledge base makes no Gemini call. **305 offline tests pass.** On the real knowledge base, `--passages` for the V3 cost question shows the two right notes ($5.576M, ~$5.6M) — and also the R1 "$6 million" note, a good test of the "similar names" rule. The real Gemini answer is **not checked yet**: the daily quota was used up today, and the script reported that clearly ("quota used up … resets in 13h 45m") without crashing.


#### Task: "I don't know from the saved research" (built 2026-12-17 — Gemini part pending)

A good assistant says "I don't know" instead of making something up. There are two very different kinds of "don't know", and the measurements showed they need two different checks.

**Measured first** (best similarity between the question and anything saved):
| Kind of question | Example | Best score |
|---|---|---|
| off-topic | "What is the capital of Australia?" | 0.19 – 0.25 |
| a passage that really answers | "Who started DeepSeek?" | 0.52 and up |
| **near-topic, not researched** | "Who is the CEO of OpenAI?", "What is new in Python 3.15?" | **0.46 – 0.72** |

The surprise is the last row: questions *near* our research score just like answerable ones. "CEO of OpenAI" finds "Liang Wenfeng serves as the CEO of **DeepSeek**"; "Python 3.15" finds the **3.14** notes. Embeddings measure "same topic", not "answers it".

**So there are two checks** (decision D-052):
1. **A score cut-off (free).** Passages below similarity **0.40** aren't about the question and are left out. If none is left: *"I don't know from the saved research. Nothing in it is about this question (closest match: similarity 0.19)."* — and **no Gemini call** is made. 0.40 sits safely between 0.25 (off-topic) and 0.52 (answers).
2. **Gemini decides for near-topic questions.** Its rule: if the passages don't answer, return no sentences. Then: *"I don't know from the saved research. The closest saved research is related but doesn't answer this question. Missing: …"*

A third case is kept apart on purpose: if Gemini fails (busy, quota), the answer says **"Could not answer right now"** — not "I don't know". "The research doesn't contain it" and "the AI service is down" mean different things to the user.

**Checked on the real knowledge base:**
- `scripts.ask "What is the capital of Australia?"` → "I don't know…" in 6 s, **no Gemini call** (it works even with the quota used up).
- 6 of 6 off-topic questions get "I don't know" without a call; **all 23** known answers are still among the passages after the cut-off.
- **Not checked yet:** whether Gemini really refuses the near-topic questions — that needs the quota reset. (Done on 2026-12-18: see "Live checks after the quota reset" in Phase 7.)

**Tests:** 3 new (no call below the cut-off, low passages and their near-duplicates filtered separately, empty knowledge base) and 2 updated. **308 offline tests pass.**

#### Task: "Research it now?" when the saved research has no answer (built 2026-12-17 — live run pending)

**The idea.** "I don't know" is honest, but the agent can do better: it *is* a research agent. So when the saved research has no answer, `scripts.ask` offers to research the question on the web, store it, and answer again:
```
I don't know from the saved research.
Nothing in it is about this question (closest match: similarity 0.19).

Research it on the web now? (3 sub-questions, 2 pages each: about 3-9 Tavily searches and 15-30 Gemini calls, 1-3 minutes) [y/N]
```
- **Default is No** — research spends free quota, so you decide each time. `--research` says yes without asking; `--no-research` never offers. If the script runs without a keyboard (from another program), it only prints a tip.
- It is **not** offered after a Gemini failure: research needs Gemini too, and the saved research may contain the answer after all.
- A small run (3 × 2) is enough to answer one question; a full topic is still `scripts.research`.

**One function for the whole chain** — `research_topic()` in `research_agent/agent/pipeline.py` (decision D-053):
```
plan → research → save the run → save the page texts → add to the knowledge base
```
Before, these steps lived inside `scripts/research.py`. Now both scripts call the same function — and the web app in Phase 6 will too. This keeps the rule from the start of the project: **the agent code never depends on the interface**; scripts only call into it. A side effect: `scripts.research` now adds every run to the knowledge base automatically (`--no-kb` to skip), so you no longer need `scripts.knowledge add` after a research run.

**Order matters for cost:** the plan (1 Gemini call) comes first. If Gemini's quota is used up, it stops there — before any Tavily search is spent. Checked live tonight: "Research failed: The free Gemini quota is used up…", no run saved, no search in the log.

**Tests:** 5 new — the pipeline (with a fake planner, researcher and knowledge base: run saved, pages saved, added under the run's file name; `store_in_kb=False`; a run without sources isn't added; a planning failure saves nothing) and when the offer is made. **313 offline tests pass.** A real "research, then answer" run waits for the quota reset.

#### Task: Conversation memory (built 2026-12-18 — Gemini rewrites pending)

**The problem.** People ask follow-ups: "What is DeepSeek V3?" → "How much did it cost to train?". On its own, the second question doesn't say what "it" is. The search might find R1's cost; Gemini, shown passages about V3 *and* R1, can't know which one you meant.

**Measured first** — 14 follow-up pairs (stored as `follow_ups` in `eval_questions.json`), three ways to search:
| Search with | hit@1 | hit@3 | hit@8 | MRR |
|---|---|---|---|---|
| the follow-up alone | 50% | 79% | 93% | 0.63 |
| previous question + follow-up | 50% | 86% | 100% | 0.67 |
| a perfect standalone rewrite | 64% | 79% | 100% | **0.73** |
The follow-up alone does better than you might expect — only 8 topics are saved — but it ranked R1's cost above V3's, and the answering step would still not know what "it" is.

**The technique: rewrite the follow-up** (called *question condensing*; `Conversation` in `research_agent/qa/conversation.py`, decision D-054):
1. The **first** question is answered as usual (no extra call).
2. For a **follow-up**, one Gemini call sees the last 3 questions and answers and rewrites it into a standalone question: "How much did it cost to train?" → "How much did it cost to train DeepSeek V3?". Rules: replace "it / they / there…", don't answer, don't add facts, leave complete questions and new subjects unchanged.
3. The standalone question then goes through the normal Q&A — search, passages, checked citations — so nothing about answering changed.
4. You always see how your question was understood: `(understood as: How much did it cost to train DeepSeek V3?)`. If the rewrite is wrong, you notice.
5. **If the rewrite fails** (Gemini busy or out of quota), the previous question is carried along for free: `How much did it cost? (follow-up to: What is DeepSeek V3?)` — the measured "previous + follow-up" row.

Think of a friend who, when you say "and how much did it cost?", silently fills in "…to train DeepSeek V3" before looking it up.

**Try it** (1 Gemini call per question, +1 per follow-up):
```powershell
.\.venv\Scripts\python.exe -m scripts.ask --chat
```
Empty line or `exit` ends the chat. The memory lasts as long as the chat; it isn't saved.

**What was checked.** 7 offline tests with a fake Gemini: no rewrite for the first question; the rewrite call sees earlier questions and answers; search and answer use the rewritten question; a failed or empty rewrite falls back; only the last turns are shown; "research it now?" replaces the last answer. **320 offline tests pass.** Live tonight: a chat with an off-topic follow-up ran end to end — the rewrite failed (quota), the fallback was used and shown. Real Gemini rewrites wait for the quota reset.

#### Task: The orchestrator — research or answer? (built 2026-12-18 — live run pending)

**The idea.** You shouldn't have to pick a command. Type anything; the agent decides:
- *"Tell me everything about solar power"* → a **new topic**: research it, store it, write a report.
- *"Who founded DeepSeek?"* → a **question**: answer it from the saved research.

**How it decides** (`decide()` in `research_agent/agent/orchestrator.py`, decision D-055) — free rules, no Gemini call, checked in order:
1. **Research wording** at the start — "research …", "investigate …", "tell me everything about …", "write a report on …" → research.
2. **Question wording** — ends with "?", or starts with who/what/how/which/is/does…, "and …", "explain …", "tell me about …" → answer. (If the saved research can't answer, the "research it now?" offer still comes.)
3. **A bare topic** — "CRISPR", "electric cars in India" → answer if the saved research **covers** it, otherwise research it.

Every decision explains itself: `This looks like a new research topic: a topic the saved research doesn't cover (similarity 0.37).`

**Measured: "covers" needs a higher bar than "is related".** For rule 3 I first reused Q&A's cut-off (0.40). On the real knowledge base:
| Bare topic | Similarity | With 0.40 | With 0.65 |
|---|---|---|---|
| the 6 researched topics (DeepSeek, intermittent fasting, …) | 0.68 – 0.83 | answer ✅ | answer ✅ |
| coffee, Tesla, CRISPR, OpenAI, flu vaccines, Python 3.15 | 0.43 – 0.64 | answer ❌ | research ✅ |
| quantum computing, solar power in Germany, history of chess | 0.22 – 0.37 | research ✅ | research ✅ |
"Coffee" is *related* to the fasting research (0.43), but not *covered* by it. So bare topics use their own cut-off, **0.65**. The same lesson as "I don't know": embeddings measure closeness of topic, not "has the answer".

**Mistakes are cheap.** Research always asks first (it spends quota) — say no, and the agent answers from the saved research instead. A wrong "answer" ends in "I don't know" and the research offer.

**The research path** — `research_and_report(topic)`: the pipeline from the previous task (plan → research → save → knowledge base), then the Phase 3 report is written and saved under the same name as the run. In the chat it prints the report's summary and where the report is; follow-up questions can then use the new research right away.

**Two fixes found by running it.** (1) After you declined a full research, the small "research it now?" was offered too — now one offer per input. (2) With Gemini unavailable, the free rewrite fallback attached the previous question to *everything*: "DeepSeek" became "DeepSeek (follow-up to: quantum computing)". Now bare topics are treated as new subjects (no rewrite), and the fallback only attaches the previous question when the input refers back ("it", "they", "and …").

**Try it:**
```powershell
.\.venv\Scripts\python.exe -m scripts.ask --chat
```
**Tests:** 36 labelled inputs (a specification — written together with the rules, so not an independent measurement), plus routing reasons, research words inside a question, bare-topic marking, the report path, the fallback rules. **365 offline tests pass.** A real research + report through the orchestrator waits for the quota reset.


### Phase 6 — Interface (CLI, FastAPI, React)

So far you ran the agent through learning scripts (`scripts.research`, `scripts.ask`, `scripts.report`…). Phase 6 gives it proper "faces": first a command line, then a web server, then a React website. All three only *call into* the agent — the agent code never knows which face is talking to it.

#### Task: The command line (done 2026-12-18)

**Using it** — from the project root in PowerShell:
```powershell
.\agent research "Tell me everything about solar power"   # research + knowledge base + report
.\agent ask "Who founded DeepSeek?"                       # answer from the saved research
.\agent ask --chat                                        # a chat; follow-ups like "how much did it cost?"
.\agent ask "Who founded DeepSeek?" --passages            # what Gemini would see (no Gemini call)
.\agent --help                                            # every command and option
```
- `research` runs the whole chain from Phase 5: plan → research → save → knowledge base → report, then prints the summary and where the report is.
- `ask` routes every input with the orchestrator: a new topic is offered as research, a question is answered, and "I don't know" comes with the research offer. Research always asks first (`--research` says yes, `--no-research` never offers).

**How it's built** (`research_agent/cli.py`, decision D-056):
- **Subcommands** with Python's `argparse` — like `git commit` / `git log`: one program, several commands, each with its own options and `--help`.
- **`python -m research_agent`** runs the package as a program: Python looks for `research_agent/__main__.py`, which just calls `cli.main()`.
- **`agent.cmd`** is a 3-line Windows "batch file" so you can type `.\agent` instead of `.\.venv\Scripts\python.exe -m research_agent`. `%~dp0` means "the folder this file is in", so it always uses the project's own Python.
- **Moved, not copied:** the code from `scripts/ask.py` moved into `cli.py`; `scripts/ask.py` now just calls it, so the old commands in your notes still work and nothing exists twice.
- **Testable by design:** everything the CLI prints goes through a `say` function, and every question to you through an `ask_user` function. Tests pass fakes for both (and a fake Gemini and knowledge base), so the whole chat can be tested offline — the same "pass the tool in" idea used since Phase 1.

**Checked.** 10 offline tests (commands need their text; research prints summary and report path; research failure; a question answered; a new topic offered, declined → answered, accepted → researched; `--no-research`; a chat with a follow-up; `--passages`; `main` end to end). **375 offline tests pass.** Live in PowerShell: `.\agent ask "What is the capital of Australia?"` → "I don't know" with no Gemini call; `--passages` lists the DeepSeek founder notes; `.\agent research …` stops cleanly at planning while Gemini's quota is used up.

#### Task: Live progress (done 2026-12-18)

A research run takes minutes. Before, you saw a long list of lines; now you see **where** the agent is:
```
[1/4 Planning] Planning: DeepSeek   0s
[2/4 Researching] Researching 2 sub-questions   4s
[2/4 Researching] Question 1/2: How was R1 trained?   4s
      searched 'R1 training': 5 results
      read HTML 2,900 words: DeepSeek-R1 ...
      took 8 notes (reference, reliability high)
      skipped: HTTP 403, the site blocks automated access: ...
[2/4 Researching] Question 2/2: How much did V3 cost?   41s
...
[3/4 Saving and adding to the knowledge base] Saving the run and its pages   80s
[4/4 Writing the report] Writing the report   85s
```
(The real format, from an offline demo with fake tools; the times are illustrative.)

**How it works** (`research_agent/progress.py`, decision D-057). The agent already reported progress as text ("[2/5] How was R1 trained?", "searched …"). Instead of changing that code, a **`ProgressTracker`** sits in between: it *is* a progress function (you can call it with text), and it turns each message into a **`ProgressEvent`** — a small record with the stage (2 of 4), the step (question 2 of 5), the message and the elapsed time:
- a message starting with `[i/n]` → the next **step**;
- anything else → a **detail** of the current step;
- the pipeline announces each **stage** with `start_stage()` (plan → research → store → report).

The tracker hands every event to a **listener**: the command line's `ProgressPrinter` prints it as above; in Phase 6b the web server will send the very same events to the browser (`event.to_dict()` is ready to become JSON). This is the "observer" idea: the agent says what happens, and whoever listens decides how to show it.

**Checked:** 6 offline tests (messages → events, a new stage resets the step, JSON form, plain functions still work, the pipeline announces its stages, the printed format) and an offline demo with the real Researcher and fake search/pages/Gemini. **381 offline tests pass.** A live run waits for the quota reset like every Gemini step.

#### Task: Past topics and reports (done 2026-12-18)

```powershell
.\agent list                       # every saved research, newest first
.\agent show 3                     # print the newest report of research no. 3
.\agent show "python 3.14"         # ... or pick it by words of its topic
.\agent show 1 --write             # write a report for it first (~1 Gemini call per sub-question + 1)
```
The real list today:
```
  3. What's new in Python 3.14?
     2026-12-17 18:45 | 4 sub-questions, 22 sources | report: 20261217-184516_what-s-new-in-python-3-14-2.md (+1 older)
  4. Is intermittent fasting effective for weight loss?
     2026-12-17 18:39 | 4 sub-questions, 21 sources | no report
```

**How it works** (`research_agent/agent/history.py`, decision D-058). There is **no separate list of past research** to keep up to date: the folders already are that list. Every `data/runs/<name>.json` is one research, and since Phase 3 its reports are saved under the same name (`reports/<name>.md`, `<name>-2.md`…). So `list_research()` reads the runs folder (newest first, because the names start with the date and time), loads each run for its topic and counts, and pairs it with its reports by name. Nothing can get out of step, because the files *are* the record. A broken run file is skipped, not a crash.

**Why two ways to pick one:** numbers are quick, but they shift when a new run is added (1 is always the newest); topic words ("python 3.14") keep working.

**Checked:** 9 offline tests (newest first; reports paired by name — "-2" yes, "-extra" no; "-10" sorts after "-2"; a broken file is skipped; pick by number or words; the list text; show, no report, no match; `--write` saves a new report). **390 offline tests pass.** Live: `.\agent list` shows the 8 saved runs; `show 3` and `show "python 3.14"` print the Python 3.14 report. `--write` waits for the quota reset.

**Phase 6a (the command line) is complete:** `.\agent research`, `ask` (with `--chat`), `list` and `show`.

#### Phase 6b — the web server (FastAPI)

**What a web server is here.** The React app (Phase 6c) runs in the browser and can't call Python functions directly. So a small **web server** sits in between: the browser sends HTTP requests ("start research on X", "how is it going?"), and the server calls the same agent functions as the command line and answers with **JSON** (text-shaped data both sides understand). **FastAPI** is a Python library for writing such servers; **uvicorn** is the program that runs it. Each URL the browser can call is an **endpoint**.

#### Task: Start a research run (done 2026-12-18)

```powershell
.\agent serve        # then open http://127.0.0.1:8000/docs in the browser
```
`/docs` is a page FastAPI makes by itself: every endpoint, with a "Try it out" button.

| Endpoint | What it does |
|---|---|
| `GET /api/health` | `{"status": "ok"}` — is the server up? |
| `POST /api/research` with `{"topic": "solar power", "questions": 5, "pages": 3}` | starts research + report, answers **at once** with the job |
| `GET /api/research/{id}` | the job: `running` / `done` / `failed`, its progress events, its result |
| `GET /api/research` | every job since the server started |

**The problem: research takes minutes, a web request should take seconds.** So `POST /api/research` doesn't wait. It creates a **job** — like a ticket number at a bakery — starts the research in a **background thread** (a second line of work inside the same program), and answers right away with status `202 Accepted`. The browser then asks "how is ticket ea5bbd03 doing?" and gets the progress events from the previous task (stage 2 of 4, question 2 of 5…) and, when it's done, a summary: sources, notes added, report name, summary sentences. `?since=12` returns only the events after the first 12, so the browser doesn't download everything again.

**Rules built in** (`research_agent/api/jobs.py`, decision D-059):
- **One job at a time.** Every run spends the free quota; a second start gets `409 Conflict` ("research on 'solar power' is still running").
- **A failed job never stops the server.** It's marked `failed` with the error text.
- **Input is checked** by pydantic: a topic of 3–300 characters, at most 5 questions / 3 pages — anything else gets `422` with an explanation.
- **Only this computer** can reach the server (it listens on `127.0.0.1`).

**Checked.** 7 offline tests with FastAPI's `TestClient` (it calls the app without a real network) and a fake research runner: health, a job with its events and result, `since`, the job list, bad input refused, a failed job, one job at a time. **397 offline tests pass.** Live: the real server answered; a real job started and ended `failed` with "The free Gemini quota is used up… Try again later" — and the server kept running. A successful job waits for the quota reset.

#### Task: Live progress in the browser (done 2026-12-18)

**The problem.** With the last task, the browser had to keep *asking*: "how is ticket ea5bbd03 doing?" every second. That's called **polling**: slow to notice changes, and many requests for nothing.

**The fix: Server-Sent Events (SSE).** The browser opens one connection that stays open, and the server **writes a short message into it each time something happens**, like a news ticker. Each message is plain text:
```
id: 3
event: progress
data: {"kind": "step", "stage": "research", "step": 1, "steps": 5, "message": "How was R1 trained?", ...}

```
(an empty line ends each message). When the job is finished, one last `end` message carries its status and result, and the stream closes.

```
GET /api/research/{id}/events
```
In the React app this will be a single line: `new EventSource("/api/research/<id>/events")`, because browsers have SSE built in.

**Reconnecting.** Every message has an `id` (its event number). If the connection drops, the browser reconnects by itself and says "the last one I got was 4" (the `Last-Event-ID` header); the server then sends only 5, 6, 7… Nothing is lost or shown twice.

**How the server does it** (`JobManager.stream` in `research_agent/api/jobs.py`, decision D-060): a loop that, every half second, sends any new events of the job, and stops after sending `end`. One subtle detail: it reads "is the job finished?" *before* sending the events, so an event added in the last moment can never be skipped.

**Why not WebSockets?** WebSockets are two-way connections. We only need server → browser, and SSE is simpler on both sides.

**Checked.** 5 offline tests (the exact message format; a finished job: every event then `end`; reconnecting with `Last-Event-ID` sends only what was missed; a running job's new events arrive in order; giving up after the time limit). **402 offline tests pass.** Live: a real server with a slow fake job — the events arrived one by one as they happened:
```
  0.3s  stage   Planning: wind power
  1.4s  step    question 1
  2.4s  detail  took 5 notes (news, reliability high)
  ...
  5.4s  end     done
```
A real research job waits for the quota reset. (Done on 2026-12-18: see "Live checks after the quota reset" in Phase 7.)

#### Task: Asking questions from the browser (built 2026-12-18 — live answer pending)

```
POST /api/ask   {"question": "Who founded DeepSeek?"}
POST /api/ask   {"question": "and where is it based?", "conversation_id": "3f9a..."}
```
The reply is the same answer as in the command line, as JSON: the sentences, each with its source numbers; the sources (link, title, reliability); the passages Gemini saw; and, if there's no answer, why (`reason`). The React app will turn this into a chat bubble with clickable `[1]`.

**Chat memory over the web** (`research_agent/api/chat.py`, decision D-061). Every reply carries a `conversation_id`. The browser sends it back with the next question, and the server keeps one `Conversation` (the chat memory from Phase 5) per id. So "and where is it based?" is understood as "Where is DeepSeek based?". Think of it as a coat-check ticket for your conversation. The newest 50 conversations are kept; they're forgotten when the server restarts.

**Research is offered, never started, by a question.** In the command line the agent can stop and ask "Research it? [y/N]". A web request can't wait for an answer like that. So the reply only **says** what could be researched, in `offer`:
- `"kind": "new_topic"`: the input looks like a new topic ("Tell me everything about solar power"), so a full research run is offered;
- `"kind": "missing_answer"`: the saved research can't answer, so a small run (3 × 2) is offered;
- `null`: nothing to offer (answered, or Gemini failed).

The offer already contains the topic and sizes, so the browser can show a "Research it" button that sends exactly that to `POST /api/research`. **The click is the user's yes**: the rule "research always needs the user's yes" holds on the web too.

**Checked.** 7 offline tests with a fake knowledge base and Gemini (an answer with citations and sources; a follow-up in the same conversation is rewritten; unknown ids and the 50-conversation limit; "nothing relevant" offers research without starting any; a new topic is offered as full research; a Gemini failure offers nothing; bad input refused). **409 offline tests pass.** Live on the real knowledge base:

| Question | Result |
|---|---|
| "What is the capital of Australia?" | "I don't know" (similarity 0.19), **no Gemini call**, offer: small research |
| "Who founded DeepSeek?" | 9 passages found, then "Could not answer right now" (quota used up), no offer |
| "Tell me everything about solar power" | route: research, offer: full research |

A real answer waits for the quota reset. (Done on 2026-12-18: see "Live checks after the quota reset" in Phase 7.)

#### Task: Past research and reports for the browser (done 2026-12-18)

| Endpoint | Gives |
|---|---|
| `GET /api/topics` | every saved research, newest first: topic, time, sub-questions, sources, report names |
| `GET /api/topics/{name}` | one research: + its sub-questions and its numbered source list |
| `GET /api/reports/{name}` | a saved report's Markdown, and which research it belongs to |

These reuse the code behind `.\agent list` and `.\agent show` (`research_agent/api/library.py`, decision D-062): the files *are* the record, nothing new is stored. The report is sent as Markdown, the same text as the `.md` file; the React app will turn it into a formatted page (its `[1]` links and source anchors are already inside).

**A security lesson: never trust a file name from the browser.** `/api/reports/{name}` opens a file. What if someone asks for `/api/reports/..%2F.env`? `%2F` is an encoded `/`, so the name becomes `../.env`: "go one folder up and open `.env`", which is **where your API keys are**. This classic attack is called **path traversal**. The fix, `safe_file()`:
- only plain names are allowed (letters, digits, `_`, `.`, `-`; no `..`, no slashes);
- the file must really exist **directly inside** the reports (or runs) folder;
- anything else gets "404 not found", the same as a name that doesn't exist, so the answer gives nothing away.

(The server only listens on your own computer anyway, but the check costs nothing and is the right habit.)

**Checked.** 5 offline tests (the topic list, one topic's details, a report with its research, missing names, and unsafe names such as `../secret`, `..\secret`, `C:\…`, `.hidden`). **414 offline tests pass.** Live on the real files: 8 topics in 0.5 s; the Python 3.14 research (4 sub-questions, 22 sources) and its report (3,398 characters); four `../.env`-style requests all got 404.

#### Task: Letting the React app call the server: CORS (done 2026-12-18)

**The rule browsers follow.** A web page may only *read the answers* of the server it came from. A page from `http://127.0.0.1:5173` (where the React app will run during development) asking `http://127.0.0.1:8000` (our server) counts as **another site**, because the port differs. Without permission, the browser sends the request but hides the answer from the page. This protects you: otherwise any website you visit could quietly call servers on your computer, or sites you're logged into.

**CORS** (Cross-Origin Resource Sharing) is how a server gives that permission: its answers carry a header like `Access-Control-Allow-Origin: http://127.0.0.1:5173`, meaning "this page may read me". Before a JSON `POST`, the browser even asks first with a small `OPTIONS` request, the **preflight**: "may a page from 5173 send a POST with Content-Type?"

**What I set up** (decision D-063): FastAPI's ready-made `CORSMiddleware` (a "middleware" is code that runs on every request before and after our endpoints), allowing **only** the React app's addresses in `config.API_ALLOWED_ORIGINS`, only GET and POST, and only the headers we use. Not `*` ("everyone"), because the server spends your free quota.

**Seen in a real browser.** The same small test page, served from two addresses:
```
page address: http://127.0.0.1:5173
GET /api/topics: OK, 8 topics
POST /api/ask: OK, reason=nothing_relevant, offer=missing_answer

page address: http://127.0.0.1:5174
GET /api/topics: BLOCKED (Failed to fetch)
POST /api/ask: BLOCKED (Failed to fetch)
```
and the browser's own explanation for 5174: *"has been blocked by CORS policy: No 'Access-Control-Allow-Origin' header is present"*.

Port 5173 is the default of **Vite**, a common React build tool. The React tooling is still your choice (the first Phase 6c task); if it uses another address, one line in `config.py` changes.

**Checked.** 4 offline tests (the React address allowed; the preflight before a POST answered; other websites, and methods other than GET/POST, refused; the list can be changed). **418 offline tests pass**, plus the browser check above.

**Phase 6b is now complete** except its test task.

#### Task: Tests for the API, end to end (done 2026-12-18)

Every endpoint already had its own tests (30 of them), written together with it. Two questions were still open:

**1. Do the pieces fit together?** Each piece can pass its own tests and still not fit the next one, like two puzzle pieces that are each fine but don't connect. So `tests/test_api_journey.py` walks **the whole journey a browser will make**, in one test:
1. start research on "Is coffee healthy?" → the job finishes with its result;
2. read its live event stream → the stages arrive in order: plan, research, store, report, then `end`;
3. the topic list now contains it, with its 2 sources and its report (real Markdown, with source anchors);
4. ask "What does site 0 report about coffee?" → answered from the knowledge base the research *just filled*; then the follow-up "and site 1?" is understood from the conversation.

Everything in between is **the real code**: the job runner, pipeline, run and page files, knowledge base (ChromaDB in memory), report writer, history, chat and Q&A. Only the outside world is faked: planning, web pages, Gemini and the embedding model. So it costs no quota and runs in about a second. It even showed a real behaviour: the two fake pages had identical text, and the knowledge base stored that chunk once, exactly as the duplicate rule from Phase 4 says.

**2. What isn't tested at all?** Instead of guessing, I measured it with **coverage**, a tool that records which lines of code run while the tests run:
```powershell
.\.venv\Scripts\python.exe -m coverage run --source=research_agent -m pytest -q
.\.venv\Scripts\python.exe -m coverage report -m
```
Before: the API code was at **96%**. The missing 4% was exactly the real research runner (which turns a finished run into the JSON the browser gets) and the shared knowledge base. Now: **100%** of `research_agent/api`. Careful: 100% means every line *ran* in some test, not that every line is *correct*; it shows that nothing is completely untested.

**421 offline tests pass.**

**Phase 6b (the web server) is complete.** Endpoints: health, start research, job status, live event stream, ask (with chat memory and research offers), topics, topic details, reports; CORS for the React app. The one thing not seen yet is a real answer and a real research run through it, which wait for the Gemini quota.

#### Phase 6c — the React website

#### Task: Choosing the tools (decided 2026-12-18 — your choice)

A React app isn't written in one file you open in the browser. It needs a few tools around it. You chose:

| Tool | What it is | Why |
|---|---|---|
| **Vite** | the *build tool*: runs the app while you develop it (`npm run dev`, at http://localhost:5173), reloads the page the moment a file changes, and packs everything into small files for real use | today's standard way to start a React app; fast and small; our server already allows port 5173 |
| **TypeScript** | JavaScript with **type hints**, like `def ask(question: str) -> Answer` in our Python code | if the page expects `answer.sentences` but the server sends `answer.sentence`, TypeScript complains *before* the page runs |
| **Tailwind CSS** | styling with short class names written right on the elements: `<button class="px-4 py-2 rounded bg-blue-600 text-white">` = padding, rounded corners, blue background, white text | quick to build with; you'll see the look of each element where it's written. (I had suggested plain CSS; you chose Tailwind.) |
| **react-markdown** | turns the report's Markdown into a formatted page | the reports are Markdown files (Phase 3), with clickable `[1]` links already inside |

**npm** (comes with Node.js, already installed) downloads these packages into `frontend/node_modules/`, like `pip` does for Python into `.venv`. `package.json` is the frontend's `requirements.txt`.

#### Task: Creating the React project (done 2026-12-18)

**Running it** (two terminals, because two servers work together):
```powershell
.\agent serve                     # 1. the agent's server (port 8000), from the project root
cd frontend; npm run dev          # 2. the website (port 5173): open http://localhost:5173
```
(First time only: `cd frontend; npm install` downloads the packages, about 120 MB in `frontend/node_modules`.)

**What's in `frontend/`:**

| File | What it does |
|---|---|
| `package.json` / `package-lock.json` | the package list (like `requirements.txt`); the lock file pins the exact versions |
| `index.html` | the one HTML page; React fills its `<div id="root">` |
| `src/main.tsx` | the starting point: puts the `App` component into that div |
| `src/App.tsx` | the page itself (for now: connection check + saved research) |
| `src/api.ts` | **every call to the agent's server**, in one place, like `llm.py` for Gemini |
| `src/index.css` | one line, `@import "tailwindcss";`, which brings in Tailwind |
| `vite.config.ts` | Vite's settings: React, Tailwind, port 5173 fixed |
| `tsconfig*.json` | TypeScript's settings |

**React in three ideas** (as used in `App.tsx`):
- A **component** is a function that returns what to show, written in **JSX**, HTML-like tags inside TypeScript: `<h1 className="text-xl font-semibold">AI Research Agent</h1>`. (`className` is HTML's `class`.)
- **State** (`useState`) is a value the page remembers; when it changes, React redraws what depends on it. Here `status` is "checking", "connected" (with the topics) or "offline" (with a message), and the page shows something different for each.
- An **effect** (`useEffect`) runs code after the page appears, here: "ask the server". It ignores a late answer if the page has moved on (`ignore`), the pattern React's own docs use. The linter caught my first version, which set the state directly inside the effect.

**TypeScript in action.** `api.ts` describes what the server sends:
```ts
export interface TopicSummary { number: number; name: string; topic: string; sources: number; latest_report: string | null; ... }
```
the same fields as `api/library.py`. If a page used `topic.source` (no "s"), `npm run build` would refuse before anything runs. `string | null` means "text, or nothing", like `str | None` in Python.

**Tailwind in action:** `rounded-lg border border-red-200 bg-red-50 p-4 text-red-800` = rounded corners, thin light-red border, very light red background, padding, dark red text. Each class does one small thing.

**Checked:**
- `npm run build`: TypeScript finds no type errors, and the app builds (69 KB of JavaScript after compression).
- `npm run lint`: no warnings.
- **In the browser:** with the agent's server off, the page showed *"Not connected — Can't reach the agent's server at http://127.0.0.1:8000. Is it running? Start it with .\agent serve"* and a **Try again** button. After starting the server and clicking it: "server connected" and the **8 saved research runs**, read from the real server, so CORS from `localhost:5173` works.

#### Task: The research page (done 2026-12-18)

**What you see:** a box "What should the agent research?", two small choices (sub-questions 1–5, pages per question 1–3) with a rough estimate of the free quota it will use, and a **Research** button. Once started:
- **Stage 2 of 4: Researching · Question 1 of 2**, a blue progress bar, and four chips (Planning → Researching → Saving → Writing the report) that turn green as they're done;
- a **timeline**: each stage and question, with its details underneath (searched…, read…, took 6 notes…), growing live;
- at the end, a green box with the numbers and the report's summary sentences, or a red box saying why the research stopped. The saved-research list below refreshes by itself.

**How the pieces fit** (decision D-067):

| File | Job |
|---|---|
| `components/ResearchPage.tsx` | puts the parts together |
| `components/ResearchForm.tsx` | the topic box and the choices |
| `components/ResearchProgress.tsx` | the bar, chips and timeline |
| `components/ResearchResult.tsx` | the finished / stopped box |
| `useResearchJob.ts` | a **hook**: starts the job and follows its live stream |
| `progress.ts` | pure functions: events → timeline and "where are we now" |

**Splitting a page into components** is like splitting Python code into small functions: each part has one job, and `ResearchPage` only arranges them. The **hook** (`useResearchJob`) is React's way to package state plus behaviour for reuse: here "the job, its events, any error, and a `start()` function". Inside it, `new EventSource(url)` opens the live stream from Phase 6b; `source.addEventListener('progress', …)` adds each event as it arrives, and the `end` event closes the stream and shows the result.

**Testing the logic without a browser.** `progress.ts` holds *pure functions*: same input, same output, no screen or network involved. For example, `summarize(events)` → `{stageLabel: "Researching", stageNumber: 2, stepText: "Question 2 of 2", percent: 44, …}`. Pure functions are easy to test, so I added **Vitest** (the test runner made for Vite, the JavaScript cousin of pytest): `npm test` runs 6 tests.

**What the browser test found.** With a slow fake job (the server's real code, only the research was fake):
- ❌→✅ **"Planning: Solar power in Germany" appeared twice.** The start answer already contained the first event, and the stream then sent everything from the beginning again. Fix: the stream starts after the events the page already has (`?since=1`). Re-tested: once.
- ✅ Starting a second research while one runs: the server refuses, and the page shows its reason ("research on 'Wind power in Denmark' is still running").
- ✅ On the **real** server: *"The research stopped — LLMQuotaError: The free Gemini quota is used up… Try again later."*
- Noted for the "loading, error and empty states" task: after a page reload, the page forgets the running job (the server still knows it), and the busy message shows a raw "409:".

A successful real run waits for the quota reset. (Done on 2026-12-18: see "Live checks after the quota reset" in Phase 7.)

#### Task: The report view (done 2026-12-18)

**What you see:** in the saved-research list, a research with a report has an **Open report** button (and after a finished research, **Open the report**). The report opens as a formatted page: title, summary, one section per question with bullet points, and the numbered source list. Click a citation like **[2]** and the page jumps to source 2 and lights it up in yellow for a moment; the source's title opens the web page in a new tab. **← Back** returns to the main page.

**From Markdown to a web page.** The report is a Markdown file. `react-markdown` turns it into HTML elements in two steps: Markdown → a tree describing the document → React elements. Along the way, *plugins* can change the tree:

```
markdown ──react-markdown──▶ tree ──rehype-raw──▶ tree with the HTML read ──rehype-sanitize──▶ cleaned tree ──▶ page
```

**Why clean it? (a security lesson, like `safe_file()` in Phase 6b).** The report contains text from web pages, page titles and facts. If a page's title were `<img src=x onerror="steal()">` and we put it into our page as HTML, the browser would run that code. This attack is called **XSS** (cross-site scripting). So:
- `rehype-raw` reads the small bit of HTML the report needs (`<a id="source-2"></a>`, where a citation jumps to);
- `rehype-sanitize` then keeps only safe tags and attributes. Scripts, `onerror=…` and `javascript:` links are removed. It also renames every id to `user-content-…`, so text from the web can't pretend to be part of our app. GitHub does the same.
- A test plants exactly those three attacks and checks they're gone.

**Citations** still point to `#source-2`, so a small function, `jumpTarget()`, maps that to `user-content-source-2`. The link component then scrolls there and highlights it.

**Two bugs the checks found:**
- **A test caught it:** my link component, which replaces every `<a>` in the report, only kept `href`. The source-list anchors `<a id="source-2">` have no href, so their id was lost and citations had nowhere to jump. Fixed: anchors without a link keep their id.
- **The browser check caught it:** a smooth (animated) scroll stopped halfway, because browsers slow animations in a background tab. Now the jump is instant, and the yellow highlight shows where you landed.

**Styling long text** comes from Tailwind's *typography* plugin: one class, `prose`, gives headings, lists and links sensible sizes and spacing.

**Found while testing (C-021, open):** the Python 3.14 report says "an **annotate** attribute" in bold, where the file says `__annotate__`. In Markdown, `__text__` means bold, and the report writer doesn't escape such characters in facts. VS Code's preview shows it the same way. I added a small task to PLAN.md to fix it in the Python writer.

#### Fix: code names shown in bold (C-021, done 2026-12-18)

**The problem:** the report view showed "an **annotate** attribute" where the fact says `__annotate__`. In Markdown, `__text__` means **bold**, so Python's double-underscore names (`__init__`, `__annotate__`) lost their underscores and turned bold. Any Markdown viewer, VS Code's preview included, shows it the same way, so the fix belongs in the Python report writer, not the React app.

**The fix: escaping.** A backslash before a special character tells Markdown "this is just a character": `\_\_annotate\_\_` shows as `__annotate__`. The new function `escape_markdown()` in [writer.py](research_agent/report/writer.py) does this for `\ ` * _ [ ] < > ~`, and the report writer now runs **every text that came from the web or the AI** through it: topic, summary, questions, facts, contradictions, open questions and source titles. The agent's own formatting (headings, `[n]` citation links, the source anchors) stays real Markdown.

```
fact:      available through an __annotate__ attribute.
in file:   available through an \_\_annotate\_\_ attribute.
on screen: available through an __annotate__ attribute.
```

**The general rule, worth remembering:** whenever text goes into a format with special characters (Markdown, HTML, SQL, file paths), escape or check it for that format. It's the same idea as `safe_file()` for file names and rehype-sanitize for HTML.

**Checked:** 3 Python tests and 1 frontend test that renders the real Python 3.14 sentence, escaped by the Python code, and finds `__annotate__` exactly, with no bold. Reports already saved change only when they're written again; `.\agent show 3 --write` will do that after the Gemini quota resets.

#### Task: The chat page (done 2026-12-18)

**What you see:** the header now has two tabs, **Research** and **Ask**. On **Ask** you type a question about the saved research and get:
- an answer whose sentences end in clickable **[1] [2]**, which highlight that answer's own source list underneath (title opens the page, website, type and reliability), plus a yellow **check: 2024** mark on any number the code couldn't find in its sources;
- or **"I don't know from the saved research"** with the reason, or **"Could not answer right now"** when Gemini is unavailable: the same wording as the command line, because "the research doesn't say" and "the AI is down" mean different things;
- for a follow-up like "and where is it based?", a small **"Understood as: Where is DeepSeek based?"** line, so you can see how it was read;
- when the agent suggests research, a **Research "…"** button with its size and "uses free quota".

**How follow-ups work in the browser.** The server's first reply carries a `conversation_id`, like a coat-check ticket. The page keeps it and sends it with every next question, so the server's conversation memory (Phase 5) can rewrite follow-ups. **New conversation** throws the ticket away.

**Research from the chat ("lifting state up").** The research job used to live inside the research page. But now the chat's button must start it too, so the job state moved up into `App`, the common parent of both pages. That's the standard React answer when two components need the same data. A click on the offer then switches to the Research tab and starts the job, and you watch its progress there. **The click is your yes**: research still never starts on its own.

**Both tabs stay on the page and are only hidden,** so switching tabs never loses a chat or a running job.

**Checked:**
- 5 new frontend tests, 15 in total: the three kinds of reply, the follow-up line, citation links and their targets, and the offer button.
- In the browser, on the real server:
  - "What is the capital of Australia?" gave "I don't know… similarity 0.19" and a research offer. This first question took about 40 s because the server was loading the search model, so the waiting message now says "up to a minute".
  - "Who founded DeepSeek?" gave "Could not answer right now", because the Gemini quota is used up.
  - The follow-up "and where is it based?" stayed in the same conversation.
  - Clicking the offer switched to Research and started the job. It stopped at planning, before any web search.
  - Switching back to Ask, the chat was still there.

A real answer with citations waits for the quota reset. (Done on 2026-12-18: see "Live checks after the quota reset" in Phase 7.)

#### Task: The sidebar of past research (done 2026-12-18)

**What you see:** on the left, **Saved research (8)**: every research, newest first, with its date, number of sources, and "report" if it has one. It's there on both tabs. Click one and the main area shows that research:
- its reports, newest first: **Latest report (version 2)** and **Version 1 (older)**. Without a report, it tells you the command that writes one, `.\agent show 7 --write`;
- its sub-questions, with how many sources each found;
- its numbered source list, with type, reliability and links.

Open a report from there, and **← Back to the research** returns to the topic. The **Research** and **Ask** tabs bring back the main pages, where a running job and a chat are still waiting.

**How it's arranged** (decision D-070): `App` now decides what the main area shows, in order: an open report, else an open topic, else the current tab. That's three pieces of state (`openReport`, `openTopic`, `tab`), no extra library.

**Phones.** Tailwind's `md:` prefix means "only on screens at least 768 px wide", so `md:grid md:grid-cols-[16rem_1fr]` puts the sidebar beside the content on a laptop and above it on a phone. The browser check at phone size (375 px) found two problems:
- the 8-topic list pushed everything else far down, so on phones it's now folded behind a **Saved research (8) ▾** button;
- the **Research** button stuck out of the form. A flexible text box normally refuses to get narrower than its natural width, and `min-w-0` allows it.

**Checked:** 4 new frontend tests (19 in total): newest-first report labels, the sidebar list, the open topic marked, the empty state. In the browser, on the real server: sidebar → Python 3.14 → Latest report → Back to the research → DeepSeek (no report: shows the command), at laptop and phone sizes.

#### Task: Loading, error and empty states (done 2026-12-18)

A good app tells you what's going on when things go wrong. This task went through the awkward moments one by one (decision D-071):

| Situation | Before | Now |
|---|---|---|
| You reload the page during research | the page forgot it; the research went on unseen | *"A research started earlier is still running: following it again."* with its whole history |
| You start research while another runs | *"409: research on 'Wind…' is still running"* | *"Only one research can run at a time. Research on 'Wind…' is still running."*, and the running one is shown |
| The server stops mid-research | the progress just froze | *"The connection to the agent's server broke off. Trying again…"*, and a red line *"The agent's server stopped answering. Start it again with .\agent serve"*. Your chat and progress stay on the page |
| The server is restarted | (froze forever) | *"The research stopped: Lost contact with this research: the server was probably stopped or restarted…"*. The warning disappears and the saved-research list reloads |
| Nothing researched yet | an empty list | a hint on both tabs: research a topic first |
| A server error | "422: Unprocessable Entity" | e.g. *"topic: String should have at least 3 characters"* |

**How the pieces work:**
- **Finding a running job again.** When the page opens, the research hook asks the server, *"what jobs do you have?"* (`GET /api/research`). If one is still running, it opens the live stream from event 0, so you see everything that already happened.
- **Two kinds of broken connection.** The browser's `EventSource` reports an error in two states:
  - *CONNECTING*: it's retrying by itself, so we show "Trying again…".
  - *CLOSED*: it gave up, for example because the restarted server answered 404 ("no such job"), so we mark the research as stopped.
- **A heartbeat.** Every 15 seconds the page quietly asks `/api/health`. That's a tiny local request and uses no quota. If it fails, a warning appears, but nothing on the page is thrown away. That's why it's separate from the first connection check, which replaces the page with "Not connected".

**Checked:** 3 new tests (22 in total) for the error wording and for finding the running job. In the browser, with the slow fake research job, every row of the table above was tried for real: stopping and restarting the server, reloading mid-research, a second start, and a server with an empty knowledge base. One fix came out of it: the "following it again" note stayed up after the research had ended.

**Phase 6c is complete.** The React app can start research and show its progress live, read reports with clickable sources, chat with follow-ups, browse past research, and cope with errors. What's left to see is the real thing with Gemini: a full research run and real answers, after the quota reset.


### Phase 7 — Testing and evaluation

Phase 7 checks the agent's quality as a whole. Most tests already exist, because every task so far was tested as it was built. So this phase starts by **measuring** what's left, not by writing tests blindly.

#### Live checks after the quota reset (2026-12-18, 13:36–13:55 IST)

Phases 3, 5 and 6 were built while Gemini's free quota was used up, so their Gemini parts were only tested with fakes. Once the quota reset, every waiting check was run for real:

| Check | Result |
|---|---|
| Gemini hello + `pytest -m live` | ✅ answer in 1.7 s; 5 live tests pass |
| Answers with citations | ✅ "V3 training cost" → $5.576M and ~$5.6M, **not** R1's "$6 million" (the similar-names trap, C-019); "Who founded DeepSeek?"; "What do B cells do?" (7 sources) |
| "I don't know" for near-topic questions | ✅ "CEO of OpenAI?" and "Python 3.15?" → *"related but doesn't answer this question"* |
| Chat memory | ✅ "How much did it cost to train?" understood as "…DeepSeek V3?" |
| Reports from saved runs | ✅ immune system, electric cars, and the Python 3.14 report rewritten with the C-021 fix: every section written, 0 numbers marked "check" |
| Full research by the orchestrator | ✅ "Tell me everything about coffee and health": 4 sub-questions, 21 sources, report, 3 min 17 s, 35 Gemini calls |
| Research offer for a missing answer | ✅ "When was the Eiffel Tower built and why?": small research, then a cited answer |
| Web server | ✅ `/api/ask` with a follow-up; a real research job streamed live through `/events` (84 s) |
| React app | ✅ research from the page with live progress, report opened (30 citation links, no scripts), chat with "Understood as" |

**About 120 Gemini calls in total**, under a quarter of the 500 per day. The logs show 2 busy answers (503) and 2 "per-minute limit" answers (429, **15 requests per minute**). Thanks to the C-016 logging, the log names that limit exactly, and both were retried automatically after 8–12 seconds.

**Two new problems found by reading the output** (both fixed the same day, see below):
- **C-022:** "According to *one* source… [1][2][3]": the words and the citations disagree.
- **C-023:** messages from the embedding library ("unauthenticated requests to the HF Hub", progress bars) appear in the command line's output.

**The lesson:** tests with fakes prove the code does what we *think* the AI will do; only real runs show what the AI *actually* does. Both new problems are about Gemini's or a library's real behaviour, which no fake would have shown.

#### Fixes from the live checks: C-022 and C-023 (2026-12-18)

**C-022: "According to one source" with three citations.** Gemini chooses the words; our code only checked the citation numbers. I first tried a stricter prompt rule, and it made things *worse*: Gemini started writing *"According to low reliability sources, … [1]…[9]"*, which was wrong about the count and wrong about the ratings (one of the nine was the official Eiffel Tower site). So now **code writes the count** (decision D-072). A small function, `match_source_count()` in [wording.py](research_agent/report/wording.py), finds "according to … source(s)" and puts in the true number of cited sources:
```
According to one source, … [1][2][3]            →  According to three sources, … [1][2][3]
According to low reliability sources, … [1]…[9]  →  According to nine sources, … [1]…[9]
According to some sources, … [12]               →  According to one source, … [12]
```
It runs on every answer sentence and every report key point, right after the citation check. The lesson: **if code can know a fact exactly, let code write it.** A prompt only makes the right words more likely.

**C-023: library messages in the output.** Each time the embedding model loaded, its library checked the Hugging Face website for a newer version (printing *"unauthenticated requests to the HF Hub"*) and drew progress bars. Now `load_local_first()` loads the model **from the copy already on your laptop** (`local_files_only=True`) and only downloads it if it's missing, the first time. `quiet_model_library()` turns off the progress bars. The command line now shows only the agent's own lines, and it no longer needs the internet just to start.

**Checked:** 6 new tests, **438 passing**. Live: the Eiffel Tower and B cells questions gave counts that match every citation, and the output had no library lines.

#### Task: Automated tests for tools, chunking, retrieval and Q&A (done 2026-12-18)

**Measuring first.** `coverage` (installed in Phase 6b) records which lines of code run during the tests:
```powershell
.\.venv\Scripts\python.exe -m coverage run --source=research_agent -m pytest -p no:cacheprovider -q
.\.venv\Scripts\python.exe -m coverage report -m
```
The tools, knowledge base and Q&A modules were already at **95%**. The report's "Missing" column lists the exact untested lines, and reading them showed two kinds:

| Kind | Examples | What I did |
|---|---|---|
| **Real gaps**: logic that could break unnoticed | the retrieval evaluation runner and its printed report (only 61% tested); a long sentence that can't fit next to the overlap; a search filter ChromaDB rejects; an empty sentence from Gemini; a password-protected PDF; a long PDF that should stop reading early | **7 new tests** |
| **Wiring to the real world** | loading the real embedding model and tokenizer, creating real ChromaDB / Gemini / web clients | left alone: these need the real model (seconds to load) or API keys. The live tests (`pytest -m live`) and real runs cover them |

**Two testing tricks worth knowing:**
- **A fake knowledge base** for the evaluation runner: it answers each question with scripted results. So the test checks the counting ("the answer is in place 2", "hit@3 = 50%") without any model or database.
- **Building test files in code:** the PDF tests make real PDFs in memory, including a password-protected one (pypdf can encrypt), and a 5-page one to check the fetcher stops reading once it has enough text.

**Result:** these modules went from 95% to **98%**, and the whole agent is at **97%**. **431 tests pass.** As in Phase 6b: 98% means almost every line *ran* in some test, not that every line is *right*. The next task, measuring answer accuracy on known questions, checks the second part.

#### Task: Evaluation set: measuring answer accuracy (done 2026-12-18)

The retrieval test (Phase 4) asks: *is the right passage found?* This one asks the question a user cares about: **is the answer right?** (decision D-073)

**The questions** (in [eval_questions.json](research_agent/knowledge/eval_questions.json)):
- **23 answerable** ones from the retrieval test, each with its "gold" words, e.g. `["v3", "5.576"]` for the V3 training cost;
- **3 near-topic** ones the research doesn't answer, although it has related passages: "CEO of OpenAI?", "Python 3.15?", "DeepSeek's revenue in 2025?";
- **4 far-off** ones, e.g. "What is the capital of Australia?".

**How each answer is scored** ([qa/evaluation.py](research_agent/qa/evaluation.py)):
- **correct:** the answer contains the gold words;
- **grounded:** the passages the answer *cites* contain them too. A correct answer that isn't grounded would mean Gemini knew it from its own memory (or got lucky), which our "only from the saved research" rule forbids;
- **"I don't know":** for the near-topic and far-off questions, no answer is the right answer;
- **Gemini failures** (busy, out of quota) are counted separately, because they say nothing about accuracy.

Run it (about 26 Gemini calls, 2 minutes; results also saved in `data/evals/`):
```powershell
.\.venv\Scripts\python.exe -m scripts.eval_answers
.\.venv\Scripts\python.exe -m scripts.eval_answers --limit 0    # only the "I don't know" questions (3 calls)
```

**Results (2026-12-18):**
```
answerable (23): correct 100%, grounded in the cited passages 100%, sentences marked 'check' 0
near-topic (3): "I don't know" 100%
unanswerable (4): "I don't know" 100%
```
The 23 answers were correct and grounded in **two separate runs**.

**The interesting part: the test was wrong, not the agent (C-024).** Twice, a question I had labelled "unanswerable" was answered, and correctly:
- "How much did it cost to train GPT-4?" got *"$100 million plus"*, from a note comparing R1's cost with GPT-4's;
- "How many employees does DeepSeek have?" got *"approximately 270 researchers and engineers"*, from another note.

I had searched the passages for a few keywords instead of reading them. The fix is a rule: read **every** passage (`--passages`, free) before calling a question unanswerable. The third candidate, DeepSeek's revenue, is a fair trap: the passages mention a valuation and funding rounds but no revenue, and the agent correctly said "I don't know".

**Honest limits:** 30 questions that I wrote myself are a small set. A perfect score shows nothing obvious is broken, not that every answer will be right. The checks are strict word matches, so a correct answer in very different words would count as a miss. That's why the report prints each miss for a person to read. Ideas like an "LLM as judge" (a second AI grading the answers) would cost a call per question and could themselves be wrong.

#### Task: Measure and limit cost (done 2026-12-18)

Everything is free, but the free tiers have **limits**: 500 Gemini calls a day (reset at midnight Pacific, about 13:30 IST) and 1,000 web searches a month. On the first day we ran out half-way through a report (C-016). This task makes the agent **know what it spends** and **refuse to start what it can't finish** (decision D-074).

**1. A usage ledger.** Think of a fuel log: every real Gemini call and web search adds one line to `data/usage.jsonl`:
```json
{"time": "2026-12-18T09:01:13+00:00", "kind": "gemini", "model": "gemini-2.5-flash", "purpose": "_LLMPlan", "prompt_tokens": 202, "reply_tokens": 97}
{"time": "2026-12-18T09:01:17+00:00", "kind": "search", "query": "how electric bikes work components"}
```
It's written in the two places that talk to the outside world, `LLMClient` and `WebSearch`, so nothing can be missed. With fake clients (tests) nothing is written.

**2. The cost of each run** is simply the ledger lines since the run started: planning, research, retries and the report together. It's printed at the end:
```
Cost: 16 Gemini calls (37,628 tokens in, 3,816 out), 4 web searches. Used today: 16 of 500 free Gemini calls; this month: 4 of 1000 web searches.
```
The React app shows the same cost line in its "Research finished" box.

**3. A check before research starts.** The run limits from Phase 2 (12 searches, 45 research calls per run) give the **most** a run can use. A full run with its report is at most 52 Gemini calls and 12 searches. Before planning, `check_quota()` compares that with what's left today and this month. If it doesn't fit, the run doesn't start:
> *Research not started: Only about 10 of the 500 free Gemini calls are left today, and this research can use up to 22. The limit resets at midnight Pacific time (about 13:30 IST). Try fewer sub-questions or pages, or wait.*

That's much better than a half-written report. The check runs in the shared pipeline, so the command line, the chat's research offer and the web server all get it.

**4. `.\agent usage`** shows today and this month at any time.

**A bug the tests caught:** the ledger stores times to the second, but a run's start time has microseconds. A call in the run's first second (e.g. 09:01:13) looked *earlier* than the start (09:01:13.4) and wasn't counted. Comparing whole seconds fixed it.

**Live check:** a small research on electric bikes reported 16 Gemini calls and 4 searches, and the log showed the same 16 calls, purpose by purpose (1 plan, 8 notes, 4 reflections, 2 report sections, 1 summary).

**Honest limits:** the ledger only sees calls made by this project since it was added (calls in AI Studio, or the ~300 made earlier today, aren't in it), so "left today" is an estimate.

#### Task: Caching, so the same page is not downloaded twice (done 2026-12-18)

A **cache** keeps a copy of something you already fetched, so next time you use the copy instead of fetching it again, like keeping a photocopy of a library book instead of borrowing it every week (decision D-075).

**What already existed:** inside one run, a page found again for another sub-question was reused (Phase 2). But each **new** run downloaded everything again.

**I measured first:** across all logs, **105 of 375 successful downloads (28%)** had downloaded the same page before. Most were from re-running the same topics while building the agent.

**What changed:** the agent already saves the full text of every useful page in `data/pages/` (Phase 4). Now, before downloading a page, the researcher looks there first:
```
search result: https://ebikes.example.com/anatomy
  → saved copy, downloaded 2 days ago?   yes → use it (2 ms)
                                        no, or older than 7 days → download it (~3 s)
```
- **Why 7 days:** web pages change, news especially. A copy from last week is fine; an old one is downloaded fresh. The number is `PAGE_CACHE_MAX_AGE_DAYS` in [config.py](research_agent/config.py).
- **Redirects:** 12% of saved pages were reached through a redirect, often just `…/page` → `…/page/`. A later search returns the first address, so those pages are now saved under both, or the lookup would miss them.
- **Honest citations:** a reused page keeps the date it was really downloaded, so the source list says when the text was read.

**Live checks:**
- On the real saved files, the copy of an electric-bike page loaded in **2 ms**, instead of **2.7 s** to download it again: same 10,861 words, no download.
- **But** a second electric-bike research reused **0** pages. Gemini planned different searches ("how e bike pedal assist works" instead of "electric bike pedal assist vs throttle"), which found different pages. So the cache helps when the same pages come up again, such as researching the same topic twice or the chat's small research on a related question, not on every run.

### Phase 8 — Polish and documentation

#### Task: README.md (done 2026-12-18)

[README.md](README.md) is the project's front page: the first file anyone opens. It explains what the agent does, how to set it up from nothing, and every command, then links to these learning docs for the details.

**How it was checked:** instructions that were never followed are often wrong. So I built a **brand-new** Python environment in a temporary folder, using exactly the README's steps (`py -3.14 -m venv`, then `pip install -r requirements.txt`), and ran the whole test suite in it: **461 passed**. That proves `requirements.txt` lists everything the code needs, and nothing depends on something installed by hand earlier. The website's packages also installed cleanly from `package-lock.json` (`npm ci`, 159 packages). The sizes it mentions were measured: the environment is 1.6 GB and the embedding model 88 MB.

#### Task: Your own settings, settings.toml (done 2026-12-18)

All 74 settings live in [config.py](research_agent/config.py), each with the reason for its value. Changing one meant editing Python code, where a typo can break the program. Now the settings a user might want to change can go in a small text file instead (decision D-076, your choice).

**How to use it:**
```powershell
Copy-Item settings.example.toml settings.toml
```
Then open `settings.toml`, remove the `#` in front of a setting, and change it:
```toml
[research]
questions = 3            # sub-questions per research (default 5)
pages_per_question = 2   # pages read per search round (default 3)
```
Check what's in effect with `.\agent settings`: it lists all 16 settings and marks yours, e.g. `questions = 3   <- yours (default 5)`.

**TOML** is a simple format made for settings: `[sections]` and `key = value`. Text goes in quotes, numbers don't. Python reads it with `tomllib`, which is built in, so no new package was needed.

**How it works:**
- [settings_file.py](research_agent/settings_file.py) has a table of the 16 settings: their name in the file, the `config.py` name they change, a type and an allowed range (e.g. `research.questions` → `PLAN_MAX_QUESTIONS`, a whole number from 1 to 10).
- At the end of `config.py`, the file is read once, when the program starts, and the chosen values replace the defaults. Every other module reads its settings from `config` after that, so they all see your values.
- **Mistakes are never ignored.** A silently ignored typo is the worst kind of bug ("why is it still doing 5 questions?"), so the program stops with a clear message:
  ```
  Settings problem: settings.toml: unknown setting 'research.qestions'. Did you mean 'research.questions'?
  ```
- **Tests don't read your file.** `tests/conftest.py` runs before any test and points the agent at a settings file that doesn't exist, so the tests give the same results on every machine.

**A problem found by testing in the browser:** the website had its own fixed limits (at most 5 sub-questions and 3 pages). With `questions = 2` in the settings, its form would still have asked for 5, and the server would have refused. Now the server sends its limits with the health check (`/api/health`), and the form offers only what the server allows. Checked in the browser: with 2 and 2 in the settings, the form offered 1–2 of each.

#### Task: Clean error messages (done 2026-12-18)

When something is set up wrong, you should get **one sentence that says what happened and what to do**, not a page of Python internals. To find what really happened, I first **broke things on purpose** (removed keys, used wrong keys, cut the internet off, took the server's port), and recorded what you'd see (decision D-077).

| Problem | Before | Now |
|---|---|---|
| A key missing in `.env` | a *traceback* (Python's long internal error report) with the message at the end | `Setup problem: GEMINI_API_KEY is not set. Open …\.env and add a line like 'GEMINI_API_KEY=your-key' … Get a free key at https://aistudio.google.com` |
| Tavily key missing | noticed only after planning had used Gemini | both keys are checked before anything is spent |
| Wrong Gemini key | a clear but technical sentence, with ".." | `Gemini rejected the API key. Check GEMINI_API_KEY in .env …` |
| Wrong Tavily key | the research **kept going**: 3 failed searches, 3 Gemini calls, an empty run saved | stops at the first search: `Research failed: Tavily rejected the API key …` |
| No internet | **81–110 s** of retries, then a list of every attempt | stops after 2 failed connections (18 s for a research): `Can't reach Gemini: … Check your internet connection` |
| Port 8000 already taken | "Web server: http://…" and then a Windows error code | `Port 8000 is already in use … Probably the agent's server is already running … Or: .\agent serve --port 8001` |
| First run, no internet, model not downloaded | traceback | `Setup problem: The embedding model … isn't on this computer yet and couldn't be downloaded … Check your internet connection` |

**The idea behind it: two kinds of errors.**
- **Problems only you can fix** (a key, the internet, a busy port) will fail again on every try. Retrying or carrying on only wastes time and free quota, so the agent stops at once and says what to do. In the code these are `SetupError`, `SearchSetupError` and `LLMConnectionError`.
- **Temporary problems** (Gemini busy, a slow answer, one website that blocks us) are still retried or skipped as before. A research run still survives one failed search or page.

**Why not just catch every error and print it nicely?** Because that would also hide real bugs behind friendly words. Real bugs still show a traceback, and the log file always has the full details.

**How "no internet" is recognised:** a *connection error* means the computer couldn't even reach Google's servers, unlike a timeout, where the server is just slow. Both Gemini models live on those same servers, so after two connection errors in a row (about 2 seconds) there's no point trying the other model.

The website gets the same messages: the server answers a setup problem with status **503** ("service unavailable") plus the explanation, and the website shows the explanation instead of "the server had a problem".

#### Task: Final review of the documents (done 2026-12-18)

The three learning documents grew task by task over two days: 77 decisions, 27 challenges and about 2,500 lines of explanation. Before calling the project done, I reviewed them in two ways.

**1. Automatic checks** (a short script, not kept): every C- and D- number exists exactly once and in order, every reference to one points to a real entry, every link points to a real file, and every function, setting and script the docs name exists in the code. All passed. The only flags were templates, examples and library functions.

**2. Reading for things that were true once but aren't any more.** Found and fixed:
- **Phase 8 was in the wrong place:** its sections had been added after the Glossary, while the Phase 8 heading still said "Not built yet". They're now under their heading.
- **The opening was a day old:** the status line said "Phase 5 started", and the stack table and diagram still named Groq as the backup, although the backup became a second Gemini model and Groq was never used.
- **Five checks said "waits for the quota reset"**, although all were done on 2026-12-18. Each now points to the results.
- **Statuses in CHALLENGES.md:** C-001's lesson was applied, C-004 was fixed by C-005, and C-019 now notes that the V3 answer is right even though its retrieval place isn't 1st.
- **DECISIONS.md:** D-004 (Groq never needed), D-011 (Python 3.12 never needed) and D-012 (the size can now be set in `settings.toml`) say so. "Open questions" listed two questions decided long ago; it now lists what really waits for you: the GitHub push and other languages.
- **Three real problems from today weren't recorded:** C-025 (a cost count missing calls in a run's first second), C-026 (the website's own copy of the limits) and C-027 (the first question takes about 30 seconds). For C-027 I measured where the time goes: importing the embedding library (it loads PyTorch) takes 26 s on this laptop. It's recorded as open, not fixed.

#### Task: A faster first question (C-027, done 2026-12-18)

**The problem:** the first question after starting the agent waited about 23 seconds; later ones took a fraction of a second.

**Measuring first.** Python can report how long each import takes (`python -X importtime`). The answer was surprising: the model itself loaded in under 3 s. The time went into *importing libraries*: PyTorch (7–9 s), `transformers` (6 s), and sentence-transformers' extras, such as training tools and scikit-learn (11 s). The agent uses none of those; it only turns text into vectors.

**The fix: the same model, run by a lighter program** (your choice, D-078). A model is just a file of numbers plus a recipe. **ONNX** is a standard file format for models, and **ONNX Runtime** is a small program that runs such files. The model's authors publish an ONNX copy of all-MiniLM-L6-v2, and ONNX Runtime was already installed, because ChromaDB uses it.

sentence-transformers used to do four steps for us. Now [local_model.py](research_agent/knowledge/local_model.py) does them:
1. **Tokenize:** split each text into token numbers (at most 256), with the model's own tokenizer file.
2. **Run the model:** it gives one vector of 384 numbers *per token*.
3. **Mean pooling:** the text's vector is the average of its tokens' vectors. Padding tokens, added so a batch of texts has equal lengths, are left out of the average.
4. **Normalise:** scale the vector to length 1, so similarity is a simple dot product.

**Proving it's the same model:** I embedded all 4,744 texts in the knowledge base again with ONNX and compared each with the stored vector: similarity **1.000000** for every one. Token counts were identical too. So nothing had to be re-embedded, and the retrieval evaluation gives exactly the same numbers as before (hit@1 74%, hit@8 100%, MRR 0.80).

**Result:**

| | Before | After |
|---|---|---|
| `.\agent ask "…" --passages` (first question) | 23–24 s | **6–7 s** |
| a full answer with Gemini | not measured | **9.8 s** |
| embedding 600 texts | 12.7 s | 10.7 s |

The remaining seconds are ChromaDB and the Gemini library starting up.

**Tests:** 5 offline tests (the pooling maths, local-first loading, refusing an unknown pooling) and 3 live ones: the ONNX vectors equal PyTorch's, the token counts equal the old tokenizer's, and answering a question does not import `torch` at all.

#### Task: Removing PyTorch (done 2026-12-18)

After the switch, PyTorch, `transformers` and sentence-transformers were still installed but unused, and they were most of the install. You chose to remove them (D-079).

- **Keeping the check:** the live tests compared ONNX with PyTorch. So *before* removing anything, I saved PyTorch's vectors and token counts for 4 test sentences in [embedding_reference.json](tests/data/embedding_reference.json). The tests now compare with that file: a check written down once instead of a 1 GB library kept around.
- **Removing only what's unused:** a library pulls in other libraries (its *dependencies*). I listed everything the remaining requirements still need and uninstalled only the 18 packages outside that list. Two that looked unused, `httptools` and `watchfiles`, stay: ChromaDB needs them.
- **A guard:** a new test fails if any agent code imports `torch`, `transformers` or `sentence_transformers` again.

**Result:** the environment shrank from **1.6 GB to 515 MB**. A brand-new environment built only from `requirements.txt` (514 MB, no PyTorch) passes all 502 tests and the live model tests, and the whole test run takes 11 s instead of 33 s.


### Phase 9 — Four changes before going public (planned, not built yet)

_Planned 2026-12-18 (D-080). Nothing below is built yet; each part gets its full explanation when it is._

| Part | What changes for you | New ideas you'll learn |
|---|---|---|
| **9a. Day/night theme** | A Light / Dark / Auto switch; Auto follows your computer | how a page reads the computer's colour setting; saving a choice in the browser |
| **9b. Delete saved research** | A trash button, with "Are you sure?"; Ask then forgets that research | deleting from a vector database safely when two researches share the same passage |
| **9c. Show waiting, then faster** | A countdown instead of a frozen screen when Gemini is busy; research done partly in parallel | rate limits (requests per minute); doing several things at once (concurrency) without breaking a limit |
| **9d. User accounts** | Sign up and log in; each person sees only their own research; daily limits; a public address | password hashing; sessions; checking who owns what on every request; hosting a website for free |

#### Tasks 9a.1 and 9a.2: the sun/moon button, remembered (done 2026-12-18)

**What you see:** one small icon in the header. In light mode it's a **sun**; in dark mode a **half-moon**. Click it to switch. Hovering shows what it does ("Switch to dark mode"). The icons are plain outlines drawn in the text colour: near-black on the light page, light grey on the dark one. Only the page's background and header have dark styles so far; the cards, sidebar and reports follow in task 3.

_How it got here:_ the first version had three buttons (Light, Dark, Auto). After reviewing it you asked for one icon instead (D-082), so that's what's built now.

**Which theme you get:**
- **First visit:** your computer's own setting (on Windows: Settings → Personalisation → Colours). The browser answers the question `(prefers-color-scheme: dark)`, a *media query*, and tells the page if the setting changes, for example at sunset.
- **After you click:** your choice is saved in the browser's **localStorage**, a small notebook each website gets in your browser, which survives closing the tab. From then on the page uses your choice and ignores the computer.

**How the colours change:** Tailwind classes can have a `dark:` version, e.g. `bg-white dark:bg-slate-900` means "white, but dark slate in dark mode". We told Tailwind (one line in `index.css`) that "dark mode" means "the `<html>` element has the class `dark`". So switching the theme is just adding or removing one class.

**No flash on reload:** React starts only after the page has loaded. If React set the theme, a dark-mode user would see a white flash on every reload. So a few lines of plain script in `index.html` set the class first, before anything is drawn, using the same rule. A test checks both places use the same storage key.

**The code** (decisions D-081, D-082):
- [theme.ts](frontend/src/theme.ts): small pure functions, each with one job: `readSavedTheme` / `saveTheme` (they never crash if the browser refuses storage), `initialTheme(saved, computerIsDark)`, `otherTheme`, `toggleLabel`, and `applyTheme`, which sets the class and `color-scheme` so the browser's own scrollbars and form controls match.
- [useTheme.ts](frontend/src/useTheme.ts): a React hook that combines them. It follows the computer until you click, then saves your choice.
- [ThemeSwitch.tsx](frontend/src/components/ThemeSwitch.tsx): the button, with the two icons drawn as small SVG pictures. `stroke="currentColor"` means "draw the lines in the text colour", which is how the icon turns light grey in dark mode without a second picture.

**Checked in the browser,** with the computer's setting emulated: first visit light → sun, near-black; first visit dark → moon, light grey; a click saves the choice and it survives a reload even against the computer's setting; a computer change is ignored after a click. 12 theme tests (34 in the website).

#### Task 9a.3: dark styles everywhere (done 2026-12-18)

**What changed:** every part of the website now has a dark version: sidebar, forms, progress log, chat answers and sources, research details, reports, and the coloured boxes for errors, warnings and notices.

**One rule instead of 45 choices** (D-083). Picking a dark colour for each of the ~45 colour classes by eye would give an uneven page. So each colour gets its partner by one rule:
- Greys flip: a white card becomes dark slate, dark text becomes light text, and faint text stays a little faint.
- Coloured boxes keep their meaning: an error box stays red, but with a very dark, see-through red background and light red text.
- Solid buttons (blue with white text) look fine on both backgrounds, so they stay as they are.
- Reports use the Typography plugin's ready-made dark version, `dark:prose-invert`: one class for headings, links, lists, tables and code.
- The yellow flash after clicking a citation becomes a dim yellow, because pale yellow behind light text can't be read.

**Measuring readability instead of guessing.** "Readable" has a standard number: the *contrast ratio* between text and its background, from 1 : 1 (invisible) to 21 : 1 (black on white). Web accessibility guidelines (WCAG) ask for at least 4.5 : 1 for normal text. A small script in the browser measured it for every visible text on the page, in both themes. It found two faint texts, both fixed: the "Uses free quota" hint (in both themes) and the dates under the selected sidebar entry (light mode, already faint before this task). Disabled buttons are meant to look faint, so they don't count.

**Not seen yet:** the live progress log and the red error boxes in dark mode, because they only appear during a research run or when the server stops. They follow the same rule, and task 4 checks them, together with phone width.

#### Task 9a.4: the final check of both themes (done 2026-12-18) — 9a is complete

**Seeing the parts that only appear sometimes.** The progress log and the error boxes only show up during a research run or when the server stops. A real run costs about 30 Gemini calls, and stopping your server would interrupt you. So the check used a **fake research job**: the real web server code, but the research is a stand-in that prints made-up progress slowly and uses no quota. It ran on its own port (8010) with its own copy of the website (5174), so your running servers and saved research were never touched. Stopping and restarting that test server brought up every error box: "server stopped answering", "trying again", and "lost contact with this research". The same contrast measurement as in task 3 found 0 faint texts in both themes.

**A real problem at phone width.** On a 375-pixel-wide phone, the header had become too crowded since the theme button was added: the "server connected" badge was cut off at the edge. The fix uses `flex-wrap`: when a row of items doesn't fit, it continues on a second line, like words in a paragraph. On a phone the header is now two lines (title and tabs, then the theme button and badge), and on a laptop it stays one line.

**Lesson:** checking "readable" isn't only about colours. Adding even one small button can push something else off a small screen, so every layout change gets a look at phone width too.

#### Task 9b.1: deciding how to handle shared passages (decided 2026-12-18)

**The problem.** Two researches can read the same web page. The knowledge base stores that page's passages only **once** (storing it twice would make search show duplicates), and each passage remembers only one research. So "delete everything belonging to research X" could also delete passages that research Y still needs, and Ask would quietly stop answering Y's questions.

**Measured first:** of 236 pages your 16 saved researches read, only 1 is shared (by the two DeepSeek runs), and none of the 1,616 notes.

**Your choice (D-084): check the other researches at delete time.** Each saved research has its run file, which lists every page it read and every note it took. When you delete one, the agent reads the *other* run files and keeps anything they still use; the rest goes. Like clearing out a shared fridge: before throwing a jar away, you check whether anyone else's name is on the shopping list for it. The stored data doesn't change shape, and adding research works exactly as before.

#### Task 9b.2: deleting in the agent (done 2026-12-18)

**What a research leaves behind,** and what `delete_research()` in [delete.py](research_agent/agent/delete.py) removes:
1. its notes and page passages in the knowledge base (this is what Ask answers from),
2. the full text of the pages it read (`data/pages/`),
3. its reports (`reports/`),
4. its run file (`data/runs/`).

**Keeping what others share** (your choice, D-084). Before removing anything, the agent reads every *other* saved run and lists what they use (`run_usage()` in [store.py](research_agent/knowledge/store.py)): their notes, by a fingerprint of the text, and the pages they read, by address. Then `KnowledgeBase.forget_run()` goes through the stored items:
- a **note** is removed if its text belongs to the deleted research and to no other;
- a **passage** is removed if its page was read by the deleted research and by no other;
- anything else is **kept**, but loses every trace of the deleted research: it takes the name and topic of a research that still uses it, and pages only the deleted research read leave its list of sources. (A test caught that last part missing, C-029: a kept passage still cited the deleted research's page.)

**Why this order:** knowledge base, pages, reports, and the run file **last**. If something fails half-way, the research is still listed, and deleting it again finishes the job: every step can safely be repeated. And if another run file can't be read, nothing is deleted at all, because the agent can't tell what that research still needs.

**Tested only on made-up research** (7 tests in `tests/test_delete.py`): a research sharing nothing, a page shared either way round, a shared exact note, a redirected page saved under two addresses, an unreadable run file, and deleting the last research. Then a **read-only dry run** on your 16 real researches showed what each delete would remove: only the two DeepSeek runs share anything (one page, which would be kept). Nothing real was deleted; the command and the trash button come in the next tasks.

#### Task 9b.3: the delete command and endpoint (done 2026-12-18)

**From the command line:**
```
.\agent delete 3              # by its number in .\agent list
.\agent delete "heat pumps"   # or by words from its topic
```
It shows what will be deleted (topic, date, sources, reports), then asks *"Are you sure? This cannot be undone. [y/N]"*. Only `y` or `yes` deletes; anything else, including just pressing Enter, deletes nothing. `--yes` skips the question.

**Why it refuses while the web server runs.** ChromaDB keeps a fast search index *in the memory* of each program that opens it. If the command line deleted passages while the server was running, the server's in-memory index wouldn't know, and Ask could still find them. So with the server running, the command says to use the website's delete (next task) instead, or to stop the server first.

**From the website:** `DELETE /api/topics/{name}`. *DELETE* is the HTTP word for "remove this", next to GET (read) and POST (create). Three guards:
- the name goes through `safe_file()` first, so a request like `../.env` can never reach a file outside the runs folder (path traversal, Phase 6b);
- while a research is running, the answer is *409 Conflict* ("delete when it has finished"), because that research may be saving one of the pages a delete would remove;
- the browser permission (CORS) now allows DELETE, but still only for the React app's own address: another website can never delete your research.

**Tested only on made-up research:** 17 new tests (yes, no and empty answers, `--yes`, the server running, unsafe names, a research in progress, an unreadable run file). Auto mode stopped me from trying the command on your real "ram katara" research even to see it refuse, which was right: the project's rule is to test deletion only on research made for the test.

#### Task 9b.4: the trash button (done 2026-12-18)

**What you see:** a small bin icon next to every saved research in the sidebar. Clicking it opens a box in the middle of the page with the research's name, date, sources and reports, what will be removed, and in red: *"Are you sure? This cannot be undone."* Only **Delete for good** deletes. Afterwards the research leaves the list, its open details or report close, and a green line says what was removed (and what was kept because another research uses it).

**The confirmation box is the browser's own `<dialog>` element** ([ConfirmDelete.tsx](frontend/src/components/ConfirmDelete.tsx)). Calling `showModal()` puts it on top, dims the page behind it, keeps the keyboard inside it, and closes it on Esc: things that are easy to get wrong by hand. **Cancel has the focus** when it opens, so pressing Enter by accident can never delete. If the server refuses (a research is running, or a file can't be read), the box stays open and shows the reason.

**Small pure helpers, tested without a browser** ([library.ts](frontend/src/library.ts)): `reportBelongsTo()` (is report `x-2` one of research `x`'s?), `closeAfterDelete()` (what to close), `deletedMessage()` (the green line), and `count()`, which writes "1 source" but "2 sources". The browser check found "1 passages" in the notice, and the same mistake ("1 sources") was already in the sidebar and research details; all now use `count()`.

**Checked safely:** the browser test used a separate test server (port 8010) holding only three made-up researches in a temporary folder, with its own copy of the website. Esc deleted nothing; deleting "TEST: frogs" closed its open report, removed it from the list, and kept the page it shared with "TEST: toads" (checked in the test folder's files). Also checked in dark mode at phone width. Your 16 real researches were never involved.

**Restart your server** (`.\agent serve`) before using the button: the server you started earlier doesn't have the delete endpoint yet.

#### Task 9b.5: the live check (done 2026-12-18): 9b is complete

The tests used fakes; this used the real thing (real web pages, Gemini, the knowledge base) through your running server, exactly as the website calls it, on two small researches made only for the test:

| Step | What Ask said about "How tall is the Burj Khalifa?" |
|---|---|
| Before the test | not in the saved research |
| Research A ("How tall is the Burj Khalifa?") and B ("Burj Khalifa height in metres") made; they shared 3 of their pages | 828 m, citing 3 pages, one of them (dubaitweeks.com) read only by A |
| A deleted: 10 notes, 19 passages, 2 page files removed; 28 items and the 3 shared pages **kept** for B | still 828 m, from B's pages; dubaitweeks.com no longer cited |
| B deleted: everything left removed | not in the saved research, as before |

So deleting does what it promises: what only the deleted research had is gone, and what another research still uses stays. Cost: 18 Gemini calls and 4 web searches.

**Two lessons from doing it for real:**
- **A restart has to really happen.** The first two "restarts" left the old server running (a new `.\agent serve` stops at once if port 8000 is taken). Asking the server itself whether it allows DELETE, and when its program started, showed which code was really answering, before anything was spent.
- **The server log records every delete** (`logs/<time>_serve.log`): which research, how many notes, passages and pages. That's how we could see exactly when a research was deleted and what went with it. A delete can't be undone, so this record matters.

#### Your change: a "⋯" menu with Rename, Pin and Delete (planned 2026-12-18, D-085)

The trash icons will be replaced by a **"⋯" menu** on each saved research, with **Rename**, **Pin/Unpin** and **Delete**. It appears when the mouse is over a research, always shows on phones, and can be reached with the keyboard.

**The first decision: where the server keeps the new names and pins** (your choice): **one small JSON file**, `data/library.json`, like a sticky note next to the filing cabinet:
```json
{"20261218-134911_how-do-heat-pumps-work": {"title": "Heat pumps (for Ram)", "pinned": true}}
```
- The research's own files, report and knowledge-base items are **never renamed**: the run name stays the label everything else uses, and the note only says how to *show* it.
- No entry means "the original title, not pinned", so old research needs nothing.
- It's written safely: to a temporary file first, then swapped in, so a crash half-way can't leave a broken file.
- With user accounts (9d), the note can get one level per user, or move into the user database chosen then.

#### Task: rename and pin on the server (done 2026-12-18)

[labels.py](research_agent/agent/labels.py) keeps the sticky note (`data/library.json`), and the server gained one endpoint:
```
PATCH /api/topics/20261218-134911_how-do-heat-pumps-work
{"title": "Heat pumps (for Ram)"}        rename
{"pinned": true}                          pin   ({"pinned": false} unpins)
```
*PATCH* is the web's word for "change part of this", next to GET (read), POST (create) and DELETE (remove).

**What the topic list sends now:** `topic` (the original title, which never changes), `title` (the name to show: yours, or the original) and `pinned`. Pinned research comes first; within each group the newest is first. Python's `sorted()` is *stable*, which means items that compare equal keep their order, so one line does it: `sorted(topics, key=lambda t: not t["pinned"])`.

**Careful choices:**
- **Names are tidied and checked:** spaces trimmed, and an empty name or one over 120 characters is refused (and nothing is saved). Renaming back to the original title just removes the new name.
- **A broken names file is never "fixed" by wiping it.** If `library.json` can't be read (say, edited by hand with a typo), the list still shows the original titles, but rename and pin are refused with a clear message until the file is fixed. Treating it as empty would erase every name at the next save.
- **Deleting a research also removes its name and pin**, so the file never fills up with names of research that's gone.
- **Tests can never touch your real file:** `tests/conftest.py` gives every test its own `library.json` in a temporary folder.

**Checked:** 28 new tests on made-up research. One proves that renaming leaves the run file, report, saved pages and knowledge base **byte-for-byte** the same. Others cover pinned order, a server restart (a fresh app reads the same file), unsafe names like `../.env`, and the browser permission for PATCH (the React app only).

#### Task: the "⋯" menu (done 2026-12-18)

**What you see:** the bin icons are gone. Point at a saved research and a **⋯** appears on its right; click it and a small menu opens with **Rename**, **Pin** (or **Unpin**) and **Delete** (in red). Delete opens the same *"Are you sure? This cannot be undone."* box as before. Rename and Pin are greyed out for now; the next two tasks make them work.

**The menu is the browser's own *popover*** ([ResearchMenu.tsx](frontend/src/components/ResearchMenu.tsx)). Two attributes do most of the work: the button says `popoverTarget="…"` (which menu it opens) and the menu says `popover="auto"`. The browser then:
- draws the menu **on top of everything**, so the sidebar's scroll area can't cut it off;
- closes it on **Escape** and on **a click anywhere else** ("light dismiss");
- gives the keyboard focus **back to the ⋯ button** when it closes.

Our own code only does three small things: places the menu under its button (`menuPosition()`, which keeps it inside the window and opens it upwards if there's no room below), moves between the items with the arrow keys (`nextIndex()`), and closes it if the page scrolls. Both helpers are plain functions with tests.

**"Show on hover, always on phones"** uses a media query about the device rather than the screen width: `[@media(hover:hover)]:opacity-0` hides the ⋯ only on devices that have a mouse (so they can hover), and `group-hover:opacity-100` shows it when the mouse is over that research. On a touch screen there's no hover, so it's always shown. A hidden ⋯ is still in the Tab order: when the keyboard focus reaches it, `focus-visible:opacity-100` makes it appear.

**Checked in the browser** on a separate test server with made-up research only (its names file in a temporary folder too): hover shows only that item's ⋯; the menu opens under it, lined up; a click elsewhere closes it; Tab → Enter → arrows → Escape works with the keyboard alone and the focus comes back; Delete from the menu deleted "TEST: bees"; at phone width in dark mode the ⋯ is always shown and the menu fits inside the screen.

#### Task: Rename (done 2026-12-18)

**What you see:** ⋯ → **Rename** turns the name into a text box, with the old name selected so typing replaces it. **Enter** saves, **Esc** cancels, and clicking somewhere else also saves (if the name is usable). An empty name gets *"The name can't be empty."* and the box stays open. The new name appears in the sidebar, in the research's details heading and in the delete box, and stays after a reload because the server saved it in `data/library.json`.

**How it fits together:**
- [RenameBox.tsx](frontend/src/components/RenameBox.tsx) is the text box. It checks the name with `titleProblem()` and tidies it with `cleanTitle()` (the same rules as the server, so most mistakes are caught before anything is sent), then calls `updateTopic()` in `api.ts`, which sends the `PATCH` request from the last server task.
- After saving, `App` loads the list again; the open research's details get a new React `key`, which makes them load again with the new name. (A *key* tells React "this is a different thing now: start it fresh".)
- The server still checks everything itself: never trust only the browser.

**Two bugs found by trying it in the browser:**
- **The focus got lost after a failed save.** While saving, the box was *disabled*, and a disabled box loses the keyboard focus, so after the error Escape and Enter went nowhere. Now the box is *read-only* while saving, which looks similar but keeps the focus.
- **Your sidebar names went blank** on your own website. Your server hadn't been restarted, so it didn't send the new `title` field yet, and the sidebar showed "nothing". Now `api.ts` fills in the original title when a server doesn't send one (`withShownName()`). The lesson: the website and the server are updated separately, so the website should cope with a slightly older server.

#### Task: Pin (done 2026-12-18): the sidebar menu is complete

**What you see:** ⋯ → **Pin** moves a research to the top of the sidebar, under a small **📌 Pinned** heading, with a pin icon in front of its name. The others follow under **Other research**. The menu then says **Unpin**, which moves it back to its place by date. While nothing is pinned there are no headings at all, so the list looks exactly as before.

**How it works:** the server already sends pinned research first (last server task). The website only splits the list into groups with one small tested function, `sidebarGroups()` in [library.ts](frontend/src/library.ts), keeping the server's order inside each group. A pin is saved with the same `PATCH` request as a rename, just with `{"pinned": true}`.

**Small details that matter:**
- The pinned item **moves** to another part of the list, so the keyboard focus is put back on it afterwards (otherwise a keyboard user would be thrown back to the top of the page).
- If the server can't save the pin, a red line says *"Not pinned: …"* with the reason, and the list doesn't change. The green "Deleted …" line from 9b became one general message line for this (green when something worked, red when it didn't).

**Checked in the browser** on made-up research: pin, reload (still pinned), Unpin, two pinned at once, dark mode at phone width, and a stopped server. Your real `data/library.json` was never created.

### 9c. Always show what is happening

#### Task: live wait messages (done 2026-12-18)

**Before:** when Gemini answered "busy" (503) or "too many requests" (429), the agent quietly waited and tried again, sometimes for 20 seconds or more. On the screen nothing moved, and it looked frozen.

**Now** every wait is announced before it starts:
```
Gemini is busy, waiting… retrying in 20 s (try 2 of 3)
Gemini's per-minute limit was reached, waiting… retrying in 15 s (try 2 of 3)
All Gemini models are busy, waiting… retrying in 20 s (round 2 of 2)
```
- **Research tab:** an amber line under the progress bar counts down second by second, and disappears as soon as Gemini answers. The sentence also stays in the timeline, so you can see later where time was lost.
- **Ask tab:** the same countdown replaces "Searching the saved research…" while your answer is on its way.
- **Command line:** the sentence is printed, e.g. `... Gemini is busy, waiting… retrying in 2 s (try 2 of 3)`.

**How the news travels** (decision D-086):
1. **In the LLM client.** Every wait goes through one small method, `_wait()`, which first tells a *listener* (if anyone is listening) and then sleeps. `report_waits(listener)` sets who listens, for everything inside a `with` block. It is stored in a `ContextVar`: think of it as a sticky note per thread, so two things running at the same time don't hear each other's waits.
2. **In research,** `show_waits(progress)` makes the listener turn each wait into a progress event of a new kind, `wait`, with the numbers for a countdown. It travels to the browser exactly like the other progress events (Server-Sent Events, D-060).
3. **In Ask,** a question used to be one request with one answer: no way to send news in between. Now the page asks with `"stream": true`, and the server sends its reply **line by line** as things happen: one line of JSON per wait, then the answer. This format is called **NDJSON** ("newline-delimited JSON": one JSON object per line). The page reads each line as it arrives (`askQuestion()` in `api.ts`).
4. **The countdown** is counted in the browser: each wait says *when* the next try starts (`until`), and a small clock (`useNow()`) ticks every second.

**Tested with a fake busy Gemini:** a script of answers like "503, 503, OK" makes a real `LLMClient` wait twice, and the tests check every sentence, every wait length, the fallback model, the cool-down, the progress events, the command line and the streamed Ask reply. In the browser, a test server with a fake Gemini that really waits showed the countdown going 6 → 4 s, then "try 3 of 3", then research continuing; and in Ask, 15 → 12 s, then the answer. **Not seen yet:** a real busy spell from Google, which can't be caused on purpose without wasting quota.

**A hiccup on the way (C-030):** your website briefly showed a blank page, because its dev server had read a new file at the moment it was still empty. Rewriting the file fixed it.

#### Task: measure where research time goes (done 2026-12-18)

Before making something faster, **measure it**: otherwise you may spend a day speeding up a part that takes 2 % of the time. (Engineers call this *profiling*.)

**How it's measured** (decision D-087): `python -m scripts.measure_research "topic"` runs a real research in a **sandbox** (temporary folder, in-memory knowledge base, so nothing is added to your library) and puts a **stopwatch** around every Gemini call, web search, page download and knowledge-base add. It does that by temporarily *wrapping* the real functions, the same trick the tests use to replace them with fakes, so the agent's code needs no timing code. Waits for a busy Gemini are counted separately from Gemini's own working time. With `--logs logs\*.log` it reads the same numbers from earlier runs' log files, for free.

**One fresh run** ("How do noise-cancelling headphones work?", 4 sub-questions, 21 sources, with its report): **474 s, about 8 minutes.**

| Part | Count | Seconds | Share |
|---|---|---|---|
| Gemini taking notes on a page | 22 calls | 246 | **52 %** |
| Waiting for a busy Gemini | 21 waits | 72 | **15 %** |
| Gemini reflecting ("enough?") | 7 calls | 58 | 12 % |
| Downloading pages | 30 pages | 48 | 10 % |
| Gemini writing the report | 5 calls | 26 | 5 % |
| Web searches | 8 | 9 | 2 % |
| Knowledge base (chunks + embeddings) | 1 | 7 | 1 % |
| Planning | 1 call | 6 | 1 % |

Nine earlier runs (from their logs) tell the same story: note-taking 46 %, downloads 19 %, reflection 12 %, searches 4 %.

**What the numbers say:**
- **Gemini is the bottleneck: 86 % of the time** is Gemini working or waiting for Gemini. Downloads and searches are only 12 %.
- **Everything happens one after another.** While Gemini reads one page, nothing else is going on: the next page isn't being downloaded, and the other sub-questions wait their turn. A note-taking call takes about 11 s on average.
- **We are far from the speed limit.** The run sent 58 requests to Gemini (35 answered, 23 failed tries) in 7.9 minutes: about **7 a minute**, while the free tier allows **15 a minute**. So doing about two things at once would still stay under the limit.
- **Google's "busy" answers are common** (21 waits). They come from Google being overloaded, not from us; sending more at once won't cure them and could meet more of them.

**Where speed could come from** (the next task asks you to choose):
1. **Several pages at once:** take notes on 2–3 pages of a sub-question at the same time instead of one by one.
2. **Several sub-questions at once:** research 2 sub-questions side by side.
3. **The report's sections at once:** each section is written separately, so they could run side by side (the report is only 7 % of the time, though).
4. **Download the next page while Gemini reads this one** (downloads are 10 %).

Each of these needs one shared **limiter** that keeps the total under 15 requests a minute. The honest ceiling: about 35 Gemini answers at 15 a minute is at least 2.5 minutes, plus waits, so roughly **8 → 4 minutes** is realistic, not 8 → 1. And the report's quality must stay the same: that's checked by repeating the same topics afterwards.

#### Your choice: how research runs in parallel (D-088)

- **A sub-question's pages are read at the same time.** Today the agent downloads page 1, waits for Gemini's notes, then page 2, then page 3. Soon all three are downloaded and sent to Gemini together, and the "enough?" reflection waits until all three are back. Sub-questions still come one after another, so progress stays "Question 2 of 5".
- **At most 3 Gemini requests at once**, and **the report's sections are written at the same time** too.
- **A limiter** will guard the free tier: like a doorman letting in at most 3 people at once and at most 14 per minute, whoever is asking. That keeps us under Google's 15 a minute.
- **Expected:** about 8 → 5 minutes. It will be measured, and the report quality compared, on the same topics afterwards.
- **Checked before choosing:** Gemini does no hidden "thinking" before answering (one test call showed 0 thinking tokens), so that isn't the slow part. A note call that works first time takes ~5 s; the slow ones are retries and the slower fallback model.

#### Task: build the parallel design (done 2026-12-18)

**Three new pieces:**
- **The limiter** ([limiter.py](research_agent/limiter.py)) is the doorman. Every request to Gemini, from any part of the program, first asks it for a place: at most 3 inside at once, and at most 14 started in any 60 seconds. A *semaphore* (a counter that threads wait on) handles the first rule; a short list of start times handles the second. If the minute is full, the wait shows on screen like Gemini's own waits.
- **`run_at_once()`** ([concurrency.py](research_agent/concurrency.py)): `run_at_once(read_page, urls, at_once=3)` is like `[read_page(u) for u in urls]`, but runs up to 3 at the same time, each in its own **thread** (a second line of work inside the same program). While one thread waits for Gemini or a website, the others carry on. The results come back **in the same order as the URLs**, whatever finishes first, so the sources keep their numbers [1], [2], [3].
- **Research and the report use it:** a sub-question's pages are downloaded and noted together, and the report's sections are written together.

**Being careful with threads:** when two threads change the same number at the same moment, one change can be lost. This is called a *race condition*. So the run's budget counts calls under a **lock** (only one thread at a time may change the count), and a batch never asks for more pages than the budget has left. A test proves it: with a budget of 2 calls and 3 pages read at once, exactly 2 calls are made.

**Tests:** 17 new ones check that:
- pages overlap (3 at once take under half the time of one by one);
- sources keep the search order even when the first page finishes last;
- a failed page is replaced by the next search result;
- the budget stays exact;
- report sections overlap but stay in order;
- the limiter's per-minute rule works (with a fake clock, so no real waiting).

The older tests, whose fakes answer in a fixed order, now run one at a time on purpose. **592 tests pass, 5 runs in a row**: thread bugs often show up only sometimes, so one green run isn't enough.

**The first real run was a surprise:** 2 sub-questions took **567 s**. The parallel part worked: pages overlapped, and there were no per-minute errors. But Google was very busy that evening, and **two calls got stuck, for 120 s and 297 s**; one of them tried the slower fallback model, which timed out twice. A sub-question waits for its slowest page, so one stuck page held up its whole question (C-031). The lesson: doing things at the same time can't hide one call that takes 5 minutes. Before comparing speed, we need to decide what to do with such a page.

#### Your choice: a time limit per page (D-089)

One page that gets stuck shouldn't hold up its whole question. So each page gets **60 seconds** for its notes, all tries included. If Gemini hasn't answered by then, the page is skipped ("took too long") and the question carries on with the pages that did answer. If that leaves too few sources, the agent searches for more, as it already does when a page fails.

It works like a kitchen timer passed into the LLM client: before each new try it checks the timer, and it never waits longer than the time left. That's needed because a thread can't be stopped from outside; the call itself has to notice that time is up.

#### Task: build the time limit (done 2026-12-19)

**In the LLM client:** `generate(prompt, ..., time_limit=60)` notes the moment the call must be done (the *deadline*) and checks it at three places:
1. **Before each try:** if less than 2 s are left, it stops; a request that can't finish isn't worth sending.
2. **Each try's own timeout** is cut to the time left. Normally one try may hang for 120 s; with 8 s left it may hang for only 8 s.
3. **Before each pause between tries:** if the pause would end at or after the deadline, it stops instead of waiting.

When time is up it raises `LLMTimeLimitError`. That's a kind of `LLMError`, so code that already handles Gemini errors keeps working.

**In the researcher:** each page's notes get `time_limit=60` (`NOTES_TIME_LIMIT_SECONDS` in config). When it runs out, the progress says *"took too long (over 60 s), skipped: <page title>"*, the reason is kept with the question's skipped pages, and the question carries on with the pages that did answer.

**Tested without waiting:** a fake Gemini "gets stuck" by moving a **fake clock** forward, and the fake sleep moves it too, so a test can check minutes of waiting in a split second. The tests check that a try gets only the time left (50 s used → the next try gets 8 s), that no pause runs past the deadline, that the slow fallback model gets only the remaining seconds, and that the researcher keeps the other pages. One test first failed because my fake ignored the per-try timeout, which the real library enforces; making the fake behave like the real thing fixed it. **600 tests pass, 3 runs in a row.**

**Not seen yet:** a real stuck page. Google's busy spells come and go, so the before/after comparison will show whether it works on real runs.

#### The before/after comparison (done 2026-12-19)

**A fair test:** if each run made its own plan, Gemini would choose different sub-questions and find different pages, and we couldn't tell whether a difference came from the parallel code or from luck. So `python -m scripts.measure_research "topic" --compare` makes **one plan**, then researches it twice: first one page at a time (the old way, without the 60 s limit), then three at a time (the new way). It prints time and report-quality numbers side by side: sources, notes, key points, sources cited, numbers not found in their sources, and failed sections.

**The first attempt couldn't finish:** Google stopped both runs after a few pages because the **daily limit of 500 requests** was used up, while our own count said 193 (C-032). Our ledger counts only answers that worked; Google counts every request, including the "busy, try again" ones, and there were many of those in the last two days. The comparison will run again after the limit resets (13:30 IST).

#### Task: count failed tries towards the quota (done 2026-12-19, D-090)

**The problem:** our usage ledger (the agent's notebook of what it spent, `data/usage.jsonl`) wrote a line only when Gemini **answered**. Google's daily limit counts every **request**, including the ones answered with "busy, try again". On a busy day half the tries can fail, so the notebook said "193 of 500" when Google said "500 of 500".

**The fix:** the LLM client now writes a line for every failed try too:

    {"time": "...", "kind": "gemini", "model": "gemini-2.5-flash", "purpose": "_LLMNotes", "failed": "503 UNAVAILABLE"}

A try that couldn't even connect isn't written, because it never reached Google. The totals keep them apart: `gemini_calls` (answered) and `failed_tries`, and `gemini_requests` adds them up. The check before research and `.\agent usage` now use requests:

    Today (since midnight Pacific time): 35 Gemini calls + 12 failed tries (52,310 tokens in, 9,120 out), 9 web searches.
    Used today: 47 of 500 free Gemini requests; this month: 61 of 1000 web searches.

**Honest limits:** the failed tries from before this change aren't in the notebook, so today's number stays too low until the reset. And Google doesn't document exactly which failures it counts; counting every one that reached it is our best reading.

#### The comparison's result

After the reset, the same tool ran again (14:01 IST): one plan, 4 sub-questions, researched both ways.

| | one at a time | three at a time |
|---|---|---|
| Total time | 175 s | 190 s |
| Research stage | 143 s | 134 s |
| Sources / notes | 20 / 123 | 21 / 135 |
| Key points / sources cited | 28 / 20 | 29 / 21 |
| Numbers not found in their sources | 0 | 0 |
| Failed sections / pages over 60 s | 0 / 0 | 0 / 0 |

**Quality stayed the same**, and so did Ask: the answer evaluation still gives 23 of 23 correct and grounded answers and "I don't know" for all 7 questions the research can't answer.

**But it wasn't faster that day.** Gemini answered a note call in about 1 second, ten times faster than two days before. At that speed even one page at a time sends close to 15 requests a minute, the free limit, so there's no room to send more at once: 19 of the parallel run's 21 waits were our own limiter saying "keeping under 15 a minute" (C-033). The knowledge-base step also took 48 s instead of 21 s; that step isn't parallel code, so that's the laptop, not the design.

**The lesson:** doing things at the same time only helps when each thing is slow. When Gemini is fast, Google's per-minute limit is the ceiling for any design; when it is slow (11 s a call), the parallel version has room to win. We kept it: same quality, it protects against stuck pages with the 60 s limit, and switching it off is one setting (`GEMINI_MAX_AT_ONCE = 1`).

Two facts that shape the plan:
- **One key for everyone.** On a public site, every user's research uses Ram's single free Gemini and Tavily quota (500 Gemini calls a day, 1,000 searches a month for the whole site). Since a research run uses about 20–50 calls, the per-user daily limits will be small.
- **Faster has a ceiling.** Gemini's free tier allows 15 requests a minute, so a run of ~50 calls needs about 3–4 minutes of Gemini time no matter how cleverly we run things in parallel. That's why 9c measures where the time goes before changing anything.

---

#### 9e. Task: the full-height sidebar (done 2026-12-19, D-091)

The first step of the new layout, the usual "chat app" look: the sidebar now runs down the **whole left edge** of the window, and the header at the top is gone.

- **Top:** the name "AI Research Agent" and a small panel button. Clicking it **folds the sidebar** into a thin strip that shows only the icons, so reports get more room; clicking again opens it. The choice is remembered in the browser (like the theme), so a reload keeps it.
- **"+ New research":** takes you back to the empty research form from wherever you are (an open research, a report, the Ask page). A research that's still running isn't stopped: its progress is still there. A finished one is cleared, so the form is empty.
- **The list:** "Pinned" (if you pinned anything), then **"Recent"**, newest first, each with its ⋯ menu. The list scrolls on its own, so the top and bottom of the sidebar stay in place.
- **Bottom:** the sun/moon button and the server status. In the folded strip the status becomes a coloured dot; a screen reader still hears "server connected".

**How it stays full height:** the page is now two columns side by side (CSS *flexbox*). The sidebar column is exactly as tall as the window (`h-screen`) and *sticky*, so it stays put while the page beside it scrolls. Inside it, three parts are stacked: the top, the list (which takes the space left over and scrolls), and the bottom.

**Not yet:** the Research/Ask tabs are still above the page; the next task replaces them with a switch inside a big centred input box. On phones the sidebar still sits above the page with its list folded; the ☰ button comes in a later 9e task.

#### 9e. Task: the start screen with one big input box (done 2026-12-19, D-091)

The tabs are gone. The page now starts like a chat app: a big friendly question in the middle, **"What should we research?"**, and under it one large rounded box to type in.

- **The Research | Ask switch** sits inside the box, at the bottom left. In Research mode the box starts a research run; in Ask mode it asks a question about your saved research (the heading becomes "What would you like to know?").
- **The research size** (sub-questions and pages per question) sits at the bottom right, only in Research mode, next to a round send button with an arrow. Under the box: roughly how much free quota the research will use.
- **Keys:** Enter sends, Shift+Enter starts a new line. One careful detail: people typing Hindi, Chinese or Japanese use an *input method*, where Enter confirms the word being typed. While that is happening the browser marks the key press as "composing", and the box doesn't send.
- **The box grows** with the text, up to a limit, using a new CSS feature (`field-sizing: content`). Browsers that don't have it yet simply show a fixed two-line box that scrolls.

**One change under the hood:** the Ask conversation used to live inside the chat page. Now the *start screen* sends the first question, so the conversation was moved up into `App` as a small hook, `useChat()`, just like the research job (`useResearchJob()`). Both pages only *show* that state. This is a common React pattern called **lifting state up**: when two parts of the page need the same data, it lives in their shared parent.

**After sending** (for now): Research shows its live progress and then the result; Ask shows the chat, with a small follow-up box under it. The next task moves that follow-up box into the same big input box at the bottom of the page.

#### 9e. Task: what you see after sending (done 2026-12-19, D-091)

**Research:** after you press Enter, the start screen makes way for the live progress (stages, progress bar, wait messages). When the research has finished, the page shows, top to bottom:
1. a short green result (sources, what was added to the knowledge base, the summary) with "Research something else";
2. the progress log, **folded** into one line, "What the agent did (progress log)": click it to open. It uses the browser's own `<details>` element, which opens and closes without any code;
3. **the report itself**, right there. Before, you had to click "Open the report".

**Ask:** after the first question the page becomes a chat. The same big input box now sits **at the bottom of the window** ("Ask a follow-up…"), and it stays there while the conversation scrolls, like a chat app. That's CSS `position: sticky; bottom: 0`: the box scrolls with the page until it reaches the bottom edge, then sticks. Each new question and answer scrolls into view. "New conversation" clears it and brings back the start screen.

The switch is inside the bottom box too: flipping to Research shows the research start screen (or the research that's running), and flipping back to Ask shows the conversation again. It's still there because it lives in `App` (`useChat`), not in the chat page.

**How it was checked without spending quota:** a research takes ~30 Gemini calls, so the finished view was checked with a fake research on a separate test server, which "finished" with one of your existing reports. Vite refuses to start a second development server for the same folder (a sensible guard), so the test copy of the website was *built* into a scratch folder and served from there.

#### 9e. Task: the ☰ sidebar on phones (done 2026-12-19, D-091)

A phone is too narrow for a sidebar next to the page, so below 768 px wide the sidebar now hides off the left edge. A slim bar at the top shows **☰** (the "hamburger" button) and the name. Tapping ☰ slides the sidebar in *over* the page, with a dim layer behind it. Tapping the dim layer, ✕, Escape, or picking a research closes it again.

**Details that matter for keyboard and screen-reader users:**
- **Focus moves with the panel.** Opening it puts the keyboard focus on its ✕ button; closing it puts the focus back on ☰. Without this, a keyboard user would be left "behind" the panel.
- **A hidden panel is really hidden.** Sliding it off-screen isn't enough: its buttons could still be reached with Tab. While closed it is also `visibility: hidden`, which takes it out of the Tab order.
- **A bug found in the browser:** at first, opening the panel didn't move the focus. The visibility was being *animated* along with the slide, so at the very moment the code moved the focus, the panel still counted as hidden and the browser refused. Now only *closing* animates the visibility (the panel turns hidden after it has slid away); opening makes it visible at once.
- **Escape only closes what's on top.** If a ⋯ menu or the delete box is open inside the panel, Escape closes that first.

While the panel is open, the page behind it doesn't scroll. On wider screens nothing changes: the sidebar stays beside the page and the ☰ bar isn't shown.

#### 9e. Task: the final check of the new layout (done 2026-12-19, D-091)

The redesign is finished, so the whole new layout was checked, measured rather than judged by eye.

**Readability:** a small checker ran inside the browser. For every visible piece of text it found the text colour and the colour really behind it (mixing see-through layers), and computed the **contrast ratio** that the web accessibility guidelines (WCAG) use: at least 4.5 : 1 for normal text, 3 : 1 for large text. It ran on every new screen, in light and dark mode: the start screen in both modes, a chat with an answer, a research while running and when finished (progress log open, report below), and the phone layout with the ☰ panel open. Result: **0 problems** in about 900 measurements. The ⋯ buttons are invisible until you point at a research, by design, and pass once shown.

**Keyboard only:** the focus ring is visible everywhere. But the walk-through found a real problem (C-035): the sidebar comes first in the page, so Tab visited every saved research, about 33 presses, before reaching the input box. The usual fix, now added: a **"Skip to the main area"** link as the very first Tab stop. It's invisible until it gets the focus, then appears at the top left; Enter jumps to the main area, and the next Tab is the input box.

#### 9f. Task: voice input (done 2026-12-19, D-092)

The input box now has a **microphone button**. Click it, speak, and the words appear in the box; click the red stop button (or press Esc) when you're done, fix anything it misheard, and send as usual.

**How it works:** browsers like Chrome and Edge have speech recognition built in, the **Web Speech API**. Our code makes a *recogniser*, sets it to English, and asks for two things: keep listening through pauses (`continuous`), and report guesses while you speak (`interimResults`). The recogniser then sends events: each one holds every piece heard so far, marked *final* (settled) or not yet. While you speak, the box shows the settled words plus the current guess; when you stop, only the settled words stay. If you had already typed something, what you said is added after it.

**It costs nothing and needs no key, but it isn't private:** the browser does the work, and Chrome sends the audio to Google's servers to do it (Edge to Microsoft's). The button's tooltip says so, and README.md now has a **Privacy** section that also says where research and questions go (Gemini's free tier, Tavily). Firefox has no speech recognition, so it doesn't show the button.

**Testable without a microphone:** the part that talks to the recogniser is plain code (`Listener` in `speech.ts`), separate from React. The tests give it a *fake* recogniser that "hears" sentences on command, so they check live words, stopping, errors and cancelling in a split second. The browser check worked the same way: the real recogniser's start and stop were swapped for a stand-in on that one page, so the real button and box were tested without switching on the microphone.

When something goes wrong, the box says what to do: the microphone was refused (allow it in the address bar), none was found, nothing was heard, or there's no internet (the browser needs it to send the audio).

#### 9f. Decision: how image questions work (2026-12-19, D-093)

You chose **both**: when you upload a photo with a question, Gemini answers the question about the photo, and in the same single call also names a topic the photo is about. The reply then offers a **"Research it"** button for that topic, which starts a normal, fully sourced research only if you click it (the same rule as the chat's offer: research always needs your yes).

The quick answer comes from the picture, not from web pages, so it carries no sources; it is labelled "from the image" to keep it apart from the sourced answers. Photos (JPG, PNG or WebP, up to 5 MB) are kept only in memory while Gemini answers, never saved on disk, never logged and never committed.

#### 9f. Task: image upload (done 2026-12-19, D-093)

The input box has a **+** button. Pick a photo (JPG, PNG or WebP, up to 5 MB), see a small preview, type a question (or none: then it asks "What is in this picture?"), and send. The photo and its answer appear in the chat, with a button to research what the photo shows.

**The path of a photo:**
1. **Browser:** `imageProblem()` refuses other files and big ones at once. The file is read as **base64**, a way to write any bytes as plain letters and digits, so it fits inside the usual JSON request (no new upload package on the server).
2. **Server** (`POST /api/ask-image`): it decodes the text and checks the photo again, this time from its **first bytes** (every PNG starts with the same 8 bytes, every JPG with `FF D8 FF`). A file renamed to `.png` doesn't fool it, and a refused file never reaches Gemini.
3. **One Gemini call** (`answer_about_image()` in `qa/image.py`): the LLM client now accepts `images=`; the picture is sent first, then the question. The answer comes back as JSON with two fields, `answer` and `research_topic`.
4. **Chat:** the answer is labelled **"From the image · no web sources"**, because it comes from the picture, not from pages we can cite. Below it, "Research …" starts a normal, fully sourced research, but only when you click.

**Privacy:** the photo lives in the server's memory only while Gemini answers. It is never written to disk or to the logs (the log line only says its type and size). In the browser, the chat's preview is a temporary address the tab forgets on "New conversation".

**Checked:** one real call on a stock Windows wallpaper took 6.3 s; Gemini recognised Windows 11's "Bloom" wallpaper and suggested researching its design. The website was checked on a test server with a fake Gemini, so no quota was used.

#### 9d. Decisions: how accounts work (2026-12-19, D-094)

The public website needs accounts, so that each person sees only their own research. You chose:

- **Username + password.** No email: the site collects no personal data. If someone forgets their password, the site's owner resets it with a command.
- **Passwords are never stored.** The site stores a **hash**: a fingerprint made by a one-way function. Logging in hashes the typed password again and compares fingerprints. The function is **scrypt**, built into Python. It's deliberately slow, so someone who stole the file couldn't try millions of guesses quickly, and it mixes in a random **salt** per user, so two people with the same password get different fingerprints.
- **A SQLite database** (`data/users.db`) holds the accounts and says which research belongs to whom. SQLite is a whole database in one file, built into Python.
- **Each user gets their own knowledge base** (their own ChromaDB collection) and their own folders for research, reports and pages. Like separate filing cabinets rather than one cabinet with name tags: even a bug that forgets to check the name tag can't show someone else's papers.

Still to decide when its task comes: the free hosting.

#### 9d. Task: sign up, log in, log out (server side, done 2026-12-19, D-094)

The server now has accounts. The website doesn't show a login screen yet: that comes with the next task, when each research starts to belong to its user.

**Signing up** (`UserStore.sign_up` in `accounts.py`): the username (3–30 letters, digits, - or _, kept in lower case) and password (8–200 characters) are checked, then a random 16-byte **salt** is made and the password goes through **scrypt**. Only the salt and the 32-byte result are saved in `data/users.db`. A test reads the database file byte by byte to check the password isn't in it.

**Logging in:** the typed password is hashed with the stored salt and compared with the stored hash, using `hmac.compare_digest`, which takes the same time however many bytes match. Then the server makes a **session token**, 256 random bits, and gives it to the browser in a **cookie**. A cookie is a small value the browser stores and sends back with every request to the same site. Three flags protect it:
- **httpOnly:** page scripts can't read it, so even a script injected into the page couldn't steal it;
- **SameSite=Lax:** another website can't make the browser send it;
- **Secure** (once the site runs on HTTPS): it only travels encrypted.

The database keeps only a **hash** of each token, so even a copy of the file can't be used to log in. Sessions end after 14 days, or on log-out.

**Small defences against guessing:**
- A wrong password and an unknown username get the same message, *"Wrong username or password."*, and take the same time. So nobody can find out which usernames exist.
- After 5 wrong passwords, that username is locked for 15 minutes, even for the right password.

**A forgotten password:** there's no email, so the site's owner runs `.\agent users reset NAME`. It asks for the new password twice without showing it, and logs that user out everywhere.


### 9d. Each user's own research, and the login screen

**The idea: a filing cabinet per user.** Every account gets its own *space*:
```
data/users/user-1/runs/          alice's research runs
data/users/user-1/reports/       her reports
data/users/user-1/pages/         the page texts her research read
data/users/user-1/library.json   her names and pins
ChromaDB collection research_user_1   her knowledge base
```
plus her own chat conversations. `api/spaces.py` builds a space the first time a user needs it and keeps it while the server runs. The folder and collection names come from the user's **number** in `users.db`, never from anything the browser sends, so nobody can type their way into another folder.

**Every endpoint checks who is asking.** FastAPI has *dependencies*: a function an endpoint lists as a parameter, run before the endpoint itself. Ours is `logged_in`: it reads the login cookie, finds the user, or answers **401 "Please log in."** Each endpoint then works only in `space_of(user)`. Only `/api/health` and the login endpoints are open.

**Someone else's research is "not found".** If alice asks for bob's research, report or research job, the answer is 404, exactly as if it didn't exist. A "403 Forbidden" would confirm that it exists, and its name could already leak something. A conversation id belonging to someone else simply starts a new conversation.

**Research is still one at a time for the whole server**, because all users share one free Gemini quota. If bob's research is running, alice gets "another research is running on this server", without bob's topic.

**Tests that try to break it** (`tests/test_ownership.py`, 25 tests): two made-up users, each with made-up research. Alice tries to list, open, read the report of, rename, pin and delete bob's research; to ask about it; to read his research job and its live progress; to reuse his conversation id. Every attempt must fail, and bob's files must stay whole. Requests without a login, with a made-up cookie, or after logging out must get 401.

**The website.** Until someone is logged in, the page shows only a login screen: **Log in** or **Create account** (username, password, and the password again). The rules are checked at once in the browser (`login.ts`, the same as the server's), and again on the server. After logging in, the usual page appears, with the name and **Log out** at the bottom of the sidebar. Logging out removes the whole page from memory, so nothing of one user's chat stays for the next person on the same computer. If the session ends some other way (expired, or logged out in another tab), the next request gets 401 and the login screen comes back with "Your session has ended".

**Why the website now goes through Vite's proxy.** The browser treats `localhost:5173` (the website) and `127.0.0.1:8000` (the server) as two different *sites*, and our cookie is `SameSite=Lax`, which a browser doesn't send from one site to another. Instead of weakening the cookie, the website now calls `/api/...` on its **own** address, and Vite passes those calls on to the server. Like a receptionist forwarding calls: the browser only ever talks to one address. The public version will do the same by serving the website from the agent's own server.

**A mistake I made and caught (C-036):** while passing the user's folders through the research code, I made it always pass a folder, even when none was given. That overrode a test's temporary folder, and the test saved made-up "Is coffee healthy?" research into the real `data/` folder. I removed exactly those 7 files (after checking each one was the test's), fixed the code, and the tests now point every data folder at a temporary one, so this can't happen again.


### 9d. Moving the old research into an account

Before accounts, everything lived in shared folders. **`.\agent users claim NAME`** moves it into one account, carefully, in four steps, like moving house with a checklist:

1. **Check first.** Is there anything to move? Does the account already have a *different* file with the same name? Is the backup folder empty? Any problem stops it before a single file changes.
2. **Copy.** The files are copied into `data/users/user-<n>/`. The knowledge-base items are copied *with their saved embeddings* (the numbers that represent each passage's meaning), so nothing has to be re-embedded: no quota, no waiting.
3. **Check the copy.** Every file is compared byte for byte, and every knowledge-base item id must be in the account's collection.
4. **Only then** the old files go to `data/backup-before-accounts/`, and the old collection is kept under a new name. Nothing is deleted: if anything looks wrong later, the backup is still there.

If it stops half-way (a crash, a full disk), the old research is still where it was, and running the command again skips what was already copied.

**Done on the real research (2026-12-20):** 15 runs, 12 reports, 251 page texts and 5,464 knowledge-base items moved into the user's account in one go, and all checked. The backup is in `data/backup-before-accounts/`; once you're happy, you can delete that folder to free about 5 MB (the old knowledge base's copy is the `research_backup_before_accounts` collection).

**The command line in an account.** With `[command_line] user = "NAME"` in settings.toml, `list`, `show`, `research`, `ask` and `delete` work in that account: `use_account()` points the research folders and the knowledge-base collection at the account's own, for that run of the program only. So research made in the terminal shows on the website, and the other way round.

**A second slip, and a stronger guard (C-037).** A new setting, the backup folder, wasn't redirected for tests, and a test moved its made-up research into the real backup folder. I removed exactly those 7 files and added a test that fails whenever *any* data folder setting isn't redirected for tests. The first guard only covered the settings I remembered; this one covers settings that don't exist yet.


### 9d. Daily limits per user

**Why:** the whole site has one free Gemini key and one Tavily key. The tightest is Tavily: **1,000 web searches a month**, and a full research can use 12. That's only about 80 full researches a month *for everyone together*. Without limits, one keen visitor could use it all in an afternoon.

**What each user gets** (your choice): **2 research runs and 30 questions per day** (a photo question counts as a question). The day starts at midnight Pacific time, the same moment Google resets its own count. Your account is listed in settings.toml as `unlimited`, and the command line has no per-user limits.

**How it counts** (`limits.py`): one small table in `data/users.db`, one row per user, day and kind:
```
user_id  day         kind      count
1        2026-12-20  question  3
```
Before an endpoint does any work, it calls `limits.use(user, "question")`. That checks the count and adds one **in a single database transaction**: SQLite lets only one writer in at a time (`BEGIN IMMEDIATE`), so ten requests arriving at the same instant can't all see "2 used" and all slip through. A test fires 12 at once with a limit of 3, and exactly 3 get through.

At the limit, the server answers **429 Too Many Requests** with a plain sentence: *"You have used today's 30 questions. The free quota is shared by everyone on this site; more from midnight Pacific time (in about 7 hours)."* A research refused because another one is running gives its count back.

**On the website**, the line under the input box says what's left, e.g. "Today you can start 2 more research runs" or "Today you can ask 1 more question". It refreshes after each research starts and each answer arrives.

**Two small fixes found while checking it in the browser:** the chat now scrolls all the way down, so a short last message can't hide behind the sticky input box (C-038); and when `.\agent serve` isn't running, the website now says so plainly instead of "error 502" (C-039).


### 9d. Where the public site runs (D-097)

**What "hosting" needs here:** a computer that runs our Python server all the time, with enough memory, internet access to fetch web pages, and a disk that **keeps** the accounts and research between restarts. I measured the server first: about **310 MB of memory**, and about **115 MB of data** to keep.

**What I found:** every free cloud host fails one of the rules. Hugging Face only lets paying accounts create the kind of Space we need (Docker). Render's free plan forgets all files whenever it restarts or sleeps. Oracle, Koyeb, Google Cloud and Fly.io want a card. PythonAnywhere's free plan can't reach most websites, so research couldn't read pages.

**Your choice:** the server stays on **this laptop**, and a **tunnel** makes it reachable from the internet. A tunnel is like a forwarding address: a small program on the laptop opens a connection *out* to the tunnel service (ngrok or Cloudflare), and visitors who go to the public `https://…` address are passed through that connection to `127.0.0.1:8000`. Nothing in the router has to be opened, and the service provides the HTTPS padlock. The cost: the site is only online while the laptop is on.


### 9d. Ready for the public (D-098)

**One address for everything.** Until now the website came from Vite's development server (port 5173), which passed `/api` calls on to our server (port 8000). A tunnel forwards **one** address to **one** port, so now our server can also hand out the website: `npm run build` turns the React code into a few plain files in `frontend/dist`, and any address that isn't `/api/...` gets one of those files (or the main page, `index.html`). A test makes sure tricks like `/../.env` can never read a file outside that folder.

**Cookies that only travel encrypted.** The login cookie is like a key card. Marked **Secure**, the browser only sends it over HTTPS, so nobody on the café Wi-Fi can copy it. Behind the tunnel, the visitor's browser uses HTTPS to reach the tunnel service, which then passes the request to the laptop over plain HTTP and adds a note: `X-Forwarded-Proto: https`. The server reads that note and makes the cookie Secure. On the laptop itself, over plain `http://127.0.0.1`, the cookie stays normal, so logging in there still works.

**Three safety headers** on every answer: other websites may not show ours inside a frame (a trick to make people click hidden buttons), browsers must not guess a file's type, and other sites aren't told which of our pages linked to them.

**A privacy note** on the login screen says in five lines what is kept, what goes to Google and Tavily, and the daily limits, before anyone signs up.

**API keys** were already safe: only the server reads `.env`, and the website never sees the keys.


### 9d. Online (D-099)

**The tunnel.** `tools\ngrok\ngrok.exe http 8000` opens a connection from the laptop to ngrok, and ngrok gives the site a fixed public address ending in `ngrok-free.dev`. The free plan has rules we had to fit: first-time visitors see an ngrok warning page once (it shows the laptop's internet address, part of the free plan), and the whole site gets 20,000 requests a month. The website's "is the server there?" check used to run every 15 seconds, which would have used the month up in 3½ days with one open tab (C-040); it now runs every 2 minutes, only while the page is on screen.

**The test.** Two test accounts, test-alice and test-bob, went through the whole journey: sign up, ask, a tiny research, a report, the daily limits. Bob was then refused (404) every time he tried to open, follow or delete Alice's things, and couldn't get answers from her research.

**Deleting an account.** `.\agent users delete NAME` removes an account and everything in it. Each account's folder and knowledge base are named after its number (`user-2`, `research_user_2`). SQLite normally gives the number of the last deleted account to the next new one, so a new user could have inherited leftovers. Now deleted numbers are written down (`retired_ids`) and never used again: the next account after 3 is 4, even if 2 and 3 were deleted.


### Fix: research that looked stuck (C-041)

A research on the public site seemed frozen at "Saving to the knowledge base", clock at 1 min 47 s. The log showed it was working the whole time: turning 534 texts into embeddings (lists of numbers) on the laptop's processor takes almost two minutes. Two small changes make that visible: the knowledge base now stores 64 texts at a time and sends a message after each batch ("128 of 534 passages added…"), and the page's clock keeps counting between messages instead of showing the time of the last one.


### The input box under every page (D-100)

Like Claude or ChatGPT, the input box now stays at the bottom of the window under a finished research and its report, and under a saved research opened from the sidebar, not only in the chat. You can ask about what you just read or start a new research without going back to the start screen. The page you see follows what you last *sent*: flipping the Research | Ask switch under a report only changes what the next message does, so the report stays on screen while you type.

The box doesn't float over the page (C-042). The page has its own scrolling area, like a window inside the window, and the box sits in a strip underneath it, the way a chat app keeps its typing area apart from the messages. Scrolling to the end of a long report stops right at the top of the box, so nothing slides underneath it. In CSS terms: the outer page is exactly one screen tall and doesn't scroll (`h-dvh overflow-hidden`); the area above the box gets `overflow-y-auto`, which means "scroll here if the content is too tall".


### The name: Delvio (D-101)

Before going public the project got a name: **Delvio** (from *delve*, to dig into something), with the tagline "Researches any topic and remembers what it learned." Only the name *people see* changed: the browser tab, the sidebar, the login and start screens, a small "D" logo (also the tab's icon), the server's docs page and the README. The code keeps its old names on purpose: renaming the Python package `research_agent`, the folders, the `.\agent` command or the database collections would touch hundreds of lines and every saved file for no gain to anyone using the site, and could break the saved research. The name lives in one small file, `frontend/src/brand.ts`, so changing it again later is one edit.


### One double-click to go online: start.cmd

`start.cmd` is a Windows *batch file*: a list of commands Windows runs when you double-click it. It does what you'd otherwise type in two terminals. It builds the website if needed, then starts the server in a window of its own (`start "Delvio server" cmd /k …`: `start` opens a new window, `cmd /k` keeps it open so you can read its messages). It asks the server's `/api/health` address with `curl` until it answers, so the tunnel doesn't start pointing at nothing, and then starts ngrok in a second window. Before starting each part it checks whether that part is already running, so a second double-click can't start a second server, which would fail on the busy port.


### Dark mode's space background (D-102)

In dark mode Delvio sits on a near-black "space" background: a faint grid, a barely visible rainbow glow and tiny drifting dots. Light mode is unchanged.

**How the dots move.** A `<canvas>` is a blank picture that code can draw on. About 30 times a second, `SpaceBackground.tsx` moves every dot a tiny step (`moveParticle()` in `starfield.ts`: position + speed × time; a dot leaving one edge comes back at the opposite one), clears the canvas and draws each dot again. `requestAnimationFrame` asks the browser for "the next good moment to draw", which it gives only while the page is on screen. The count depends on the screen size, so a phone draws about 40 dots and a big screen at most 160.

**Being kind to people and batteries.** If the tab is hidden, the animation stops. If someone has asked their computer for *reduced motion* (an accessibility setting for people who get dizzy from movement), the dots are drawn once and stand still.

**Panels, glass and a CSS lesson.** Every panel (sidebar, input box, menus, chat, reports) uses one `glass` style: very dark, slightly see-through, a thin light border, and `backdrop-filter: blur()`, which blurs whatever is behind the panel. That way the dots show around the panels, but never sharp under the text. Getting the style to win taught a CSS lesson (C-043). Tailwind sorts its classes into *layers*, and any CSS written outside those layers beats everything inside them. That's why `glass` is plain CSS.


### Delvio's logo and purple colours (D-103)

Delvio now uses its owner's logo, a purple "d", and purple instead of blue for buttons, links and highlights.

**From a picture to a drawing.** The logo arrived as a picture: a grid of coloured dots. Shrunk to a 16-pixel tab icon or blown up on a big screen, a picture gets blurry. So the "d" was redrawn as an **SVG**, a drawing made of instructions like "go to here, draw an arc to there". The browser re-draws it sharp at any size. The "d" is just two shapes: a straight stem with rounded corners, and the left half of an oval ring. To check the copy is faithful, the drawing was laid over the original picture with a thin outline.

**One logo, two backgrounds.** On the page the "d" has nothing behind it, so it sits on the starfield in dark mode and on the plain light page in light mode. Light purple on white is hard to see, so in light mode the gradient uses darker purples. The colours come from two CSS variables that change with the theme. Icons for the browser tab and phone home screens need a background of their own, so there the "d" sits on a near-black square, the same colour as the dark page.

**Swapping blue for violet safely.** Tailwind's colour scales are designed so that the same number has a similar lightness in every colour: `violet-600` is about as dark as `blue-600`. That's why every `blue-…` class could become `violet-…` with the same number and stay readable. It was still measured on every screen in both themes, and one grey label just below the minimum was darkened.

## 6. Glossary

| Term | Simple meaning |
|---|---|
| **Agent** | An LLM in a loop that chooses actions and uses tools to reach a goal |
| **API** | A way for one program to talk to another over the internet |
| **API key** | Secret code that lets your program use a service |
| **Chunk** | A small piece of a longer document |
| **Citation** | A reference showing which source a claim came from |
| **Context window** | The maximum amount of text an LLM can read at once |
| **Embedding** | Numbers that represent the meaning of text |
| **Hallucination** | When an LLM states something false as if it were true |
| **LLM** | Large Language Model — the AI that reads and writes text |
| **Metadata** | Extra info stored with a chunk (URL, title, date) |
| **Prompt** | The text instructions we send to the LLM |
| **RAG** | Retrieve relevant saved text, then generate an answer from it |
| **Rate limit** | Max number of requests a free service allows per minute/day |
| **Tool** | A Python function the LLM can ask the agent to run |
| **Vector database** | A database that finds text by similarity of meaning |
| **Virtual environment** | A private folder of Python packages just for this project |
