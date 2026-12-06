# GoldCoast Legends — video pipeline

Turns AI-generated clips into finished YouTube episodes and Shorts, with a separate voice
for every character, music that dips under dialogue, and end cards. Then it asks for
approval on Telegram.

```
You: generate clips in Google Flow → upload to Google Drive (ep01/shot01.mp4 …)
You: send /build 1 to the Telegram bot
GitHub Actions: download clips → generate character voices (Gemini TTS) →
                assemble full episode (16:9) + Short (9:16) with ffmpeg
Telegram: previews + [Approve] [Redo] [Reject]
Approve → full-quality files + title/description/tags, ready to upload
```

## Project map

| Path | What it does |
|---|---|
| `episodes/ep01.yaml` | One file per episode: shots, durations, dialogue, music, Short, YouTube text |
| `config/voices.yaml` | The voice cast: one fixed voice + style per character |
| `config/settings.yaml` | Video sizes, frame rate, end-card colour |
| `pipeline/assemble.py` | The ffmpeg video assembly (the core) |
| `pipeline/voices.py` | Text-to-speech for each line |
| `pipeline/drive.py` | Downloads clips and music from Google Drive |
| `pipeline/telegram.py` | Sends previews and buttons |
| `pipeline/bot.py` | Hourly check for your commands and button taps |
| `pipeline/build.py` | Runs a whole episode build |
| `.github/workflows/studio-bot.yml` | Runs the bot every 15 minutes, and builds when asked |

## One-time setup

### 1. Telegram bot
1. In Telegram, open **@BotFather**, send `/newbot`, follow the steps. Copy the **token**.
2. Open your new bot and send it any message (e.g. "hi").

### 2. GitHub secrets
In this repo: **Settings → Secrets and variables → Actions → New repository secret**. Add:

| Secret | Value |
|---|---|
| `TELEGRAM_BOT_TOKEN` | the token from BotFather |
| `TELEGRAM_CHAT_ID` | see step 3 |
| `GEMINI_API_KEY` | from https://aistudio.google.com/apikey |
| `GDRIVE_SA_JSON` | the whole service-account JSON file (step 4) |
| `DRIVE_ROOT_FOLDER_ID` | the Drive folder id (step 4) |

### 3. Find your Telegram chat id
**Actions → "Setup helper (find my Telegram chat id)" → Run workflow.** The bot replies to you
on Telegram with your chat id (it isn't printed in the logs, because this repo is public).
Save that number as `TELEGRAM_CHAT_ID`. The bot ignores messages from anyone else.

### 4. Google Drive access
1. Go to https://console.cloud.google.com → create a project (e.g. `goldcoast`).
2. **APIs & Services → Library →** enable **Google Drive API**.
3. **IAM & Admin → Service Accounts → Create**. No roles needed.
4. Open it → **Keys → Add key → JSON**. A file downloads. Paste its entire contents into the
   `GDRIVE_SA_JSON` secret, then delete the file from your computer.
5. In Google Drive, create a folder **GoldCoast Legends** with sub-folders **ep01** and **music**.
6. Share **GoldCoast Legends** with the service account's email (ends in
   `iam.gserviceaccount.com`) as **Viewer**.
7. Open the folder; the id is the last part of the URL
   (`drive.google.com/drive/folders/<THIS PART>`). Save it as `DRIVE_ROOT_FOLDER_ID`.

## Making an episode

1. Generate the shots in Flow. Name them `shot01.mp4`, `shot02.mp4`, … matching the shot
   numbers in the episode kit, and upload them to the episode's folder (`ep01`, `ep02`, …).
2. Make sure the series theme `sankofa_theme.mp3` is in the `music` folder (uploaded once, used by every episode).
3. Send `/build 1` to your bot (picked up within about 15 minutes), **or** for an instant build go to
   **Actions → Studio bot → Run workflow** and type `1`.
4. About 10 minutes later the previews arrive. Tap **Approve**, **Redo** or **Reject**.
   Full-quality files are kept in a draft release that only you can see.
5. After approving: download the files from the link, upload both in YouTube Studio, paste the
   title/description/tags, and set **Altered or synthetic content → Yes**.

For a new episode, copy `episodes/ep01.yaml` to `ep02.yaml` and fill it in from the Monday
episode kit.

## Voices
Each character in `config/voices.yaml` keeps one Gemini voice forever, like a cast. To test
voices, change `voice:` / `style:`, rebuild, and listen. Add new characters there before using
them as a `speaker:` in an episode.

## Test locally (no internet needed)
```
pip install -r requirements.txt          # plus ffmpeg installed on your computer
python -m pipeline.build 1 --local-clips ./my_clips --local-music ./theme.mp3 --offline-voices --no-send
```
Offline voices are beeps of the right length, so you can check timing. Output goes to `out/ep01/`.

## Costs and limits
- **GitHub Actions:** this repo is public, so Actions minutes are free and unlimited. (GitHub
  can delay scheduled runs by a few minutes when it's busy.)
- **Privacy:** the code and episode files are public (good for your portfolio, but they show
  upcoming story beats). Finished videos stay in **draft** releases, which only you can see.
  Secrets are never shown in the repo or logs.
- **Gemini TTS:** a few cents per episode (needs billing enabled on the API key's project if the
  free tier doesn't cover it).
- **YouTube auto-upload:** not enabled. Videos uploaded by an unaudited API project are locked
  private, so uploading stays manual until the project passes YouTube's API audit.
