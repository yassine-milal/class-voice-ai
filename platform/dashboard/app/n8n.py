"""Talks to the class n8n. The dashboard has no passwords of its own: n8n's sign-in cookie is the account."""
import os
from urllib.parse import parse_qs, urlparse

import httpx

URL = os.environ.get("N8N_URL", "http://n8n:5678")
_client = httpx.AsyncClient(base_url=URL, timeout=30)


class N8nError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


class Session:
    """One signed-in browser. n8n may renew the cookie, so new cookies are kept to be sent back."""

    def __init__(self, cookie: str = "", browser_id: str = ""):
        self.cookie, self.browser_id, self.set_cookies = cookie, browser_id, []

    async def call(self, method: str, path: str, data: dict | None = None):
        headers = {"browser-id": self.browser_id} if self.browser_id else {}
        if self.cookie:
            headers["cookie"] = f"n8n-auth={self.cookie}"
        try:
            r = await _client.request(method, "/rest" + path, json=data, headers=headers)
        except httpx.HTTPError:
            raise N8nError(503, "n8n is not answering. Try again in a minute.")
        finally:
            _client.cookies.clear()   # never let one student's cookie end up in another student's request
        for line in r.headers.get_list("set-cookie"):
            if line.startswith("n8n-auth="):
                self.set_cookies.append(line)
                self.cookie = line.split(";", 1)[0].split("=", 1)[1]
        return _result(r)


def _result(r: httpx.Response):
    try:
        body = r.json()
    except ValueError:
        body = {}
    if r.is_error:
        message = body.get("message") if isinstance(body, dict) else ""
        raise N8nError(r.status_code, message or f"n8n answered with error {r.status_code}.")
    return body.get("data", body) if isinstance(body, dict) else body


async def invite(api_key: str, email: str) -> str:
    """Creates an empty account and returns its invitation token. No email is sent."""
    try:
        r = await _client.post("/api/v1/users", json=[{"email": email, "role": "global:member"}],
                               headers={"X-N8N-API-KEY": api_key})
    except httpx.HTTPError:
        raise N8nError(503, "n8n is not answering. Try again in a minute.")
    if r.status_code in (401, 403):
        raise N8nError(503, "Sign-up is not working. Ask the owner to open it again.")
    rows = _result(r)
    row = rows[0] if isinstance(rows, list) and rows else {}
    link = (row.get("user") or {}).get("inviteAcceptUrl") or ""
    token = parse_qs(urlparse(link).query).get("token", [""])[0]
    if not token:
        raise N8nError(409, "This email already has an account. Sign in instead.")
    return token
