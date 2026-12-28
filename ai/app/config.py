"""All settings. They come from ai/.env, and every one has a normal value."""
import os
from pathlib import Path

STATE_DIR = Path(os.environ.get("STATE_DIR", "/state"))

# The chat model runs in Ollama, outside Docker
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://host.docker.internal:11434").rstrip("/")
CHAT_MODEL = os.environ.get("CHAT_MODEL", "voice-assistant-chat")
CHAT_NUM_CTX = int(os.environ.get("CHAT_NUM_CTX", "4096"))
MAX_TOKENS = int(os.environ.get("MAX_TOKENS", "250"))   # the longest answer

# Hearing and speaking. gpu-voice/ does it on the graphics card. Without it, the processor does the work.
GPU_VOICE_URL = os.environ.get("GPU_VOICE_URL", "").rstrip("/")
WHISPER_MODEL = os.environ.get("WHISPER_MODEL", "distil-small.en")   # .en = English only, "small" = many languages
KOKORO_VOICE = os.environ.get("KOKORO_VOICE", "af_heart")

# Requests per key. The platform's own key serves the whole class; the dashboard has a limit per student.
PER_MINUTE = int(os.environ.get("PER_MINUTE", "20"))
PER_DAY = int(os.environ.get("PER_DAY", "500"))
PLATFORM_PER_MINUTE = int(os.environ.get("PLATFORM_PER_MINUTE", "400"))
PLATFORM_PER_DAY = int(os.environ.get("PLATFORM_PER_DAY", "20000"))
