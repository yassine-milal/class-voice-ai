# Installation

- [On one computer](#on-one-computer)
- [Faster voices with an NVIDIA card](#faster-voices-with-an-nvidia-card)
- [For a real class](#for-a-real-class)
- [Every day](#every-day)
- [Backups](#backups)
- [Safety](#safety)
- [If something goes wrong](#if-something-goes-wrong)

## On one computer

You need:

- [Docker](https://docs.docker.com/get-docker/) (Docker Desktop on Windows and Mac), running
- [Ollama](https://ollama.com), running
- Python 3.10 or newer
- about 10 GB of free disk space and 8 GB of free memory
- a graphics card with 8 GB, if you want quick answers

```
python manage.py setup
```

This downloads the AI model, builds the containers, makes all keys and passwords, and starts everything. Your settings are in `ai/.env` and `platform/.env`. They contain your keys, so they never go into Git.

Then:

1. Open `http://localhost:5679/setup` and create your account. **This first account is the owner**, so do it before you give the address to anybody.
2. Open `http://localhost:5679/class/` and sign in.
3. Click **Class**, then **Open sign-up**. You get a link for your students.
4. **I decide who gets in** is a good idea when the link can be passed on.

## Faster voices with an NVIDIA card

```
python manage.py gpu-voice
```

Whisper large-v3-turbo and Kokoro then run on the card, next to the chat model. It needs about 1.3 GB of video memory. You also get the extra voices, such as Robot and Santa. If it stops, the processor takes over by itself: slower, English only, and without the extra voices.

## For a real class

Browsers only allow the microphone on `https://` or `localhost`. So for other people you need an address with HTTPS.

**Everything on your computer.** Put a tunnel or a reverse proxy with HTTPS in front of port 5679, for example a [Cloudflare Tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/). Write the public address in `platform/.env` as `PUBLIC_URL`, then `python manage.py on`.

**The platform on a small server, the AI on your computer.** The server needs 2 GB of free memory and no graphics card. The two talk over [Tailscale](https://tailscale.com), so the AI itself is never on the internet.

On your computer:

```
python manage.py setup --ai-only
python manage.py key add platform
python manage.py on --tailscale
```

On the server, in the folder `platform`:

1. Copy `.env.example` to `.env`.
2. Fill in `PUBLIC_URL`, `AI_URL`, `AI_HOST` and `AI_IP` (the comments show how), and the key from above as `AI_KEY`.
3. Make `N8N_ENCRYPTION_KEY` with `openssl rand -hex 24`.
4. Set `LISTEN` to the address that your tunnel or proxy reaches.
5. `docker compose up -d --build`

## Every day

| | |
|---|---|
| Start | `python manage.py on` |
| Stop | `python manage.py off` |
| What is running | `python manage.py status` |

**After a restart of the computer,** make sure Docker and Ollama are running, then `python manage.py on`. Turn off sleep mode while a class uses it.

**A student forgot the password:** in n8n, open Settings, Users, click the three dots next to the name and choose **Copy Password Reset Link**.

## Backups

`platform/backup.sh` saves all accounts and workflows and keeps the last 14 nights. On a Linux server, run `crontab -e` and add:

```
30 2 * * * /path/to/platform/backup.sh >> $HOME/backup.log 2>&1
```

The backup contains the keys that are needed to read it, so keep the folder private. To go back to a night (everything made after it is lost):

```
cd platform && docker compose stop n8n dashboard
docker run --rm --user 1000:1000 -v class-voice-platform_n8n_data:/n8n -v class-voice-platform_dashboard_data:/dashboard \
  -v ~/class-voice-backups/night-DATE:/from --entrypoint sh class-voice-dashboard:1.0.0 -c \
  'rm -f /n8n/database.sqlite-* /dashboard/class.db-*; cp /from/n8n.sqlite /n8n/database.sqlite; cp /from/dashboard.sqlite /dashboard/class.db'
docker compose up -d
```

## Safety

- n8n and the dashboard have no internet and can't reach your home network. Only the gateway can.
- Nodes that run commands or read files of the server are switched off.
- A student can't open another student's workflows. **You can open all of them**, so tell your students to use invented data.
- Everybody who has a webhook address can use that assistant. It counts for the student's limit.
- This was made for a class that you know. No security company has tested it.

## If something goes wrong

| You see | Do this |
|---|---|
| Ollama does not answer | Start Ollama. On Linux, containers can't reach `127.0.0.1`: set `OLLAMA_HOST=0.0.0.0` for Ollama and block that port from outside. |
| "The voices are still loading" | Wait a minute. The first start downloads them. |
| "AI is off" on the site | `python manage.py on`, and check that Ollama runs. |
| Slow answers | `ollama ps` must say 100% GPU. Close other programs that use the card. Ask for short answers in Brain. |
| The microphone does not work on another computer | The address must start with `https://`. |
| Sign-up says it is not working | Sign in as the owner, click **Class**, close sign-up and open it again. |

On Linux, `gpu-voice` also has to listen where containers can reach it: start it with `GPU_VOICE_HOST=172.17.0.1`.
