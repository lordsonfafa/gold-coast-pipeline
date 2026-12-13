"""Turns script lines into audio, giving every character their own fixed voice.

Uses Gemini text-to-speech. In offline mode (for testing without an API key) each line
becomes a quiet tone of roughly the right length, so timing can still be checked.
"""
import base64
import hashlib
import os
import re
import time
from pathlib import Path

import requests
import yaml

from . import ff

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".voice_cache"   # finished lines are reused across builds (kept by GitHub Actions cache)
MIN_GAP = 21                    # seconds between API calls: the free tier allows 3 requests a minute
_last_call = [0.0]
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
    empty = [0]                       # answers that came back without audio
    for attempt in range(8):
        wait = _last_call[0] + MIN_GAP - time.time()   # pace requests to stay under the per-minute limit
        if wait > 0:
            time.sleep(wait)
        _last_call[0] = time.time()
        try:
            r = requests.post(TTS_URL.format(model=model), params={"key": api_key}, json=body, timeout=120)
        except (requests.ConnectionError, requests.Timeout) as e:
            # A dropped connection is usually a brief network blip: wait and ask again.
            print(f"  voice API connection problem ({type(e).__name__}), retrying in 15s...")
            time.sleep(15)
            continue
        if r.status_code == 200:
            cand = (r.json().get("candidates") or [{}])[0]
            parts = cand.get("content", {}).get("parts", [])
            audio = next((p["inlineData"]["data"] for p in parts if "inlineData" in p), None)
            if audio:
                return base64.b64decode(audio)
            # The TTS model sometimes answers with no audio (finishReason OTHER), mostly on very
            # short lines. It is random, so asking again usually works.
            reason = cand.get("finishReason", "unknown")
            print(f"  voice API returned no audio (finishReason {reason}), retrying...")
            empty[0] += 1
            if empty[0] >= 4:
                raise RuntimeError(f"Gemini TTS returned no audio 4 times for: {text[:60]!r} "
                                   f"(finishReason {reason}). Try rewording the line slightly.")
            continue
        if r.status_code in (429, 500, 503):
            # Rate limited or busy: wait as long as Google asks (or 30 s), then try again.
            m = re.search(r'"retryDelay":\s*"(\d+)', r.text)
            delay = int(m.group(1)) + 2 if m else 30
            if "PerDay" in r.text or "per day" in r.text.lower():
                raise RuntimeError("Gemini TTS daily free quota is used up. Try again tomorrow, "
                                   "or enable billing on the API key's Google Cloud project.")
            print(f"  voice API busy ({r.status_code}), retrying in {delay}s...")
            time.sleep(delay)
            continue
        raise RuntimeError(f"Gemini TTS error {r.status_code}: {r.text[:500]}")
    raise RuntimeError("Gemini TTS kept refusing after several retries (rate limit).")


def synthesize(speaker, text, out_wav, offline=False):
    """Create a 48 kHz stereo WAV of one line, with the character's filter applied."""
    cfg = load_cast()
    if speaker not in cfg["cast"]:
        raise KeyError(f"Speaker '{speaker}' is not in config/voices.yaml")
    actor = cfg["cast"][speaker]

    filters = []
    if actor.get("tempo"):
        filters.append(f"atempo={actor['tempo']}")   # speed up/slow down without changing pitch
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

    # Same character + same words = same audio, so reuse it instead of calling the API again.
    key = hashlib.sha1("|".join([cfg["tts_model"], actor["voice"], actor.get("style", ""), text])
                       .encode()).hexdigest()[:16]
    cached = CACHE / f"{speaker}_{key}.pcm"
    if cached.exists():
        pcm = cached.read_bytes()
    else:
        api_key = os.environ["GEMINI_API_KEY"]
        print(f"  generating voice: {speaker}: {text[:50]}")
        pcm = _gemini_pcm(text, actor["voice"], actor.get("style", ""), cfg["tts_model"], api_key)
        CACHE.mkdir(exist_ok=True)
        cached.write_bytes(pcm)
    raw = out_wav.with_suffix(".pcm")
    raw.write_bytes(pcm)
    ff.run(["-f", "s16le", "-ar", "24000", "-ac", "1", "-i", raw, "-af", af, "-ac", "2", out_wav])
    raw.unlink()
    return out_wav
