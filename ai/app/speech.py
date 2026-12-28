"""Speech to text (Whisper) and text to speech (Kokoro). First on the graphics card, otherwise on the processor."""
import asyncio
import io
import re
import threading
import time
import wave

import av
import httpx
import numpy as np
from faster_whisper import WhisperModel, decode_audio

from . import config

_whisper: WhisperModel | None = None
_gpu = httpx.Client(base_url=config.GPU_VOICE_URL or "http://off", timeout=httpx.Timeout(40, connect=1.5))
_gpu_off_until = 0.0


def _on_gpu(path: str, **body) -> httpx.Response | None:
    """Asks the graphics card first (gpu-voice/server.py). None means: use the processor."""
    global _gpu_off_until
    if not config.GPU_VOICE_URL or time.time() < _gpu_off_until:
        return None
    try:
        r = _gpu.post(path, **body)
        r.raise_for_status()
        return r
    except httpx.HTTPStatusError as e:   # it works, but not with this text or recording
        print(f"The graphics card could not do this one ({e.response.status_code}), using the processor", flush=True)
        return None
    except httpx.HTTPError as e:
        print(f"Voice on the graphics card is not available ({type(e).__name__}), using the processor", flush=True)
        _gpu_off_until = time.time() + 20
        return None


_whisper_lock = threading.Lock()


def load_whisper() -> None:
    global _whisper
    _whisper = WhisperModel(config.WHISPER_MODEL, device="cpu", compute_type="int8", cpu_threads=6)


class TooLong(ValueError):
    pass


def transcribe(audio: bytes) -> str:
    """Returns '' when there is no speech. Whisper's own VAD filter removes silence first,
    because Whisper tends to invent words when it hears only noise."""
    samples = decode_audio(io.BytesIO(audio), sampling_rate=16000)
    if len(samples) > 120 * 16000:   # nobody else is heard while a long one is worked on
        raise TooLong
    done = _on_gpu("/hear", content=samples.astype("<f4").tobytes())
    if done:
        return done.json()["text"]
    with _whisper_lock:
        segments, _ = _whisper.transcribe(
            samples, language="en" if config.WHISPER_MODEL.endswith(".en") else None, vad_filter=True,
            beam_size=3,  # with 1, numbers were sometimes misheard
            condition_on_previous_text=False)
        return " ".join(s.text.strip() for s in segments if s.no_speech_prob < 0.8).strip()


_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2190-\u21FF\u2B00-\u2BFF\uFE0F\u200D]")


def speakable(text: str) -> str:
    """Remove everything that sounds wrong when read aloud."""
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)        # [label](url) -> label
    text = re.sub(r"(https?://|www\.)\S+", " ", text)
    text = _EMOJI.sub("", text)
    text = re.sub(r"(?m)^\s*(#{1,6}|[-*+>]|\d+[.)])\s+", "", text)  # headings, bullets, numbering
    text = re.sub(r"(?<=\d)\s*\*\s*(?=\d)", " times ", text)
    text = re.sub(r"[*_`~|#]+", "", text)
    # "NR-1042" -> "N R 1 0 4 2"
    text = re.sub(r"\b([A-Z]{1,3})-(\d{2,6})\b", lambda m: " ".join(m[1] + m[2]), text)
    text = re.sub(r"€\s?(\d+(?:[.,]\d+)?)", r"\1 euros", text)
    text = re.sub(r"(\d)\s?€", r"\1 euros", text)
    # "134.1 euros" -> "134 euros 10", the way people say prices
    text = re.sub(r"(\d+)[.,](\d{1,2}) euros?\b", lambda m: f"{m[1]} euros" + (f" {int(m[2].ljust(2, '0'))}" if int(m[2]) else ""), text)
    text = re.sub(r"\s*\n+\s*", ". ", text.strip())
    text = re.sub(r"([.!?:,])\s*\.", r"\1", text)
    return re.sub(r"\s{2,}", " ", text).strip()


# ---------- Kokoro ----------
KOKORO_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
KOKORO_LANG = {"a": "en-us", "b": "en-gb", "f": "fr-fr", "e": "es", "i": "it", "p": "pt-br"}  # first letter of a voice
_kokoro = None
_tts_queue = asyncio.Lock()   # first come, first served: the first sentence is always spoken first


def _kokoro_file(name: str) -> str:
    """Downloads the file once into the state volume."""
    target = config.STATE_DIR / "kokoro" / name
    if target.is_file():
        return str(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {name}", flush=True)
    part = target.with_suffix(".part")
    with httpx.stream("GET", KOKORO_URL + name, follow_redirects=True, timeout=60) as r, open(part, "wb") as f:
        r.raise_for_status()
        for block in r.iter_bytes(1 << 20):
            f.write(block)
    part.rename(target)
    return str(target)


def load_kokoro() -> None:
    global _kokoro
    import onnxruntime
    from kokoro_onnx import Kokoro
    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = 6
    session = onnxruntime.InferenceSession(_kokoro_file("kokoro-v1.0.onnx"), options, providers=["CPUExecutionProvider"])
    _kokoro = Kokoro.from_session(session, _kokoro_file("voices-v1.0.bin"))
    _kokoro_wav("Ready.", config.KOKORO_VOICE)   # the first run is slow, so do it now


def voices() -> list[str]:
    return [v for v in _kokoro.get_voices() if v[0] in KOKORO_LANG] if _kokoro else []


def _kokoro_wav(text: str, voice: str, wanted: str = "", speed: float = 1.0) -> bytes:
    """wanted can be an extra voice that only gpu-voice/ has. The processor then uses voice."""
    done = _on_gpu("/speak", json={"text": text, "voice": wanted or voice, "speed": speed})
    if done:
        return done.content
    samples, rate = _kokoro.create(text, voice=voice, speed=speed, lang=KOKORO_LANG[voice[0]])
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
    return buf.getvalue()


def mp3(wav: bytes) -> bytes:
    """Makes a WAV file about six times smaller."""
    with wave.open(io.BytesIO(wav)) as w:
        rate, samples = w.getframerate(), np.frombuffer(w.readframes(w.getnframes()), "<i2")
    out = io.BytesIO()
    with av.open(out, "w", format="mp3") as box:
        stream = box.add_stream("libmp3lame", rate=rate, layout="mono")
        stream.bit_rate = 64_000
        frame = av.AudioFrame.from_ndarray(samples.reshape(1, -1), format="s16", layout="mono")
        frame.sample_rate = rate
        for packet in (*stream.encode(frame), *stream.encode(None)):
            box.mux(packet)
    return out.getvalue()


def silence(seconds: float = 0.2) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(24000)
        w.writeframes(bytes(int(24000 * seconds) * 2))
    return out.getvalue()


async def synthesize(text: str, voice: str = "", speed: float = 1.0) -> bytes:
    """Reads a text aloud and returns a WAV file."""
    text = speakable(text)
    if not re.search(r"\w", text):   # only an emoji or a link: nothing to say
        return silence()
    async with _tts_queue:
        chosen = voice if voice in voices() else config.KOKORO_VOICE
        return await asyncio.to_thread(_kokoro_wav, text, chosen, voice, speed)


def ready() -> bool:
    return bool(_whisper and _kokoro)
