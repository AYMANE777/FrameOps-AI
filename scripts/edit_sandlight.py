"""Local edit for the directed Z-Image episode. No publishing or approval operations."""
from pathlib import Path
import json, math, subprocess, time, hashlib
import numpy as np
import cv2
import soundfile as sf
from scipy import signal
from content_system import media
from content_system.store import digest
from sandlight import root,shots

RATE=24000
FPS=30

def narrate():
    from piper_tts import PiperVoice
    weights=Path('.local/speech/en_US-joe-medium.onnx')
    if digest(weights)!='abf4b998e34045cbd00eaf050de2de620f81ded6eb8b85a24b022a1c2b3f08d2':
        raise ValueError('Unexpected voice file')
    voice=PiperVoice.load(str(weights),config_path='.local/speech/joe.onnx.json',use_cuda=False)
    timeline=[]
    for i,(line,_) in enumerate(shots):
        path=root/f'voice-{i:02}.wav'
        key=hashlib.sha256((line+'joe1').encode()).hexdigest()
        manifest=path.with_suffix('.json')
        if not manifest.exists() or not path.exists() or json.loads(manifest.read_text())!=[key,digest(path)]:
            chunks=list(voice.synthesize(line))
            x=np.concatenate([c.audio_float_array for c in chunks])
            x=signal.resample_poly(x,RATE,chunks[0].sample_rate)
            active=np.flatnonzero(abs(x)>.009)
            x=x[max(0,active[0]-1000):active[-1]+2200]
            x=.76*x/max(abs(x))
            sf.write(path,x,RATE)
            manifest.write_text(json.dumps([key,digest(path)]))
        x,_=sf.read(path)
        pad=.15 if i not in (0,5,8,9,10,12,13,14) else .40
        frames=math.ceil((len(x)/RATE+pad)*FPS)
        timeline.append((line,x,frames))
    return timeline

def mix(timeline):
    total=sum(n for _,_,n in timeline)*RATE//FPS
    music=np.zeros(total)
    speech=np.zeros(total)
    rng=np.random.default_rng(49)
    cues=[]
    pos=0
    for i,(line,x,frames) in enumerate(timeline):
        size=frames*RATE//FPS
        speech[pos:pos+len(x)]=x
        # Divide long phrases at punctuation or the nearest speech energy minimum.
        words=line.split()
        if len(words)>5:
            k=min(range(2,len(words)-1),key=lambda k: abs(len(words)/2-k)-(1 if words[k-1][-1] in ',.!?' else 0))
            split=len(' '.join(words[:k]))/len(line)
            cuts=np.arange(int(len(x)*(split-.09)),int(len(x)*(split+.09)),120)
            m=min(cuts,key=lambda j: np.mean(x[j:j+480]**2))
            cues.extend([(pos/RATE,(pos+m)/RATE,' '.join(words[:k])),
                         ((pos+m)/RATE,(pos+len(x))/RATE,' '.join(words[k:]))])
        else: cues.append((pos/RATE,(pos+len(x))/RATE,line))
        # Original bell, strings, sub pulses and filtered wind. Each cue has its own decay.
        for beat in range(0,size,int(RATE*.78)):
            n=min(total-pos-beat,RATE*3)
            t=np.arange(n)/RATE
            chord=[(146.83,220,349.23),(116.54,174.61,261.63),(130.81,196,293.66),
                   (110,164.81,261.63)][i//2%4] if i<11 else (146.83,220,369.99)
            freq=chord[(beat//int(RATE*.78))%3]
            env=np.exp(-t*1.7)*(1-np.exp(-30*t))
            music[pos+beat:pos+beat+n]+=.037*env*(np.sin(2*np.pi*freq*t)+.4*np.sin(2*np.pi*freq*2.002*t))
        t=np.arange(size)/RATE
        if i in (0,6,8,12):
            music[pos:pos+size]+=.10*np.sin(2*np.pi*(47*t-2*np.exp(-18*t)))*np.exp(-4*t)
        if i in (4,9,10,13,14):
            for h in (1,2.008,3.03):
                music[pos:pos+size]+=.035/h*np.sin(2*np.pi*(660 if i!=10 else 880)*h*t)*np.exp(-2*t)
        if i in (1,6,7,8,9,10,11):
            wind=signal.sosfilt(signal.butter(2,[130,1100],fs=RATE,btype='band',output='sos'),rng.normal(size=size))
            music[pos:pos+size]+=.09*wind*np.sin(np.pi*t/t[-1])
        pos+=size
    duck=signal.sosfilt(signal.butter(1,3,fs=RATE,output='sos'),abs(speech))
    music*=1-.45*np.clip(duck*18,0,1)
    sf.write(root/'mix.wav',speech+music,RATE)
    media.write_cues(cues,root)
    # Explicit 1080p coordinates keep captions out of Shorts controls.
    header="""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,Arial,68,&H00FFFFFF,&H000000FF,&H00140D08,&H70000000,-1,0,0,0,100,100,0,0,1,4,3,2,104,134,375,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    def stamp(s):
        cs=round(s*100)
        return f'0:{cs//6000:02}:{cs//100%60:02}.{cs%100:02}'
    for a,b,line in cues:
        parts=line.split()
        parts[-1]=r'{\c&H61DCFF&}'+parts[-1]
        header+=f'Dialogue: 0,{stamp(a)},{stamp(b)},Caption,,0,0,0,,'+r'{\fad(55,45)}'+' '.join(parts)+'\n'
    (root/'titles.ass').write_text(header,encoding='utf-8')

def film(tl):
    ff=media.executable('ffmpeg')
    out=root/'The-Desert-Coast.mp4'
    proc=subprocess.Popen([ff,'-loglevel','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s','720x1280',
        '-r','30','-i','-','-i','mix.wav','-vf','scale=1080:1920:flags=lanczos,setsar=1,ass=titles.ass,format=yuv420p',
        '-af','loudnorm=I=-16:TP=-1.7:LRA=9','-ar','48000','-c:a','aac','-b:a','192k',
        '-c:v','libx264','-crf','17','-preset','fast','-threads','5','-movflags','+faststart',str(out)],
        cwd=root,stdin=subprocess.PIPE)
    rng=np.random.default_rng(843)
    cv2.setNumThreads(3)
    # Camera framing is authored per shot. Keep the tower light and eyes in the safe frame.
    moves=[(1.02,1.17,.5,.24),(1.32,1,.46,.49),(1.03,1.16,.7,.64),
      (1.12,1.29,.55,.36),(1.27,1.04,.59,.41),(1.02,1.18,.46,.36),
      (1.21,1,.5,.42),(1.04,1.26,.5,.47),(1,1.18,.47,.52),(1.03,1.34,.44,.43),
      (1.32,1,.5,.29),(1.03,1.18,.57,.34),(1.23,1.02,.48,.58),(1.04,1.19,.51,.42),(1.26,1,.48,.41)]
    # Moving grains and optical glow are composited separately from the generated scene.
    y,x=np.mgrid[:320,:180].astype('float32')
    dust=rng.uniform(size=(470,4))
    plate=root/'sand.png'
    if digest(plate)!=json.loads(plate.with_suffix('.metrics.json').read_text())['sha']:
        raise ValueError('Sand texture integrity failure')
    sand=cv2.imdecode(np.fromfile(plate,dtype=np.uint8),cv2.IMREAD_COLOR)
    front=x+.23*y+9*np.sin(y*.08)+rng.normal(0,5,x.shape)
    lamps=[(370,776),(383,615),(362,483),(366,344),(368,265),(368,232),(368,194)]
    try:
        for i,(_,_,n) in enumerate(tl):
            path=root/f'{i:02}.png'
            if digest(path)!=json.loads(path.with_suffix('.metrics.json').read_text())['sha']:
                raise ValueError('Scene integrity failure')
            im=cv2.imdecode(np.fromfile(path,dtype=np.uint8),cv2.IMREAD_COLOR)
            z0,z1,fx,fy=moves[i]
            for j in range(n):
                t=j/30
                p=j/(n-1)
                z=z0+(z1-z0)*(.4*p+.6*(3*p*p-2*p*p*p))
                dx=(1-z)*720*fx
                dy=(1-z)*1280*fy
                source=im
                if i==7:
                    # A gust fills the tread from the lower left toward the toe.
                    mask=np.clip(((p-.24)*535-60-(front-.46*y))/60,0,1)
                    mask=cv2.resize(mask.astype('float32'),(720,1280))[:,:,None]
                    source=(im*(1-mask)+sand*mask).astype('uint8')
                frame=cv2.warpAffine(source,np.array([[z,0,dx],[0,z,dy]]),(720,1280),flags=cv2.INTER_CUBIC,borderMode=cv2.BORDER_REFLECT)
                particles=np.zeros((320,180,3),np.uint8)
                storm=i in (6,7,8)
                for a,b,c,d in dust[:420 if storm else 36]:
                    u=int((a*180+t*(.4+c)*(126 if storm else 8))%180)
                    v=int((b*320-t*(.3+d)*(17 if storm else 5))%320)
                    if storm: cv2.line(particles,(u,v),(u+int(1+c*6),v-1),(9,22,36),1,cv2.LINE_AA)
                    elif c>.35:particles[v,u]=[16,35,48]
                if i==14:
                    for k,(lx,ly) in enumerate(lamps):
                        r2=(x-(lx*z+dx)/4)**2+(y-(ly*z+dy)/4)**2
                        pulse=math.exp(-((t-.26-.26*k)/.2)**2)
                        halo=np.exp(-r2/(270*.69**k))*pulse
                        particles=cv2.add(particles,(halo[:,:,None]*np.array([89,162,226])).astype('uint8'))
                if i==9:
                    particles[:]=np.array([85,160,218])*math.exp(-((t-1.85)/.13)**2)
                if i in (0,4,10):
                    ax,ay={0:(.5,.22),4:(.165,.57),10:(.51,.258)}[i]
                    a=(ax*720*z+dx)/4
                    b=(ay*1280*z+dy)/4
                    glow=np.exp(-((x-a)**2+(y-b)**2)/260)
                    if i in (0,10):
                        glow+=np.exp(-((y-b-(x-a)*(.38-.75*p))**2)/(3+.006*(x-a)**2))*.75
                    strength=(.45+.45*math.sin(math.pi*p)) if i!=4 else .35+.06*math.sin(t*13)
                    if i==10:
                        strength=.21+1.6*math.exp(-((t-1.75)/.17)**2)
                    particles=cv2.add(particles,np.clip(glow[:,:,None]*np.array([58,126,175])*strength,0,255).astype('uint8'))
                frame=cv2.add(frame,cv2.resize(particles,(720,1280)))
                if i==14 and n-j<12: frame=cv2.convertScaleAbs(frame,alpha=(n-j)/12)
                proc.stdin.write(frame.tobytes())
            print('Shot',i+1,flush=True)
    finally:
        proc.stdin.close()
        if proc.wait():raise RuntimeError('FFmpeg failed')
    return out

if __name__=='__main__':
    started=time.monotonic()
    tl=narrate()
    mix(tl)
    out=film(tl)
    report=dict(title='The Desert Coast',fiction=True,method='Z-Image Turbo keyframes, editorial camera motion, composited dust and light',
        voice='Piper Joe medium',timings=[n/FPS for _,_,n in tl],seconds=sum(n for _,_,n in tl)/FPS,
        edit_seconds=round(time.monotonic()-started,2),sha256=digest(out),qc=media.qc(out),
        status='unpublished preview for review')
    (root/'edit.json').write_text(json.dumps(report,indent=2))
    print(report)
