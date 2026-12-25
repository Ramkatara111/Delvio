<p align="center">
  <img src="frontend/public/icon-192.png" alt="Delvio logo" width="96" />
</p>

<h1 align="center">Delvio</h1>

<p align="center"><b>An AI research agent that researches any topic and remembers what it learned.</b></p>

<p align="center">
  Python · FastAPI · React · TypeScript · Tailwind · ChromaDB · Gemini API · RAG
</p>

<p align="center">
  <a href="docs/delvio-demo.mp4"><img src="docs/delvio-demo.png" alt="Delvio showing a finished research and its report" width="720" /></a>
  <br />
  <a href="docs/delvio-demo.mp4"><b>▶ Watch the 80-second demo</b></a>
</p>

---

## What it does

Type a topic, for example *"Tell me everything about DeepSeek"*. Delvio then:

1. **Plans:** splits the topic into focused sub-questions.
2. **Researches:** searches the web, reads pages and PDFs, and rates how reliable each source is.
3. **Writes a report:** a summary and a section per sub-question, with a source on every fact. Numbers not found in the cited source are flagged.
4. **Remembers (RAG):** saves what it learned in a knowledge base.
5. **Answers follow-up questions** from that saved research, with citations. It says *"I don't know"* instead of guessing.

## Highlights

- **Accurate answers:** all 23 test questions were answered correctly, and all 7 unanswerable ones were declined.
- **Fast start:** switching to ONNX Runtime cut first-query time from 24 s to 7 s.
- **Web app:** live research progress, user accounts, voice input, image questions, and dark/light mode.
- **Secure:** salted password hashes, each user sees only their own research, daily limits.
- **Free to run:** built entirely on free API tiers, with a rate limiter that stays within them.
- **Well tested:** 800+ automated tests and 95% backend coverage.

## How it works

```text
Topic → Plan → Web search → Read pages → Notes → Report
                                           ↓
                              Knowledge base (ChromaDB)
                                           ↓
                       Follow-up question → Cited answer
```

| Part | Technology |
|---|---|
| Agent | Python 3.14, plain code, no agent framework |
| LLM | Google Gemini (free tier) |
| Search | Tavily, plus trafilatura and pypdf for reading pages |
| RAG | all-MiniLM-L6-v2 embeddings (ONNX Runtime) + ChromaDB |
| Backend | FastAPI |
| Frontend | React, TypeScript, Vite, Tailwind CSS |

## Run it locally

Needs Python 3.14, Node.js 22, and two free API keys ([Gemini](https://aistudio.google.com) and [Tavily](https://app.tavily.com)). No credit card is needed.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env      # then add your two API keys
cd frontend; npm install; npm run build; cd ..
.\agent serve                    # open http://127.0.0.1:8000
```

Or use the command line:

```powershell
.\agent research "How do solar panels work?"
.\agent ask "What is a photovoltaic cell?"
```

Run the tests with `.\.venv\Scripts\python.exe -m pytest` (and `npm test` in `frontend`).

## Learn more

- [SETUP.md](SETUP.md): the full guide to installing, using and hosting it, settings, and privacy
- [EXPLAIN.md](EXPLAIN.md): how every part works, in simple language
- [DECISIONS.md](DECISIONS.md): technical choices and why they were made
- [CHALLENGES.md](CHALLENGES.md): real problems and how they were solved
- [PLAN.md](PLAN.md): the build roadmap
