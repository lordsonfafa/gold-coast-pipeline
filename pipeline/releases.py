"""Stores finished videos as private GitHub Releases (one per build).

Releases stay as drafts, which only you can see even though the repo is public.
Approving renames the draft; rejecting deletes it. Uses the `gh` command-line tool that GitHub Actions provides.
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


def mark_approved(tag, title):
    """Keep the release as a draft (drafts are only visible to you, even in a public repo)."""
    _gh("release", "edit", tag, "--title", title)
    return url(tag)


def delete(tag):
    _gh("release", "delete", tag, "--yes", "--cleanup-tag")
