# Class voice AI

A whole class builds voice assistants in [n8n](https://n8n.io), and all the AI runs on **one** computer. Students need a browser and a microphone. No graphics card, no installation, no paid AI service.

## Why I made this

My class got an assignment: build an AI that you can talk to. Many students couldn't do it, for two reasons:

1. **You need experience with computers.** Before you hear a single word, you have to install Docker, inference engines and models, and connect them all with keys and ports.
2. **You need a good PC.** These models are slow on a normal laptop without a graphics card.

So I put all of that on one computer. The students open a website and start with the part that the assignment is really about: building their own assistant.

![The Talk page: press the button, ask something, and hear the answer](docs/images/talk.jpg)

**Every student gets**

- their own n8n account with a voice assistant that already works, to change into their own idea
- a page to talk to it: hands-free, and you can interrupt it
- an AI key and an API in the OpenAI format, with examples to copy
- a guide with pictures

**You get**

- one link to invite the class, and you decide who gets in
- a limit per student and one fair line, so nobody can block the others
- a page that shows how busy the computer is

## Install

You need [Docker](https://docs.docker.com/get-docker/), [Ollama](https://ollama.com) and Python 3.10 or newer. A graphics card with 8 GB makes it fast. Then:

```
git clone https://github.com/yassine-milal/class-voice-ai
cd class-voice-ai
python manage.py setup
```

It downloads about 4 GB the first time, and then tells you which page to open. With an NVIDIA card, also run `python manage.py gpu-voice`, which makes hearing and speaking much faster and adds 25 extra voices.

[**Installation guide**](docs/install.md): a server for the real class, HTTPS, backups, and what to do after a restart.

## Tutorial for students

[English](docs/tutorial.md) · [Français](docs/tutoriel.fr.md)

Five steps with pictures, from joining to talking to your own assistant.

## How it works

```
browser ──> gateway ──> dashboard   Talk, API, guide, sign-up, one key and one limit per student
                   └──> n8n         every student's own workflow, with two webhooks:

   your voice ──> input webhook ──> Ears ──> Question ──> Brain ──> the answer as text
   the answer ──> output webhook ──> Mouth ──> the answer as sound

n8n ──> dashboard (one fair line) ──> AI service ──> Ollama    Qwen3-VL 4B writes the answer
                                               ├──> Whisper   voice to text
                                               └──> Kokoro    text to voice
```

**Which inference engine runs which model.** An inference engine is the program that runs a trained model:

| Job | Model | Inference engine |
|---|---|---|
| Voice to text | Whisper large-v3-turbo | [faster-whisper](https://github.com/SYSTRAN/faster-whisper), which uses [CTranslate2](https://github.com/OpenNMT/CTranslate2) |
| Writing the answer | Qwen3-VL 4B | [Ollama](https://github.com/ollama/ollama), which uses [GGML](https://github.com/ggml-org/ggml), the library behind llama.cpp |
| Text to voice | Kokoro 82M | [ONNX Runtime](https://github.com/microsoft/onnxruntime) |
| Cutting out the silence | Silero VAD | ONNX Runtime |

All of them use CUDA on an NVIDIA card, except the last one, which is tiny and runs on the processor. How each model works inside is in [how each model runs](docs/models.md).

**The folders**

| Folder | What is in it |
|---|---|
| [`manage.py`](manage.py) | Installs, starts and stops everything |
| [`platform/`](platform) | The dashboard, n8n and the gateway. Can run on a small server. |
| [`ai/`](ai) | The AI service. Runs on the computer with Ollama. |
| [`gpu-voice/`](gpu-voice) | Hearing and speaking on an NVIDIA card (optional) |
| [`docs/`](docs) | Installation, tutorial, how it works, how the models run |
| [`tests/`](tests) | Tests that use it like a student |

More about why it is built this way: [how it works](docs/how-it-works.md).

## How fast, and for how many

Measured on a Quadro P4000 (8 GB, from 2017) with short answers: the first words came **2 to 3 seconds** after a question. The AI answers one person at a time, so people wait when many ask together. Eight typed questions at the same moment all had their answer within 7 seconds.

It has not been tested with a full class talking at once.

## What it can't do

- **Workflows have no internet.** Students can use the AI, tables, code and webhooks, but not Gmail or Google Sheets. That keeps a shared n8n safe.
- **The model is small.** With 4 billion parameters it sometimes invents facts. Good instructions and tools help.
- **It speaks English and French.** It can't read Arabic aloud.
- **In a loud room,** hands-free can take a neighbour's voice for yours. Turn it off there.
- **Installed and tested on Windows 11** with Docker Desktop, and with the platform on Ubuntu. Other systems may need small changes, see the installation guide.

## Tests

```
node tests/noise.js                 hands-free in a noisy room, needs nothing else
python tests/platform_test.py       sign-up, workflows, limits, sleep mode (only on a test copy)
cd tests && npm install && node conversation.js
```

## Made with AI help

Most of the code and the documentation was written with an AI assistant. The idea, the decisions and the real use in a class are mine. Read the code before you rely on it, as with any project.

## Licence

[GPL-3.0](LICENSE): you may use, change and share this. If you share your changed version, it must stay open under the same licence. Copyright (C) 2026 yassine-milal.

The font, two voices, n8n and the AI models have their own licences: see [THIRD_PARTY.md](THIRD_PARTY.md).
