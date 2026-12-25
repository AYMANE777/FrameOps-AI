"""Telegram approval and explicitly enabled YouTube publishing."""
import json
from functools import lru_cache
import os
import secrets
import time
import urllib.parse
import urllib.request
from .providers import request


TG_KEYS=("TELEGRAM_BOT_TOKEN","TELEGRAM_CHAT_ID","TELEGRAM_USER_ID")


@lru_cache(maxsize=1)
def saved_telegram():
    try:
        values=json.loads(credential_store().get_password("autonomous-content-system","telegram") or "[]")
        if isinstance(values,list) and len(values)==3 and all(isinstance(x,str) for x in values):
            return tuple(values)
    except Exception:
        pass
    return ("","","")


def telegram_config():
    values=tuple(os.getenv(k,"") for k in TG_KEYS)
    return values if any(values) else saved_telegram()


def telegram(method, payload, token=None):
    token = token or telegram_config()[0]
    try:
        result = json.loads(request("https://api.telegram.org/bot" + token + "/" + method, payload))
    except Exception:
        raise RuntimeError("Telegram request failed") from None
    if not result.get("ok"):
        raise RuntimeError("Telegram request failed")
    return result["result"]


def approval_markup(jid, nonce):
    buttons = [{"text": label, "callback_data": action + ":" + jid + ":" + nonce}
               for label, action in (("Approve", "approve"), ("Reject", "reject"),
                                     ("Regenerate", "regenerate"))]
    if any(len(b["callback_data"].encode("utf-8")) > 64 for b in buttons):
        raise ValueError("Telegram callback exceeds 64 bytes")
    return {"inline_keyboard": [buttons]}


def notify(store, jid, decision=None):
    j = store.get(jid)
    if j["state"] != "AWAITING_APPROVAL":
        raise ValueError("Job is not awaiting approval")
    from .store import digest
    if digest(j["artifact"]) != j["hash"]:
        raise ValueError("Artifact changed")
    # Store a random callback capability locally; callback must match this exact hash.
    nonce = secrets.token_hex(10)
    chat = telegram_config()[1]
    story = j["data"].get("story") or {}
    title = str(story.get("title") or j["topic"])[:300]
    narration = str(story.get("narration") or story.get("script") or "")
    sources = "\n".join(str(s["url"]) for s in j["data"].get("sources", []))
    text = (title + "\n" + narration + "\nSources:\n" + sources +
            "\nQC: " + json.dumps(j["data"].get("qc", {})))
    telegram("sendMessage", {"chat_id": chat, "text": text[:4000]})
    caption = title + "\nSHA256: " + j["hash"]
    # Telegram accepts a multipart upload for the actual preview.
    token = telegram_config()[0]
    boundary = "----content" + secrets.token_hex(12)
    markup = approval_markup(jid, nonce)
    if decision:
        markup["inline_keyboard"] = [[next(b for b in markup["inline_keyboard"][0]
                                             if b["callback_data"].startswith(decision+":"))]]
    parts = []
    for key, val in {"chat_id": chat, "caption": caption, "reply_markup": json.dumps(markup)}.items():
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"\r\n\r\n{val}\r\n".encode())
    parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"video\"; filename=\"preview.mp4\"\r\nContent-Type: video/mp4\r\n\r\n".encode())
    from pathlib import Path
    import hashlib
    video = Path(j["artifact"]).read_bytes()
    if hashlib.sha256(video).hexdigest()!=j["hash"]:
        raise ValueError("Artifact changed")
    parts.append(video)
    parts.append(f"\r\n--{boundary}--\r\n".encode())
    req = urllib.request.Request("https://api.telegram.org/bot" + token + "/sendVideo",
                                 data=b"".join(parts), headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
    try:
        with urllib.request.urlopen(req, timeout=180) as res:
            if not json.load(res).get("ok"):
                raise RuntimeError("Telegram preview failed")
    except Exception:
        raise RuntimeError("Telegram preview failed") from None
    with store.db:
        store.db.execute("BEGIN IMMEDIATE")
        latest=store.get(jid)
        if latest["state"]!="AWAITING_APPROVAL" or latest["hash"]!=j["hash"]:
            raise ValueError("Review expired")
        store.db.execute("INSERT OR REPLACE INTO approval_tokens VALUES(?,?,?)", (jid, nonce, j["hash"]))


def callback(store, update, allowed_user, allowed_chat):
    q = update.get("callback_query", {})
    if str(q.get("from", {}).get("id")) != str(allowed_user) or not allowed_user:
        raise PermissionError("Unauthorized Telegram user")
    if str(q.get("message", {}).get("chat", {}).get("id")) != str(allowed_chat) or not allowed_chat:
        raise PermissionError("Unauthorized Telegram chat")
    action, jid, nonce = q["data"].split(":")
    j = store.get(jid)
    row = store.db.execute("SELECT token,hash FROM approval_tokens WHERE job=?",
                           (jid,)).fetchone()
    if not row or not secrets.compare_digest(row[0], nonce) or row[1] != j["hash"]:
        raise PermissionError("Invalid approval token")
    store.decide(jid, action, str(allowed_user), str(allowed_user))
    if action == "regenerate":
        store.regenerate(jid)
    return jid


def poll(store):
    _, chat, user = telegram_config()
    offset = 0
    while True:
        updates = telegram("getUpdates", {"offset": offset, "timeout": 30, "allowed_updates": ["callback_query"]})
        for update in updates:
            offset = update["update_id"] + 1
            try:
                callback(store, update, user, chat)
            except (ValueError, KeyError, PermissionError, OSError):
                pass
            qid = update.get("callback_query", {}).get("id")
            if qid:
                telegram("answerCallbackQuery", {"callback_query_id": qid})


SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.readonly",
          "https://www.googleapis.com/auth/yt-analytics.readonly"]


def readiness():
    """Report configuration presence without returning credential values."""
    import importlib.util
    from pathlib import Path
    configured = dict(zip(TG_KEYS,map(bool,telegram_config())))
    token_file = os.getenv("YOUTUBE_TOKEN_FILE")
    credential_present = None
    try:
        credential_present = bool(credential_store().get_password("autonomous-content-system", "youtube"))
    except (ImportError, RuntimeError, OSError):
        pass
    return {"telegram": {"configured": all(configured.values()),
                          "missing": [k for k, v in configured.items() if not v],
                          "live_verified": False},
            "youtube": {"publishing_enabled": os.getenv("YOUTUBE_ENABLED", "").lower() == "true",
                        "oauth_dependencies": all(importlib.util.find_spec(x) is not None for x in
                                                  ("google_auth_oauthlib", "googleapiclient", "keyring")),
                        "token_file_configured": bool(token_file),
                        "token_file_exists": bool(token_file and Path(token_file).is_file()),
                        "windows_credential_present": credential_present,
                        "live_verified": False}}


def youtube_check():
    """Check the authorized channel with a read-only request. Never uploads."""
    status = readiness()["youtube"]
    if not status["token_file_exists"] and not status["windows_credential_present"]:
        return {"authorized": False, "reason": "No YouTube OAuth credential is configured", "published": False}
    try:
        service, credentials = youtube_service()
        response = service.channels().list(part="id", mine=True).execute()
    except Exception:
        raise RuntimeError("YouTube authorization check failed; verify OAuth setup and API access") from None
    granted = getattr(credentials, "granted_scopes", None)
    return {"channel_found": bool(response.get("items")),
            "upload_scope_confirmed": (SCOPES[0] in granted) if granted else None,
            "published": False}


def credential_store():
    import keyring
    backend = keyring.get_keyring()
    if not type(backend).__module__.startswith("keyring.backends.Windows"):
        raise RuntimeError("Windows Credential Manager keyring backend required")
    return keyring


def oauth_setup(client_file,config=None):
    from google_auth_oauthlib.flow import InstalledAppFlow
    flow = (InstalledAppFlow.from_client_config(config, SCOPES) if config else
            InstalledAppFlow.from_client_secrets_file(client_file, SCOPES))
    credentials = flow.run_local_server(host="127.0.0.1", port=0, authorization_prompt_message=None, timeout_seconds=180)
    credential_store().set_password("autonomous-content-system", "youtube", credentials.to_json())


def youtube_service():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    token_file = os.getenv("YOUTUBE_TOKEN_FILE")
    if token_file:
        credentials = Credentials.from_authorized_user_file(token_file, SCOPES)
    else:
        token = credential_store().get_password("autonomous-content-system", "youtube")
        if not token:
            raise RuntimeError("Run oauth-setup first")
        credentials = Credentials.from_authorized_user_info(json.loads(token), SCOPES)
    return build("youtube", "v3", credentials=credentials, cache_discovery=False), credentials


def publish(store, jid, dry_run=True):
    j = store.get(jid)
    if dry_run:
        return {"dry_run": True, "state": j["state"], "job": jid}
    if os.getenv("YOUTUBE_ENABLED", "").lower() != "true":
        raise PermissionError("YouTube publishing is disabled")
    # Obtain client before claiming the job. An interrupted upload remains PUBLISHING
    # for manual reconciliation to avoid duplicate uploads.
    service, _ = youtube_service()
    from googleapiclient.http import MediaFileUpload
    j = store.begin_publish(jid)
    import shutil
    import tempfile
    from pathlib import Path
    from .store import digest
    story = j["data"]["story"]
    body = {"snippet": {"title": story["title"], "description": "\n".join(
        s["url"] for s in j["data"].get("sources", [])), "categoryId": "22"},
        "status": {"privacyStatus": "private"}}
    # Upload a verified snapshot so edits to the original cannot race the upload.
    with tempfile.TemporaryDirectory(prefix="upload-", dir=Path(j["artifact"]).parent) as temp:
        snapshot = Path(temp) / "approved.mp4"
        shutil.copyfile(j["artifact"], snapshot)
        if digest(snapshot) != j["approved_hash"]:
            raise PermissionError("Approval snapshot changed")
        response = service.videos().insert(part="snippet,status", body=body,
            media_body=MediaFileUpload(str(snapshot), mimetype="video/mp4", resumable=True)).execute()
    store.published(jid, response["id"])
    return response["id"]


def analytics(video_id):
    from googleapiclient.discovery import build
    _, credentials = youtube_service()
    service = build("youtubeAnalytics", "v2", credentials=credentials, cache_discovery=False)
    from datetime import date
    return service.reports().query(ids="channel==MINE", startDate="2020-01-01",
        endDate=date.today().isoformat(), metrics="views,estimatedMinutesWatched,averageViewDuration",
        filters="video==" + video_id).execute()


def collect_analytics(store, video_id):
    import re
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        raise ValueError("Invalid YouTube video ID")
    result = analytics(video_id)
    rows = result.get("rows", [])
    suggestions = []
    if rows:
        names = [c["name"] for c in result.get("columnHeaders", [])]
        metrics = dict(zip(names, rows[0]))
        views = metrics.get("views", 0)
        average = metrics.get("averageViewDuration", 0)
        if views:
            suggestions.append(f"Average view duration is {average} seconds. Review the opening and pacing alongside retention data.")
        else:
            suggestions.append("Wait for more views before drawing conclusions.")
    store.remember("analytics", video_id, json.dumps({"metrics": result, "suggestions": suggestions}), True)
    return {"metrics": result, "suggestions": suggestions}
