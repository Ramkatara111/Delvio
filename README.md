<img src="frontend/public/icon-192.png" alt="Delvio logo: a purple lowercase d" width="96" />

# Delvio

**Researches any topic and remembers what it learned.**

Give it a topic, and it researches the web on its own, writes a detailed report with a source on every fact, and remembers what it learned, so you can ask follow-up questions later.

```text
.\agent research "Tell me everything about DeepSeek"
.\agent ask "How much did it cost to train DeepSeek V3?"
```

It runs on a normal laptop, with **free tools only**: Google Gemini's free tier, Tavily's free search plan, and a small embedding model plus a database that run locally.

## What it does

1. **Plans:** splits a topic into about 5 sub-questions, each with a web search.
2. **Researches:** searches, reads web pages and PDFs, and takes notes with sources. After each round it decides whether it knows enough or should search again, within strict limits.
3. **Rates sources:** labels each one (news, research paper, blog…) and how reliable it looks.
4. **Writes a report:** a summary, a section per sub-question, contradictions between sources, open questions and a numbered source list. Every fact links to its source, and numbers not found in the cited source are marked "check".
5. **Remembers (RAG):** stores the notes and the pages' full text in a local knowledge base.
6. **Answers questions** only from that saved research, with citations. It says "I don't know" when the research doesn't cover the question, and offers to research it.

You can use it from the **command line** or from a **website** (React) in your browser.

## Requirements

- **Windows 11** (tested; the commands below are for PowerShell)
- **Python 3.14**
- **Node.js 22**, only for the website
- About **700 MB of disk space** (the libraries ~515 MB, the embedding model ~90 MB) and an internet connection
- Two free API keys (step 3 below). No credit card is needed.

No graphics card is needed: everything runs on the CPU.

## Setup

Run every command from the project folder (the one with this file).

**1. Create the virtual environment** (a private set of Python libraries for this project):

```powershell
py -3.14 -m venv .venv
```

**2. Install the libraries** (a minute or two the first time):

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

**3. Add your API keys.** Copy the template:

```powershell
Copy-Item .env.example .env
```

Then open `.env` and paste your keys right after the `=`:
- `GEMINI_API_KEY`: from [Google AI Studio](https://aistudio.google.com), under "Get API key".
- `TAVILY_API_KEY`: from [Tavily](https://app.tavily.com) after signing up.
- `GROQ_API_KEY` can stay empty.

`.env` is never saved in git. Don't share it.

**4. Check that Gemini answers:**

```powershell
.\.venv\Scripts\python.exe -m scripts.hello_llm
```

The first research or question also downloads the embedding model (about 90 MB, once).

**5. The website (optional):**

```powershell
cd frontend
npm install
cd ..
```

## Using it from the command line

`.\agent` is a shortcut for `.\.venv\Scripts\python.exe -m research_agent`.

| Command | What it does |
|---|---|
| `.\agent research "topic"` | researches the topic, stores it, and writes a report to `reports/` (1–4 minutes) |
| `.\agent research "topic" --questions 2 --pages 2` | a smaller, cheaper research |
| `.\agent ask "question"` | answers from the saved research, with sources |
| `.\agent ask --chat` | a conversation: follow-ups like "and how much did it cost?" are understood |
| `.\agent ask "question" --passages` | shows what the AI would read, without asking it (free) |
| `.\agent list` | lists past research, newest first |
| `.\agent show 2` | prints the report of research no. 2 (or use words from its topic) |
| `.\agent show 2 --write` | writes a new report for it first |
| `.\agent delete 2` | deletes research no. 2: its run, reports, saved pages and knowledge-base notes (asks first; cannot be undone; stop `serve` first) |
| `.\agent usage` | the free quota used today and this month |
| `.\agent settings` | the settings you can change, and their values now |
| `.\agent users` / `.\agent users reset NAME` | the website's accounts; give one a new password if it was forgotten (asked twice, never shown) |
| `.\agent users claim NAME` | move the research saved before accounts into that account (copied and checked first; the old files go to `data/backup-before-accounts/`). Stop `.\agent serve` first |
| `.\agent serve` | starts the web server for the website |

You can also just type a question or a topic to `.\agent ask`. The agent decides whether to answer from what it knows or to offer new research. **Research always asks you first**, because it uses free quota.

## Using the website

You need two terminals, both in the project folder:

```powershell
.\agent serve
```

```powershell
cd frontend; npm run dev
```

Then open **http://localhost:5173**. The first time, choose **Create account** and pick a username and a password (no email). Each account sees only its own research; your name and **Log out** are at the bottom of the sidebar. Forgot a password? `.\agent users reset NAME` sets a new one; `.\agent users delete NAME` deletes an account with all its research (stop the server first). Each account may start 2 researches and ask 30 questions a day (the free quota is shared); the line under the input box says what's left. Your own account can be freed from this in `settings.toml`:
```toml
[limits]
unlimited = ["your-name"]
```
To make the command line work in your account too (so research appears in both places), add to `settings.toml`:
```toml
[command_line]
user = "your-name"
```
The website passes its calls on to `.\agent serve` (Vite's proxy), so keep both running.

**One terminal instead of two:** build the website once (`cd frontend; npm run build`), and `.\agent serve` delivers it itself at **http://127.0.0.1:8000**. This is how the public version runs (through a tunnel to this one address). After changing the website's code, run `npm run build` again.

Type into the big box in the middle: with the switch inside it on **Research** you start a research and watch its progress live, then read the report; on **Ask** you chat with your saved research. Enter sends, Shift+Enter makes a new line, and the microphone button lets you speak instead of typing (Chrome and Edge), and the **+** button adds a photo (JPG, PNG or WebP, up to 5 MB) to ask about it. The sun/moon button switches light and dark mode; dark mode sits on a softly moving space background, and both use Delvio's purple "d" logo and purple accents (it stands still if your computer is set to reduce motion). The sidebar on the left lists past research (⋯ menu: rename, pin, delete); on a phone it opens with the ☰ button.

## Putting it online (the public version)

Delvio runs on this laptop; a free **ngrok** tunnel gives it a public `https://` address so other people can use the website (D-097, D-099). It is online only while the laptop is on and both windows below are running.

**Once:** create a free account at ngrok.com (no card), download `ngrok.exe` into `tools\ngrok\` (git-ignored), and give it your authtoken from the ngrok dashboard:
```powershell
.\tools\ngrok\ngrok.exe config add-authtoken YOUR_TOKEN
```
Keep the token to yourself: it is like a password for your ngrok account.

**Each time, the easy way:** double-click **`start.cmd`** in the project folder. It:
- builds the website first if it isn't built yet;
- opens a **"Delvio server"** window running `.\agent serve`, and waits until the server answers;
- opens a **"Delvio tunnel"** window running ngrok; your public address is on its `Forwarding` line;
- skips whatever is already running, so double-clicking it twice does no harm.

To stop Delvio, press Ctrl+C in both windows (or close them). If ngrok isn't installed yet, `start.cmd` starts only the server and says so; the website then works on this computer at http://127.0.0.1:8000.

**Each time, step by step** (what `start.cmd` does for you):
1. Build the website (only needed the first time and after its code changed):
   ```powershell
   cd frontend; npm run build; cd ..
   ```
2. Start Delvio. It delivers the website and its data at http://127.0.0.1:8000:
   ```powershell
   .\agent serve
   ```
3. In a second window, start the tunnel:
   ```powershell
   .\tools\ngrok\ngrok.exe http 8000
   ```
   The `Forwarding` line shows your public address (`https://<your-name>.ngrok-free.dev`; it stays the same each time).
4. Open that address, click **Visit Site** on ngrok's page, and log in. The very first time, choose **Create account** for yourself, then add your username under `[limits] unlimited` (and `[command_line] user`) in `settings.toml` and restart `.\agent serve`.
5. Share the address. To stop, press Ctrl+C in both windows: the site is offline until you start both again.

**What visitors see:**
- The first time, ngrok shows a warning page ("You are about to visit …"); they click **Visit Site**. This is ngrok's free plan, not a problem with the site.
- The login screen, with a privacy note. They choose **Create account** (a username and a password, no email). Each person sees only their own research and chats.
- Each account may start **2 researches** and ask **30 questions** a day (the free Gemini and Tavily quota is shared by everyone). The line under the input box shows what's left. Accounts listed under `[limits] unlimited` in `settings.toml` (yours) have no daily limits.

**As the site's owner:**
- `.\agent users` lists accounts; `.\agent users reset NAME` sets a new password for someone who forgot theirs (there is no email); `.\agent users delete NAME` deletes an account with all its research (stop `.\agent serve` first).
- Login cookies only travel encrypted when visitors come over `https://`, and passwords are stored only as scrypt hashes (D-094, D-098).
- ngrok's free plan allows about 1 GB of traffic and 20,000 requests a month; the website checks the server every 2 minutes only while it is visible, to stay well inside that.
- Only share the address with people you trust: their topics and questions go to Google Gemini's free tier, and everyone's research shares your free quota.

## Changing settings

Copy `settings.example.toml` to `settings.toml`, then remove the `#` in front of a setting and change it, for example `questions = 3` under `[research]`. You can change the Gemini models, the research size and limits, how many passages answers use, and the server port. `.\agent settings` shows what's in effect. A typo stops the agent with a clear message, instead of being silently ignored.

## When something goes wrong

The agent says what happened and what to do, for example:
- `Setup problem: GEMINI_API_KEY is not set …`: add the key to `.env` (step 3 of the setup).
- `Can't reach Gemini … Check your internet connection`: the internet is down; run the command again later.
- `Port 8000 is already in use`: the server is probably already running in another window.
- `Could not answer right now`: Gemini is busy or the daily quota is used up; try again later (`.\agent usage` shows the quota).

For anything else, the newest file in `logs/` has the full details.

## Free limits

| Service | Free limit | One research run |
|---|---|---|
| Gemini (`gemini-2.5-flash`) | 500 calls a day and 15 a minute, reset at midnight Pacific time (about 13:30 IST) | up to about 50 calls |
| Tavily search | 1,000 searches a month | up to 12 searches |

The agent records what it spends (`.\agent usage`) and won't start research that would run out of quota half-way. A question costs 1–2 Gemini calls; "I don't know" answers often cost none.

## Privacy

Everything is saved on this computer only (see below). But some things leave it to do their job:
- **Research and questions:** the topic, the pages read and your questions go to **Google Gemini's free tier**. Google may use what is sent to its free tier to improve its products, so don't type anything private. Searches go to **Tavily**.
- **Photos:** a photo you add with **+** goes to Gemini with your question (1 call) and is then forgotten: the agent never saves or logs it.
- **Voice input:** speech is turned into text by **your browser**, not by this project. Chrome sends the audio to Google's servers to do it, Edge to Microsoft's. Nothing is recorded or saved by the agent: only the text appears in the box, and you can edit it before sending. Browsers without speech recognition (e.g. Firefox) don't show the microphone button.

## Where things are saved

| Folder | What |
|---|---|
| `reports/` | the reports, as Markdown files |
| `data/runs/` | each research run: sub-questions, notes and sources |
| `data/pages/` | the full text of the pages read |
| `data/knowledge/` | the knowledge base (ChromaDB): one collection per website user |
| `data/users.db` | website accounts: usernames, password hashes (never the passwords), sessions |
| `data/users/user-<n>/` | each website user's own runs, reports, pages and names/pins |
| `data/usage.jsonl` | what each run spent |
| `logs/` | a detailed log of every run: read the newest one when something goes wrong |

None of these are saved in git.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest
```

These tests use fake AI, search and web pages, so they're free and fast. Tests that call the real services are skipped unless you run them with `-m live`. Two measurements use real data:

```powershell
.\.venv\Scripts\python.exe -m scripts.eval_retrieval
```

```powershell
.\.venv\Scripts\python.exe -m scripts.eval_answers
```

The first is free. The second checks the answers to 23 questions with known answers, and costs about 26 Gemini calls. The website's tests: `cd frontend; npm test`.

## How it's built

- **Python 3.14**, plain code with no agent framework, so every step can be read and understood.
- **Gemini** for planning, notes, reports and answers. All calls go through one place, `research_agent/llm.py`, which handles retries and limits.
- **Tavily** for search; **trafilatura** and **pypdf** to read pages and PDFs.
- The **all-MiniLM-L6-v2** embedding model, run with **ONNX Runtime**, and **ChromaDB** as the vector database, both on your laptop.
- **FastAPI** for the web server; **React + TypeScript + Vite + Tailwind CSS** for the website.

## Learn more

This project was built step by step, for learning Agentic AI and RAG:

- [EXPLAIN.md](EXPLAIN.md): how every part works, in simple language
- [PLAN.md](PLAN.md): the phases and tasks
- [DECISIONS.md](DECISIONS.md): every technical choice, with alternatives and reasons
- [CHALLENGES.md](CHALLENGES.md): real problems hit along the way, and how they were solved
- [CLAUDE.md](CLAUDE.md): working rules and a map of the code
