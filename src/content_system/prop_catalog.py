"""Local handhelds. Dimensions and anchors use scene units, Y up."""
import json
import re
from pathlib import Path

CATALOG = Path(__file__).resolve().parents[2] / "scripts/prop-catalog.json"
COLORS = "navy red amber teal ivory brown green pink silver".split()


def valid(parts):
    return (isinstance(parts, list) and 3 <= len(parts) <= 6 and all(
        isinstance(p, dict) and set(p) == set("xyzwhd") | {"shape", "color"}
        and p["shape"] in ("box", "sphere", "cone", "ring", "tube")
        and p["color"] in COLORS
        and all(type(p[k]) in (int, float) and (.03 if k in "whd" else -1) <= p[k] <= 1
                for k in "xyzwhd") for p in parts))


def resolve(asset, path=CATALOG):
    """Return provenance and renderer parts. Never load a path from the plan."""
    asset = asset if isinstance(asset, dict) else {}
    name = str(asset.get("name", "")).casefold()
    try:
        rows = json.loads(path.read_text(encoding="utf8"))
        matches = [r for r in rows if asset.get("kind") == "prop" and
                   any(re.search(r"\b" + re.escape(t) + r"\b", name) for t in r["tags"] if t)]
        if len(matches) == 1:
            r = matches[0]
            if (r["units"] != "scene" or r["ground"] != [0, 0, 0] or
                    not all(r[k] for k in ("id", "category", "license", "source"))):
                raise ValueError
            # Existing sculpture root is .14 above the palm at scale .215.
            grip = r["grip"]
            dims = r["dimensions"]
            if len(grip) != 3 or len(dims) != 3 or not all(0 < d <= 1 for d in dims):
                raise ValueError
            parts = []
            for shape, material, *v in r["parts"]:
                if len(v) != 6:
                    raise ValueError
                for i in range(3):
                    lo, hi = (0, dims[i]) if i == 1 else (-dims[i]/2, dims[i]/2)
                    if not lo-1e-6 <= v[i]-v[i+3] <= v[i]+v[i+3] <= hi+1e-6 or not lo <= grip[i] <= hi:
                        raise ValueError
                    v[i] -= grip[i] + (.14 if i == 1 else 0)
                parts.append(dict(zip("xyzwhd", (round(x/.215, 7) for x in v)),
                                  shape=shape, color=r["materials"][material]))
            if valid(parts):
                return r["id"], parts
    except (OSError, KeyError, ValueError, TypeError, OverflowError):
        pass
    cached = asset.get("parts")
    if isinstance(cached, dict) and valid(cached.get("object")):
        return "cached", cached["object"]
    # Small neutral parcel for missing or invalid geometry.
    return "placeholder", [dict(shape="box", color=c, x=0, y=0, z=0, w=w, h=h, d=d)
                           for c,w,h,d in [("brown",.7,.7,.55),("ivory",.1,.72,.57),
                                           ("ivory",.72,.1,.57)]]
