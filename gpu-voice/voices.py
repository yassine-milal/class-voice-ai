"""The extra voices: mixes of Kokoro voices, two community voices (see voices/README.md), and voices with an effect."""
from pathlib import Path

import numpy as np

RATE = 24000
BRITISH, FRENCH = "en-gb", "fr-fr"


def robot_effect(samples, rate=24000):
    """A short metallic echo, chopped 55 times a second."""
    out, delay = samples.copy(), int(rate * 0.009)
    for start in range(delay, len(out), delay):
        block = out[start:start + delay]
        block += 0.6 * out[start - delay:start - delay + len(block)]
    out *= 0.45 + 0.55 * np.sign(np.sin(2 * np.pi * 55 * np.arange(len(out)) / rate))
    return out / max(1.0, float(np.abs(out).max(initial=0)))


def change_pitch(samples, factor):
    """Higher or lower by playing faster or slower (make it at speed/factor to keep the pace)."""
    return np.interp(np.arange(0, len(samples), factor), np.arange(len(samples)), samples)


def echo(x, delay, fade, times):
    """Repeats the sound more and more quietly, like in a big room."""
    step = int(RATE * delay)
    out = np.concatenate([x, np.zeros(step * times)])
    for i in range(1, times + 1):
        out[step * i:step * i + len(x)] += x * fade ** i
    return out / max(1.0, np.abs(out).max())


def only(x, low, high):
    """Keeps the tones between low and high, like a small loudspeaker."""
    tones = np.fft.rfft(x)
    hertz = np.fft.rfftfreq(len(x), 1 / RATE)
    tones[(hertz < low) | (hertz > high)] = 0
    return np.fft.irfft(tones, len(x))


def old_radio(x):
    x = np.tanh(only(x, 350, 2800) * 5) * 0.6
    noise = np.random.default_rng(1).normal(0, 1, len(x))
    return x + only(noise, 500, 5000) * 0.012 + (np.abs(noise) > 4.0) * noise * 0.05


def demon(x):
    low = change_pitch(x, 0.7)   # the same words with a second, lower voice underneath
    low = np.interp(np.linspace(0, len(low) - 1, len(x)), np.arange(len(low)), low)
    return echo(np.tanh((x + low * 0.6) * 1.6) * 0.7, 0.05, 0.3, 2)


def alien(x):
    return x * (0.45 + 0.55 * np.sin(2 * np.pi * 70 * np.arange(len(x)) / RATE))


def wobbly(x):
    t = np.arange(len(x))
    return np.interp(t + 95 * np.sin(2 * np.pi * 1.6 * t / RATE), t, x)


def extra_voices(kokoro) -> dict:
    """Every entry: voice (a name or a mix), and if needed lang, speed, pitch and effect."""
    def mix(**parts):
        return sum(kokoro.get_voice_style(name) * share for name, share in parts.items()) / sum(parts.values())

    def file(name):
        return np.fromfile(Path(__file__).resolve().parent / "voices" / f"{name}.bin", "<f4").reshape(510, 1, 256)

    return {
        "warm-flame": {"voice": mix(af_heart=60, af_bella=40)},
        "pro-authority": {"voice": mix(am_michael=50, am_fenrir=30, am_onyx=20)},
        "uk-elegance": {"voice": mix(bf_emma=60, bm_fable=40), "lang": BRITISH},
        "audiobook": {"voice": mix(af_heart=40, am_michael=30, bf_emma=30)},
        "euro-delight": {"voice": mix(ff_siwis=35, if_sara=35, ef_dora=30), "lang": FRENCH},
        "nicole-clear": {"voice": file("nicole-clear")},
        "nicole-soft": {"voice": file("nicole-soft")},
        "whisper": {"voice": "af_nicole"},
        "santa": {"voice": "am_santa", "speed": 0.95},
        "movie-voice": {"voice": "am_onyx", "pitch": 0.86},
        "commentator": {"voice": "am_puck", "speed": 1.1},
        "robot": {"voice": "am_michael", "speed": 0.95, "effect": robot_effect},
        "chipmunk": {"voice": "af_bella", "pitch": 1.4},
        "giant": {"voice": "am_fenrir", "pitch": 0.72},
        "italian": {"voice": "im_nicola"},
        "teacher": {"voice": "bm_george", "lang": BRITISH},
        # Funny ones. None of them copies a real person.
        "hype-youtuber": {"voice": mix(am_puck=60, am_fenrir=40), "speed": 1.25, "pitch": 1.07},
        "anime": {"voice": mix(jf_nezumi=40, jf_gongitsune=30, jf_tebukuro=30), "pitch": 1.12},
        "stadium": {"voice": "am_fenrir", "speed": 0.9, "effect": lambda x: echo(x, 0.22, 0.42, 4)},
        "old-radio": {"voice": "bm_george", "speed": 1.05, "effect": old_radio},
        "demon": {"voice": "am_onyx", "speed": 0.95, "pitch": 0.8, "effect": demon},
        "ghost": {"voice": "af_nicole", "speed": 0.85, "effect": lambda x: echo(x, 0.13, 0.6, 7)},
        "alien": {"voice": "af_sky", "pitch": 1.12, "effect": alien},
        "wobbly": {"voice": "am_michael", "speed": 0.82, "effect": wobbly},
        "helium": {"voice": "am_puck", "pitch": 1.65},
    }
