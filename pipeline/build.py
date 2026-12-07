"""Build one episode: full video + Short, then send previews to Telegram for approval.

Usage:
    python -m pipeline.build 1                          # normal run (Drive + Gemini + Telegram)
    python -m pipeline.build 1 --local-clips ./clips --offline-voices --no-send
                                                        # local test, no internet needed
"""
import argparse
import os
import time
import traceback
from pathlib import Path

import yaml

from . import assemble

ROOT = Path(__file__).resolve().parent.parent


def load_episode(number):
    path = ROOT / "episodes" / f"ep{int(number):02d}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"No episode spec at {path.relative_to(ROOT)}")
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def load_settings():
    return yaml.safe_load((ROOT / "config" / "settings.yaml").read_text())


def metadata_text(ep):
    yt = ep["youtube"]
    return (f"FULL EPISODE TITLE:\n{yt['title']}\n\n"
            f"SHORT TITLE:\n{yt['short_title']}\n\n"
            f"DESCRIPTION:\n{yt['description'].strip()}\n\n"
            f"TAGS:\n{', '.join(yt['tags'])}\n\n"
            f"PINNED COMMENT:\n{yt.get('pinned_comment', '')}\n\n"
            "REMEMBER: in YouTube Studio, set 'Altered or synthetic content' to Yes.")


def build_episode(number, local_clips=None, local_music=None, offline_voices=False, send=True):
    ep = load_episode(number)
    cfg = load_settings()
    out = ROOT / "out" / ep["id"]
    out.mkdir(parents=True, exist_ok=True)

    # 1. Get the clips
    if local_clips:
        clips = {}
        for p in Path(local_clips).iterdir():
            digits = "".join(c for c in p.stem if c.isdigit())
            if digits and p.suffix.lower() in {".mp4", ".mov", ".webm", ".mkv"}:
                clips[int(digits)] = p
    else:
        from . import drive
        clips = drive.download_clips(ep["id"], out / "clips")

    needed = sorted({s["n"] for s in ep["shots"]} | {s["n"] for s in ep["short"]["shots"]})
    missing = [n for n in needed if n not in clips]
    if missing:
        raise FileNotFoundError(
            f"Missing clips for shots {missing}. Upload them to Drive as shotNN.mp4 "
            f"(e.g. shot{missing[0]:02d}.mp4) in the '{ep['id']}' folder.")

    # 2. Get the music
    music = None
    early_warnings = []
    if ep.get("music"):
        if local_music:
            music = local_music
        elif not local_clips:
            from . import drive
            try:
                music = drive.download_music(ep["music"]["file"], out)
            except FileNotFoundError:
                # Don't fail the whole build: make it without music and say so.
                early_warnings.append(f"No music: '{ep['music']['file']}' isn't in the Drive 'music' "
                                      "folder yet, so this build has voices and sound effects only.")

    common = dict(fps=cfg["fps"], font=cfg["font"], card_color=cfg["end_card_color"],
                  music=music, music_volume=ep.get("music", {}).get("volume", 0.25),
                  clip_audio_volume=ep.get("clip_audio_volume", 0.5), offline_voices=offline_voices)

    # 3. Full episode (16:9). Main lines use "shot"; convert to play-order "slot".
    slot_of = {s["n"]: i + 1 for i, s in enumerate(ep["shots"])}
    full_lines = [{**l, "slot": slot_of[l["shot"]]} for l in ep["lines"]]
    full, warn_full = assemble.build(
        ep["shots"], full_lines, clips.__getitem__, out / f"{ep['id']}_full.mp4",
        width=cfg["full"]["width"], height=cfg["full"]["height"],
        end_card=ep.get("end_card"), work=out / "work_full", **common)

    # 4. The Short (9:16)
    short, warn_short = assemble.build(
        ep["short"]["shots"], ep["short"]["lines"], clips.__getitem__, out / f"{ep['id']}_short.mp4",
        width=cfg["short"]["width"], height=cfg["short"]["height"],
        end_card=ep["short"].get("end_card"), work=out / "work_short",
        music_start=ep["short"].get("music_start", 0.0), **common)

    # 5. Small previews for Telegram
    pv = cfg["preview"]
    full_pv = assemble.preview(full, out / "preview_full.mp4", pv["width"], pv["video_bitrate"])
    short_pv = assemble.preview(short, out / "preview_short.mp4", pv["width"], pv["video_bitrate"])
    (out / "metadata.txt").write_text(metadata_text(ep), encoding="utf-8")

    warnings = early_warnings + warn_full + [f"(Short) {w}" for w in warn_short]
    print(f"Built {full} and {short}")
    for w in warnings:
        print("WARNING:", w)

    if send:
        from . import releases, telegram
        tag = f"{ep['id']}-build-{os.environ.get('GITHUB_RUN_NUMBER', int(time.time()))}"
        link = releases.create_draft(tag, f"{ep['series']} {ep['id']} (awaiting approval)",
                                     metadata_text(ep), [full, short, out / "metadata.txt"])
        telegram.send_video(full_pv, f"{ep['series']} Ep. {ep['number']}: {ep['title']} (full episode preview)")
        telegram.send_video(short_pv, "Short preview")
        note = ("\n\nTiming warnings:\n- " + "\n- ".join(warnings)) if warnings else ""
        telegram.send(
            f"Episode {ep['number']} is ready for review.\nFull-quality files: {link}{note}\n\n"
            "Tap a button within 20 minutes for an instant reply (later taps are handled at the "
            "next check, or run the Studio bot workflow with the episode box empty).",
            buttons=[[{"text": "Approve", "callback_data": f"a|{ep['number']}|{tag}"},
                      {"text": "Redo", "callback_data": f"r|{ep['number']}|{tag}"},
                      {"text": "Reject", "callback_data": f"x|{ep['number']}|{tag}"}]])
    return full, short, warnings


def main():
    p = argparse.ArgumentParser()
    p.add_argument("episode", type=int)
    p.add_argument("--local-clips")
    p.add_argument("--local-music")
    p.add_argument("--offline-voices", action="store_true")
    p.add_argument("--no-send", action="store_true")
    a = p.parse_args()
    try:
        build_episode(a.episode, a.local_clips, a.local_music, a.offline_voices, send=not a.no_send)
    except Exception as e:
        traceback.print_exc()
        if not a.no_send and os.environ.get("TELEGRAM_BOT_TOKEN"):
            from . import telegram
            telegram.send(f"Build of episode {a.episode} failed:\n{e}"[:3500])
        raise SystemExit(1)


if __name__ == "__main__":
    main()
