"""Explicit account setup. Only sanitized status leaves the loopback server."""
import json
import os
import re
import threading
import time
from . import integrations as api

_lock=threading.Lock()
_checks={}


def status():
    ready=api.readiness()
    yt=ready["youtube"]
    return dict(telegram=dict(configured=ready["telegram"]["configured"],
                              environment=any(os.getenv(k) for k in api.TG_KEYS)),
                youtube=dict(configured=yt["token_file_exists"] or bool(yt["windows_credential_present"]),
                             dependencies=yt["oauth_dependencies"],publishing=yt["publishing_enabled"],
                             environment=yt["token_file_configured"]),
                checks=dict(_checks))


def verify_bot(token,chat,user):
    if not (re.fullmatch(r"[0-9]{5,16}:[A-Za-z0-9_-]{25,100}",token)
            and re.fullmatch(r"-?[1-9][0-9]{0,18}",chat)
            and re.fullmatch(r"[1-9][0-9]{0,18}",user)):
        raise ValueError()
    bot=api.telegram("getMe",{},token)
    target=api.telegram("getChat",{"chat_id":chat},token)
    if not bot.get("is_bot") or str(target.get("id"))!=chat:
        raise ValueError()
    if target["type"]=="private":
        if chat!=user:
            raise ValueError()
    else:
        member=api.telegram("getChatMember",{"chat_id":chat,"user_id":int(user)},token)
        if member["status"] not in ("member","administrator","creator") or str(member["user"]["id"])!=user:
            raise ValueError()
    return "@"+bot["username"]


def confirm(text):
    import ctypes
    if ctypes.windll.user32.MessageBoxW(None,text,"FrameOps · Confirm local setup",0x10000|0x104|0x30)!=6:
        raise PermissionError()


def desktop_client(client):
    cfg=client["installed"]
    if (cfg["auth_uri"]!="https://accounts.google.com/o/oauth2/auth"
            or cfg["token_uri"]!="https://oauth2.googleapis.com/token"
            or not re.fullmatch(r"[a-zA-Z0-9-]+\.apps\.googleusercontent\.com",cfg["client_id"])
            or not isinstance(cfg["client_secret"],str) or not cfg["client_secret"]):
        raise ValueError()
    return {"installed":{k:cfg[k] for k in ("auth_uri","token_uri","client_id","client_secret")}}


def perform(service,action,body):
    if service not in ("telegram","youtube") or action not in ("link","check"):
        raise ValueError()
    if not _lock.acquire(False):
        return {"error":"Another connection check is in progress."}
    try:
        if service=="telegram":
            if action=="link":
                if any(os.getenv(k) for k in api.TG_KEYS):
                    return {"error":"Telegram is managed by environment variables."}
                values=[body[k].strip() for k in ("token","chat","user")]
                name=verify_bot(*values)
                confirm(f"Authorize {name} for chat {values[1]} and reviewer {values[2]}? This replaces any saved Telegram configuration.")
                api.credential_store().set_password("autonomous-content-system","telegram",json.dumps(values))
                api.saved_telegram.cache_clear()
            else:
                name=verify_bot(*api.telegram_config())
        else:
            if action=="link":
                if os.getenv("YOUTUBE_TOKEN_FILE"):
                    return {"error":"YouTube is managed by YOUTUBE_TOKEN_FILE."}
                config=desktop_client(body)
                confirm("Start Google sign-in and save the authorized YouTube account? Publishing settings will not change.")
                api.oauth_setup(None,config)
            result=api.youtube_check()
            if not result.get("channel_found"):
                raise ValueError()
            name="Channel accessible"
        _checks[service]=dict(ok=True,label=name,at=time.time())
        return status()
    except PermissionError:
        return {"error":"Setup cancelled or access denied."}
    except Exception:
        if action=="check":
            _checks[service]=dict(ok=False,label="Check failed",at=time.time())
        return {"error":("Verify the token, chat and reviewer IDs. Start the bot in Telegram first."
                         if service=="telegram" else "Check the desktop OAuth client, Google consent and YouTube Data API access.")}
    finally:
        _lock.release()
