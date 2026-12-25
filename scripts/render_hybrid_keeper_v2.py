"""Compile validated shot direction for the original Keeper's Light sequence."""
import argparse
import json
import math
import random
import wave
from array import array

if __package__:
    from .render_bridge_short import main
else:
    from render_bridge_short import main

CAMERAS = frozenset(("establishing", "medium", "closeUp", "extremeCloseUp",
                     "reaction", "overShoulder", "tracking", "detail", "reveal", "exterior"))
ACTIONS = ("approach", "pull", "reveal", "exterior")
EMOTIONS = frozenset(("focus", "surprise", "relief"))
MOODS = frozenset(("cool", "warm"))
LINES = (
    "At dusk, Sera found the lantern cold.",
    "She pulled the brass lever. Nothing.",
    "Then it caught. Sera smiled.",
    "Light swept across the dunes.",
)
DIRECTION = [
    dict(camera="establishing", action="approach", emotion="focus", mood="cool"),
    dict(camera="medium", action="pull", emotion="focus", mood="cool"),
    dict(camera="reaction", action="reveal", emotion="relief", mood="warm"),
    dict(camera="exterior", action="exterior", emotion="relief", mood="warm"),
]


def compile_direction(shots):
    """Reject unexpected keys and values before sending plain data to the renderer."""
    if not isinstance(shots, list) or len(shots) != len(ACTIONS):
        raise ValueError("Expected four shots")
    fields = {"camera", "action", "emotion", "mood"}
    for shot, action in zip(shots, ACTIONS):
        if not isinstance(shot, dict) or set(shot) != fields:
            raise ValueError("Invalid shot fields")
        if not all(isinstance(value, str) for value in shot.values()):
            raise ValueError("Shot values must be strings")
        if (shot["action"] != action or shot["camera"] not in CAMERAS
                or shot["emotion"] not in EMOTIONS or shot["mood"] not in MOODS):
            raise ValueError("Unknown or out-of-order shot direction")
    return [dict(shot) for shot in shots]


def mix_foley(voice, timings, folder):
    """Mix original footfalls, lever clicks, and ignition against measured shot cuts."""
    with wave.open(str(voice), "rb") as source:
        if source.getsampwidth() != 2 or source.getnchannels() != 1:
            raise ValueError("Expected mono PCM16 narration")
        rate = source.getframerate()
        signal = array("h", source.readframes(source.getnframes()))
    rng = random.Random(166)
    events = [(timings[0] * p, 85, .13, 3400, .5) for p in (.23, .41, .57, .74)]
    events += [(timings[0] + timings[1] * p, 490, .13, 4900, .38) for p in (.32, .67)]
    events += [(sum(timings[:2]), 156, .65, 5300, .62)]
    for offset, hz, duration, volume, noise in events:
        start = round(offset * rate)
        for i in range(min(round(rate * duration), len(signal) - start)):
            time = i / rate
            envelope = min(1.0, time * 180) * math.exp(-5 * time / duration)
            sound = math.sin(math.tau * hz * time) * (1-noise) + rng.uniform(-noise, noise)
            signal[start+i] = max(-32768, min(32767, round(signal[start+i] + volume * sound * envelope)))
    out = folder / "voice-and-foley.wav"
    with wave.open(str(out), "wb") as target:
        target.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        target.writeframes(signal.tobytes())
    return out


def ai_direction():
    from content_system.cinematic import CreativeDirector
    from content_system.store import Store

    store = Store("data/runtime.sqlite")
    try:
        candidate = CreativeDirector().direct_hybrid(
            LINES, ACTIONS, dict(camera=CAMERAS, emotion=EMOTIONS, mood=MOODS), store)
        return compile_direction(candidate)
    finally:
        store.close()


if __name__ == "__main__":
    options = argparse.ArgumentParser(add_help=False)
    options.add_argument("--ai-direction", action="store_true")
    options.add_argument("--direction-only", action="store_true")
    args, remaining = options.parse_known_args()
    direction = ai_direction() if args.ai_direction else compile_direction(DIRECTION)
    if args.direction_only:
        print(json.dumps(direction, indent=2))
    else:
        main(remaining, scene_file="hybrid_keeper_v2.html", lines=LINES, sources=[],
             output_name="The-Keepers-Light-V2.mp4", default_output="data/hybrid-b",
             min_duration=8, direction=direction, soundtrack=mix_foley)
