"""Sign up, log in, log out (9d, D-094): the web side of research_agent/accounts.py.

    POST /api/auth/signup   {username, password}   create an account and log in
    POST /api/auth/login    {username, password}   log in
    POST /api/auth/logout                          log out (ends the session)
    GET  /api/auth/me                              who is logged in (401 if nobody)

A login sets a cookie holding the session token. It is **httpOnly** (page scripts
can't read it, so even an injected script couldn't steal it), **SameSite=Lax**
(other websites' forms and scripts can't send it) and, on HTTPS, **Secure**.
Browsers send it by themselves, also with the live progress stream (EventSource),
which can't carry other headers.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from research_agent import config
from research_agent.accounts import AccountError, User, UserStore

COOKIE = "research_agent_session"


class Credentials(BaseModel):
    """What the login and sign-up forms send. Lengths are checked again in accounts.py."""

    username: str = Field(min_length=1, max_length=60)
    password: str = Field(min_length=1, max_length=300)


def session_token(request: Request) -> str | None:
    return request.cookies.get(COOKIE)


def current_user(request: Request, users: UserStore) -> User | None:
    """The logged-in user of this request, or None."""
    return users.user_for(session_token(request))


def _set_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE, token, max_age=config.SESSION_DAYS * 86400, httponly=True,
        samesite="lax", secure=config.SESSION_COOKIE_SECURE, path="/")


def auth_routes(users: UserStore) -> APIRouter:
    """The four account endpoints, for `users`."""
    router = APIRouter(prefix="/api/auth")

    @router.post("/signup", status_code=201)
    def sign_up(credentials: Credentials, response: Response) -> dict:
        """Create an account and log in at once."""
        try:
            user = users.sign_up(credentials.username, credentials.password)
        except AccountError as error:
            raise HTTPException(400, str(error)) from None
        _set_cookie(response, users.start_session(user))
        return {"username": user.username}

    @router.post("/login")
    def log_in(credentials: Credentials, response: Response) -> dict:
        try:
            user = users.check_password(credentials.username, credentials.password)
        except AccountError as error:
            # 429 "too many requests" when the name is locked; 401 for a wrong password.
            raise HTTPException(429 if "Too many" in str(error) else 401, str(error)) from None
        _set_cookie(response, users.start_session(user))
        return {"username": user.username}

    @router.post("/logout", status_code=204)
    def log_out(request: Request, response: Response) -> None:
        users.log_out(session_token(request))
        response.delete_cookie(COOKIE, path="/", httponly=True, samesite="lax",
                               secure=config.SESSION_COOKIE_SECURE)

    @router.get("/me")
    def me(request: Request) -> dict:
        user = current_user(request, users)
        if user is None:
            raise HTTPException(401, "Not logged in.")
        return {"username": user.username}

    return router
