"""Checks Telegram for your commands and button taps. Runs every hour on GitHub Actions.

Commands you can send the bot:
    /build 1    build episode 1 (picked up at the next hourly check)
    /help       list commands
Buttons under a preview: Approve / Redo / Reject.

If a build was requested, this writes `build=<number>` to $GITHUB_OUTPUT so the workflow's
next step (which installs ffmpeg) runs it. Approvals are handled here directly.
"""
import os
import sys
from pathlib import Path

import yaml

from . import releases, telegram

ROOT = Path(__file__).resolve().parent.parent

HELP = ("Commands:\n"
        "/build N  build episode N from the clips in Drive (ep0N folder)\n"
        "/help  show this\n\n"
        "Checks run every hour, so allow up to an hour for a reply. For an instant build, "
        "open GitHub > Actions > Studio bot > Run workflow and enter the episode number.")


def _set_output(key, value):
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a") as f:
            f.write(f"{key}={value}\n")
    print(f"{key}={value}")


def _episode(number):
    return yaml.safe_load((ROOT / "episodes" / f"ep{int(number):02d}.yaml").read_text(encoding="utf-8"))


def handle_button(cb):
    action, number, tag = cb["data"].split("|", 2)
    if action == "a":
        link = releases.publish(tag)
        telegram.answer_button(cb["id"], "Approved")
        from .build import metadata_text
        telegram.send(f"Approved. Download the full-quality videos here:\n{link}\n\n"
                      "Upload both in YouTube Studio with this info:")
        telegram.send(metadata_text(_episode(number)))
    elif action == "r":
        telegram.answer_button(cb["id"], "OK")
        telegram.send(f"To redo: replace the weak shots in Drive (same file names, e.g. shot07.mp4), "
                      f"or edit episodes/ep{int(number):02d}.yaml, then send /build {number}.\n"
                      f"(This draft stays until you approve or reject it.)")
    elif action == "x":
        releases.delete(tag)
        telegram.answer_button(cb["id"], "Rejected")
        telegram.send(f"Rejected and deleted build {tag}.")


def main():
    updates = telegram.get_updates()
    if not updates:
        print("No new messages.")
        return
    # Confirm first, so a crash can't make the same command repeat forever.
    telegram.confirm_updates(updates[-1]["update_id"])

    mine = str(telegram.chat_id())
    build = None
    for u in updates:
        if "callback_query" in u:
            cb = u["callback_query"]
            if str(cb["message"]["chat"]["id"]) == mine:
                try:
                    handle_button(cb)
                except Exception as e:
                    telegram.send(f"Couldn't do that: {e}"[:3500])
            continue
        msg = u.get("message") or {}
        if str(msg.get("chat", {}).get("id")) != mine:
            continue  # ignore anyone who isn't you
        text = (msg.get("text") or "").strip()
        if text.startswith("/build"):
            parts = text.split()
            if len(parts) == 2 and parts[1].isdigit():
                build = int(parts[1])
                telegram.send(f"Building episode {build} now. Previews in about 10 minutes.")
            else:
                telegram.send("Use it like this: /build 1")
        elif text.startswith(("/help", "/start")):
            telegram.send(HELP)

    if build is not None:
        _set_output("build", build)


def print_chat_ids():
    """Setup helper: shows the chat id of whoever messaged the bot recently."""
    for u in telegram.get_updates():
        chat = (u.get("message") or {}).get("chat")
        if chat:
            print(f"chat id {chat['id']}  ({chat.get('first_name', '')} {chat.get('username', '')})")


if __name__ == "__main__":
    print_chat_ids() if "--chat-ids" in sys.argv else main()
