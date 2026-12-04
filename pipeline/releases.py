"""Stores finished videos as private GitHub Releases (one per build).

A draft release = waiting for your approval. Approving publishes it inside the private
repo; rejecting deletes it. Uses the `gh` command-line tool that GitHub Actions provides.
"""
import subprocess


def _gh(*args):
    r = subprocess.run(["gh", *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args)} failed: {r.stderr}")
    return r.stdout.strip()


def create_draft(tag, title, notes, files):
    _gh("release", "create", tag, *[str(f) for f in files], "--draft", "--title", title, "--notes", notes)
    return url(tag)


def url(tag):
    return _gh("release", "view", tag, "--json", "url", "-q", ".url")


def publish(tag):
    _gh("release", "edit", tag, "--draft=false")
    return url(tag)


def delete(tag):
    _gh("release", "delete", tag, "--yes", "--cleanup-tag")
