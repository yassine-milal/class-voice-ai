"""Loads Whisper (hearing) and Kokoro (speaking), on the graphics card if that works, otherwise on the processor."""
import os
import sys
import sysconfig
import threading
import urllib.request
from pathlib import Path

import numpy as np

MODELS = Path(os.environ.get("GPU_VOICE_MODELS") or Path(__file__).resolve().parent / "models")
KOKORO_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
CPU, CUDA = "CPUExecutionProvider", "CUDAExecutionProvider"


def find_nvidia_libraries():
    """On Windows the CUDA libraries are not found by themselves. Ollama and the nvidia pip packages bring them."""
    if os.name != "nt":
        return
    ollama = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Ollama/lib/ollama/cuda_v12"
    for folder in [ollama, *(Path(sysconfig.get_paths()["purelib"]) / "nvidia").glob("*/bin")]:
        if folder.is_dir() and str(folder) not in os.environ["PATH"]:
            os.environ["PATH"] = f"{folder}{os.pathsep}{os.environ['PATH']}"
            os.add_dll_directory(str(folder))


def model_file(name: str) -> str:
    """Downloads a Kokoro file once."""
    target = MODELS / name
    if not target.is_file():
        MODELS.mkdir(parents=True, exist_ok=True)
        print(f"Downloading {name}", flush=True)
        urllib.request.urlretrieve(KOKORO_URL + name, target.with_suffix(".part"))
        target.with_suffix(".part").rename(target)
    return str(target)


class OnlyTheseLanguages:
    """Whisper guesses between 99 languages, and takes a mumble for Icelandic. This keeps the ones you speak."""

    def __init__(self, model, languages):
        self.model, self.languages = model, languages

    def __getattr__(self, name):
        return getattr(self.model, name)

    def detect_language(self, encoded):
        return [[guess for guess in guesses if guess[0][2:-2] in self.languages] for guesses in self.model.detect_language(encoded)]


class Whisper:
    def __init__(self, name: str, languages: list[str], device: str = "auto"):
        from faster_whisper import WhisperModel
        self.lock, self.languages = threading.Lock(), languages
        for self.device, precision in ([("cuda", "int8_float32")] if device != "cpu" else []) + [("cpu", "int8")]:
            try:
                self.model = WhisperModel(name, device=self.device, compute_type=precision, download_root=str(MODELS))
                list(self.model.transcribe(np.zeros(16000, np.float32), language="en")[0])   # missing libraries only show here
                break
            except Exception as e:
                if self.device == "cpu":
                    raise
                print(f"Whisper cannot use the graphics card: {e}", file=sys.stderr, flush=True)
        self.model.model = OnlyTheseLanguages(self.model.model, languages)


class Voice:
    def __init__(self, device: str = "auto"):
        import onnxruntime
        self.lock, self.device = threading.Lock(), "cpu"   # the part that makes sounds from letters is not thread safe
        if device != "cpu" and CUDA in onnxruntime.get_available_providers():
            try:
                self._load(CUDA)
                self.kokoro.create("Ready.", voice="af_heart")
                self.device = "cuda" if self.session.get_providers()[0] == CUDA else "cpu"
            except Exception as e:
                print(f"Kokoro cannot use the graphics card: {e}", file=sys.stderr, flush=True)
        if self.device == "cpu":
            self._load(CPU)

    def _load(self, provider: str):
        import onnxruntime
        from kokoro_onnx import Kokoro
        options = onnxruntime.SessionOptions()
        options.log_severity_level = 3
        # Normally its memory doubles for a longer sentence and is never given back. It then grows to several GB and
        # pushes the chat model off the card. This way it takes what it needs and gives it back: about 0.5 GB.
        settings = {"arena_extend_strategy": "kSameAsRequested"}
        self.session = onnxruntime.InferenceSession(model_file("kokoro-v1.0.onnx"), options,
                                                    providers=[CPU] if provider == CPU else [(CUDA, settings), CPU])
        if provider == CUDA:
            give_back, run = onnxruntime.RunOptions(), self.session.run
            give_back.add_run_config_entry("memory.enable_memory_arena_shrinkage", "gpu:0")
            self.session.run = lambda names, feed, options=None: run(names, feed, options or give_back)
        self.kokoro = Kokoro.from_session(self.session, model_file("voices-v1.0.bin"))
