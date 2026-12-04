"""Downloads clips and music from a Google Drive folder using a service account.

Drive layout expected (inside the root folder you shared with the service account):
    ep01/shot01.mp4, shot02.mp4, ...
    music/ep01_theme.mp3, ...
"""
import json
import os
import re
from pathlib import Path

import requests
from google.auth.transport.requests import Request
from google.oauth2 import service_account

API = "https://www.googleapis.com/drive/v3/files"
SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]


def _session():
    info = json.loads(os.environ["GDRIVE_SA_JSON"])
    creds = service_account.Credentials.from_service_account_info(info, scopes=SCOPES)
    creds.refresh(Request())
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {creds.token}"
    return s


def _list(s, parent_id):
    files, token = [], None
    while True:
        params = {
            "q": f"'{parent_id}' in parents and trashed=false",
            "fields": "nextPageToken, files(id, name, mimeType)",
            "pageSize": 200, "supportsAllDrives": "true", "includeItemsFromAllDrives": "true",
        }
        if token:
            params["pageToken"] = token
        r = s.get(API, params=params, timeout=60)
        r.raise_for_status()
        data = r.json()
        files += data["files"]
        token = data.get("nextPageToken")
        if not token:
            return files


def _folder(s, parent_id, name):
    for f in _list(s, parent_id):
        if f["name"] == name and f["mimeType"].endswith(".folder"):
            return f["id"]
    raise FileNotFoundError(f"No folder named '{name}' in the Drive root folder")


def _download(s, file_id, dest):
    with s.get(f"{API}/{file_id}", params={"alt": "media", "supportsAllDrives": "true"},
               stream=True, timeout=300) as r:
        r.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    return dest


def download_clips(episode_id, dest):
    """Download every shotNN video for an episode. Returns {shot number: path}."""
    s = _session()
    root = os.environ["DRIVE_ROOT_FOLDER_ID"]
    folder = _folder(s, root, episode_id)
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    clips = {}
    for f in _list(s, folder):
        m = re.match(r"(?:shot)?\s*0*(\d+)\.(mp4|mov|webm|mkv)$", f["name"], re.IGNORECASE)
        if m:
            n = int(m.group(1))
            clips[n] = _download(s, f["id"], dest / f["name"])
    return clips


def download_music(filename, dest):
    s = _session()
    root = os.environ["DRIVE_ROOT_FOLDER_ID"]
    folder = _folder(s, root, "music")
    for f in _list(s, folder):
        if f["name"] == filename:
            return _download(s, f["id"], Path(dest) / filename)
    raise FileNotFoundError(f"Music file '{filename}' not found in the Drive 'music' folder")
