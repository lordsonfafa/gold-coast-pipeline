"""Builds a finished video from clips, voice lines, music and an end card.

The steps, in order:
  1. Normalise every clip to the same size, frame rate and length (a "segment").
  2. Make an end-card segment (black screen, gold text).
  3. Join all segments into one silent-ish base video (keeps Flow's sound effects).
  4. Place every voice line at its exact time on a voice track.
  5. Loop the music to the right length and make it dip ("duck") under the voices.
  6. Mix sound effects + voices + music onto the base video.
"""
from pathlib import Path

from . import ff, voices


# Colour grades a shot can ask for with `look:` in the episode file. A grade is a filter
# that changes the colours of every frame, the way a film colourist would in post.
LOOKS = {
    # memory: drain most of the colour (hue s=0.25 keeps 25% saturation), lift the
    # blacks a little and add a soft dark edge (vignette), so a flashback reads as a
    # faded memory without regenerating the clip.
    "memory": "hue=s=0.25,eq=contrast=0.92:brightness=0.02,vignette=PI/5",
    # grey: almost no colour at all, for scenes that must match Asamando's grey world.
    "grey": "hue=s=0.08",
}


def _segment(clip, sec, w, h, fps, clip_vol, out, start=0.0, fade_out=0.0, look=None):
    """Resize/crop a clip to w x h, skip its first `start` seconds, force its length to `sec`,
    and give it a stereo track."""
    clip_len = ff.duration(clip) - start
    if clip_len <= 0.1:
        raise ValueError(f"{Path(clip).name}: 'start: {start}' is past the end of the clip "
                         f"({ff.duration(clip):.1f} s long). Check the episode file or the uploaded clip.")
    pad = max(0.0, sec - clip_len) + 0.1  # freeze the last frame if the clip is too short
    vf = (f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,"
          f"fps={fps},tpad=stop_mode=clone:stop_duration={pad:.2f},format=yuv420p")
    if look:
        if look not in LOOKS:
            raise ValueError(f"Unknown look '{look}'. Use one of: {', '.join(LOOKS)}")
        vf += "," + LOOKS[look]
    if fade_out:
        vf += f",fade=t=out:st={sec - fade_out:.2f}:d={fade_out}"  # fade the picture to black
    cmd = (["-ss", f"{start}"] if start else []) + ["-i", clip]
    if ff.has_audio(clip) and clip_vol > 0:
        af = f"[0:a]volume={clip_vol},aresample=48000,aformat=channel_layouts=stereo,apad[a]"
        cmd += ["-filter_complex", f"[0:v]{vf}[v];{af}", "-map", "[v]", "-map", "[a]"]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                "-filter_complex", f"[0:v]{vf}[v]", "-map", "[v]", "-map", "1:a"]
    cmd += ["-t", f"{sec}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
            "-c:a", "aac", "-ar", "48000", "-ac", "2", out]
    ff.run(cmd)
    return out


def _end_card(text, sec, w, h, fps, font, color, out):
    # Keep the text inside the middle 80% of the frame, so TikTok's and YouTube's
    # side buttons never cover it. On a narrow (vertical) frame, long text wraps
    # onto two or more centred lines instead of shrinking to a tiny font.
    size = int(min(w, h) / 14)
    max_chars = max(8, int(w * 0.8 / (size * 0.62)))
    if "\n" in text:          # the episode file chose the line breaks itself
        rows = [r.strip() for r in text.split("\n") if r.strip()]
    else:
        rows = _wrap(text, max_chars) if len(text) > max_chars else [text]
    size = int(min(size, w * 0.8 / (max(len(r) for r in rows) * 0.62)))
    gap = int(size * 0.4)
    block = len(rows) * size + (len(rows) - 1) * gap
    draws = []
    for i, row in enumerate(rows):
        txt_file = Path(out).with_name(f"{Path(out).stem}_row{i}.txt")
        txt_file.write_text(row, encoding="utf-8")
        y = f"(h-{block})/2+{i * (size + gap)}"
        draws.append(f"drawtext=fontfile={font}:textfile={txt_file}:fontcolor={color}:"
                     f"fontsize={size}:x=(w-text_w)/2:y={y}")
    vf = ",".join(draws) + f",fade=t=in:st=0:d=0.6,fade=t=out:st={max(0, sec - 0.5)}:d=0.5"
    ff.run(["-f", "lavfi", "-i", f"color=c=black:s={w}x{h}:r={fps}:d={sec}",
            "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
            "-vf", vf, "-t", f"{sec}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-ac", "2", out])
    return out


def _voice_track(placed, total, work, offline):
    """placed = [(start_seconds, speaker, text, from_clip_seconds)], where from_clip_seconds is
    None for a line we synthesize, or the length of a line the clip already speaks itself.
    Returns (voice WAV, ducking-key WAV, warnings, timings): timings =
    [(start, end, speaker, text)] for the captions. The key is the voices plus a quiet
    noise burst wherever a clip speaks, so the music dips under both kinds of dialogue."""
    out, key = work / "voices.wav", work / "duck_key.wav"
    silent = ["-f", "lavfi", "-i", f"anullsrc=r=48000:cl=stereo:d={total}"]
    inputs, chains, warnings, timings, bursts = [], [], [], [], []
    prev_end = 0.0
    for i, (start, speaker, text, clip_sec) in enumerate(placed):
        if clip_sec:
            # Spoken inside the clip (lip-synced): keep its exact time, caption it,
            # and remember where it is so later lines don't talk over it.
            end = min(start + clip_sec, total)
            timings.append((start, end, speaker, text))
            bursts.append((start, clip_sec))
            prev_end = max(prev_end, end)
            continue
        wav = voices.synthesize(speaker, text, work / f"line{i:02d}.wav", offline=offline)
        length = ff.duration(wav)
        # Never let two lines talk over each other: if the previous line is still playing,
        # start this one 0.3 s after it ends.
        if start < prev_end + 0.3:
            shift = prev_end + 0.3 - start
            if shift > 2.0:
                warnings.append(f"Line {i + 1} ({speaker}) was pushed {shift:.1f}s later so it doesn't "
                                f"overlap the previous line: \"{text[:40]}...\"")
            start = prev_end + 0.3
        # A voice-over line can't move a line spoken inside a clip, so check it doesn't run into one.
        for c_start, c_spk, _, c_sec in placed:
            if c_sec and c_start > start and start + length > c_start:
                warnings.append(f"Line {i + 1} ({speaker}) runs {start + length - c_start:.1f}s into "
                                f"{c_spk}'s spoken line at {c_start:.1f}s: \"{text[:40]}...\" "
                                "Start it earlier, shorten it, or give its shot more time.")
                break
        if start + length > total:
            warnings.append(f"Line {i + 1} ({speaker}) runs {start + length - total:.1f}s past the end "
                            f"of the video: \"{text[:40]}...\"")
        prev_end = start + length
        timings.append((start, min(start + length, total), speaker, text))
        ms = int(start * 1000)
        chains.append(f"[{len(inputs) // 2}:a]adelay={ms}|{ms}[v{len(chains)}]")
        inputs += ["-i", wav]
    if chains:
        mix = "".join(f"[v{i}]" for i in range(len(chains)))
        fc = ";".join(chains) + f";{mix}amix=inputs={len(chains)}:normalize=0,apad,atrim=0:{total}[out]"
        ff.run(inputs + ["-filter_complex", fc, "-map", "[out]", "-ar", "48000", "-ac", "2", out])
    else:
        ff.run(silent + [out])
    if bursts:
        b_in, b_ch = ["-i", out], []
        for j, (start, sec) in enumerate(bursts):
            ms = int(start * 1000)
            b_in += ["-f", "lavfi", "-i", f"anoisesrc=d={sec}:a=0.2:r=48000"]
            b_ch.append(f"[{j + 1}:a]aformat=channel_layouts=stereo,adelay={ms}|{ms}[b{j}]")
        mix = "[0:a]" + "".join(f"[b{j}]" for j in range(len(bursts)))
        fc = ";".join(b_ch) + f";{mix}amix=inputs={len(bursts) + 1}:normalize=0,apad,atrim=0:{total}[k]"
        ff.run(b_in + ["-filter_complex", fc, "-map", "[k]", "-ar", "48000", "-ac", "2", key])
    else:
        key = out
    return out, key, warnings, timings


def _wrap(text, max_chars):
    """Split a caption into lines of at most max_chars, breaking between words."""
    lines, cur = [], ""
    for word in text.split():
        if cur and len(cur) + 1 + len(word) > max_chars:
            lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    if cur:
        lines.append(cur)
    return lines


def _caption_filter(timings, w, h, font, cast, work):
    """Burned-in subtitles. Dialogue lines start with the speaker's name in their colour,
    so viewers always know who is talking (and can follow with the sound off)."""
    vertical = h > w
    size = int(w / 20) if vertical else int(h / 24)
    max_chars = 24 if vertical else 58
    bottom = h * (0.70 if vertical else 0.90)   # Shorts: stay above the like/comment buttons
    gap = int(size * 1.35)
    parts = []
    for i, (start, end, speaker, text) in enumerate(timings):
        actor = cast.get(speaker, {})
        name = actor.get("caption_name")
        colour = str(actor.get("caption_color", "white")).replace("#", "0x")  # ffmpeg wants 0xRRGGBB
        # Long lines are shown a chunk (at most 2 rows) at a time, each for its share of the
        # spoken time, so the screen never fills with text.
        chunks = _caption_chunks(text, max_chars * 2)
        total_chars = sum(len(c) for c in chunks)
        t0 = start
        for k, chunk in enumerate(chunks):
            t1 = t0 + (end - start) * len(chunk) / total_chars
            shown = f"{name}: {chunk}" if name and k == 0 else chunk
            rows = _wrap(shown, max_chars)
            last = k == len(chunks) - 1
            for j, row in enumerate(rows):
                f = work / f"cap{i:02d}_{k}_{j}.txt"
                f.write_text(row, encoding="utf-8")
                y = bottom - (len(rows) - 1 - j) * gap
                parts.append(
                    f"drawtext=fontfile={font}:textfile={f}:fontsize={size}:fontcolor={colour}:"
                    f"borderw=3:bordercolor=black@0.85:shadowx=2:shadowy=2:"
                    f"x=(w-text_w)/2:y={y:.0f}-text_h:"
                    f"enable='between(t,{t0:.2f},{t1 + (0.3 if last else 0):.2f})'")
            t0 = t1
    return ",".join(parts)


def _caption_chunks(text, limit):
    """Split text into sentence-based chunks no longer than `limit` characters."""
    import re
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    chunks, cur = [], ""
    for s in sentences:
        if cur and len(cur) + 1 + len(s) > limit:
            chunks.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        chunks.append(cur)
    out = []
    for c in chunks:          # a single very long sentence: split by words
        while len(c) > limit:
            cut = c.rfind(" ", 0, limit)
            out.append(c[:cut])
            c = c[cut + 1:]
        out.append(c)
    return out


def _music_track(music, volume, voice_wav, total, work, start=0.0):
    """Loop the music to the video's length (starting `start` seconds into the track),
    fade it out, and duck it under the voices."""
    out = work / "music.wav"
    fade_start = max(0, total - 3)
    fc = (f"[0:a]atrim=0:{total},asetpts=N/SR/TB,aresample=48000,aformat=channel_layouts=stereo,"
          f"volume={volume},afade=t=out:st={fade_start}:d=3[m];"
          f"[m][1:a]sidechaincompress=threshold=0.02:ratio=8:attack=20:release=500[out]")
    ff.run(["-stream_loop", "-1"] + (["-ss", f"{start}"] if start else []) + ["-i", music, "-i", voice_wav,
            "-filter_complex", fc, "-map", "[out]", "-t", f"{total}", out])
    return out


def build(shots, lines, clip_for, out_path, *, width, height, fps, font, card_color,
          end_card=None, music=None, music_volume=0.25, music_start=0.0, clip_audio_volume=0.5,
          work=None, offline_voices=False, captions=True):
    """
    shots: [{"n": shot number, "sec": seconds, "start": optional seconds to skip,
             "fade_out": optional seconds of fade to black at the end,
             "look": optional colour grade from LOOKS, e.g. "memory",
             "clip_volume": optional volume of this clip's own sound, 0 = mute}] in play order
    lines: [{"slot": position in `shots` (1-based), "at": seconds, "speaker", "text"}]
    clip_for: function shot_number -> path of the clip file
    Returns (output path, list of warnings).
    """
    work = Path(work or Path(out_path).parent / "work")
    work.mkdir(parents=True, exist_ok=True)

    segments, starts, t = [], [], 0.0
    for i, s in enumerate(shots):
        starts.append(t)
        seg = work / f"seg{i:02d}.mp4"
        # A shot can set its own clip_volume (0 = mute), e.g. when the video model
        # added its own speech that would clash with our cast voices.
        _segment(clip_for(s["n"]), s["sec"], width, height, fps,
                 s.get("clip_volume", clip_audio_volume), seg,
                 start=s.get("start", 0.0), fade_out=s.get("fade_out", 0.0),
                 look=s.get("look"))
        segments.append(seg)
        t += s["sec"]
    if end_card:
        seg = work / "endcard.mp4"
        _end_card(end_card["text"], end_card["sec"], width, height, fps, font, card_color, seg)
        segments.append(seg)
        t += end_card["sec"]
    total = round(t, 3)

    concat_list = work / "concat.txt"
    concat_list.write_text("".join(f"file '{p.resolve()}'\n" for p in segments))
    base = work / "base.mp4"
    ff.run(["-f", "concat", "-safe", "0", "-i", concat_list, "-c", "copy", base])

    # from_clip lines are already spoken inside the clip (lip-synced); `sec` says how long.
    placed = sorted((starts[l["slot"] - 1] + l["at"], l["speaker"], l["text"],
                     (l.get("sec") or 2.5) if l.get("from_clip") else None) for l in lines)
    voice_wav, duck_key, warnings, timings = _voice_track(placed, total, work, offline_voices)

    inputs = ["-i", base, "-i", voice_wav]
    mix = "[0:a][1:a]"
    n = 2
    if music:
        inputs += ["-i", _music_track(music, music_volume, duck_key, total, work, music_start)]
        mix += "[2:a]"
        n = 3
    fc = f"{mix}amix=inputs={n}:normalize=0,alimiter=limit=0.95[a]"
    video = ["-map", "0:v", "-c:v", "copy"]
    if captions and timings:
        vf = _caption_filter(timings, width, height, font, voices.load_cast()["cast"], work)
        fc += f";[0:v]{vf}[v]"
        video = ["-map", "[v]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p"]
    ff.run(inputs + ["-filter_complex", fc] + video + ["-map", "[a]",
                     "-c:a", "aac", "-b:a", "192k", "-t", f"{total}", "-movflags", "+faststart", out_path])
    return Path(out_path), warnings


def preview(src, out, max_side=854, bitrate="900k"):
    """Small copy for Telegram (bots can only send up to 50 MB)."""
    vf = (f"scale='if(gt(iw,ih),{max_side},-2)':'if(gt(iw,ih),-2,{max_side})'")
    ff.run(["-i", src, "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-b:v", bitrate,
            "-maxrate", bitrate, "-bufsize", "2M", "-c:a", "aac", "-b:a", "96k",
            "-movflags", "+faststart", out])
    return Path(out)
