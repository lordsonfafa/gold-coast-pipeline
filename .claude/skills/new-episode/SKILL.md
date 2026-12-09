---
name: new-episode
description: Turn a SANKOFA episode kit (pasted text or the series doc) into episodes/epNN.yaml, ready to build. Use when asked to add, create or set up a new episode.
---

# New episode

1. Get the episode kit: the user pastes it, or ask them to paste the "Episode N film kit"
   section from the SANKOFA series doc.
2. Copy the structure of `episodes/ep01.yaml` exactly. Fill in:
   - `id: epNN`, `number`, `title`
   - `shots`: every shot from the kit's shot list, with its seconds
   - `lines`: every narration/dialogue line, with `speaker`, the `shot` it starts in and `at`
     (seconds into that shot). Leave ~0.5 s before a line and don't let lines overlap; a spoken
     line takes roughly 0.4 s per word.
   - `music.file`: `sankofa_theme.mp3` (the series theme) unless the user names another file
   - `end_card`, `short` (shots, lines using `slot`, end card) and `youtube` from the kit.
     The Short is also posted on TikTok: its end card text must be "Full episode on YouTube\n@GoldCoastLegends" (\n = line break).
3. Every `speaker` must exist in `config/voices.yaml`. For a new character, add them there with
   a voice and style, and tell the user which voice you chose and why.
4. Check timing: for each line, estimate its length and confirm it ends before the next line.
5. Show the user a short summary (shots, total length, new characters) and explain one thing
   they could tweak themselves, then commit with a clear message.
6. Remind them: upload clips to Drive as `epNN/shot01.mp4` … then send `/build N`.


## Colour grades
A shot can carry `look: memory` (faded, mostly grey, soft vignette: flashbacks and memories) or `look: grey` (almost no colour: to match Asamando when a clip came out too colourful). Use it instead of regenerating a clip that is right except for its colours.

A shot can also set `clip_volume: 0` to mute that clip's own sound, e.g. when Gemini or Flow added spoken words that would clash with the cast voices.
