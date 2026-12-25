"""Validated local production submissions for the existing SQLite pipeline."""
from contextlib import closing
from functools import lru_cache
import os
import subprocess

from .providers import Ollama
from .store import Store


@lru_cache(maxsize=1)
def voices():
    if os.name != "nt":
        return []
    script = """$v=(New-Object -ComObject SAPI.SpVoice).GetVoices()
foreach($i in $v){if($i.GetAttribute('Language') -eq '409'){$i.GetDescription()}}"""
    return subprocess.check_output(["powershell.exe","-NoProfile","-Command",script],
                                   text=True,timeout=10,stderr=subprocess.DEVNULL).splitlines()


def stick_default(names):
    from .qwen_voice import VOICES
    return next((n for n in names if VOICES.get(n) == "Ryan"), next(iter(names), None))


def options():
    try:
        tags = Ollama().tags()
    except OSError:
        tags = []
    models = [m["name"] for m in tags if not m.get("remote_host")
              and "cloud" not in m["name"].lower() and "trading" not in m["name"].lower()]
    from .qwen_voice import ready, VOICES
    preferred = "qwen3.5-9b-q4km:latest"
    names = voices() + (list(VOICES) if ready() else [])
    return dict(models=sorted(models,key=lambda m:m!=preferred), voices=names, stick_default=stick_default(names))


def submit(root, fields, executor):
    from .cartoon import MODE, choose_art
    if not isinstance(fields,dict):
        raise ValueError("Invalid submission")
    fields=fields.copy()
    source=fields.pop("input_mode","auto")
    style=fields.pop("style","auto")
    review=fields.pop("review_plan",False)
    if source not in ("auto","script","idea","research") or style not in ("auto","heritage","sunlit","noir") or type(review)!=bool:
        raise ValueError("Invalid storyboard options")
    fields.setdefault("voice", None)
    if set(fields)!={"idea","renderer","model","voice","seconds","fps"}:
        raise ValueError("Invalid submission fields.")
    idea = fields["idea"]
    if not isinstance(idea,str) or not idea.strip() or "\x00" in idea:
        raise ValueError("Enter a story idea or complete script.")
    renderer = fields["renderer"]
    fps, seconds = fields["fps"], fields["seconds"]
    if type(fps)!=int or fps not in (24,30) or type(seconds)!=int or seconds<0:
        raise ValueError("Invalid duration or frame rate.")
    if source=="auto":
        source="script" if len(idea.split())>=65 else "idea"
    if renderer in ("kit","studio") and (source in ("script","research") or not 30<=seconds<=60):
        renderer="stick"
    if renderer=="kit":
        renderer="studio"
    if renderer not in ("studio","stick","illustration","comfy"):
        raise ValueError("Unsupported renderer.")
    if renderer!="stick" and (review or style!="auto" or source in ("script","research")):
        raise ValueError("Choose Stick 3D for script, style or storyboard controls.")
    if renderer in ("illustration","comfy") and (fps!=24 or not 30<=seconds<=60):
        raise ValueError("Classic needs 24 fps and a 30 to 60 second target. Use Stick 3D for automatic timing.")
    available = options()
    if renderer=="stick" and fields["voice"] in (None, ""):
        fields["voice"] = stick_default(available["voices"])
    needs_model=renderer!="stick" or source!="script"
    if (fields["model"] not in available["models"] and (needs_model or fields["model"]!="")) or fields["voice"] not in available["voices"]:
        raise ValueError("Select an installed local model and voice.")
    from .qwen_voice import VOICES
    if fields["voice"] in VOICES and renderer!="stick":
        raise ValueError("Select Stick 3D for Qwen3-TTS")
    if renderer=="comfy":
        choose_art()
    settings = dict(mode=MODE,renderer=renderer if renderer in ("studio","kit","stick") else "classic",
                    art=renderer if renderer in ("illustration","comfy") else "auto",
                    input_mode=source,style=style,review_plan=review,cartoon_demo=False,target_seconds=seconds,fps=fps,text_model=fields["model"],
                    voice_name=fields["voice"],voice_index=available["voices"].index(fields["voice"]))
    if fields["voice"] in VOICES:
        settings.update(qwen_speaker=VOICES[fields["voice"]],voice_index=-1)
    if renderer=="stick" and source=="script" and fields["model"]:
        settings["director_version"]=1
    root.mkdir(parents=True,exist_ok=True)
    with closing(Store(root/"runtime.sqlite")) as store:
        jid=store.create(idea if source=="script" else idea.strip(),settings)
    executor.submit(run,root,jid)
    return jid


def run(root,jid):
    from .pipeline import produce
    with closing(Store(root/"runtime.sqlite")) as store:
        job=store.get(jid)
        if job["state"]!="DISCOVERED" or job["attempts"]:
            return
        try:
            produce(store,jid,root/"jobs")
        except Exception as exc:
            # produce records failures after acquiring its lease. A separate worker may own it.
            if not store.get(jid)["attempts"] and not store.db.execute(
                    "SELECT 1 FROM locks WHERE name=?",("job:"+jid,)).fetchone():
                store.failure(jid,exc)
