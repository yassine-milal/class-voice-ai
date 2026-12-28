# How each model runs

**Inference** means: using a model that is already trained. You give it something, it calculates, and it gives something back. Nothing is learned and nothing is saved. Your question does not change the model.

The program that does the calculating is the **inference engine**. The model is only a big file of numbers, a bit like a song on a disc, and the engine is the player. Different models need different players, so there are three here.

One spoken question uses three models, one after another:

```
your voice ──> Whisper ──> text ──> Qwen3-VL ──> text ──> Kokoro ──> a voice
               (hears)              (thinks)              (speaks)
```

| | Whisper large-v3-turbo | Qwen3-VL 4B | Kokoro 82M |
|---|---|---|---|
| Job | Voice to text | Text (or a picture) to text | Text to voice |
| Size | 809 million numbers | 4 billion numbers | 82 million numbers |
| Inference engine | CTranslate2, through faster-whisper | Ollama, which uses GGML (from llama.cpp) | ONNX Runtime |
| Video memory | about 0.8 GB | about 3.3 GB | about 0.5 GB |
| Time for a short question | about 0.3 s | about 1 s | about 0.5 s |

Measured on a Quadro P4000. The "numbers" are the parameters: what the model learned in training.

**Why these engines?**

- **CTranslate2** is made for models like Whisper. It is faster than the original program and needs less memory.
- **Ollama** is the easiest way to run a chat model. It downloads it, keeps it loaded and speaks the OpenAI format.
- **ONNX Runtime** runs models from many different makers, and Kokoro is available in its format.

They share the graphics card through **CUDA**, NVIDIA's software for calculating on it.

## 1. Whisper: from voice to text

**In:** a recording. **Out:** `What time do you open?`

1. A small helper model (Silero, on ONNX Runtime) cuts out the silence. Whisper invents words when it hears nothing, so this matters.
2. The sound becomes a **picture of the sound**: time from left to right, low to high tones from bottom to top.
3. The first half of the model, the *encoder*, looks at the whole picture once.
4. The second half, the *decoder*, writes the text piece by piece. For each piece it looks back at the picture and at what it already wrote. It keeps the 3 best versions in mind and picks the best one at the end.

Without a language setting, it first guesses English or French from the same picture.

## 2. Qwen3-VL: from question to answer

**In:** the instructions from Brain, the conversation, and the question. **Out:** `We open at 7 am.`

1. The text is cut into **tokens**, which are words or parts of words. 25 words are about 37 tokens.
2. The model reads all tokens at once and calculates one thing: **which token probably comes next?**
3. It picks one, adds it to the text, and asks itself the same question again. And again, until the answer is finished or 250 tokens long.

So it writes one token at a time, about 38 per second here. That is why a short answer is a fast answer.

- **Temperature** decides how it picks. Low: almost always the most likely token, so steady answers. High: sometimes a less likely one, so more surprising answers. The starter uses 0.2.
- **Context** is how much it can see at once: 4096 tokens here, for instructions, conversation and answer together. What does not fit is cut off, and the model never saw it.
- **A tool** works the same way. Instead of an answer, the model writes "call `get_order` with 1043". n8n does that, adds the result to the text, and the model goes on writing.
- **A picture** is cut into small squares, and each square becomes a token. After that it is the same as text.

It does not look facts up. It continues the text in a likely way, and so it can say something wrong very confidently.

## 3. Kokoro: from text to voice

**In:** a sentence and the name of a voice. **Out:** a sound.

1. Emoji, links and signs such as `*` are removed.
2. The words become **sounds of speech**. "Knight" becomes `naɪt`, because that is how you say it.
3. The model gets those sounds and a **voice**: a small file of numbers that describes how somebody sounds.
4. It makes the whole sentence at once, 24,000 values per second of sound. It does not work piece by piece like the other two.

Because a voice is only a list of numbers, you can mix voices. `warm-flame` is 60% of one voice and 40% of another. Robot and Ghost are a normal voice with an effect on top.

## Why it fits on one card with 8 GB

- **Smaller numbers.** A model normally stores each number in 16 bits. Qwen3-VL uses about 4 here (*Q4_K_M*), and Whisper 8. That takes a quarter or half of the memory, and the answers are almost as good.
- **The models stay loaded.** Loading takes seconds, answering takes less.
- **One at a time.** Each model works on one request, and the others wait in line.

## Without a graphics card

Everything still works on the processor, only slower. Whisper is then a smaller model, `distil-small.en`, that hears only English, and Kokoro has only its own voices. The chat model is the slowest part without a card.

The code: [`gpu-voice/engine.py`](../gpu-voice/engine.py) loads Whisper and Kokoro, [`gpu-voice/server.py`](../gpu-voice/server.py) uses them, and [`ai/app/main.py`](../ai/app/main.py) talks to Ollama.
