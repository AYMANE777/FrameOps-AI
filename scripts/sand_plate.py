from sandlight import root,graph,Store,gpu_slot,resource_monitor,comfy_image,digest,require_cuda
import json,time
def plate():
    require_cuda()
    s=Store('data/runtime.sqlite')
    g=graph('z-image-text.json')
    g['7']['inputs'].update(width=720,height=1280)
    g['8']['inputs']['seed']=84130
    prompt='Top down extreme closeup of empty clean pristine fine warm orange desert sand, subtle delicate tiny ripples of wind over smooth golden sand grains, late afternoon raking sunlight from the left, cinematic macro photograph, frame entirely filled with sand texture.'
    path=root/'sand.png'
    try:
        manifest=path.with_suffix('.metrics.json')
        if path.exists() and manifest.exists():
            saved=json.loads(manifest.read_text())
            if saved.get('prompt')==prompt and saved.get('sha')==digest(path) and saved.get('graph')==g:
                return
        start=time.monotonic()
        with gpu_slot(s),resource_monitor() as stats:
            comfy_image(g,prompt,path,s,allow_reduction=False)
        stats.update(seconds=round(time.monotonic()-start,2),prompt=prompt,graph=g,sha=digest(path))
        path.with_suffix('.metrics.json').write_text(json.dumps(stats,indent=2))
        print(stats)
    finally:s.close()
if __name__=='__main__':plate()
