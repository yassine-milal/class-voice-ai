"""Installs and runs everything. Needs Python 3.10+, Docker and Ollama, no extra packages.

  python manage.py setup               the whole class platform on this computer
  python manage.py setup --ai-only     only the AI, when the platform runs on another server
  python manage.py gpu-voice           install hearing and speaking on an NVIDIA card (optional, much faster)
  python manage.py on                  start
  python manage.py on --tailscale      start, and let your server reach the AI over Tailscale (private, not public)
  python manage.py off                 stop. Accounts and workflows are kept.
  python manage.py status              what is running, and who used it
  python manage.py key add NAME        an API key for somebody (shown once)
  python manage.py key remove NAME"""
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
AI, PLATFORM, VOICE = ROOT / "ai", ROOT / "platform", ROOT / "gpu-voice"
WINDOWS = os.name == "nt"
VOICE_PYTHON = VOICE / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")
PID = VOICE / "server.pid"


def run(*command, cwd=ROOT, check=True, show=False) -> str:
    try:
        r = subprocess.run([str(c) for c in command], cwd=cwd, capture_output=not show, text=True, encoding="utf-8")
    except FileNotFoundError:
        sys.exit(f"{command[0]} is not installed, or this window does not know it yet.")
    if check and r.returncode:
        sys.exit(((r.stderr or r.stdout or "").strip() or f"{command[0]} failed")[-800:])
    return ((r.stdout or "") + (r.stderr or "")).strip()


def answers(url: str) -> dict | None:
    """The JSON behind an address, {} for anything else, None if nobody answers."""
    try:
        body = urllib.request.urlopen(url, timeout=5).read()
    except urllib.error.HTTPError as e:
        return None if e.code >= 500 else {}
    except OSError:
        return None
    try:
        return json.loads(body)
    except ValueError:
        return {}


def wait(what: str, ready, minutes: int):
    print(f"Waiting for {what}", end="", flush=True)
    end = time.time() + minutes * 60
    while not ready():
        if time.time() > end:
            sys.exit(f"\n{what} did not start. Look at: docker compose logs (in the folder ai or platform)")
        print(".", end="", flush=True)
        time.sleep(3)
    print(" ready")


# ---------- Settings ----------

def settings(folder: Path) -> dict:
    path = folder / ".env"
    if not path.exists():
        return {}
    lines = path.read_text(encoding="utf-8").splitlines()
    return dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))


def fill(folder: Path, **values) -> dict:
    """Makes .env from .env.example if needed, and fills in what is still empty."""
    path = folder / ".env"
    if not path.exists():
        shutil.copy(folder / ".env.example", path)
        if not WINDOWS:
            path.chmod(0o600)
    text = path.read_text(encoding="utf-8")
    for name, value in values.items():
        text = re.sub(rf"(?m)^{name}=[ \t]*$", lambda _: f"{name}={value}", text)
    path.write_text(text, encoding="utf-8", newline="\n")
    return settings(folder)


def ai_url() -> str:
    return "http://127.0.0.1:" + settings(AI).get("API_PORT", "8602")


def keys(*args, check=True) -> str:
    return run("docker", "compose", "exec", "-T", "ai", "python", "-m", "app.keys", *args, cwd=AI, check=check)


# ---------- Hearing and speaking on the graphics card ----------

def voice_url() -> str:
    port = re.search(r":(\d+)$", settings(AI).get("GPU_VOICE_URL", ""))
    return f"http://127.0.0.1:{port[1]}" if port else ""


def voice_on() -> bool:
    url = voice_url()
    if not url or not VOICE_PYTHON.exists():
        return False
    if answers(url) is None:
        with open(VOICE / "server.log", "w") as log:
            hidden = {"creationflags": subprocess.CREATE_NO_WINDOW} if WINDOWS else {"start_new_session": True}
            p = subprocess.Popen([VOICE_PYTHON, VOICE / "server.py"], stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                                 env={**os.environ, "GPU_VOICE_PORT": url.rsplit(":", 1)[1]}, **hidden)
        PID.write_text(str(p.pid))
        for _ in range(300):   # the first time it downloads 2 GB
            if answers(url) is not None or p.poll() is not None:
                break
            time.sleep(2)
    return answers(url) is not None


def voice_off():
    if PID.exists():   # only the one that this script started
        if WINDOWS:
            subprocess.run(["taskkill", "/PID", PID.read_text(), "/T", "/F"], capture_output=True)
        else:
            try:
                os.kill(int(PID.read_text()), signal.SIGTERM)
            except OSError:
                pass
        PID.unlink()


def install_voice():
    if not shutil.which("nvidia-smi"):
        sys.exit("No NVIDIA card found. You don't need this: hearing and speaking also work on the processor.")
    if not VOICE_PYTHON.exists():
        run(sys.executable, "-m", "venv", VOICE / ".venv")
    print("Installing, this takes a few minutes")
    run(VOICE_PYTHON, "-m", "pip", "install", "-q", "-r", VOICE / "requirements.txt", show=True)
    # faster-whisper also brings the package for the processor, and the two get in each other's way
    run(VOICE_PYTHON, "-m", "pip", "uninstall", "-q", "-y", "onnxruntime", show=True)
    run(VOICE_PYTHON, "-m", "pip", "install", "-q", "--force-reinstall", "--no-deps",
        next(x for x in (VOICE / "requirements.txt").read_text().split() if x.startswith("onnxruntime-gpu")), show=True)
    print("Starting it. The first time it downloads the models, about 2 GB.")
    print("Hearing and speaking now use the graphics card." if voice_on() else f"It did not start. Look at {VOICE / 'server.log'}")


# ---------- Commands ----------

def make_chat_model(env: dict):
    """The same model file with a fixed context size, so Ollama never has to load it twice."""
    if answers(env["OLLAMA_URL"].replace("host.docker.internal", "127.0.0.1") + "/api/version") is None:
        sys.exit("Ollama does not answer. Start it (https://ollama.com) and try again.")
    models = run("ollama", "list")
    if env["CHAT_MODEL"] in models:
        return
    if env["BASE_MODEL"] not in models:
        print(f"Downloading {env['BASE_MODEL']}, about 3 GB")
        run("ollama", "pull", env["BASE_MODEL"], show=True)
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "Modelfile").write_text(f"FROM {env['BASE_MODEL']}\nPARAMETER num_ctx {env['CHAT_NUM_CTX']}\n")
        run("ollama", "create", env["CHAT_MODEL"], "-f", Path(folder) / "Modelfile")


def start_ai():
    run("docker", "compose", "up", "-d", "--build", cwd=AI)
    wait("the AI service (the first time it downloads about 700 MB)", lambda: (answers(ai_url()) or {}).get("voices") == "ready", 20)


def start_platform():
    env = settings(PLATFORM)
    run("docker", "compose", "up", "-d", "--build", cwd=PLATFORM)
    local = f"http://127.0.0.1:{env.get('PORT', '5679')}"
    wait("n8n and the dashboard", lambda: answers(local + "/rest/login") is not None and answers(local + "/class/") is not None, 5)


def setup(ai_only: bool):
    run("docker", "info")
    env = fill(AI)
    make_chat_model(env)
    start_ai()
    if ai_only:
        keys("on")
        return print(f"\nThe AI is on. Now make a key for your server and put it in platform/.env there, as AI_KEY:\n"
                     f"  python manage.py key add platform\n  python manage.py on --tailscale")
    if not settings(PLATFORM).get("AI_KEY"):
        keys("remove", "platform", check=False)
        fill(PLATFORM, AI_KEY=keys("add", "platform"), N8N_ENCRYPTION_KEY=secrets.token_hex(24))
    keys("on")
    start_platform()
    url = settings(PLATFORM)["PUBLIC_URL"]
    print(f"\nReady.\n  1. Open {url}/setup and create your own account. This first account is the owner.\n"
          f"  2. Open {url}/class/ and sign in with it.\n  3. Click Class, then Open sign-up, and send the link to your class.")


def on(tailscale: bool):
    start_ai()
    print("Voices: on the graphics card" if voice_on() else "Voices: on the processor")
    keys("on")
    if tailscale:
        port = settings(AI).get("API_PORT", "8602")
        run("tailscale", "serve", "--bg", "--https=8443", f"http://127.0.0.1:{port}")
        name = json.loads(run("tailscale", "status", "--json"))["Self"]["DNSName"].rstrip(".")
        print(f"Your server reaches the AI at https://{name}:8443 (only inside your Tailscale network)")
    if settings(PLATFORM).get("AI_KEY"):
        start_platform()
        print(f"The class platform is on: {settings(PLATFORM)['PUBLIC_URL']}/class/")


def off():
    keys("off", check=False)
    voice_off()
    for folder in (PLATFORM, AI):
        if settings(folder):
            run("docker", "compose", "stop", cwd=folder)
    print("Everything is off. Accounts and workflows are kept.")


def status():
    ai = answers(ai_url()) if settings(AI) else None
    print(f"AI:             {ai['status'] if ai else 'off'}\nGraphics card:  {'on' if voice_url() and answers(voice_url()) is not None else 'off'} (hearing and speaking)")
    if settings(PLATFORM).get("AI_KEY"):
        up = answers(f"http://127.0.0.1:{settings(PLATFORM).get('PORT', '5679')}/class/") is not None
        print(f"Class platform: {'on, ' + settings(PLATFORM)['PUBLIC_URL'] + '/class/' if up else 'off'}")
    if ai:
        print("\n" + keys("list"))


def main():
    command, *more = sys.argv[1:] or [""]
    if command == "setup":
        setup("--ai-only" in more)
    elif command == "gpu-voice":
        install_voice()
    elif command == "on":
        on("--tailscale" in more)
    elif command == "off":
        off()
    elif command == "status":
        status()
    elif command == "key" and len(more) == 2 and more[0] in ("add", "remove") and re.fullmatch(r"[\w .-]{1,40}", more[1]):
        print(keys(*more))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
