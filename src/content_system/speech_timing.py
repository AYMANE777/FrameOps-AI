"""Optional recorded-take JSON fields (seconds on the same hashed mono WAV).
word_clock: {sha256, source: forced_alignment|manual_verified, words: [{word,start,end},...]}.
anchors: one object per scene, e.g. [{"action":{"word":"go","occurrence":2},"camera":{"word":"go"}},{}].
Without anchors the scene cut starts both phases. Provenance is declared by the
importer, not acoustically checked here. PCM segment durations use the live path.
"""
import math
import re
from .stick import verify


def tokens(text):
    return re.findall(r"\w+(?:['’]\w+)*", text.casefold().replace("’", "'"))


def number(x):
    return type(x) in (float, int) and math.isfinite(x)


def word_starts(entry, words, duration):
    clock = entry.get("word_clock")
    if clock is None:
        return None, "absent"
    if not isinstance(clock, dict) or clock.get("sha256") != entry["sha256"]:
        return None, "unbound"
    if clock.get("source") not in ("forced_alignment", "manual_verified"):
        return None, "unverified"
    rows = clock.get("words")
    if not isinstance(rows, list) or len(rows) != len(words):
        return None, "incomplete"
    starts, previous = [], 0
    for word, row in zip(words, rows):
        if not isinstance(row, dict) or not isinstance(row.get("word"), str) or tokens(row["word"]) != [word]:
            return None, "text mismatch"
        a, b = row.get("start"), row.get("end")
        if not number(a) or not number(b) or not previous <= a < b <= duration:
            return None, "invalid interval"
        starts.append(a)
        previous = b
    return starts, clock["source"]


def timeline(story, entry, duration, fps):
    """Resolve optional anchors by one-based occurrence within a scene.
    Word starts determine caption cuts. Silence stays with the preceding cue.
    Missing/invalid word clocks use whole phrase starts, never interpolation.
    """
    scenes = story["scenes"]
    verify(story["narration"], (s["narration"] for s in scenes))
    words, phrases, groups = [], [], []
    last = 0
    for scene, group in zip(scenes, entry["phrases"], strict=True):
        verify(scene["narration"], (line for end,line in group))
        groups.append((len(phrases), len(group), len(words)))
        for end, line in group:
            terms = tokens(line)
            if not terms or not number(end) or not last < end <= duration:
                raise ValueError("Invalid recorded phrase")
            phrases.append((len(words), last, line))
            words.extend(terms)
            last = end
    if abs(last-duration) > .001:
        raise ValueError("Incomplete recorded take")
    starts, reason = word_starts(entry, words, duration)
    cuts = [starts[k] if starts else a for k,a,_ in phrases] + [duration]
    cuts[0] = 0
    if any(round(a*1000) >= round(b*1000) for a,b in zip(cuts,cuts[1:])):
        raise ValueError("Collapsed caption interval")
    cues = [(cuts[i],cuts[i+1],line) for i,(_,_,line) in enumerate(phrases)]
    anchors = entry.get("anchors", [{} for _ in scenes])
    timings = []
    for scene,(first,count,offset),requests in zip(scenes,groups,anchors,strict=True):
        a,b = cuts[first],cuts[first+count]
        frames = round(b*fps)-round(a*fps)
        if frames < 1 or not isinstance(requests,dict) or not requests.keys() <= {"action","camera"}:
            raise ValueError("Invalid beat timing or anchor type")
        sync = {}
        for kind, request in requests.items():
            if not isinstance(request,dict) or not isinstance(request.get("word"),str):
                raise ValueError("Invalid cue word")
            hits = [offset+i for i,w in enumerate(tokens(scene["narration"])) if [w]==tokens(request["word"])]
            occurrence = request.get("occurrence",1)
            if type(occurrence) is not int or not 1 <= occurrence <= len(hits):
                raise ValueError("Missing cue occurrence")
            index = hits[occurrence-1]
            when = starts[index] if starts else max(cuts[j] for j in range(first,first+count) if phrases[j][0]<=index)
            frame = round(when*fps)-round(a*fps)
            if not 0 <= frame < frames-1:
                raise ValueError("No animation interval after cue")
            sync[kind] = frame
        scene.update(start=a,end=b,duration=b-a,frames=frames)
        scene.pop("sync",None)
        if sync:
            scene["sync"] = sync
        timings.append(b-a)
    quality = "imported words" if starts else "measured phrases" if entry.get("phrase_source")=="pcm_segments" else "estimated phrases"
    return cues, timings, dict(basis=quality,word_status=reason)
