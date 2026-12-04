---
name: tune-voices
description: Audition and adjust character voices in config/voices.yaml. Use when the user says a voice sounds wrong or wants to try new voices.
---

# Tune voices

1. Ask which character and what's wrong (too young, too fast, wrong accent, not scary enough).
2. Suggest 2-3 alternative Gemini prebuilt voices and an improved `style:` instruction.
3. If GEMINI_API_KEY is available, write each option to `out/voice_tests/<character>_<voice>.wav`
   using `pipeline.voices.synthesize` with a sample line, so the user can listen and pick.
   (Temporarily change the voice in a copy of the config, or call `_gemini_pcm` directly.)
4. Update `config/voices.yaml` with the chosen option and commit. Explain what the `style`
   text and the ffmpeg `filter` each change, so the user can adjust them alone next time.
