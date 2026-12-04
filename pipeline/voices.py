"""Turns script lines into audio, giving every character their own fixed voice.

Uses Gemini text-to-speech. In offline mode (for testing without an API key) each line
becomes a quiet tone of roughly the right length, so timing can still be checked.
"""
import base64
import os
from pathlib import Path

import requests
import yaml

from . import ff

ROOT = Path(__file__).resolve().parent.parent
TTS_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def load_cast():
    with open(ROOT / "config" / "voices.yaml") as f:
        return yaml.safe_load(f)


def _gemini_pcm(text, voice, style, model, api_key):
    """Ask Gemini to speak one line. Returns raw 24 kHz, 16-bit mono PCM bytes."""
    body = {
        "contents": [{"parts": [{"text": f"{style}: {text}" if style else text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}},
        },
    }
    r = requests.post(TTS_URL.format(model=model), params={"key": api_key}, json=body, timeout=120)
    if r.status_code != 200:
        raise RuntimeError(f"Gemini TTS error {r.status_code}: {r.text[:500]}")
    data = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]
    return base64.b64decode(data)


def synthesize(speaker, text, out_wav, offline=False):
    """Create a 48 kHz stereo WAV of one line, with the character's filter applied."""
    cfg = load_cast()
    if speaker not in cfg["cast"]:
        raise KeyError(f"Speaker '{speaker}' is not in config/voices.yaml")
    actor = cfg["cast"][speaker]

    filters = []
    if actor.get("filter"):
        filters.append(actor["filter"])
    filters.append(f"volume={actor.get('volume', 1.0)}")
    filters.append("aresample=48000")
    af = ",".join(filters)

    out_wav = Path(out_wav)
    if offline:
        seconds = max(1.0, len(text.split()) * 0.38)
        ff.run(["-f", "lavfi", "-i", f"sine=frequency=330:duration={seconds}",
                "-af", f"volume=3,{af}", "-ac", "2", out_wav])
        return out_wav

    api_key = os.environ["GEMINI_API_KEY"]
    pcm = _gemini_pcm(text, actor["voice"], actor.get("style", ""), cfg["tts_model"], api_key)
    raw = out_wav.with_suffix(".pcm")
    raw.write_bytes(pcm)
    ff.run(["-f", "s16le", "-ar", "24000", "-ac", "1", "-i", raw, "-af", af, "-ac", "2", out_wav])
    raw.unlink()
    return out_wav
