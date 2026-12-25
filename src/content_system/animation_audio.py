"""Generate deterministic, original Foley at animation action cues."""
import math
import random
from array import array
import wave


def mix_action_audio(voice, timings, folder, shots):
    with wave.open(str(voice), "rb") as reader:
        if reader.getnchannels() != 1 or reader.getsampwidth() != 2:
            raise ValueError("Animation Foley requires mono PCM16 speech")
        rate = reader.getframerate()
        pcm = array("h", reader.readframes(reader.getnframes()))
    cues = {
        "step": [(p,89,.14,2600,.5) for p in (.12,.37,.62,.87)],
        "click": [(.52,780,.12,3200,.32)],
        "string": [(.09,440,.81,1700,.01),(.11,880,.68,620,.01),(.58,659,.78,1250,.01)],
        "chime": [(.45,960,.52,2400,.02),(.56,1440,.42,1600,.01)],
        "approach": [(p,78,.16,3400,.62) for p in (.24,.43,.60,.78)],
        "operate": [(.28,350,.10,3800,.42),(.70,240,.17,3400,.50)],
        "react": [(.03,148,.55,2000,.56)],
    }
    offset = 0.0
    rng = random.Random(2026)
    for shot, duration in zip(shots,timings,strict=True):
        for fraction, hz, decay, gain, noise in cues.get(shot["action"], []):
            start = round((offset+fraction*duration)*rate)
            for i in range(min(round(rate*decay),len(pcm)-start)):
                t = i/rate
                envelope = min(1.0,220*t)*math.exp(-4*t/decay)
                value = gain*envelope*((1-noise)*math.sin(math.tau*hz*t)+rng.uniform(-noise,noise))
                pcm[start+i] = max(-32768,min(32767,round(pcm[start+i]+value)))
        offset += duration
    path = folder/"voice-with-action-audio.wav"
    with wave.open(str(path),"wb") as writer:
        writer.setparams((1,2,rate,0,"NONE","not compressed"))
        writer.writeframes(pcm.tobytes())
    return path
