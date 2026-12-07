"""Minimal Telegram Bot API client (just the calls this pipeline needs)."""
import json
import os

import requests


def _url(method):
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError(
            "TELEGRAM_BOT_TOKEN is empty. Add it under Settings > Secrets and variables > Actions > "
            "'Secrets' tab > New repository secret, named exactly TELEGRAM_BOT_TOKEN.")
    return f"https://api.telegram.org/bot{token}/{method}"


def _call(method, files=None, **params):
    if "reply_markup" in params and not isinstance(params["reply_markup"], str):
        params["reply_markup"] = json.dumps(params["reply_markup"])
    r = requests.post(_url(method), data=params, files=files, timeout=300)
    data = r.json()
    if not data.get("ok"):
        raise RuntimeError(f"Telegram {method} failed: {data}")
    return data["result"]


def chat_id():
    return os.environ["TELEGRAM_CHAT_ID"]


def send(text, buttons=None):
    params = {"chat_id": chat_id(), "text": text, "disable_web_page_preview": "true"}
    if buttons:
        params["reply_markup"] = {"inline_keyboard": buttons}
    return _call("sendMessage", **params)


def send_video(path, caption=""):
    with open(path, "rb") as f:
        return _call("sendVideo", files={"video": f}, chat_id=chat_id(),
                     caption=caption[:1000], supports_streaming="true")


def get_updates(offset=None):
    params = {"timeout": 0}
    if offset is not None:
        params["offset"] = offset
    return _call("getUpdates", **params)


def confirm_updates(last_update_id):
    """Tell Telegram we've handled everything up to last_update_id so it isn't sent again."""
    _call("getUpdates", offset=last_update_id + 1, timeout=0)


def answer_button(callback_id, text=""):
    """Stop the button's loading spinner. Telegram rejects this if the tap is old (the bot only
    checks every so often), which is harmless, so ignore that error."""
    try:
        _call("answerCallbackQuery", callback_query_id=callback_id, text=text)
    except RuntimeError:
        pass
