"""The built website, delivered by the agent's own server (9d, D-098).

For the public site there is one address (the tunnel's): the server answers both the
website's pages and its /api calls, so the browser sees one site and the login cookie
stays same-site. `npm run build` puts the website in frontend/dist; during development
Vite's own server (port 5173) is used instead, as before.
"""
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse

from research_agent import config

NOT_BUILT = """<!doctype html><meta charset="utf-8"><title>AI Research Agent</title>
<p style="font-family: sans-serif">The website isn't built yet. In the project folder run
<code>cd frontend</code> and <code>npm run build</code>, then reload this page.
(The server's API works: <a href="/docs">/docs</a>.)</p>"""


def website_file(folder: Path, path: str) -> Path | None:
    """The file of the built website at `path`, or None. Never a file outside `folder`."""
    if not path:
        return None
    root = folder.resolve()
    candidate = (root / path).resolve()
    if not candidate.is_relative_to(root) or not candidate.is_file():
        return None                           # "../.env" and friends end here
    return candidate


def add_website(app: FastAPI, folder: Path | None = None) -> None:
    """Answer every GET that isn't /api/... with the built website (its files, else index.html)."""
    folder = Path(folder or config.WEBSITE_DIR)

    @app.get("/{path:path}", include_in_schema=False, response_model=None)
    def website(path: str, request: Request) -> FileResponse | HTMLResponse:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")    # an unknown API address
        index = folder / "index.html"
        if not index.is_file():
            return HTMLResponse(NOT_BUILT, status_code=503)
        found = website_file(folder, path)
        if found is not None:
            # Built file names contain a fingerprint (index-3f2a.js), so they may be kept long.
            cache = "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"
            return FileResponse(found, headers={"Cache-Control": cache})
        return FileResponse(index, headers={"Cache-Control": "no-cache"})   # the app itself; it has no other pages
