"""Small helpers around the ffmpeg / ffprobe command-line tools."""
import json
import subprocess


def run(cmd):
    """Run an ffmpeg command and raise a readable error if it fails."""
    full = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"] + [str(c) for c in cmd]
    result = subprocess.run(full, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg failed:\n{' '.join(full)}\n\n{result.stderr[-3000:]}")


def probe(path):
    """Return ffprobe's JSON description of a media file."""
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        capture_output=True, text=True, check=True,
    )
    return json.loads(out.stdout)


def duration(path):
    return float(probe(path)["format"]["duration"])


def has_audio(path):
    return any(s.get("codec_type") == "audio" for s in probe(path)["streams"])
