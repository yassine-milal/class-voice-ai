# How it works

What the models do inside is in [how each model runs](models.md).

## From speaking to hearing the answer

1. **The page listens.** The browser measures how loud the microphone is, every 20 milliseconds. Three times louder than the background is speech. After 0.6 seconds of silence, the recording is finished.
2. **The recording goes to the student's input webhook** in n8n, together with `sessionId`.
3. **Ears** sends it to the AI service. Whisper turns it into text.
4. **Brain**, an n8n AI Agent, sends the student's instructions and the question to the chat model, and gets the answer.
5. The answer goes back to the page as text, and appears.
6. The page cuts it into pieces. The first piece is a short sentence, and goes to the **output webhook**. **Mouth** sends it to Kokoro, which makes the sound.
7. The first piece plays while the next one is being made. If the student starts talking, it stops and listens.

Two webhooks instead of one, because then every step is visible and students can explain it. It costs about half a second.

## One fair line

The dashboard is the only door to the AI. It checks the student's key, counts the requests, and lets one request of each kind through at a time: hearing, answering, speaking. Two answers at once would both be slow. Short texts to read aloud go first, because somebody is waiting in silence for them.

## Hands-free in a noisy room

This was the hardest part. What helped:

- The page learns the noise of the room: if even the quietest moment of two seconds is loud, that is the room.
- While it thinks or speaks, only a voice at least half as loud as your own last sentence interrupts it.
- If you go on talking while it thinks, both parts become one question. That happens at most three times, so there is always an answer.

`tests/noise.js` checks all of this with a fake microphone.

## Small things that made it faster

| What | Why |
|---|---|
| Whisper looks at 15 seconds instead of 30 | Half the time for a short question, with the same words in our tests |
| The first piece of an answer is one short sentence | You hear something while the rest is being made |
| MP3 instead of WAV | About six times smaller |
| Photos are made smaller, 1024 pixels at most | A phone photo kept the model busy for 24 seconds, now about 4 |
| At most 250 tokens per answer | One long answer makes everybody wait |

## The AI service

It speaks the OpenAI format, so n8n, the `openai` library and most tools can use it. The API page on the site explains it with examples that you can try.

| Address | What it does |
|---|---|
| `POST /v1/chat/completions` | Text, pictures, tools, JSON |
| `POST /v1/audio/transcriptions` | Voice to text, 2 minutes at most |
| `POST /v1/audio/speech` | Text to voice, MP3 or WAV |

Hearing and speaking first ask `gpu-voice`. If it does not answer, the service uses the processor for the next 20 seconds and then tries again.

## Accounts

A student has one account: the n8n account. The dashboard keeps no passwords. It passes the sign-in on to n8n and uses n8n's cookie, so one sign-in opens both.

Every new student gets an n8n member account, an AI key that is saved in n8n as "Class AI", and a published copy of the starter workflow. The starter is made in `platform/dashboard/app/workflow.py`.

## Networks

```
internet ──> tunnel or proxy ──> gateway ──> dashboard, n8n     (closed network, no way out)
                                    │
                                    └──> AI service              (only with the platform's own key)
```

n8n runs what students build, so it sits in a closed network. It reaches the dashboard and nothing else: not the internet, not your home network, not the computer it runs on.
