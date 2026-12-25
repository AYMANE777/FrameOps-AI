"""Compile local model decisions to bounded, data-only directions for the 3D stage."""
from .telemetry import tracked
import hashlib
import json
import re
from pathlib import Path

from .providers import Ollama, gpu_slot

OPTIONS = json.loads((Path(__file__).resolve().parents[2]/"scripts/studio.json").read_text())
FIELDS = ("world", "light", "action", "camera")


def seed(value):
    return int(hashlib.sha256(value.encode()).hexdigest()[:8], 16)


def schema(count=6):
    from .cartoon import obj, COLORS, SHAPES
    enum = lambda values: dict(type="string", enum=list(values))
    actor = obj(dict(name=dict(type="string", minLength=3, maxLength=12),
                     species=enum(OPTIONS["species"]), color=enum(COLORS), accent=enum(COLORS),
                     shape=enum(SHAPES)))
    shot = obj({**{k:enum(OPTIONS[k]) for k in FIELDS},
                "cast":enum(["hero","friend","both"]),
                "line":dict(type="string", minLength=65, maxLength=100)})
    return obj(dict(hero=actor, friend=actor, prop=enum(OPTIONS["prop"]),
                    shots=dict(type="array",items=shot,minItems=count,maxItems=count)))


def compile_story(idea, raw, duration):
    from .cartoon import validate_story
    cast = {}
    for role in ("hero","friend"):
        c = raw[role]
        if not re.fullmatch("[A-Za-z]{3,12}", c["name"]) or c["species"] not in OPTIONS["species"]:
            raise ValueError("Invalid cast")
        cast[role] = dict(c, appearance=c["species"], personality=role, clothing="flight scarf",
                          face="bright eyes", voice="warm")
    shots = raw["shots"]
    if not 6 <= len(shots) <= 8 or raw["prop"] not in OPTIONS["prop"]:
        raise ValueError("Invalid stage")
    scenes = []
    for i,s in enumerate(shots):
        if any(s[k] not in OPTIONS[k] for k in FIELDS) or not 1 <= len(s["line"].strip()) <= 160:
            raise ValueError("Invalid shot")
        roles = list(cast) if s["cast"]=="both" else [s["cast"]]
        if any(r not in cast for r in roles):
            raise ValueError("Invalid actor")
        scenes.append(dict(id=f"shot-{i+1}", duration=duration/len(shots),
                           characters=[cast[r]["name"] for r in roles], location=s["world"],
                           light=s["light"], camera=s["camera"], action=s["action"],
                           visual=raw["prop"], dialogue="", speaker="", narration=s["line"], sound="chime"))
    for scene in scenes:
        line = scene["narration"].lower()
        if scene["action"]=="swim" and scene["location"]!="reef":
            scene["action"]="run"
        for phrase, action in (("release|send|launch|toss","release"),("lift|rais|hoist","lift"),
                               ("look|search|find","search"),("jump|leap","jump"),("danc","dance")):
            if re.search(r"\b("+phrase+")",line):
                scene["action"]=action
                break
    direct(scenes, [c["name"] for c in cast.values()])
    return validate_story(dict(title=idea[:100], hook=scenes[0]["narration"], characters=list(cast.values()),
                               scenes=scenes, stage="studio"))


def direct(scenes, names):
    """Resolve contradictory model directions before writing the timed voice track."""
    used = set()
    launch = any(s["action"]=="release" for s in scenes)
    for i,scene in enumerate(scenes):
        if scene["camera"] in used:
            choices = [x for x in OPTIONS["camera"] if x not in used]
            if choices:
                scene["camera"] = choices[seed(scene["narration"]) % len(choices)]
        used.add(scene["camera"])
        if launch:
            if i==len(scenes)-1:
                scene["action"]="release"
            elif i==len(scenes)-2:
                scene["action"]="lift"
            elif scene["action"] in ("release","lift"):
                scene["action"] = "reach" if i%2 else "jump"
        if i==0 or i>=len(scenes)-2 or any(n.lower() in scene["narration"].lower() for n in names
                                            if n not in scene["characters"]):
            scene["characters"]=names[:]
        if i and scene["action"]==scenes[i-1]["action"]:
            choices=[x for x in ("search","walk","reach","jump","run") if x!=scene["action"]]
            scene["action"]=choices[seed(scene["narration"])%len(choices)]


def finished(line):
    return (isinstance(line,str) and 20 <= len(line.strip()) <= 160
            and line.strip()[-1] in ".!?"
            and not re.search(r"\b(a|an|the|and|to|of|for|from|with|on|in|at|their|its|into)[.!?]$",line.strip(),re.I))


def visual_proxy(draft,shot,prop,line):
    """Select approximations for unsupported sets. Never rewrite the script."""
    context=(draft["setting"]+" "+draft["concept"]).lower()
    worlds={"reef":r"ocean|underwater|submarine|coral|reef",
            "snow":r"snow|glacier|arctic", "forest":r"forest|woodland|jungle",
            "desert":r"desert|dune", "moon":r"moon|lunar",
            "city":r"town|city|village|shop|kitchen|bakery"}
    world=next((w for w,pattern in worlds.items() if re.search(pattern,context)),shot["world"])
    explicit=next((item for item in OPTIONS["prop"] if re.search(r"\b"+item+r"s?\b",context)),None)
    prop=explicit or ("lantern" if re.search("machine|device|engine|mechanism",context) else "orb")
    moves={"swim":"swim|div(e|ing)|float", "search":"search|listen|hear|scan|feel|discover",
           "jump":"jump|leap", "dance":"dance|celebrat", "run":"run|sprint|rush",
           "lift":"lift|rais|hoist", "release":"release|toss|drop|throw",
           "reach":"reach|touch|build|create|communicat|mix|press|grab|tap"}
    action=next((act for act,pattern in moves.items() if re.search(r"\b("+pattern+")",line,re.I)),None)
    if not action:
        action=shot["action"] if shot["action"] in ("walk","reach","search") else "search"
    if action=="swim" and world!="reef":
        action="walk"
    return dict(world=world,prop=prop,action=action)


def stage_story(idea, draft, raw, duration):
    """Attach visual approximations without feeding them back to the narrator."""
    from .cartoon import validate_story
    lines=draft["lines"]
    if not isinstance(raw,dict) or not isinstance(raw.get("shots"),list) or len(raw["shots"])!=len(lines):
        raise ValueError("Invalid shot count")
    for shot,line in zip(raw["shots"],lines):
        shot["line"]=line
    # Blocking labels are internal identifiers. They never supply the narrator's character name.
    for role, label in (("hero", "Primary"), ("friend", "Secondary")):
        if not isinstance(raw.get(role), dict):
            raise StoryError("Missing blocking actor")
        raw[role]["name"] = label
    story=compile_story(idea,raw,duration)
    hero=story["characters"][0]
    original=hero["name"]
    hero.update(role=draft["protagonist"],appearance=draft["protagonist"],clothing="stylized costume")
    name=draft["name"].strip()
    if not re.fullmatch(r"[A-Za-z][A-Za-z '-]{0,19}",name):
        raise ValueError("Invalid protagonist name")
    hero["name"]=name
    friend=story["characters"][1]
    if friend["name"].casefold()==name.casefold():
        friend["name"]="Supporting actor"
    story["premise"]={k:draft[k] for k in ("protagonist","setting","concept","conflict")}
    story["topic"]=idea
    story["visual_mode"]="story3d"
    # The original closed stage vocabulary stays in blocking only.
    for scene,line,shot in zip(story["scenes"], lines,raw["shots"]):
        scene["characters"]=[name if n==original else friend["name"] for n in scene["characters"]]
        scene["blocking"]=visual_proxy(draft,shot,scene["visual"],line)
        scene.update(location=draft["setting"],action=line,visual=draft["concept"])
    return validate_story(story)


@tracked
def write(idea,store,duration):
    from .narrative import write_story, generate, record, StoryError
    count=min(8,max(6,round(duration/7)))
    client=Ollama(store=store)
    with gpu_slot(store):
        try:
            draft,attempt=write_story(client,store,idea,count)
            count=len(draft["lines"])
            plan=schema(count)
            shot=plan["properties"]["shots"]["items"]
            del shot["properties"]["line"]
            shot["required"].remove("line")
            prompt=("Stage this fixed script using the closest available symbolic rigs and locations. "
                    "Keep the named lead on camera. Use only the hero for solo action. "
                    "Vary camera moves. Use reef for underwater, city for a settlement. "
                    "Use a robot for technical roles. Prefer an orb for abstract phenomena. "
                    "Never invent a crystal unless explicitly requested. "
                    "Brief: "+idea+" Script: "+json.dumps(draft["lines"]))
            raw=generate(client,store,"blocking",prompt,plan,1)
            story=stage_story(idea,draft,raw,duration)
            story["generation"]=dict(model=client.model,attempts=attempt,fallback=False,semantic_review="verbatim" if draft.get("supplied") else "passed")
            return story
        except Exception as exc:
            message=str(exc) if isinstance(exc,StoryError) else "Studio generation failed: "+type(exc).__name__
            record(store,dict(task="generation_failed",model=client.model,error=message,fallback=False))
            raise StoryError(message) from exc


def directions(story, timings, fps):
    from .cartoon import COLORS, SHAPES
    actors = story["characters"]
    names = [c["name"] for c in actors]
    cast = [dict(species=c["species"],color=COLORS[c["color"]],accent=COLORS[c["accent"]],
                 shape=c["shape"],seed=seed(c["name"])) for c in actors]
    shots, elapsed, start = [], 0., 0
    for s,t in zip(story["scenes"],timings,strict=True):
        elapsed += t
        end = round(elapsed*fps)
        stage=s.get("blocking",dict(world=s["location"],prop=s["visual"],action=s["action"]))
        shots.append(dict(world=stage["world"], light=s["light"], prop=stage["prop"], action=stage["action"],
                          camera=s["camera"], cast=[names.index(n) for n in s["characters"]],frames=end-start))
        start = end
    if (len(cast)!=2 or any(c["species"] not in OPTIONS["species"] or c["shape"] not in SHAPES for c in cast)
            or any(any(s[k] not in OPTIONS[k] for k in (*FIELDS,"prop")) for s in shots)):
        raise ValueError("Invalid studio plan")
    return dict(version=2, fps=fps, seed=seed(story["title"]), actors=cast, shots=shots)
