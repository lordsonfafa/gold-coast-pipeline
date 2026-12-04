# GoldCoast Legends pipeline: notes for Claude Code

## What this is
A pipeline that turns AI-generated clips (made by hand in Google Flow) into finished YouTube
episodes and Shorts for the channel **GoldCoast Legends**. First series: **SANKOFA: Return from
Asamando**, an original dark fantasy inspired by Akan mythology.

Flow: clips in Google Drive → `/build N` on Telegram → GitHub Actions assembles the video with
ffmpeg and Gemini TTS voices → previews on Telegram → owner approves → manual YouTube upload.

## About the owner
Lordson is a data science student learning as he builds. **Teach while working**: explain
why each change is made, name the concept (e.g. "this is a sidechain compressor"), and suggest
he try small changes himself. Prefer Plan Mode for anything touching more than two files.

## Where things are
- `episodes/epNN.yaml`: one spec per episode (shots, lines, music, Short, YouTube text)
- `config/voices.yaml`: voice cast; every `speaker:` used in an episode must exist here
- `pipeline/assemble.py`: ffmpeg assembly (core logic)
- `pipeline/build.py`: builds one episode; `pipeline/bot.py`: Telegram check every 15 minutes
- `.github/workflows/studio-bot.yml`: the scheduled/on-demand workflow

## Rules
- Story content stays original: no plots, characters or text from existing novels or films.
- Respect rules for the series: ancestors choose to help (never mindless undead), invented names
  only, no real sacred objects, royal families or chieftaincies, no gore.
- The repo is PUBLIC: never print chat ids, tokens or personal data in logs; videos stay in draft releases.
- Never commit secrets (API keys, the service-account JSON). They live in GitHub secrets.
- YouTube uploads stay manual until the API project passes YouTube's audit.
- Encode with `-preset veryfast` unless asked for best quality.

## Test before pushing
```
python -m pipeline.build 1 --local-clips <dir> --offline-voices --no-send
```
Make dummy clips with ffmpeg `testsrc2` if no real ones are available.

## Series doc
Episode kits, characters and the continuity log live in the SANKOFA doc:
https://claude.ai/artifact/UWqkiF1q3Svccwmd5AhpZe
