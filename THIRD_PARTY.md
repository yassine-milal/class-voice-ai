# What this project uses from others

The GPL-3.0 licence in `LICENSE` covers the code in this repository, not the parts below.

**In this repository**

| Part | From | Licence |
|---|---|---|
| `platform/dashboard/app/static/najma.woff2` | Najma 212 font | SIL Open Font License, see `najma-OFL.txt` beside it |
| `gpu-voice/voices/nicole-*.bin` | [kokoro-evovoice-voices](https://huggingface.co/dynafire/kokoro-evovoice-voices) by dynafire | Apache 2.0 |

The recipes of five voice mixes in `gpu-voice/voices.py` follow [OfflineTTS](https://offlinetts.com/voice-maker/packs/). The screenshots show n8n.

**Downloaded when you install it**

| Part | What for |
|---|---|
| [n8n](https://github.com/n8n-io/n8n) | The workflows. It has its own licence, the Sustainable Use License: read it before you offer this to paying customers. |
| [Ollama](https://github.com/ollama/ollama) with Qwen3-VL 4B | Writes the answers |
| [Whisper](https://github.com/openai/whisper), through [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | Turns voice into text |
| [Kokoro 82M](https://huggingface.co/hexgrad/Kokoro-82M), through [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx) | Turns text into voice |
| [Caddy](https://github.com/caddyserver/caddy), [FastAPI](https://github.com/fastapi/fastapi), [Pillow](https://github.com/python-pillow/Pillow), [PyAV](https://github.com/PyAV-Org/PyAV) | The web parts, pictures and sound files |
