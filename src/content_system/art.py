"""Compile narrative features to a data-only Three.js production plan."""
import re
import json
from .providers import Ollama
from .telemetry import current


def sculpt(story, keys=("head","body","object","building"), client=None):
    """Ask the local model for bounded geometry when no specialist builder fits."""
    number = dict(type="number", minimum=-1, maximum=1)
    size = dict(type="number", minimum=.03, maximum=1)
    part = dict(shape=dict(enum=["box","sphere","cone","ring","tube"]),
                color=dict(enum=["navy","red","amber","teal","ivory","brown","green","pink","silver"]),
                x=number,y=number,z=number,w=size,h=size,d=size)
    item = dict(type="object",properties=part,required=list(part),additionalProperties=False)
    groups = {k:dict(type="array",items=item,minItems=3,maxItems=6)
              for k in keys}
    client=client or Ollama(store=current.get()[0] if current.get() else None)
    guidance = {
        ("head","body"): "Model only fitted headgear and costume for this role. The face exists already. "
                         "Use a solid base layer with overlapping recognizable occupational details.",
        ("building",): "Build a single recognizable landmark for the named place, repeated across the background. "
                       "Choose terrain, trees or architecture appropriate to this environment. Ground at y=-1.",
        ("object",): "Model only the named handheld object. Choose its defining silhouette and accurate colors. "
                     "Rings face camera, cylinders are vertical. Use symmetry and repeated features where appropriate."
    }
    parts = client.generate(json.dumps(story["premise"],ensure_ascii=False),
        schema=dict(type="object",properties=groups,required=list(groups),additionalProperties=False),
        system=guidance.get(keys, "Design distinct 3D miniatures for this story. Model the protagonist's head with face, "
        "torso with costume, key object and characteristic scenery separately.") + " Each local center is "
        "0,0,0. Y up, Z toward viewer. w h d are half sizes. Use all three dimensions. "
        "Compose overlapping solid shapes with contrasting details. Return JSON only.")
    return normalize(parts, keys)


def normalize(parts, keys=("head","body","object","building")):
    """Fit each local mesh assembly to its rig socket before Node validation."""
    if not isinstance(parts, dict) or set(parts) != set(keys):
        raise ValueError("Incomplete story geometry")
    for group in parts.values():
        if not isinstance(group, list) or not 3 <= len(group) <= 6:
            raise ValueError("Invalid primitive count")
        for part in group:
            if not isinstance(part, dict) or set(part) != set("xyzwhd") | {"shape", "color"}:
                raise ValueError("Invalid primitive")
            if part["shape"] not in ("box","sphere","cone","ring","tube") or part["color"] not in ("navy","red","amber","teal","ivory","brown","green","pink","silver"):
                raise ValueError("Invalid primitive material or shape")
            for k in "xyzwhd":
                n = part[k]
                if type(n) not in (int, float) or not -100 <= n <= 100 or (k in "whd" and n <= 0):
                    raise ValueError("Invalid primitive dimensions")
        for axis, size in zip("xyz", "whd"):
            lo = min(p[axis] - p[size] for p in group)
            hi = max(p[axis] + p[size] for p in group)
            radius = (hi - lo) / 2
            if radius < 1e-6:
                raise ValueError("Degenerate primitive dimensions")
            for p in group:
                p[axis] = max(-1, min(1, (p[axis] - (lo + hi) / 2) / radius))
                p[size] = min(1, max(.03, p[size] / radius))
    return parts


def sea_signal(place, text):
    return place == "sea" or "sonar" in text


def design(story, spec):
    premise=story["premise"]
    hero=premise["protagonist"].lower()
    place=premise["setting"].lower()+" "+story["topic"].lower()
    text=" ".join(s["narration"] for s in story["scenes"]).lower()
    def pick(source, rules):
        return next((key for key,pattern in rules.items() if re.search(r"\b(?:"+pattern+")",source)),"sculpt")
    suit=pick(hero,{"space":r"astronaut|cosmonaut|spaceman","chef":r"baker|chef|cook"})
    set_id=pick(place,{"sea":r"underwater|ocean|submerged|seabed","village":r"village|bakery|hamlet"})
    prop=pick(text,{"machine":r"machine|invention|device","sonar":r"sonar|sound waves|singing|voices|humm"})
    if prop=="sonar" and not sea_signal(set_id, text):
        prop="sculpt"
    if "basketball" in text and ("court" in text or "team" in text):
        suit, set_id, prop = "jersey", "court", "basketball"
    parts=sculpt(story) if "sculpt" in (suit,set_id,prop) else {}
    motions={"listen":r"hear|listen|voices|humm|sonar|whisper",
             "signal":r"song|sing|greet|choir|language|answer|silence",
             "operate":r"creat|invent|switch|press|oven|activat|shut",
             "build":r"build|shelter|repair","speak":r"tell|warn|council|share|decid",
             "discover":r"discover|city|surfac|reveal|realiz|watch",
             "run":r"run|rush|chas|escap","jump":r"jump|leap|bounc"}
    if set_id == "court":
        motions = {"cross":r"gorilla|costume|mascot", "pass":r"pass|team|basketball", **motions}
    shots=[]
    for scene,shot in zip(story["scenes"],spec["shots"],strict=True):
        move=pick(scene["narration"].lower(),motions)
        shots.append(dict(frames=shot["frames"],camera=shot["camera"],light=shot["light"],
                          move="travel" if move=="sculpt" else move))
    dial=bool(re.search(r"\b(clock|watch|timepiece|gauge|compass)\b",premise.get("concept",""),re.I))
    return dict(dial=dial,version=3,fps=spec["fps"],seed=spec["seed"],shots=shots,
                suit=suit,place=set_id,prop=prop,shelter="shelter" in text,blind="blind" in hero,parts=parts,
                accent=spec["actors"][0]["accent"])
