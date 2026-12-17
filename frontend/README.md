# Frontend — the React website of the AI research agent

React + TypeScript, built with Vite, styled with Tailwind CSS (decision D-065).
It talks to the agent's web server (`research_agent/api`, Phase 6b).

```powershell
# 1. the agent's server, from the project root
.\agent serve
# 2. this website, in a second terminal
cd frontend
npm install        # first time only
npm run dev        # http://localhost:5173
```

- `npm run build` — type-check (TypeScript) and build into `dist/`
- `npm run lint` — check the code (oxlint)
- The server address is `http://127.0.0.1:8000`; to change it, put `VITE_API_URL=...` in `frontend/.env.local`.
- `src/api.ts` is the only place that calls the server.

See EXPLAIN.md (Phase 6c) for how it works.
