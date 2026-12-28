"""The AI service (port 8602): chat, hearing and speaking in the OpenAI format, so n8n and the openai library work.
It is a gateway, not a direct line to Ollama: it checks the key, applies limits, and fixes the model."""
import asyncio
import json
import re
from contextlib import asynccontextmanager

import httpx
from fastapi import Depends, FastAPI, File, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse, Response, StreamingResponse

from . import config, keys, speech


async def warm_up():
    """Loads everything in the background, so the first question is not slow. Also after Ollama was restarted."""
    await asyncio.to_thread(speech.load_whisper)
    await asyncio.to_thread(speech.load_kokoro)
    print("Hearing and speaking are ready", flush=True)
    while True:
        try:
            async with httpx.AsyncClient(timeout=180) as c:
                (await c.post(f"{config.OLLAMA_URL}/api/generate", json={
                    "model": config.CHAT_MODEL, "keep_alive": "24h", "options": {"num_ctx": config.CHAT_NUM_CTX}})).raise_for_status()
            await asyncio.sleep(240)
        except httpx.HTTPError as e:
            print(f"Ollama is not ready: {type(e).__name__}", flush=True)
            await asyncio.sleep(15)


@asynccontextmanager
async def lifespan(_):
    task = asyncio.create_task(warm_up())
    task.add_done_callback(lambda t: t.cancelled() or (t.exception() and print("Could not load the voices:", t.exception(), flush=True)))
    yield
    task.cancel()


api = FastAPI(title="Class voice AI", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
MAX_BODY = 8_000_000
ALLOWED = {"messages", "tools", "tool_choice", "temperature", "top_p", "stop", "seed", "stream", "stream_options",
           "response_format", "frequency_penalty", "presence_penalty"}
_chat = asyncio.Semaphore(1)   # one answer at a time: two at once would both be slow
_ears = asyncio.Semaphore(1)


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status, self.code, self.message = status, code, message


@api.exception_handler(ApiError)
async def _api_error(_: Request, e: ApiError):
    return JSONResponse({"error": {"message": e.message, "type": "api_error", "code": e.code}}, e.status)


@api.exception_handler(RequestValidationError)
async def _bad_request(_: Request, e: RequestValidationError):
    first = e.errors()[0]
    return JSONResponse({"error": {"message": f"{'.'.join(map(str, first['loc']))}: {first['msg']}",
                                   "type": "api_error", "code": "bad_request"}}, 400)


def known(request: Request) -> str:
    if not keys.enabled():
        raise ApiError(503, "api_off", "The API is switched off at the moment. Ask the owner to turn it on.")
    name = keys.owner_of(request.headers.get("authorization", "").removeprefix("Bearer ").strip())
    if not name:
        raise ApiError(401, "invalid_api_key", "This API key is not valid.")
    if int(request.headers.get("content-length") or 0) > MAX_BODY:
        raise ApiError(413, "too_large", "The request is larger than 8 MB.")
    problem = keys.take(name)
    if problem:
        raise ApiError(429, "rate_limit_exceeded", problem)
    return name


async def _json(request: Request) -> dict:
    body = bytearray()
    async for part in request.stream():   # also stops senders that lie about the size
        body += part
        if len(body) > MAX_BODY:
            raise ApiError(413, "too_large", "The request is larger than 8 MB.")
    try:
        data = json.loads(body)
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise ApiError(400, "bad_request", "Send a JSON object.")
    return data


def _loaded():
    if not speech.ready():
        raise ApiError(503, "starting", "The voices are still loading. Try again in a minute.")


async def _wait_turn(lock: asyncio.Semaphore):
    try:
        await asyncio.wait_for(lock.acquire(), 45)
    except asyncio.TimeoutError:
        raise ApiError(429, "busy", "Other people are using the model right now. Try again in a minute.")


@api.get("/")
async def hello():
    """Off also means that Ollama does not answer, because then nobody gets an answer."""
    on = keys.enabled() and bool(await _ask(f"{config.OLLAMA_URL}/api/version"))
    return {"service": "Class voice AI", "status": "on" if on else "off", "voices": "ready" if speech.ready() else "loading"}


async def _ask(url: str) -> dict:
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(3, connect=1.5)) as c:
            r = await c.get(url)
            return r.json() if r.is_success else {}
    except (httpx.HTTPError, ValueError):
        return {}


def dashboard_only(request: Request):
    if keys.owner_of(request.headers.get("authorization", "").removeprefix("Bearer ").strip()) != "platform":
        raise ApiError(401, "invalid_api_key", "This API key is not valid.")


@api.get("/v1/pc", dependencies=[Depends(dashboard_only)])
async def pc():
    """How busy this PC is and which models are loaded. Only for the class dashboard, and not counted as a request."""
    stats, loaded = await asyncio.gather(
        _ask(f"{config.GPU_VOICE_URL}/stats") if config.GPU_VOICE_URL else asyncio.sleep(0, {}), _ask(f"{config.OLLAMA_URL}/api/ps"))
    known_models = {config.CHAT_MODEL: ("Qwen3-VL 4B", "Writes the answers and reads images")}
    models = []
    for m in loaded.get("models", []):
        name, job = known_models.get(m["name"].removesuffix(":latest"), (m["name"], "Something else on this PC"))
        models.append({"name": name, "job": job, "gpu": m.get("size_vram", 0) > m["size"] / 2, "gb": round(m["size"] / 2**30, 1)})
    fast = bool(stats)
    models.append({"name": "Whisper large-v3-turbo" if fast else f"Whisper {config.WHISPER_MODEL}", "job": "Turns voice into text", "gpu": fast, "gb": 0.8 if fast else None})
    models.append({"name": "Kokoro 82M", "job": "Turns text into voice", "gpu": fast, "gb": 0.5 if fast else None})
    return {**stats, "models": models}


@api.get("/v1/models", dependencies=[Depends(known)])
def models():
    return {"object": "list", "data": [{"id": m, "object": "model", "created": 0, "owned_by": "homelab"}
                                       for m in (config.CHAT_MODEL,)]}


def end_well(answer: bytes) -> bytes:
    """An answer that reached the maximum length stops in the middle of a sentence. This ends it after the last full one."""
    try:
        data = json.loads(answer)
        for choice in data["choices"]:
            text = choice["message"].get("content") or ""
            ends = [m.end() for m in re.finditer(r"(?:(?<!\d)\.|[!?\u2026\u061f])(?=\s)", text)]   # "3." is the start of a list line
            if choice.get("finish_reason") == "length" and ends and ends[-1] > len(text) / 3:
                choice["message"]["content"] = text[:ends[-1]]
        return json.dumps(data).encode()
    except (ValueError, KeyError, TypeError, AttributeError):
        return answer


@api.post("/v1/chat/completions", dependencies=[Depends(known)])
async def chat(request: Request):
    data = await _json(request)
    if not isinstance(data.get("messages"), list) or not data["messages"]:
        raise ApiError(400, "bad_request", "messages must be a list with at least one message.")
    asked = data.get("max_completion_tokens") or data.get("max_tokens") or config.MAX_TOKENS
    body = {k: v for k, v in data.items() if k in ALLOWED}
    # Always our own loaded model, whatever name was sent: loading another one would push it out of the GPU.
    body |= {"model": config.CHAT_MODEL,
             "max_tokens": max(1, min(int(asked) if isinstance(asked, (int, float)) else 1, config.MAX_TOKENS))}
    await _wait_turn(_chat)
    client, done = httpx.AsyncClient(timeout=httpx.Timeout(120, connect=4)), False

    async def finish():
        nonlocal done
        if not done:
            done = True
            timer.cancel()
            _chat.release()
            await client.aclose()
    # Safety net: if somebody disconnects at a moment when nothing else cleans up, the lock still opens.
    timer = asyncio.get_running_loop().call_later(180, lambda: asyncio.ensure_future(finish()))
    try:
        r = await client.send(client.build_request("POST", f"{config.OLLAMA_URL}/v1/chat/completions", json=body), stream=True)
        if not body.get("stream") or r.status_code != 200:
            answer = Response(end_well(await r.aread()), r.status_code, media_type="application/json")
            await finish()
            return answer
    except BaseException as e:
        await finish()
        if isinstance(e, httpx.TimeoutException):
            raise ApiError(504, "timeout", "The model took too long to answer.")
        if isinstance(e, httpx.HTTPError):
            raise ApiError(503, "model_down", "The model is not running at the moment.")
        raise

    async def relay():
        try:
            async for part in r.aiter_raw():
                yield part
        finally:
            await finish()
    return StreamingResponse(relay(), media_type="text/event-stream")


@api.post("/v1/audio/transcriptions", dependencies=[Depends(known)])
async def transcriptions(file: UploadFile = File(), response_format: str = Form("json")):
    audio = await file.read(MAX_BODY + 1)
    if len(audio) > MAX_BODY:
        raise ApiError(413, "too_large", "The audio file is larger than 8 MB.")
    _loaded()
    await _wait_turn(_ears)
    try:
        text = await asyncio.to_thread(speech.transcribe, audio)
    except speech.TooLong:
        raise ApiError(400, "too_long", "The recording is longer than 2 minutes. Send a shorter one.")
    except Exception:
        raise ApiError(400, "bad_audio", "The audio could not be read. Use WAV, MP3, WebM or M4A.")
    finally:
        _ears.release()
    return PlainTextResponse(text) if response_format == "text" else {"text": text}


@api.post("/v1/audio/speech", dependencies=[Depends(known)])
async def text_to_speech(request: Request):
    data = await _json(request)
    text = data.get("input")
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 2000:
        raise ApiError(400, "bad_request", "input must be a text of 1 to 2000 characters.")
    if len(re.findall(r"[\u0600-\u06ff]", text)) > len(text) * 0.3:   # it would spell every letter, for up to a minute
        raise ApiError(400, "language", "The voice can't read Arabic. Tell your assistant to always answer in English.")
    try:
        speed = min(1.5, max(0.7, float(data.get("speed") or 1.15)))   # a little quicker than a reading voice
    except (TypeError, ValueError):
        raise ApiError(400, "bad_request", "speed must be a number from 0.7 to 1.5.")
    _loaded()
    audio = await speech.synthesize(text, str(data.get("voice") or ""), speed)
    if data.get("response_format") == "wav":
        return Response(audio, media_type="audio/wav")
    return Response(await asyncio.to_thread(speech.mp3, audio), media_type="audio/mpeg")   # about 6x smaller, so it arrives sooner
