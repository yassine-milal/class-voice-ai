"""Hearing (Whisper large-v3-turbo) and speaking (Kokoro) on the graphics card. Needs about 1.3 GB of video memory.
manage.py starts it. It runs outside Docker, and the AI service uses the processor when it is off.

  POST /hear    16 kHz mono float32 sound  ->  {"text": "..."}
  POST /speak   {"text", "voice", "speed"}  ->  a WAV file
  GET  /stats   how busy this computer is"""
import io
import json
import os
import subprocess
import sys
import threading
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import engine

engine.find_nvidia_libraries()   # before the next imports

import faster_whisper.transcribe as whisper  # noqa: E402
import numpy as np  # noqa: E402
import psutil  # noqa: E402

from voices import BRITISH, FRENCH, change_pitch, extra_voices  # noqa: E402

HOST, PORT = os.environ.get("GPU_VOICE_HOST", "127.0.0.1"), int(os.environ.get("GPU_VOICE_PORT", "8603"))
DEVICE = os.environ.get("GPU_VOICE_DEVICE", "auto")   # cpu = never use the graphics card, for tests
LANGUAGES = os.environ.get("WHISPER_LANGUAGES", "en,fr").split(",")

voice, ears = engine.Voice(DEVICE), engine.Whisper(os.environ.get("WHISPER_GPU_MODEL", "large-v3-turbo"), LANGUAGES, DEVICE)
if DEVICE != "cpu" and "cpu" in (voice.device, ears.device):
    sys.exit("The graphics card cannot be used, so the AI service keeps using the processor.")

# Picking the language and understanding the words both start with the same heavy step (0.5 s). This runs it once.
_encode, _last = ears.model.encode, None


def encode_once(sound):
    global _last   # hear() holds the lock, so there is only one recording at a time
    if _last is None or _last[0].shape != sound.shape or (_last[0] != sound).any(axis=0).sum() > 1:   # the end can differ by one frame
        _last = sound.copy(), _encode(sound)
    return _last[1]


ears.model.encode = encode_once
VOICES = {v for v in voice.kokoro.get_voices() if v[0] in "abf"}
EXTRA = extra_voices(voice.kokoro)


# Whisper always looks at 30 seconds, also when you said three words. 15 seconds takes half the time and gave
# the same words; 10 seconds lost some.
_window, _fit = 3000, whisper.pad_or_trim
whisper.pad_or_trim = lambda sound, length=3000, **more: _fit(sound, _window if length == 3000 else length, **more)


def hear(audio: np.ndarray) -> str:
    global _window
    short = len(audio) <= 12 * 16000
    # An unclear recording is tried again up to five times, and nobody else is heard meanwhile. Short ones get one more try.
    limits = {"temperature": [0.0, 0.4], "max_new_tokens": 120, "without_timestamps": True} if short else {}
    with ears.lock:
        _window = 1500 if short else 3000
        segments, _ = ears.model.transcribe(audio, beam_size=3, vad_filter=True, condition_on_previous_text=False,
                                            language=ears.languages[0] if len(ears.languages) == 1 else None, **limits)
        return " ".join(s.text.strip() for s in segments if s.no_speech_prob < 0.8).strip()


_speaker = ThreadPoolExecutor(1)   # the voice engine prepares itself again in every new thread (0.2 s), so it keeps this one


def speak(text: str, name: str, speed: float = 1.0) -> bytes:
    how = EXTRA.get(name) or {"voice": name if name in VOICES else "af_heart"}
    style, pitch = how["voice"], how.get("pitch", 1.0)
    lang = how.get("lang") or ({"b": BRITISH, "f": FRENCH}.get(style[0], "en-us") if isinstance(style, str) else "en-us")
    with voice.lock:
        samples, rate = _speaker.submit(voice.kokoro.create, text, voice=style, lang=lang,
                                        speed=min(2.0, max(0.5, how.get("speed", 1.0) * speed / pitch))).result()
    if pitch != 1.0:
        samples = change_pitch(samples, pitch)
    if "effect" in how:
        samples = how["effect"](samples)
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
    return out.getvalue()


_stats, _stats_at, _stats_lock = {}, 0.0, threading.Lock()


def stats() -> dict:
    """How busy this computer is right now. Measured at most once per 1.5 seconds, however many people look."""
    global _stats, _stats_at
    with _stats_lock:
        if time.time() - _stats_at < 1.5:
            return _stats
        ram = psutil.virtual_memory()
        out = {"ram": {"used": round((ram.total - ram.available) / 2**30, 1), "total": round(ram.total / 2**30, 1)}, "cpu": round(psutil.cpu_percent())}
        try:
            line = subprocess.run(["nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu",
                                   "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=4,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.splitlines()[0]
            name, load, used, size, heat = [x.strip() for x in line.split(",")]
            out["gpu"] = {"name": name, "load": int(load), "used": round(int(used) / 1024, 1), "total": round(int(size) / 1024, 1), "temperature": int(heat)}
        except (OSError, ValueError, IndexError, subprocess.SubprocessError):
            pass
        _stats, _stats_at = out, time.time()
        return out


class Handler(BaseHTTPRequestHandler):
    def reply(self, status: int, body: bytes, kind: str):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/stats":
            return self.reply(200, json.dumps(stats()).encode(), "application/json")
        self.reply(200, json.dumps({"ok": True, "voices": sorted(VOICES) + list(EXTRA)}).encode(), "application/json")

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        try:
            if self.path == "/hear":     # 16 kHz mono float32
                text = hear(np.frombuffer(body, "<f4"))
                self.reply(200, json.dumps({"text": text}).encode(), "application/json")
            elif self.path == "/speak":
                data = json.loads(body)
                self.reply(200, speak(data["text"], data.get("voice") or "af_heart", float(data.get("speed") or 1)), "audio/wav")
            else:
                self.reply(404, b"{}", "application/json")
        except Exception as e:
            self.reply(500, json.dumps({"error": str(e)[:300]}).encode(), "application/json")

    def log_message(self, *_):
        pass


speak("Ready.", "af_heart")
print(f"Hearing on {ears.device}, speaking on {voice.device}, port {PORT}", flush=True)
ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
