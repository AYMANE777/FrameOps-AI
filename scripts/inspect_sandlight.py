"""Optional local visual inspection. Only run after unloading ComfyUI."""
from pathlib import Path
import json
from PIL import Image, ImageChops, ImageStat
from content_system import media
from content_system.providers import gpu_slot
from content_system.store import Store,digest
from content_system.vision import vision_json_many

def flagged_frames(reviews, count):
    if len(reviews) != count:
        raise ValueError('Incomplete frame review')
    return [i for i, row in enumerate(reviews)
            if row.get('clipped_text') is not False or row.get('corruption') is not False]


def inspect():
    folder=Path('data/sandlight')
    video=folder/'The-Desert-Coast.mp4'
    edit=json.loads((folder/'edit.json').read_text())
    if digest(video)!=edit['sha256']:
        raise ValueError('Video changed')
    frames=[]
    differences=[]
    offset=0
    for i,d in enumerate(edit['timings']):
        pair=Image.new('RGB',(504,448))
        for j,k in enumerate((.22,.79)):
            sample=media.sample_frame(video,folder,offset+k*d,'inspect.png')
            with Image.open(sample) as im:
                pair.paste(im.resize((252,448)),(252*j,0))
        path=folder/f'pair-{i}.png'
        pair.save(path)
        delta=ImageChops.difference(pair.crop((0,0,252,448)),pair.crop((252,0,504,448)))
        differences.append(round(sum(ImageStat.Stat(delta).mean)/3,2))
        frames.append(media.sample_frame(video,folder,offset+.5*d,f'frame-{i}.png'))
        offset+=d
    store=Store('data/runtime.sqlite')
    try:
        with gpu_slot(store):
            reviews=vision_json_many(frames, 'Inspect this one vertical animated film frame. Describe its main subject. Check whether subtitle letters are cut off by the image boundary and whether the image has obvious visual corruption. Return JSON with subject (max 6 words), clipped_text (boolean), corruption (boolean), evidence (max 12 words).')
        flags=flagged_frames(reviews, len(frames))
        (folder/'vision.json').write_text(json.dumps(dict(sha256=edit['sha256'],reviews=reviews,
            pair_mean_pixel_differences=differences,flagged_indices=flags),indent=2))
        print(len(reviews), flags)
    finally:store.close()

if __name__=='__main__':inspect()
