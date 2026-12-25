"""Measured narration, bounded capture batches and review artifacts for Kit v4."""
import json
import re
import subprocess
import tempfile
import wave
from itertools import accumulate
from pathlib import Path

from . import media, kit, prop_catalog
from .cartoon import read_cues
from .animation_audio import mix_action_audio
from .stick import verify, signature
from .store import digest
from .telemetry import tracked, current


def batches(rows, size=10):
    for i in range(0,len(rows),size):
        yield i,rows[i:i+size]


def recorded_voice(folder, story, speaker, fps):
    """Optional local PCM take with contiguous, scene-aligned phrase boundaries."""
    base = folder.parent.parent/"narration"/signature(speaker+"\n"+story["narration"])
    if not base.with_suffix(".json").is_file():
        return None
    entry = json.loads(base.with_suffix(".json").read_text(encoding="utf8"))
    path = base.with_suffix(".wav")
    if digest(path)!=entry["sha256"]:
        raise ValueError("Narration hash mismatch")
    with wave.open(str(path)) as reader:
        duration=reader.getnframes()/reader.getframerate()
    from .speech_timing import timeline
    cues,timings,source=timeline(story,entry,duration,fps)
    import shutil
    mixed=mix_action_audio(path,timings,folder,[dict(action=s["sound"]) for s in story["scenes"]])
    shutil.copyfile(mixed,folder/"voice.wav")
    media.write_cues(cues,folder)
    return dict(story=story,duration=duration,scene_timings=timings,alignment="recorded phrase cues",speech_timing=source,
                voice=str(folder/"voice.wav"),audio_hash=digest(folder/"voice.wav"),caption_hash=digest(folder/"captions.srt"))


@tracked
def voice(folder, story, index, fps, speaker=None):
    if speaker:
        take=recorded_voice(folder, story, speaker, fps)
        if take:
            return take
    scenes=story["scenes"]
    offset=0
    all_cues=[]
    timings=[]
    with wave.open(str(folder/"voice.wav"),"wb") as output:
        for start,group in batches(scenes):
            parts=[media.caption_segments(s["narration"],6) for s in group]
            phrases=[line for part in parts for line in part]
            with tempfile.TemporaryDirectory(dir=folder) as wd:
                tmp=Path(wd)
                kwargs = dict(provider="qwen3", speaker=speaker, cache=folder/"qwen-cache") if speaker else {}
                path,_,method=media.narrate_aligned(" ".join(phrases),tmp,voice_index=index,segments=phrases,**kwargs)
                if method!="measured phrase durations":
                    raise ValueError("Measured phrase audio required")
                cues=read_cues(tmp/"captions.srt")
                if len(cues)!=len(phrases) or any(b<=a for a,b,_ in cues):
                    raise ValueError("Missing spoken phrase")
                boundaries=list(accumulate(map(len,parts),initial=0))
                lengths=[cues[b-1][1]-cues[a][0] for a,b in zip(boundaries,boundaries[1:])]
                mixed=mix_action_audio(path,lengths,tmp,[dict(action=s["sound"]) for s in group])
                with wave.open(str(mixed),"rb") as audio:
                    rate=audio.getframerate()
                    if not start:
                        output.setparams(audio.getparams())
                    if rate!=output.getframerate():
                        raise ValueError("Voice format changed")
                    offset=output.tell()/rate
                    output.writeframesraw(audio.readframes(audio.getnframes()))
                pos=0
                for s,part in zip(group,parts,strict=True):
                    a=offset+cues[pos][0]
                    pos+=len(part)
                    b=offset+cues[pos-1][1] if pos<len(cues) else output.tell()/rate
                    s.update(start=a,end=b,duration=b-a,frames=round(b*fps)-round(a*fps))
                    if s["frames"]<1:
                        raise ValueError("Empty scene audio")
                    timings.append(b-a)
                all_cues.extend((a+offset,b+offset,line) for a,b,line in cues)
        duration=output.tell()/output.getframerate()
    verify(story["narration"],(x[2] for x in all_cues))
    media.write_cues(all_cues,folder)
    return dict(story=story,duration=duration,scene_timings=timings,alignment=f"measured Qwen3-TTS {speaker} phrases" if speaker else "measured SAPI phrases",
                voice=str(folder/"voice.wav"),audio_hash=digest(folder/"voice.wav"),caption_hash=digest(folder/"captions.srt"))


def design(asset, actor_line=""):
    """Route individual entities, never whole stories, to supported mesh builders."""
    label = asset["name"].strip().casefold()
    if asset["kind"] == "place":
        if re.search(r"\borchards?\b", label):
            return "orchard"
        if re.fullmatch(r"(?:the )?(?:mars|red planet|martian (?:surface|desert|plain))", label):
            return "martian"
        # Match the named place only. Keep ambiguous combinations on the custom path.
        layouts = {layout for layout, pattern in (
            ("harbor", r"\b(?:harbou?rs?|marinas?|seaports?)\b"),
            ("library", r"\blibrar(?:y|ies)\b"),
            ("lab", r"\b(?:labs?|laborator(?:y|ies))\b"),
        ) if re.search(pattern, label)}
        if len(layouts) == 1:
            return layouts.pop()
    if asset["kind"] == "prop":
        if re.search(r"\bhoneycomb\b", label):
            return "comb"
        if re.search(r"\bgyroscope\b", label):
            return "gyro"
    if asset["kind"] == "actor":
        look = asset["look"] + " " + label
        role = re.search(re.escape(label) + r"\s+(?:the |an? )?(astronaut|beekeeper)\b", actor_line, re.I)
        if role:
            look += " " + role[1]
        if re.search(r"\bastronaut|\bspace ?suit", look, re.I):
            return "eva"
        if re.search(r"\bbeekeeper|\bapiarist", look, re.I):
            return "apiary"
    return "custom"


_SWATCH = dict(white="ivory", yellow="amber", blue="navy", grey="silver", gray="silver",
                **{c:c for c in prop_catalog.COLORS})


def apply_brief(story, scene, shot, brief):
    """Only use matched nouns and renderer palette enums. Never forward source text."""
    if not isinstance(brief,dict):
        return
    rows, sources = brief.get("observed"), brief.get("sources")
    if not isinstance(rows,dict) or not isinstance(sources,dict) or not 1 <= len(rows) <= 5:
        return
    fields={"environment","attire","props","materials","colors"}
    for key,row in rows.items():
        if (not isinstance(key,str) or not re.fullmatch("[a-f0-9]{64}",key)
                or not isinstance(sources.get(key),dict) or not isinstance(row,dict)
                or set(row)!=fields or any(not isinstance(v,str) or len(v)>180 or
                    not re.fullmatch(r"[a-zA-Z ,./'-]*",v) for v in row.values())):
            return
    assets=story["assets"]
    def words(text):
        return {w.rstrip("s") for w in re.findall("[a-z]+",text.lower()) if len(w)>=3}
    def locked(asset):
        return words(story.get("narration","")+" "+asset["name"]+" "+asset.get("look","")) & (
            set(_SWATCH)|{"black","purple","orange","gold","violet","crimson","beige"})
    g=shot["geometry"]
    place=assets[scene["place_id"]]
    prop=assets.get(scene.get("prop_id"))
    ids=[]
    for key,r in rows.items():
        palette=list(dict.fromkeys(_SWATCH[c] for c in re.findall("[a-z]+",r["colors"].lower()) if c in _SWATCH))
        if (g["terrain"] in {"lab","library","workshop","observatory"} and not locked(place)
                and g["terrain"] in words(r["environment"]) and len(palette)>=2 and "palette" not in g):
            g["palette"]=palette[:3]
            ids.append(key)
        if (prop and not locked(prop) and "object" in g and words(prop["name"]) & words(r["props"])
                and "glass" in r["materials"].lower().split(", ") and "ivory" in palette):
            g["object"]=[dict(part,color="ivory") if part["color"]=="silver" else part for part in g["object"]]
            ids.append(key)
        for actor,index in zip(shot["cast"],scene["cast"]):
            a=assets[story["characters"][index]["id"]]
            attire=r["attire"].lower().split()
            if (attire and attire[0] in _SWATCH and not locked(a) and words(a.get("look",""))
                    and words(a["look"]) <= words(r["attire"])):
                actor["geometry"]["body"]=[dict(part,color=_SWATCH[attire[0]]) if part["color"] in ("silver","ivory")
                                          else part for part in actor["geometry"]["body"]]
                ids.append(key)
    if ids:
        g["sourceIds"]=list(dict.fromkeys(ids))


def plan(story, fps, start, group, preview=False):
    shots=[]
    actors=story["characters"]
    for s in group:
        shots.append(dict(effect=s.get("effect","none"),blackout=s.get("blackout",False),frames=1 if preview else s["frames"],camera=s["camera"],light=s["light"],
            set=s["location"],motion=s["action"],prop=s["visual"],emotion=s["emotion"],
            cast=[dict(role=actors[i]["appearance"],seed=actors[i]["seed"]) for i in s["cast"]]))
        if s.get("sync") and not preview:
            shots[-1]["sync"]=s["sync"]
        if s["visual"]=="clock":
            shots[-1]["cast"][0]["role"]="artisan"
        elif "assets" in story:
            assets=story["assets"]
            shot=shots[-1]
            shot["geometry"]=dict(terrain=design(assets[s["place_id"]]), item="custom", building=assets[s["place_id"]]["parts"]["building"])
            if s["prop_id"]:
                prop = assets.get(s["prop_id"])
                source, parts = prop_catalog.resolve(prop)
                if source == "cached" and isinstance(prop.get("name"), str) and prop.get("kind") == "prop":
                    shot["geometry"]["item"] = design(prop)
                shot["geometry"]["object"] = parts
            for actor,index in zip(shot["cast"],s["cast"]):
                if s.get("tracks"):
                    track=s["tracks"][s["cast"].index(index)]
                    if track["actor"]!=index:
                        raise ValueError("Actor track mismatch")
                    actor["track"]={k:track[k] for k in ("start","end","action","contact")}
                asset=assets[actors[index]["id"]]
                line=next((r["narration"] for r in story["scenes"] if index in r["cast"]), "")
                actor["geometry"]=dict(asset["parts"], costume=design(asset,line))
            apply_brief(story,s,shot,story.get("visual_brief"))
    return dict(version=4,parts=story.get("parts",{}),seed=story["seed"],fps=fps,style=story["style"],shots=shots,
                offset=start,total=len(story["scenes"]),preview=preview)


def capture(folder,story,fps,preview):
    from PIL import Image,ImageStat
    ff=media.executable("ffmpeg")
    clips=[]
    total=0
    for start,group in batches(story["scenes"]):
        spec=plan(story,fps,start,group,preview)
        with tempfile.TemporaryDirectory(dir=folder) as wd:
            tmp=Path(wd)
            result=kit.capture(spec,tmp)
            total+=result["count"]
            frame=0
            for n,shot in enumerate(spec["shots"]):
                with Image.open(tmp/f"{frame+shot['frames']//2:05d}.jpg") as im:
                    if im.size!=(1080,1920) or ImageStat.Stat(im.convert("L")).stddev[0]<6:
                        raise ValueError(f"Blank or malformed shot {start+n+1}")
                    im.thumbnail((360,640))
                    im.save(folder/f"still-{start+n}.jpg",quality=91)
                frame+=shot["frames"]
            if not preview:
                clip=f"batch-{start}.mp4"
                subprocess.run([ff,"-loglevel","error","-y","-framerate",str(fps),"-i",str(tmp/"%05d.jpg"),
                    "-c:v","libx264","-threads","4","-preset","veryfast","-pix_fmt","yuv420p",
                    "-video_track_timescale",str(fps*1000),clip],cwd=folder,check=True,timeout=1800)
                clips.append("file '"+clip+"'")
    return clips,dict(version=4,shots=story["scenes"],fps=fps,count=total,gpu=result["gpu"])


@tracked
def render(folder,data):
    story=data["story"]
    fps=data["fps"]
    if digest(folder/"voice.wav")!=data["audio_hash"] or digest(folder/"captions.srt")!=data["caption_hash"]:
        raise ValueError("Audio assets changed")
    clips,manifest=capture(folder,story,fps,False)
    if current.get():
        store,jid=current.get()
        with store.db:
            store.event(jid,"ASSEMBLY_STARTED","FFmpeg")
    (folder/"clips.txt").write_text("\n".join(clips)+"\n",encoding="ascii")
    ff=media.executable("ffmpeg")
    filters="fps="+str(fps)+",subtitles=captions.srt:force_style='FontName=Arial,FontSize=13,Bold=1,Outline=2,MarginV=46'"
    recorded=data.get("alignment")=="recorded phrase cues"
    if recorded:
        filters=filters.replace("MarginV=46","MarginV=76").replace("FontSize=13","FontSize=16")
    subprocess.run([ff,"-loglevel","error","-y","-f","concat","-safe","1","-i","clips.txt","-i","voice.wav",
        "-vf",filters,"-c:v","libx264","-threads","4","-preset","veryfast",
        "-af",("loudnorm=I=-14:TP=-2:LRA=7,aresample=192000,volume=0.65dB,alimiter=limit=0.72:attack=5:release=45:level=false:latency=true,aresample=48000" if recorded else "loudnorm=I=-16:TP=-1.5:LRA=10,aresample=48000"),"-c:a","aac","-movflags","+faststart",
        "assembly.mp4"],cwd=folder,check=True,timeout=max(900,data["duration"]*5))
    path=folder/"video.mp4"
    (folder/"assembly.mp4").replace(path)
    return path,manifest


def audit(job):
    data=job["data"]
    story=data["story"]
    text=story["narration"]
    path=Path(job["artifact"])
    if signature(text)!=story["source_hash"] or (data["input_mode"]=="script" and job["topic"]!=text):
        raise ValueError("Script changed after submission")
    verify(text,(s["narration"] for s in story["scenes"]))
    last=0
    names={a["name"] for a in story["characters"]}
    for s in story["scenes"]:
        if not s["characters"] or not set(s["characters"]).issubset(names) or not s["location"]:
            raise ValueError("Missing storyboard character or location")
        if abs(s["start"]-last)>.002 or s["end"]<=s["start"]:
            raise ValueError("Discontinuous scene timeline")
        last=s["end"]
    if abs(last-data["duration"])>.002:
        raise ValueError("Final scene does not cover narration")
    cues=read_cues(path.with_name("captions.srt"))
    verify(text,(c[2] for c in cues))
    if abs(cues[0][0])>.001 or abs(cues[-1][1]-data["duration"])>.01 or any(abs(a-b)>.002 for (_,a,_),(b,_,_) in zip(cues,cues[1:])):
        raise ValueError("Phrase gaps or missing ending")
    if digest(path)!=job["hash"] or digest(path.with_name("voice.wav"))!=data["audio_hash"] or digest(path.with_name("captions.srt"))!=data["caption_hash"]:
        raise ValueError("Production assets changed")
    report=kit.qc(path,data)
    if (report["frames"]!=data["kit_manifest"]["count"] or
            report["frames"]!=sum(s["frames"] for s in story["scenes"])):
        raise ValueError("Frame loss in assembly")
    report.update(captions=data["alignment"],source_hash=signature(text),phrase_count=len(cues),
                  visual="Frame bounds and shot contrast checked. Human review required for fidelity and contact.")
    return report
