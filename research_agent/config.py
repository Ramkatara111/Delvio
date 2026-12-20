"""Project settings in one place.

Every other module imports its settings (paths, model names, API keys) from
here, so changing a value means editing one line instead of hunting through
the code. See CLAUDE.md: "Configuration in one config place".
"""
import os
from pathlib import Path

from dotenv import load_dotenv

# --- Paths -------------------------------------------------------------------
# This file is research_agent/config.py, so the project root is two levels up.
# Building paths from here means the program works no matter which folder it
# is started from.
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent
ENV_FILE: Path = PROJECT_ROOT / ".env"
REPORTS_DIR: Path = PROJECT_ROOT / "reports"
DATA_DIR: Path = PROJECT_ROOT / "data"  # created later; git-ignored
RUNS_DIR: Path = DATA_DIR / "runs"      # saved research runs (JSON), D-030
PAGES_DIR: Path = DATA_DIR / "pages"    # full text of pages read (JSON), D-041
KNOWLEDGE_DIR: Path = DATA_DIR / "knowledge"   # the ChromaDB knowledge base, D-044
LOGS_DIR: Path = PROJECT_ROOT / "logs"  # one detailed log file per run; git-ignored (D-032)

# Read the .env file into environment variables. We pass the exact path
# (see CHALLENGES.md C-002). Keys already set in the environment win.
load_dotenv(ENV_FILE)

# --- LLM ---------------------------------------------------------------------
# Main model: fast (~1 s) and reliable on the free tier (D-022).
GEMINI_MODEL: str = "gemini-2.5-flash"
# Newest model, but very slow/overloaded on the free tier (CHALLENGES C-005).
# The LLM client switches to it if the main model keeps failing or is
# retired for new users.
GEMINI_FALLBACK_MODEL: str = "gemini-3.8-flash"

# How hard the LLM client tries before giving up (see research_agent/llm.py).
LLM_ATTEMPTS_PER_MODEL: int = 3     # tries per model before moving on
LLM_RETRY_BASE_DELAY: float = 2.0   # seconds; doubles each retry: 2, 4, 8...
LLM_TIMEOUT_SECONDS: float = 120.0  # give up on a single call after this long
# Busy periods (C-013): if every model failed with temporary errors, wait
# and go through the models once more. Logs showed the next call usually
# worked within 1-8 s of a lost one.
LLM_PASSES: int = 2
LLM_COOLDOWN_SECONDS: float = 20.0
# A 429 says how long to wait. Up to this long we wait and retry; longer
# (e.g. "retry in 18h" = daily free quota used up) we skip that model until then.
LLM_MAX_RATE_LIMIT_WAIT_SECONDS: float = 60.0
# Parallel research (D-088): a shared limiter for every Gemini request of this program.
GEMINI_MAX_AT_ONCE: int = 3          # requests waiting for Gemini at the same time
GEMINI_MAX_PER_MINUTE: int = 14      # requests started in any 60 s (the free tier allows 15)
# One page's note-taking may take this long in total, all tries included (D-089):
# then the page is skipped, so one stuck page can't hold up its whole question (C-031).
NOTES_TIME_LIMIT_SECONDS: float = 60.0


# --- Web search (Tavily) -------------------------------------------------------
SEARCH_MAX_RESULTS: int = 5        # results per search query
# "basic" costs 1 credit per search, "advanced" costs 2. The free plan has a
# monthly credit allowance, so we use basic.
SEARCH_DEPTH: str = "basic"
SEARCH_TIMEOUT_SECONDS: float = 30.0
SEARCH_ATTEMPTS: int = 2           # 1 retry on network problems / timeouts
SEARCH_RETRY_DELAY: float = 2.0    # seconds to wait before the retry


# --- Page fetching -------------------------------------------------------------
FETCH_TIMEOUT_SECONDS: float = 20.0
FETCH_MAX_BYTES: int = 5_000_000   # stop downloading web pages bigger than ~5 MB
FETCH_MAX_PDF_BYTES: int = 25_000_000  # PDFs are bigger (DeepSeek's R1 paper is 5.0 MB)
# Keep up to this much text per page: the knowledge base stores it (D-041).
# Was 20,000; Wikipedia's DeepSeek page and the R1 paper were cut off.
FETCH_MAX_CHARS: int = 100_000     # ~15,000 words
FETCH_MIN_WORDS: int = 30          # less than this = no real article found
# Robot-check phrases only count on pages shorter than this; a long article
# that merely mentions CAPTCHAs is a real page (C-011).
FETCH_BOT_CHECK_MAX_WORDS: int = 300
# Pages in other languages are skipped (English only, D-013 / D-026).
# Codes are ISO 639-1: "en" English, "zh" Chinese, "fr" French...
# Set to None to accept every language.
FETCH_ALLOWED_LANGUAGES: tuple[str, ...] | None = ("en",)
FETCH_LANGUAGE_SAMPLE_CHARS: int = 3_000  # how much text to look at to detect the language
# A generic, honest name for our program, sent with every request so site
# owners can see what is visiting. Contains no personal information.
FETCH_USER_AGENT: str = "Mozilla/5.0 (compatible; ResearchAgent/0.1; learning project)"


# --- Research planning (Phase 2) ------------------------------------------------
PLAN_MAX_QUESTIONS: int = 5      # sub-questions per topic (D-012)
PLAN_TEMPERATURE: float = 0.3    # low: we want sensible, focused questions

# --- Research loop (Phase 2) -----------------------------------------------------
# 5 sub-questions x 3 pages = about 15 pages per topic (D-012).
RESEARCH_PAGES_PER_QUESTION: int = 3
NOTES_MAX_PER_PAGE: int = 8      # most useful facts to keep from one page
# Note-taking reads only the start of a page, to keep Gemini tokens (and the
# free quota) as before; the full text is kept for the knowledge base (D-041).
NOTES_MAX_CHARS: int = 20_000
# Pause between downloads when fetching pages of older runs again (D-049).
REFETCH_WAIT_SECONDS: float = 1.0
NOTES_TEMPERATURE: float = 0.0   # note-taking must stick to the text: no creativity

# The agent decides when a sub-question is answered (D-029). After each
# search round it reflects; if something important is missing it searches
# again with a new query, up to these limits:
RESEARCH_MAX_ROUNDS_PER_QUESTION: int = 3   # 1 planned search + up to 2 follow-ups
# A question is never "answered" from fewer sources than this, whatever the
# LLM says: one source can be wrong, two let us cross-check (C-008).
RESEARCH_MIN_SOURCES_PER_QUESTION: int = 2
REFLECTION_TEMPERATURE: float = 0.2
# Phase 3: merging each sub-question's notes into cited key points (D-035).
SYNTHESIS_MAX_POINTS: int = 10       # key points per sub-question
SYNTHESIS_TEMPERATURE: float = 0.2   # mostly faithful, a little freedom to rephrase
# The report (D-037): summary + open questions in one call over the key points.
REPORT_SUMMARY_SENTENCES: int = 5     # at most this many summary sentences
REPORT_MAX_OPEN_QUESTIONS: int = 5
REPORT_TEMPERATURE: float = 0.3
REPORT_RETRY_WAIT_SECONDS: float = 30.0   # wait before retrying a section Gemini failed

# --- Knowledge base (Phase 4) ------------------------------------------------------
# Local embedding model (D-006/D-015), tested in Phase 0.
EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDING_BATCH_SIZE: int = 32   # texts embedded together; faster than one by one
KNOWLEDGE_COLLECTION: str = "research"   # one ChromaDB collection holds all chunks and notes
RETRIEVAL_TOP_K: int = 8   # chunks/notes returned for one question (D-046)
# Near-duplicates are grouped under one result (D-047): same meaning (similarity
# at least this) AND the same numbers and names like "V3". Candidates fetched: k * factor.
NEAR_DUPLICATE_SIMILARITY: float = 0.90
RETRIEVAL_CANDIDATES_FACTOR: int = 3
# Bonus added to a result's score for containing the question's key terms
# (names and numbers like "V3", "16:8"), times the share it contains (D-048).
# Chosen on 23 known questions: MRR 0.72 -> 0.76, hit@3 74% -> 83%.
KEY_TERM_BONUS: float = 0.15
# Places in the top k kept for notes (short single facts), so long general
# chunks can't push every note out (C-020, D-050).
RETRIEVAL_MIN_NOTES: int = 2   # measured: hit@8 96% -> 100%, nothing worse (D-050)

# --- Answer evaluation (Phase 7, D-073) ---------------------------------------------
EVALS_DIR: Path = DATA_DIR / "evals"   # saved answer-evaluation results (JSON), git-ignored with data/

# --- Follow-up questions (Phase 5, D-051) -------------------------------------------------
QA_TEMPERATURE: float = 0.2     # answer from the passages, little freedom to rephrase
QA_MAX_PASSAGES: int = 16       # retrieved results + their attached near-duplicates
# Below this similarity a passage isn't about the question. If no passage reaches it,
# the answer is "I don't know" without a Gemini call. Measured: off-topic questions
# score <= 0.25, passages that answer a question >= 0.52 (D-052).
QA_MIN_SIMILARITY: float = 0.40
# Size of the new research offered when the saved research has no answer (D-053):
# small, because it costs ~1 Tavily search per question and ~5 Gemini calls per question.
QA_RESEARCH_QUESTIONS: int = 3
QA_RESEARCH_PAGES: int = 2

# Image questions (9f, D-093): photos the browser may send with a question. Held in
# memory only while Gemini answers; never saved or logged.
IMAGE_MAX_BYTES: int = 5 * 1024 * 1024
IMAGE_TYPES: tuple[str, ...] = ("image/jpeg", "image/png", "image/webp")
# Conversation memory (D-054): how many earlier turns the question rewriter sees.
QA_HISTORY_TURNS: int = 3
QA_REWRITE_TEMPERATURE: float = 0.0   # rewriting, not creative writing
# Orchestrator (D-055): a bare topic ("CRISPR") counts as covered by the saved research
# only from this similarity on. Measured: researched topics 0.68-0.83, near but not
# researched ones (coffee, Tesla, OpenAI, flu vaccines, Python 3.15) 0.43-0.64.
ROUTE_TOPIC_MIN_SIMILARITY: float = 0.65

# --- Web server (Phase 6b, D-059) ---
API_HOST: str = "127.0.0.1"   # only this computer can reach the server
API_PORT: int = 8000
# Web pages allowed to call the server from the browser (CORS, D-063): the React
# development server. Vite's default port is 5173; change this if the React
# tooling (decided in Phase 6c) uses another address.
API_ALLOWED_ORIGINS: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
# The model reads at most 256 tokens and silently ignores the rest. Chunks
# are measured with the model's own tokenizer (C-017), not in words: real
# pages average ~1.8 tokens per word. 256 - 2 special tokens - a small margin:
CHUNK_MAX_TOKENS: int = 250
CHUNK_OVERLAP_TOKENS: int = 50    # tokens repeated from the end of the previous chunk

# Hard limits for a whole run, so the agent can never use up the free quota.
RESEARCH_MAX_SEARCHES: int = 12      # Tavily credits per run
RESEARCH_MAX_LLM_CALLS: int = 45     # Gemini calls per run (notes + reflections)

# Page cache (D-075): a page saved by an earlier run (data/pages/) is reused
# instead of downloaded again, if it is younger than this. Web pages change
# (news especially), so old copies are downloaded fresh.
PAGE_CACHE_MAX_AGE_DAYS: int = 7

# What the free tiers allow, and where real usage is recorded (D-074).
USAGE_FILE: Path = DATA_DIR / "usage.jsonl"   # one line per real Gemini call or web search
# Shown names and pins of saved research, set from the website's "⋯" menu (D-085).
# Keyed by run name; the research's own files are never renamed.
LIBRARY_FILE: Path = DATA_DIR / "library.json"

# Accounts (9d, D-094): users, password hashes and sessions in one SQLite file.
USERS_FILE: Path = DATA_DIR / "users.db"
USERS_DATA_DIR: Path = DATA_DIR / "users"   # data/users/user-<id>/: each user's runs, reports, pages, names
# The website account the command line works in (D-095), so research made in the terminal shows
# on the website too. Empty: the old shared folders (data/runs, reports/, ...). settings.toml: [command_line] user.
CLI_USER: str = ""
# Daily limits per website user (9d, D-096), so everyone together stays inside the shared free
# quota: one key for the whole site, 500 Gemini calls a day and only 1,000 web searches a MONTH
# (a full research uses up to 12 searches and 52 Gemini calls; a question 1-2 calls). A "day" is
# Google's quota day, from midnight Pacific time. Accounts in UNLIMITED_USERS (the site's owner)
# have none; the site-wide quota check (check_quota, D-074) still protects everyone.
DAILY_RESEARCH_LIMIT: int = 2
DAILY_QUESTION_LIMIT: int = 30     # questions and photo questions together
UNLIMITED_USERS: list[str] = []
# Where `.\agent users claim` puts the old shared research after copying it into an account (D-095).
CLAIM_BACKUP_DIR: Path = DATA_DIR / "backup-before-accounts"
SESSION_DAYS: int = 14                 # a login lasts this long, then the user logs in again
LOGIN_MAX_FAILURES: int = 5            # wrong passwords for one name before it is locked for a while
LOGIN_LOCK_MINUTES: int = 15
SESSION_COOKIE_SECURE: bool = False     # True: HTTPS-only cookies always. Visitors through the tunnel (HTTPS) get them anyway (D-098)
WEBSITE_DIR: Path = PROJECT_ROOT / "frontend" / "dist"   # the built website the server delivers (npm run build; D-098)
TITLE_MAX_CHARS: int = 120          # longest name a research may be given
GEMINI_DAILY_LIMIT: int = 500        # main model's free requests per day (C-016), reset midnight Pacific
TAVILY_MONTHLY_LIMIT: int = 1000     # free Tavily searches (credits) per month


class SetupError(RuntimeError):
    """Something on this computer must be set up before the agent can work
    (a key, a model download). Shown as one clear line, not a traceback (Phase 8)."""


class MissingAPIKeyError(SetupError):
    """Raised when a required API key is not set in .env."""


class ModelDownloadError(SetupError):
    """The local embedding model isn't downloaded yet and can't be downloaded now."""


def get_api_key(name: str) -> str:
    """Return the API key called `name` from the environment.

    Raises MissingAPIKeyError with setup instructions if it is missing,
    instead of failing later with a confusing error from the API.
    """
    value = os.environ.get(name, "").strip()
    if not value:
        where = KEY_SOURCES.get(name, "")
        raise MissingAPIKeyError(
            f"{name} is not set. Open {ENV_FILE} and add a line like "
            f"'{name}=your-key' (see .env.example and README.md)."
            + (f" Get a free key at {where}." if where else "")
        )
    return value


# Where each free key comes from, for the "key is missing" message.
KEY_SOURCES: dict[str, str] = {
    "GEMINI_API_KEY": "https://aistudio.google.com (Get API key)",
    "TAVILY_API_KEY": "https://app.tavily.com",
}


def require_research_keys() -> None:
    """Raise MissingAPIKeyError before research starts if a key it needs is missing,
    instead of failing half-way (Gemini plans first, Tavily searches next)."""
    for name in ("GEMINI_API_KEY", "TAVILY_API_KEY"):
        get_api_key(name)


# --- Your own settings (settings.toml, D-076) ------------------------------------
# A few settings above can be changed in settings.toml (see settings.example.toml)
# without editing this file. This runs when config is first imported, so every
# module sees the changed values. RESEARCH_AGENT_SETTINGS can point to another
# file: the tests use it so your own settings.toml never changes their results.
from research_agent.settings_file import apply_settings   # noqa: E402

SETTINGS_FILE: Path = Path(os.environ.get("RESEARCH_AGENT_SETTINGS") or PROJECT_ROOT / "settings.toml")
CHANGED_SETTINGS: dict[str, tuple[object, object]] = apply_settings(globals(), SETTINGS_FILE)  # name -> (default, yours)

