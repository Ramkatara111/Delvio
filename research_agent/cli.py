r"""The command-line interface of the research agent (Phase 6a, D-056).

    .\agent research "Tell me everything about solar power"   research + knowledge base + report
    .\agent ask "Who founded DeepSeek?"                       answer from the saved research
    .\agent ask --chat                                        chat; follow-ups like "how much did it cost?"
    .\agent ask "Who founded DeepSeek?" --passages            what Gemini would see (no Gemini call)
    .\agent list                                              past research and reports (D-058)
    .\agent serve                                             the web server for the React app (D-059)
    .\agent show 1                                            print the report of research no. 1
    .\agent show "deepseek v3" --write                        write a report for it first (~1 Gemini call per sub-question + 1)

`.\agent` is agent.cmd in the project root, a shortcut for
`.\.venv\Scripts\python.exe -m research_agent`. This module only calls into
the agent code (orchestrator, pipeline, Q&A); the agent never imports it.

Costs: `research` ~5-12 Tavily searches and ~25-45 Gemini calls (with the
report); `ask` 1 Gemini call per question (+1 for each follow-up rewrite).
`ask` routes every input (D-055): a new topic is offered as research first,
and a question the saved research can't answer is offered a small research
(D-053). Research always asks first; --research says yes, --no-research no.
"""
from __future__ import annotations

import argparse
import getpass
import sys
import time
from collections.abc import Callable

from research_agent import config
from research_agent.logging_setup import setup_logging

Say = Callable[[str], None]


def open_knowledge_base():
    """The knowledge base (loads ChromaDB and, on first search, the embedding model):
    the account's own collection when the command line works in an account (D-095)."""
    from research_agent.knowledge.store import KnowledgeBase
    return KnowledgeBase(collection_name=config.KNOWLEDGE_COLLECTION, pages_dir=config.PAGES_DIR)


# The commands that read or write research; they work in the account named in settings.toml.
RESEARCH_COMMANDS = ("list", "show", "research", "ask", "delete")


def use_account(name: str) -> str:
    """Make this run of the command line work in website account `name` (D-095).

    The research folders and the knowledge-base collection in config are pointed at
    the account's own (data/users/user-<n>/...), for this program only: the same way
    settings.toml changes settings. Returns the account's name; raises SetupError if
    there is no such account.
    """
    from research_agent.accounts import UserStore
    from research_agent.api.spaces import collection_name, user_folder

    user = UserStore().find(name)
    if user is None:
        raise config.SetupError(
            f"settings.toml says [command_line] user = {name!r}, but there is no such account. "
            "Create it on the website (or check the spelling: .\\agent users), or remove that line.")
    folder = user_folder(user)
    config.RUNS_DIR, config.REPORTS_DIR, config.PAGES_DIR = folder / "runs", folder / "reports", folder / "pages"
    for path in (config.RUNS_DIR, config.REPORTS_DIR, config.PAGES_DIR):
        path.mkdir(parents=True, exist_ok=True)
    config.LIBRARY_FILE = folder / "library.json"
    config.KNOWLEDGE_COLLECTION = collection_name(user)
    return user.username


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agent", description="AI research agent: research topics, then ask questions about them.")
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    research = commands.add_parser("research", help="research a topic on the web and write a report")
    research.add_argument("topic", help="what to research, in quotes")
    research.add_argument("--questions", type=int, default=config.PLAN_MAX_QUESTIONS,
                          help=f"sub-questions (default {config.PLAN_MAX_QUESTIONS})")
    research.add_argument("--pages", type=int, default=config.RESEARCH_PAGES_PER_QUESTION,
                          help=f"pages read per sub-question (default {config.RESEARCH_PAGES_PER_QUESTION})")

    commands.add_parser("list", help="list past research and their reports")
    commands.add_parser("usage", help="show the free quota used today and this month")
    commands.add_parser("settings", help="show the settings you can change in settings.toml")
    serve = commands.add_parser("serve", help="start the web server (for the React app)")
    serve.add_argument("--port", type=int, default=config.API_PORT, help=f"default {config.API_PORT}")
    show = commands.add_parser("show", help="print the report of one past research")
    show.add_argument("choice", help="its number from 'list', or words from its topic")
    show.add_argument("--write", action="store_true",
                      help="write a new report first (about 1 Gemini call per sub-question + 1)")

    delete = commands.add_parser("delete", help="delete one past research (asks first; cannot be undone)")
    delete.add_argument("choice", help="its number from 'list', or words from its topic")
    delete.add_argument("--yes", action="store_true", help="don't ask for confirmation")

    users = commands.add_parser("users", help="list the website's accounts, or reset a forgotten password")
    users.add_argument("action", nargs="?", choices=["list", "reset", "claim", "delete"], default="list",
                       help="list | reset NAME (new password) | claim NAME (move the research saved "
                            "before accounts into that account) | delete NAME (the account and all its research)")
    users.add_argument("username", nargs="?", help="for reset, claim and delete: whose account")
    users.add_argument("--yes", action="store_true", help="claim, delete: don't ask for confirmation")

    ask = commands.add_parser("ask", help="ask a question; the answer comes from the saved research")
    ask.add_argument("question", nargs="?", help="the question, in quotes")
    ask.add_argument("--chat", action="store_true", help="keep asking; follow-ups are understood")
    ask.add_argument("-k", type=int, default=config.RETRIEVAL_TOP_K, help="search results to use")
    ask.add_argument("--topic", help="only use research on this exact topic")
    ask.add_argument("--passages", action="store_true",
                     help="only show the passages Gemini would get (no Gemini call)")
    offer = ask.add_mutually_exclusive_group()
    offer.add_argument("--research", action="store_true", help="when research is offered, say yes without asking")
    offer.add_argument("--no-research", action="store_true", help="never offer research")
    return parser


def main(argv: list[str] | None = None, say: Say = print, ask_user: Callable[[str], str] = input,
         ask_password: Callable[[str], str] | None = None) -> int:
    """Run one command; returns the exit code (0 = success)."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # the Windows console can't print every character
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "ask" and not args.question and not args.chat:
        parser.error("give a question in quotes, or --chat")
    if args.command == "ask" and args.passages and not args.question:
        parser.error("--passages needs a question")

    if args.command in RESEARCH_COMMANDS and config.CLI_USER:
        try:
            say(f"Account: {use_account(config.CLI_USER)}")
        except config.SetupError as error:
            say(f"Setup problem: {error}")
            return 2
    if args.command == "list":
        return list_command(say)
    if args.command == "usage":
        return usage_command(say)
    if args.command == "settings":
        return settings_command(say)
    if args.command == "users":
        if args.action in ("reset", "claim", "delete") and not args.username:
            parser.error(f"{args.action} needs a username, e.g. users {args.action} ram")
        if args.action == "claim":
            return claim_command(args.username, args.yes, say, ask_user)
        if args.action == "delete":
            return delete_user_command(args.username, args.yes, say, ask_user)
        return users_command(args.action, args.username, say, ask_password or getpass.getpass)
    if args.command == "show" and not args.write:
        return show_command(args.choice, False, say)
    log_file = setup_logging(args.command)
    say(f"Log file: {log_file}\n")
    try:
        return run_command(args, say, ask_user)
    except config.SetupError as error:          # a missing key, a model that can't be downloaded
        say(f"Setup problem: {error}")
        return 2


def run_command(args, say: Say, ask_user: Callable[[str], str]) -> int:
    """The commands that may need API keys (show --write, serve, research, ask)."""
    if args.command == "show":
        return show_command(args.choice, True, say)
    if args.command == "serve":
        return serve_command(args.port, say)
    if args.command == "research":
        return 0 if research_command(args.topic, args.questions, args.pages, open_knowledge_base(), say) else 1
    if args.command == "delete":
        return delete_command(args.choice, args.yes, say, ask_user)
    return ask_command(args, open_knowledge_base(), say, ask_user)


# --- users ----------------------------------------------------------------------------

def users_command(action: str, username: str | None, say: Say, ask_password: Callable[[str], str]) -> int:
    """List the website's accounts, or give one a new password (D-094).

    The new password is typed twice and never shown (getpass); resetting also logs
    that user out everywhere.
    """
    from research_agent.accounts import AccountError, UserStore

    users = UserStore()
    if action == "list":
        names = [user.username for user in users.all_users()]
        say(f"{len(names)} account(s): " + ", ".join(names) if names else "No accounts yet.")
        return 0
    if users.find(username) is None:
        say(f"No user called {username!r}. '.\\agent users' lists them.")
        return 1
    first = ask_password(f"New password for {username.strip().lower()}: ")
    if ask_password("Type it again: ") != first:
        say("The two passwords are different. Nothing changed.")
        return 1
    try:
        users.set_password(username, first)
    except AccountError as error:
        say(f"{error} Nothing changed.")
        return 1
    say(f"New password set for {username.strip().lower()}; they were logged out everywhere.")
    return 0


def delete_user_command(username: str, yes: bool, say: Say, ask_user: Callable[[str], str],
                        server_running: bool | None = None, client=None) -> int:
    """Delete a website account and everything in it: research, reports, pages, names and pins,
    its knowledge base, sessions and daily counts (D-099). Asks first; cannot be undone.

    Refuses the command line's own account (settings.toml) and while the server runs (it keeps
    the knowledge base open). Tests pass `server_running` and an in-memory ChromaDB `client`.
    """
    import shutil
    from research_agent.accounts import UserStore, clean_username
    from research_agent.api.spaces import collection_name, user_folder

    users = UserStore()
    user = users.find(username)
    if user is None:
        say(f"No account called {clean_username(username)!r}. '.\\agent users' lists them.")
        return 1
    if config.CLI_USER and clean_username(config.CLI_USER) == user.username:
        say(f"{user.username!r} is the command line's own account (settings.toml [command_line] user). "
            "Not deleted: change that setting first if you really mean it.")
        return 1
    if server_running is None:
        server_running = not port_is_free(config.API_HOST, config.API_PORT)
    if server_running:
        say(f"The web server is running ({config.API_HOST}:{config.API_PORT}). Stop it first, then run this again.")
        return 1
    folder = user_folder(user)
    if folder.resolve().parent != config.USERS_DATA_DIR.resolve():
        say(f"Unexpected account folder {folder}. Nothing deleted.")      # never rmtree anything else
        return 1
    if client is None:
        import chromadb
        client = chromadb.PersistentClient(path=str(config.KNOWLEDGE_DIR))
    collection = collection_name(user)
    existing = {c.name if hasattr(c, "name") else c for c in client.list_collections()}
    items = client.get_collection(collection).count() if collection in existing else 0
    runs = len(list((folder / "runs").glob("*.json"))) if (folder / "runs").is_dir() else 0
    say(f"The account {user.username!r} will be deleted with everything in it: {runs} research run(s), "
        f"their reports and pages ({folder}) and {items} knowledge-base item(s). This cannot be undone.")
    if not yes:
        if ask_user is input and not sys.stdin.isatty():
            say("Not deleted: add --yes to delete without asking.")
            return 1
        if ask_user(f"Delete {user.username!r}? [y/N] ").strip().lower() not in ("y", "yes"):
            say("Not deleted.")
            return 1
    # The account goes last: if a step fails, it is still there and the command can run again.
    if collection in existing:
        client.delete_collection(collection)
    if folder.exists():
        shutil.rmtree(folder)
    users.delete(user.username)
    say(f"Deleted the account {user.username!r} and all its research.")
    return 0


def claim_command(username: str, yes: bool, say: Say, ask_user: Callable[[str], str],
                  server_running: bool | None = None, client=None) -> int:
    """Copy the research saved before accounts into `username`'s account (D-095).

    The old files go to a backup folder and the old knowledge-base collection is
    renamed, only after the copy has been checked. Tests pass `server_running` and
    an in-memory ChromaDB `client`.
    """
    from research_agent.accounts import UserStore
    from research_agent.api.spaces import collection_name, user_folder
    from research_agent.claim import ClaimError, Folders, claim_research, files_to_claim
    from research_agent.knowledge.store import KnowledgeBase

    user = UserStore().find(username)
    if user is None:
        say(f"No account called {username!r}. Create it on the website first ('.\\agent users' lists them).")
        return 1
    if server_running is None:
        server_running = not port_is_free(config.API_HOST, config.API_PORT)
    if server_running:
        # The server keeps the knowledge base open in its own memory: stop it while files move.
        say(f"The web server is running ({config.API_HOST}:{config.API_PORT}). Stop it first, then run this again.")
        return 1
    old = Folders(config.RUNS_DIR, config.REPORTS_DIR, config.PAGES_DIR, config.LIBRARY_FILE)
    folder = user_folder(user)
    new = Folders(folder / "runs", folder / "reports", folder / "pages", folder / "library.json")
    if client is None:
        import chromadb
        client = chromadb.PersistentClient(path=str(config.KNOWLEDGE_DIR))
    old_kb = KnowledgeBase(client=client, collection_name=config.KNOWLEDGE_COLLECTION, pages_dir=old.pages)
    new_kb = KnowledgeBase(client=client, collection_name=collection_name(user), pages_dir=new.pages)

    pairs = files_to_claim(old, new)
    runs = sum(1 for path, _ in pairs if path.parent == old.runs)
    say(f"{runs} research run(s), {len(pairs) - runs} other file(s) and {old_kb.collection.count()} "
        f"knowledge-base item(s) will be copied into the account {user.username!r} ({folder}).\n"
        f"After the copy is checked, the old files move to {config.CLAIM_BACKUP_DIR} and the old "
        "knowledge base is kept under another name, so nothing is lost.")
    if not yes:
        if ask_user is input and not sys.stdin.isatty():
            say("Not moved: add --yes to move without asking.")
            return 1
        if ask_user("Move them? [y/N] ").strip().lower() not in ("y", "yes"):
            say("Nothing moved.")
            return 1
    try:
        result = claim_research(old, new, old_kb, new_kb, config.CLAIM_BACKUP_DIR)
    except ClaimError as error:
        say(f"Not moved: {error}.")
        return 1
    say(f"Moved into {user.username!r}: {result.runs} runs, {result.reports} reports, {result.pages} saved pages"
        f"{', names and pins' if result.library else ''}, {result.passages} knowledge-base items.\n"
        f"Backup of the old files: {result.backup}\n"
        "To make the command line work in this account too, add to settings.toml:\n"
        f"    [command_line]\n    user = \"{user.username}\"")
    return 0


# --- serve ----------------------------------------------------------------------------

def port_is_free(host: str, port: int) -> bool:
    """True if a server could listen on host:port right now."""
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            probe.bind((host, port))
        except OSError:
            return False
    return True


def serve_command(port: int, say: Say) -> int:
    """Run the FastAPI server until Ctrl+C (only reachable from this computer)."""
    import uvicorn
    from research_agent.api.app import create_app

    if not port_is_free(config.API_HOST, port):
        say(f"Port {port} is already in use, so the server can't start. Probably the agent's server is "
            f"already running (another '.\\agent serve' window?): use that one, or stop it first. "
            f"Or start this one on another port: .\\agent serve --port {port + 1} "
            f"(the website then needs VITE_API_URL=http://127.0.0.1:{port + 1} in frontend/.env.local).")
        return 1
    say(f"Web server: http://{config.API_HOST}:{port}  (API docs: http://{config.API_HOST}:{port}/docs)  Ctrl+C to stop")
    if (config.WEBSITE_DIR / "index.html").is_file():
        say(f"The website is served here too: http://{config.API_HOST}:{port}  (built copy; after changing it, run npm run build)")
    else:
        say("The website isn't built: run 'npm run build' in frontend/ to serve it here, or use 'npm run dev'.")
    uvicorn.run(create_app(), host=config.API_HOST, port=port, log_level="warning")
    return 0


# --- list / show ----------------------------------------------------------------------

def list_command(say: Say, runs_dir=None, reports_dir=None) -> int:
    """Print every saved research, newest first, with its report (if any)."""
    from research_agent.agent.history import list_research

    past = list_research(runs_dir or config.RUNS_DIR, reports_dir or config.REPORTS_DIR)
    if not past:
        say('No saved research yet. Start one: .\\agent research "topic"')
        return 0
    say(f"{len(past)} saved research run(s), newest first:\n")
    for item in past:
        when = item.when.strftime("%Y-%m-%d %H:%M") if item.when else "unknown time"
        reports = (f"report: {item.latest_report.name}" + (f" (+{len(item.reports) - 1} older)" if len(item.reports) > 1 else "")
                   if item.reports else "no report")
        say(f"{item.number:>3}. {item.topic}\n     {when} | {item.questions} sub-questions, "
            f"{item.sources} sources | {reports}")
    say("\nPrint a report: .\\agent show <number>   (add --write to write one)")
    return 0


def show_command(choice: str, write: bool, say: Say, runs_dir=None, reports_dir=None) -> int:
    """Print the newest report of one past research; with `write`, write a new one first."""
    from research_agent.agent.history import find_research, list_research

    reports_dir = reports_dir or config.REPORTS_DIR
    item = find_research(choice, list_research(runs_dir or config.RUNS_DIR, reports_dir))
    if item is None:
        say(f"No saved research matches {choice!r}. See the list: .\\agent list")
        return 1
    if write:
        path = write_report_for(item, reports_dir, say)
        if path is None:
            return 1
    elif item.latest_report is None:
        say(f"Research {item.number} ({item.topic}) has no report yet. Write one: "
            f".\\agent show {item.number} --write   (about {item.questions + 1} Gemini calls)")
        return 1
    else:
        path = item.latest_report
    say(path.read_text(encoding="utf-8"))
    say(f"\n(Report file: {path})")
    return 0


def delete_command(choice: str, yes: bool, say: Say, ask_user: Callable[[str], str], kb=None,
                   runs_dir=None, reports_dir=None, pages_dir=None, server_running: bool | None = None) -> int:
    """Delete one past research after asking (D-084); tests pass folders and a knowledge base."""
    from research_agent.agent.delete import DeleteError, delete_research
    from research_agent.agent.history import find_research, list_research

    item = find_research(choice, list_research(runs_dir or config.RUNS_DIR, reports_dir or config.REPORTS_DIR))
    if item is None:
        say(f"No saved research matches {choice!r}. See the list: .\\agent list")
        return 1
    if server_running is None:
        server_running = not port_is_free(config.API_HOST, config.API_PORT)
    if server_running:
        # The server keeps the knowledge base open in its own memory and wouldn't see this delete.
        say(f"The web server is running ({config.API_HOST}:{config.API_PORT}). Delete it in the website "
            "(the trash button), or stop the server first and run this again.")
        return 1
    when = item.when.strftime("%Y-%m-%d %H:%M") if item.when else "unknown time"
    say(f"Research {item.number}: {item.topic}\n   {when} | {item.sources} sources | {len(item.reports)} report(s)\n"
        "Its run, reports, saved pages and knowledge-base notes will be deleted; anything another "
        "research uses is kept.")
    if not yes:
        if ask_user is input and not sys.stdin.isatty():      # no one to ask (run from another program)
            say("Not deleted: add --yes to delete without asking.")
            return 1
        if ask_user("Are you sure? This cannot be undone. [y/N] ").strip().lower() not in ("y", "yes"):
            say("Not deleted.")
            return 1
    try:
        result = delete_research(item, kb=kb or open_knowledge_base(), runs_dir=runs_dir or config.RUNS_DIR,
                                 pages_dir=pages_dir or config.PAGES_DIR)
    except DeleteError as error:
        say(str(error))
        return 1
    knowledge = result.knowledge
    say(f"Deleted {result.topic!r}: {knowledge.notes} notes and {knowledge.chunks} page passages from the "
        f"knowledge base, {result.pages_removed} saved page file(s), {len(result.reports)} report(s) "
        "and the run file.")
    if knowledge.kept or result.pages_kept:
        say(f"Kept because another research uses them: {knowledge.kept} knowledge-base item(s), "
            f"{result.pages_kept} saved page(s).")
    return 0


def write_report_for(item, reports_dir, say: Say):
    """Write and save a new report for a past run; returns its path (None if it failed)."""
    from research_agent.agent.run_store import load_run
    from research_agent.llm import LLMError
    from research_agent.report.writer import render_markdown, save_report, write_report

    say(f"Writing a report for: {item.topic}")
    try:
        report = write_report(load_run(item.run_file), progress=say)
    except LLMError as error:
        say(f"Writing the report failed: {error}")
        return None
    return save_report(render_markdown(report), report.topic, folder=reports_dir, name=item.name)


# --- settings -------------------------------------------------------------------------

def settings_command(say: Say) -> int:
    """Print every setting that settings.toml can change, with its value now."""
    from research_agent.settings_file import SETTINGS
    file = config.SETTINGS_FILE
    say(f"Settings file: {file} ({'found' if file.exists() else 'not found: every value is the default'})")
    say("Copy settings.example.toml to settings.toml and change what you need.\n")
    section = ""
    for key, setting in SETTINGS.items():
        group, name = key.split(".")
        if group != section:
            say(f"[{group}]")
            section = group
        value = getattr(config, setting.name)
        mark = ""
        if setting.name in config.CHANGED_SETTINGS:
            mark = f"   <- yours (default {config.CHANGED_SETTINGS[setting.name][0]!r})"
        say(f"  {name} = {value!r}{mark}")
        say(f"      {setting.help}")
    return 0


# --- usage ----------------------------------------------------------------------------

def quota_line(ledger=None) -> str:
    """e.g. 'Used today: 166 of 500 free Gemini requests; this month: 61 of 1000 web searches.'

    Requests include failed tries: Google counts them towards the daily limit (C-032).
    """
    from research_agent.usage import UsageLedger
    ledger = ledger or UsageLedger()
    today, month = ledger.quota_day(), ledger.month()
    return (f"Used today: {today.gemini_requests} of {config.GEMINI_DAILY_LIMIT} free Gemini requests; "
            f"this month: {month.searches} of {config.TAVILY_MONTHLY_LIMIT} web searches.")


def usage_command(say: Say, ledger=None) -> int:
    """Print the free quota used today (Gemini) and this month (web searches)."""
    from research_agent.usage import UsageLedger, research_estimate
    ledger = ledger or UsageLedger()
    today = ledger.quota_day()
    say(f"Today (since midnight Pacific time): {today.describe()}.")
    say(quota_line(ledger))
    biggest = research_estimate(config.PLAN_MAX_QUESTIONS, config.RESEARCH_PAGES_PER_QUESTION)
    say(f"A full research run with report uses at most {biggest.gemini_calls} Gemini calls "
        f"and {biggest.searches} web searches.")
    say("Counted from data/usage.jsonl: failed tries count too (Google counts every request); "
        "calls made outside this program (e.g. AI Studio) are not included.")
    return 0


# --- research -------------------------------------------------------------------------

def research_command(topic: str, questions: int, pages: int, kb, say: Say) -> bool:
    """Research `topic`, store it, write the report; print the summary. True on success."""
    from research_agent.agent.orchestrator import research_and_report
    from research_agent.agent.planner import PlanError
    from research_agent.llm import LLMError
    from research_agent.progress import ProgressTracker
    from research_agent.tools.search import SearchError
    from research_agent.usage import NotEnoughQuota

    start = time.time()
    tracker = ProgressTracker(ProgressPrinter(say), stages=["plan", "research", "store", "report"])
    try:
        done = research_and_report(topic, questions=questions, pages=pages, progress=tracker, kb=kb,
                                   runs_dir=config.RUNS_DIR, pages_dir=config.PAGES_DIR, reports_dir=config.REPORTS_DIR)
    except NotEnoughQuota as error:
        say(f"Research not started: {error}")
        return False
    except (PlanError, LLMError, SearchError, config.MissingAPIKeyError) as error:
        say(f"Research failed: {error}")
        return False
    added = done.outcome.added
    say(f"\nResearched in {time.time() - start:.0f}s: {len(done.outcome.result.sources)} sources; "
        f"{added.notes if added else 0} notes and {added.chunks if added else 0} chunks added to the knowledge base.")
    if done.cost is not None:
        say(f"Cost: {done.cost.describe()}. {quota_line()}")
    if done.report is not None:
        say("\nSummary:")
        for point in done.report.summary:
            say(f"- {point.text}")
        say(f"\nReport saved: {done.report_file}")
    say("Ask questions about it: .\\agent ask \"...\"")
    return bool(done.outcome.result.sources)


class ProgressPrinter:
    """Shows progress events in the terminal (D-057):

        [1/4 Planning] 0s
        [2/4 Researching] Question 2/5: How was R1 trained?   38s
              searched 'R1 training': 5 results
    """

    def __init__(self, say: Say) -> None:
        self.say = say

    def __call__(self, event) -> None:
        from research_agent.progress import DETAIL, STAGE, STEP, STAGE_LABELS, STEP_WORDS, WAIT

        where = f"[{event.stage_number}/{event.stages} {STAGE_LABELS.get(event.stage, event.stage)}]"
        if event.kind == STAGE:
            self.say(f"\n{where} {event.message}   {event.elapsed:.0f}s")
        elif event.kind == STEP:
            word = STEP_WORDS.get(event.stage, "Step")
            self.say(f"{where} {word} {event.step}/{event.steps}: {event.message}   {event.elapsed:.0f}s")
        elif event.kind == DETAIL:
            self.say(f"      {event.message}")
        elif event.kind == WAIT:
            self.say(f"      ... {event.message}")


# --- ask ------------------------------------------------------------------------------

def ask_command(args: argparse.Namespace, kb, say: Say, ask_user: Callable[[str], str], llm=None) -> int:
    """Answer one question, or chat until an empty line."""
    from research_agent.qa.answer import build_passages, describe_passage
    from research_agent.qa.conversation import Conversation

    where = {"topic": args.topic} if args.topic else None
    if args.passages:
        passages = build_passages(kb.search(args.question, k=args.k, where=where),
                                  min_similarity=config.QA_MIN_SIMILARITY)
        if not passages:
            say(f"No passage reaches similarity {config.QA_MIN_SIMILARITY}: the answer would be "
                "\"I don't know\" (no Gemini call).")
        for passage in passages:
            say(f"{describe_passage(passage)}  similarity {passage.similarity:.2f}\n    {passage.text[:300]}\n")
        return 0

    chat = Conversation(kb=kb, llm=llm, where=where)
    helper = Asker(args, chat, say, ask_user)
    if not args.chat:
        return 0 if helper.handle(args.question) else 1
    say("Chat mode: ask a question; follow-ups can say 'it' or 'they'. Empty line or 'exit' to stop.")
    if args.question:
        helper.handle(args.question)
    while True:
        try:
            text = ask_user("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if text.lower() in ("", "exit", "quit"):
            break
        say("")
        helper.handle(text)
    say(f"\n{len(chat.turns)} question(s) in this chat.")
    return 0


class Asker:
    """Handles one input of `ask`: route it, research or answer, offer research."""

    def __init__(self, args: argparse.Namespace, chat, say: Say, ask_user: Callable[[str], str]) -> None:
        self.args, self.chat, self.say, self.ask_user = args, chat, say, ask_user

    def handle(self, text: str) -> bool:
        """True if something was answered or researched."""
        from research_agent.agent.orchestrator import RESEARCH, decide
        from research_agent.qa.answer import FAILED, format_answer, should_offer_research

        route = decide(text, kb=self.chat.kb)
        offered = False
        if route.action == RESEARCH:
            offered = True
            self.say(f"This looks like a new research topic: {route.reason}.")
            if self.wants_research(full_research_cost(), "Research it and write a report?"):
                return research_command(text, config.PLAN_MAX_QUESTIONS, config.RESEARCH_PAGES_PER_QUESTION,
                                        self.chat.kb, self.say)
            self.say("Answering from the saved research instead.\n")

        from research_agent.llm import report_waits

        start = time.time()
        with report_waits(lambda info: self.say(f"... {info.message}")):   # a busy Gemini: say so (9c)
            answer = self.chat.ask(text, rewrite=not route.bare_topic)
        self.say(format_answer(answer))
        if not answer.passages:
            gemini = "no Gemini call"
        elif answer.reason == FAILED:
            gemini = f"{len(answer.passages)} passages found, but Gemini didn't answer"
        else:
            gemini = f"{len(answer.passages)} passages shown to {answer.model}"
        self.say(f"\n({gemini}, {time.time() - start:.1f}s)")
        if should_offer_research(answer) and not offered and self.wants_research(small_research_cost()):
            answer = self.research_and_answer_again(answer.question)
            self.chat.replace_last_answer(answer)
        return answer.answered

    def wants_research(self, cost: str, prompt: str = "Research it on the web now?") -> bool:
        """Offer research (it spends quota); True if the user accepts or gave --research."""
        if self.args.no_research:
            return False
        if self.args.research:
            self.say(f"\nResearching it on the web now ({cost}).")
            return True
        if self.ask_user is input and not sys.stdin.isatty():   # no one to ask (run from another program)
            self.say(f"\nTip: add --research to research it on the web ({cost}).")
            return False
        reply = self.ask_user(f"\n{prompt} ({cost}) [y/N] ")
        return reply.strip().lower() in ("y", "yes")

    def research_and_answer_again(self, question: str):
        """A small research on the question, stored; then answer it again."""
        from research_agent.agent.pipeline import research_topic
        from research_agent.agent.planner import PlanError
        from research_agent.llm import LLMError
        from research_agent.qa.answer import Answer, answer_question, format_answer
        from research_agent.tools.search import SearchError
        from research_agent.usage import NotEnoughQuota

        try:
            outcome = research_topic(question, questions=config.QA_RESEARCH_QUESTIONS,
                                     pages=config.QA_RESEARCH_PAGES, progress=self.say, kb=self.chat.kb,
                                     runs_dir=config.RUNS_DIR, pages_dir=config.PAGES_DIR)
        except NotEnoughQuota as error:
            self.say(f"Research not started: {error}")
            return Answer(question=question)
        except (PlanError, LLMError, SearchError, config.MissingAPIKeyError) as error:
            self.say(f"Research failed: {error}")
            return Answer(question=question)
        added = outcome.added
        self.say(f"Saved {outcome.run_file.name}; added {added.notes if added else 0} notes and "
                 f"{added.chunks if added else 0} chunks to the knowledge base.\n")
        answer = answer_question(question, kb=self.chat.kb)   # the new research has its own topic
        self.say(format_answer(answer))
        return answer


def full_research_cost() -> str:
    return (f"{config.PLAN_MAX_QUESTIONS} sub-questions, {config.RESEARCH_PAGES_PER_QUESTION} pages each, "
            f"then a report: about {config.PLAN_MAX_QUESTIONS}-{config.RESEARCH_MAX_SEARCHES} Tavily searches "
            f"and 25-45 Gemini calls, 3-6 minutes")


def small_research_cost() -> str:
    return (f"{config.QA_RESEARCH_QUESTIONS} sub-questions, {config.QA_RESEARCH_PAGES} pages each: "
            f"about {config.QA_RESEARCH_QUESTIONS}-{config.QA_RESEARCH_QUESTIONS * 3} Tavily searches "
            f"and {config.QA_RESEARCH_QUESTIONS * 5}-{config.QA_RESEARCH_QUESTIONS * 10} Gemini calls, 1-3 minutes")
