"""Class dashboard: one sign-up for the dashboard and n8n, a ready webhook workflow, and the AI API with a key per student."""
import asyncio
import base64
import binascii
import hashlib
import io
import heapq
import hmac
import itertools
import json
import os
import re
import time
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps
from pydantic import BaseModel, Field

from . import n8n, store, workflow

AI_URL = os.environ.get("AI_URL", "http://gateway:8090").rstrip("/")   # leads to the GPU PC
AI_KEY = os.environ.get("AI_KEY", "")
PUBLIC_URL = os.environ.get("PUBLIC_URL", "http://localhost:5679").rstrip("/")
PER_MINUTE, PER_DAY = int(os.environ.get("PER_MINUTE", "30")), int(os.environ.get("PER_DAY", "1000"))
MAX_BODY, WAIT = 8_000_000, 100   # bytes, seconds in the queue
STATIC = Path(__file__).parent / "static"
CREDENTIAL = "Class AI"

ai = httpx.AsyncClient(base_url=AI_URL, timeout=httpx.Timeout(150, connect=6))


class Line:
    """One at a time, first come first served. Something urgent goes ahead of whoever has waited less than 3 seconds."""

    def __init__(self):
        self.busy, self.waiting, self.number = False, [], itertools.count()

    async def acquire(self, urgent: bool = False):
        if not self.busy:
            self.busy = True
            return
        turn = asyncio.get_running_loop().create_future()
        heapq.heappush(self.waiting, (time.monotonic() + (0 if urgent else 3), next(self.number), turn))
        try:
            await turn
        except asyncio.CancelledError:
            if turn.done() and not turn.cancelled():   # it was just this one's turn
                self.release()
            raise

    def release(self):
        while self.waiting:
            turn = heapq.heappop(self.waiting)[2]
            if not turn.done():
                return turn.set_result(None)
        self.busy = False


_queues = {"chat": Line(), "ears": Line(), "mouth": Line()}
_waiting = 0
_seen = (0.0, "unknown")
_setup: dict[str, asyncio.Lock] = {}
_wrong: dict[str, list[float]] = {}


@asynccontextmanager
async def life(_: FastAPI):
    store.open_db(Path(os.environ.get("STATE_DIR", "/state")) / "class.db")
    yield


app = FastAPI(title="Class dashboard", docs_url=None, redoc_url=None, openapi_url=None, lifespan=life)
page = APIRouter(prefix="/class/api")


class Problem(Exception):
    def __init__(self, status: int, message: str, code: str = "error"):
        self.status, self.message, self.code = status, message, code


@app.exception_handler(Problem)
async def _problem(request: Request, e: Problem):
    # Same error shape as OpenAI on /v1, so n8n and the openai library can read it
    return JSONResponse({"error": {"message": e.message, "type": "api_error", "code": e.code}}, e.status)


@app.exception_handler(n8n.N8nError)
async def _n8n_problem(_: Request, e: n8n.N8nError):
    return JSONResponse({"error": {"message": e.message, "type": "n8n_error", "code": "n8n"}}, e.status)


@app.exception_handler(RequestValidationError)
async def _bad(_: Request, e: RequestValidationError):
    first = e.errors()[0]
    return JSONResponse({"error": {"message": f"{first['loc'][-1]}: {first['msg']}", "type": "api_error", "code": "bad_request"}}, 400)


@app.middleware("http")
async def _headers(request: Request, call_next):
    api = request.url.path.startswith("/v1/")
    # A student's own web page may call the API. The key is in the request itself, so no cookies are involved.
    r = Response(status_code=204) if api and request.method == "OPTIONS" else await call_next(request)
    if api:
        r.headers["Access-Control-Allow-Origin"] = "*"
        r.headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
        r.headers["Access-Control-Allow-Methods"] = "GET, POST"
    if request.url.path.startswith("/class"):
        r.headers["Content-Security-Policy"] = ("default-src 'self'; media-src 'self' blob:; img-src 'self' data:; "
                                                "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["Referrer-Policy"] = "same-origin"
        r.headers["Cross-Origin-Opener-Policy"] = "same-origin-allow-popups"   # like n8n, so the page can find its n8n tab again
        r.headers["Cache-Control"] = "no-store" if "/api/" in request.url.path else "no-cache"
    return r


# ---------- Accounts ----------

def session(request: Request) -> n8n.Session:
    return n8n.Session(request.cookies.get("n8n-auth", ""), request.headers.get("browser-id", "")[:100])


def answer(s: n8n.Session, data) -> JSONResponse:
    r = JSONResponse(data)
    for line in s.set_cookies[-1:]:
        r.headers.append("set-cookie", line)
    return r


async def signed_in(s: n8n.Session) -> dict:
    if not s.cookie:
        raise Problem(401, "Sign in first.", "signed_out")
    try:
        user = await s.call("GET", "/login")
    except n8n.N8nError as e:
        if e.status == 401:
            raise Problem(401, "Sign in first.", "signed_out")
        raise
    if not user or not user.get("id"):
        raise Problem(401, "Sign in first.", "signed_out")
    return user


def is_owner(user: dict) -> bool:
    return user.get("role") == "global:owner"


def person(user: dict) -> dict:
    name = " ".join(x for x in (user.get("firstName"), user.get("lastName")) if x) or user["email"].split("@")[0]
    row = store.student(user["id"]) or store.add(user["id"], user["email"], name)
    if row["name"] != name or row["email"] != user["email"]:
        store.change(user["id"], name=name, email=user["email"])
        row = store.student(user["id"])
    return row


async def ready(s: n8n.Session, user: dict, fresh: bool = False) -> dict:
    """Makes sure the student has an AI key in n8n and a published workflow. Safe to call every time."""
    async with _setup.setdefault(user["id"], asyncio.Lock()):
        row, first = person(user), user.get("firstName") or "my"
        found = None
        if row["workflow"] and not fresh:
            try:
                found = await s.call("GET", f"/workflows/{row['workflow']}")
            except n8n.N8nError as e:
                if e.status not in (403, 404):
                    raise
        if row["workflow"] and not fresh:   # deleted or archived by the student: say so, and let them ask for a new one
            gone = found is None or found.get("isArchived")
            return {"row": row, "workflow": None if gone else workflow.describe(found)}

        credential = row["credential"]
        if credential:
            try:
                await s.call("GET", f"/credentials/{credential}")
            except n8n.N8nError as e:
                if e.status not in (403, 404):
                    raise
                credential = None
        if not credential:
            made = await s.call("POST", "/credentials", {
                "name": CREDENTIAL, "type": "openAiApi",
                "data": {"apiKey": row["key"], "url": workflow.AI, "header": False, "allowedHttpRequestDomains": "all"}})
            credential = made["id"]
            store.change(user["id"], credential=credential)
        made = await s.call("POST", "/workflows", workflow.build(first, credential, CREDENTIAL))
        live = await s.call("POST", f"/workflows/{made['id']}/activate", {"versionId": made["versionId"]})
        store.change(user["id"], workflow=made["id"])
        return {"row": store.student(user["id"]), "workflow": workflow.describe({**made, **(live or {})})}


async def home(s: n8n.Session, user: dict, fresh: bool = False) -> JSONResponse:
    state = await ready(s, user, fresh)
    row = state["row"]
    return answer(s, {"name": row["name"], "email": row["email"], "owner": is_owner(user), "key": row["key"],
                      "blocked": bool(row["blocked"]), "workflow": state["workflow"], "url": PUBLIC_URL,
                      "limits": {"minute": PER_MINUTE, "day": PER_DAY}, "ai": await ai_state(),
                      "requests": store.waiting() if is_owner(user) else 0})


class Ask(BaseModel):
    code: str = Field(max_length=60)
    first: str = Field(min_length=1, max_length=32)
    last: str = Field(min_length=1, max_length=32)
    email: str = Field(max_length=120)


class Join(Ask):
    password: str = Field(max_length=64)


class Token(BaseModel):
    token: str = Field(max_length=60)


class Finish(Token):
    password: str = Field(max_length=64)


class Login(BaseModel):
    email: str = Field(max_length=120)
    password: str = Field(max_length=64)


def is_open() -> bool:
    return store.get("open") == "1" and bool(store.get("n8n_key"))


def allowed(data: Ask, request: Request) -> str:
    """Checks the class code and the email. Returns the clean email."""
    who, now = request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "?"), time.time()
    wrong = [t for t in _wrong.get(who, []) if now - t < 600]
    if len(wrong) >= 40:   # a whole class can share one school address, so this is generous
        raise Problem(429, "Too many wrong class codes. Wait ten minutes.")
    if not hmac.compare_digest(data.code.strip().lower().encode(), store.get("code").encode()):
        _wrong[who] = [*wrong, now]
        raise Problem(403, "This class code is not right. Ask for the newest invitation link.", "code")
    if not is_open():
        raise Problem(403, "Sign-up is closed at the moment. Ask the owner to open it.", "closed")
    email = data.email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise Problem(400, "Check the email address.", "email")
    return email


async def create(first: str, last: str, email: str, password: str, request: Request) -> tuple[n8n.Session, dict]:
    if len(password) < 8 or not re.search(r"\d", password) or not re.search(r"[A-Z]", password):
        raise Problem(400, "The password needs 8 characters or more, with a number and a capital letter.", "password")
    s = session(request)
    s.cookie = ""
    token = await n8n.invite(store.get("n8n_key"), email)
    user = await s.call("POST", "/invitations/accept", {
        "token": token, "firstName": first.strip(), "lastName": last.strip(), "password": password})
    return s, user


@page.get("/door")
async def door():
    return {"open": is_open(), "approve": store.get("approve") == "1"}


@page.post("/join")
async def join(data: Join, request: Request):
    email = allowed(data, request)
    if store.get("approve") == "1":
        raise Problem(403, "Ask to join first. The owner lets people in.", "approve")
    return await home(*await create(data.first, data.last, email, data.password, request))


@page.post("/ask")
async def ask(data: Ask, request: Request):
    """Asking creates nothing in n8n. The account is made after the owner says yes."""
    problem, token = store.ask(data.first.strip(), data.last.strip(), allowed(data, request))
    if problem:
        raise Problem(409, problem)
    return {"token": token}


@page.post("/ask/state")
async def ask_state(data: Token):
    row = store.request(data.token)
    if not row:
        raise Problem(404, "This request is not there any more. Ask again.", "gone")
    return {"state": row["state"], "first": row["first"], "email": row["email"]}


@page.post("/ask/finish")
async def ask_finish(data: Finish, request: Request):
    row = store.request(data.token)
    if not row or row["state"] != "approved":
        raise Problem(403, "The owner has not let you in yet.", "approve")
    s, user = await create(row["first"], row["last"], row["email"], data.password, request)
    store.decide(row["id"], "joined")
    return await home(s, user)


@page.post("/login")
async def login(data: Login, request: Request):
    s = session(request)
    s.cookie = ""
    try:
        user = await s.call("POST", "/login", {"emailOrLdapLoginId": data.email.strip().lower(), "password": data.password})
    except n8n.N8nError as e:
        if e.status == 401:
            raise Problem(401, "The email or the password is not right.", "wrong")
        if e.status == 429:
            raise Problem(429, "Too many tries. Wait a minute.")
        raise
    return await home(s, user)


@page.post("/logout")
async def logout(request: Request):
    s = session(request)
    try:
        await s.call("POST", "/logout")
    except n8n.N8nError:
        pass
    r = JSONResponse({"ok": True})
    r.delete_cookie("n8n-auth", path="/")
    return r


@page.get("/me")
async def me(request: Request):
    s = session(request)
    return await home(s, await signed_in(s))


@page.post("/workflow")
async def new_workflow(request: Request):
    """A fresh copy of the starter workflow. The old one stays in n8n."""
    s = session(request)
    return await home(s, await signed_in(s), fresh=True)


# ---------- Owner ----------

async def owner(request: Request) -> n8n.Session:
    s = session(request)
    if not is_owner(await signed_in(s)):
        raise Problem(403, "Only the owner can do this.")
    return s


class Change(BaseModel):
    open: bool | None = None
    ai: bool | None = None
    approve: bool | None = None
    code: str | None = Field(default=None, max_length=60)


def admin_view() -> dict:
    return {"open": is_open(), "ai": store.get("ai") == "1", "approve": store.get("approve") == "1", "requests": store.requests(),
            "code": store.get("code"), "link": f"{PUBLIC_URL}/class/#join={store.get('code')}", "students": store.listing()}


@page.get("/admin")
async def admin(s: n8n.Session = Depends(owner)):
    return answer(s, admin_view())


@page.post("/admin")
async def admin_change(data: Change, s: n8n.Session = Depends(owner)):
    if data.code is not None:
        code = data.code.strip().lower()
        if not re.fullmatch(r"[a-z0-9-]{6,40}", code):
            raise Problem(400, "Use 6 to 40 letters, numbers or dashes for the class code.")
        store.put("code", code)
    if data.ai is not None:
        store.put("ai", "1" if data.ai else "0")
    if data.approve is not None:
        store.put("approve", "1" if data.approve else "0")
    if data.open is not None:
        if data.open and not store.get("n8n_key"):   # lets the dashboard create accounts, and nothing else
            made = await s.call("POST", "/api-keys", {"label": "Class dashboard sign-up", "scopes": ["user:create"], "expiresAt": None})
            store.put("n8n_key", made["rawApiKey"])
        store.put("open", "1" if data.open else "0")
    return answer(s, admin_view())


class Decision(BaseModel):
    id: int
    let_in: bool


@page.post("/admin/request")
async def admin_request(data: Decision, s: n8n.Session = Depends(owner)):
    store.decide(data.id, "approved" if data.let_in else "refused")
    return answer(s, admin_view())


class Block(BaseModel):
    id: str
    blocked: bool


@page.post("/admin/block")
async def block(data: Block, s: n8n.Session = Depends(owner)):
    store.change(data.id, blocked=int(data.blocked))
    return answer(s, admin_view())


# ---------- The AI ----------

async def ai_state() -> dict:
    """on, paused (by the owner) or off (the GPU PC does not answer), and how many people wait."""
    global _seen
    if store.get("ai") != "1":
        return {"state": "paused", "waiting": _waiting}
    if time.time() - _seen[0] > 5:
        try:
            r = await ai.get("/", timeout=4)
            _seen = (time.time(), "on" if r.is_success and r.json().get("status") == "on" else "off")
        except (httpx.HTTPError, ValueError):
            _seen = (time.time(), "off")
    return {"state": _seen[1], "waiting": _waiting}


@page.get("/ai")
async def ai_status():
    return await ai_state()


def key_owner(request: Request) -> dict:
    row = store.by_key(request.headers.get("authorization", "").removeprefix("Bearer ").strip())
    if not row:
        raise Problem(401, "This API key is not valid.", "invalid_api_key")
    return row


_pc, _pc_at, _pc_lock = {}, 0.0, asyncio.Lock()


@page.get("/pc", dependencies=[Depends(key_owner)])
async def pc():
    """Live numbers of the GPU PC. Everybody who looks shares one measurement."""
    global _pc, _pc_at
    async with _pc_lock:
        if time.time() - _pc_at > 1.5:
            try:
                r = await ai.get("/v1/pc", headers={"authorization": f"Bearer {AI_KEY}"}, timeout=8)
                _pc = r.json() if r.is_success else {}
            except (httpx.HTTPError, ValueError):
                _pc = {}
            _pc_at = time.time()
    return {**_pc, "waiting": _waiting}


def student(request: Request) -> dict:
    row = key_owner(request)
    if row["blocked"]:
        raise Problem(403, "This API key is blocked. Ask the owner.", "blocked")
    if store.get("ai") != "1":
        raise Problem(503, "The owner paused the AI. Try again later.", "api_off")
    problem = store.take(row["id"], PER_MINUTE, PER_DAY)
    if problem:
        raise Problem(429, problem, "rate_limit_exceeded")
    return row


def is_short(body: bytes) -> bool:
    """A short text to read aloud is usually the start of an answer, and somebody is waiting for it in silence."""
    try:
        return len(json.loads(body)["input"]) <= 120
    except (ValueError, KeyError, TypeError):
        return False


PICTURE = 1024   # pixels on the longest side. A phone photo of 4000 pixels keeps the AI busy for 25 seconds, this takes 3.
_pictures = asyncio.Lock()


def smaller(url: str) -> str:
    """Makes one picture of a message small enough. It comes and goes as a data URL."""
    with Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1]))) as picture:
        if max(picture.size) <= PICTURE:
            return url
        if picture.format != "JPEG" and picture.width * picture.height > 25_000_000:
            raise ValueError("too many pixels")
        picture.draft("RGB", (PICTURE, PICTURE))   # reads a big JPEG at a lower size at once, which saves memory
        picture = ImageOps.exif_transpose(picture).convert("RGB")
        picture.thumbnail((PICTURE, PICTURE))
        out = io.BytesIO()
        picture.save(out, "JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()


def small_pictures(body: bytes) -> bytes:
    data = json.loads(body)
    for message in data["messages"]:
        for part in message["content"] if isinstance(message.get("content"), list) else []:
            if part.get("type") == "image_url":
                link = part["image_url"] if isinstance(part["image_url"], dict) else {"url": part["image_url"]}
                if not link["url"].startswith("data:"):
                    raise Problem(400, "Send the picture itself as a data URL, not a link to it. The AI has no internet.", "bad_picture")
                part["image_url"] = {**link, "url": smaller(link["url"])}
    return json.dumps(data).encode()


async def forward(request: Request, path: str, queue: str) -> Response:
    global _waiting
    body = bytearray()
    async for part in request.stream():
        body += part
        if len(body) > MAX_BODY:
            raise Problem(413, "The request is larger than 8 MB.", "too_large")
    if queue == "chat" and b'"image_url"' in body:
        try:
            async with _pictures:
                body = await asyncio.to_thread(small_pictures, bytes(body))
        except (ValueError, KeyError, TypeError, AttributeError, IndexError, OSError, binascii.Error, Image.DecompressionBombError):
            raise Problem(400, "The picture could not be read. Send a JPG or PNG.", "bad_picture")
    lock = _queues[queue]
    _waiting += 1
    try:
        await asyncio.wait_for(lock.acquire(queue == "mouth" and is_short(bytes(body))), WAIT)
    except asyncio.TimeoutError:
        raise Problem(429, "Many classmates are using the AI right now. Try again in a minute.", "busy")
    finally:
        _waiting -= 1
    try:
        r = await ai.post(path, content=bytes(body), headers={
            "authorization": f"Bearer {AI_KEY}", "content-type": request.headers.get("content-type", "application/json")})
    except httpx.TimeoutException:
        raise Problem(504, "The AI took too long to answer.", "timeout")
    except httpx.HTTPError:
        raise Problem(503, "The AI is off at the moment. Ask the owner to turn it on.", "api_off")
    finally:
        lock.release()
    if r.status_code == 401:   # the platform's own key is wrong, not the student's
        raise Problem(503, "The dashboard cannot sign in to the AI. Tell the owner.", "api_off")
    if r.status_code == 502:
        raise Problem(503, "The AI is off at the moment. Ask the owner to turn it on.", "api_off")
    return Response(r.content, r.status_code, media_type=r.headers.get("content-type"))


@app.get("/v1/models")
async def models(_: dict = Depends(student)):
    return {"object": "list", "data": [{"id": "voice-assistant-chat", "object": "model", "created": 0, "owned_by": "class"}]}


@app.post("/v1/chat/completions", dependencies=[Depends(student)])
async def chat(request: Request):
    return await forward(request, "/v1/chat/completions", "chat")


@app.post("/v1/audio/transcriptions", dependencies=[Depends(student)])
async def ears(request: Request):
    return await forward(request, "/v1/audio/transcriptions", "ears")


@app.post("/v1/audio/speech", dependencies=[Depends(student)])
async def mouth(request: Request):
    return await forward(request, "/v1/audio/speech", "mouth")


@app.api_route("/v1/{path:path}", methods=["GET", "POST"], include_in_schema=False)
def unknown(path: str):
    raise Problem(404, f"There is no /v1/{path[:60]} here. The API page lists everything there is.", "not_found")


@app.get("/healthz")
def healthz():
    return {"ok": True}


app.include_router(page)


def versioned() -> str:
    """Cloudflare lets browsers keep scripts for hours. A new version number makes them load the new ones at once."""
    version = hashlib.sha256(b"".join(f.read_bytes() for f in sorted(STATIC.iterdir()))).hexdigest()[:10]
    return re.sub(r'(src|href)="(\w+\.(?:js|css))"', rf'\1="\2?v={version}"', (STATIC / "index.html").read_text(encoding="utf-8"))


INDEX = versioned()


@app.get("/class/", include_in_schema=False)
def index():
    return HTMLResponse(INDEX)


app.mount("/class", StaticFiles(directory=STATIC, html=True), name="class")
