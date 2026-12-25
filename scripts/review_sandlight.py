"""Decode the complete cut and extract one review frame per shot."""
import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path
from PIL import Image
from content_system import media

def caption_boxes(folder):
    """Render each ASS cue at full opacity against black and check glyph bounds."""
    lines = (folder / 'titles.ass').read_text(encoding='utf8').splitlines()
    header = [line for line in lines if not line.startswith('Dialogue:')]
    events = []
    for line in lines:
        if not line.startswith('Dialogue:'):
            continue
        fields = line.split(',', 9)
        i = len(events)
        fields[1:3] = [f'0:{t//60:02}:{t%60:02}.00' for t in (i, i+1)]
        events.append(','.join(fields))
    if not events:
        raise ValueError('Missing captions')
    with tempfile.TemporaryDirectory() as directory:
        Path(directory, 'bounds.ass').write_text('\n'.join(header + events) + '\n', encoding='utf8')
        raw = subprocess.run([media.executable('ffmpeg'), '-v', 'error', '-f', 'lavfi',
                              '-i', f'color=black:s=1080x1920:r=1:d={len(events)}',
                              '-vf', 'settb=1/100,setpts=PTS+50,ass=bounds.ass,setpts=PTS-50,format=gray',
                              '-f', 'rawvideo', '-'], cwd=directory, capture_output=True, check=True).stdout
    size = 1080*1920
    if len(raw) != size*len(events):
        raise ValueError('Incomplete caption render')
    boxes = []
    for offset in range(0, len(raw), size):
        im = Image.frombytes('L', (1080,1920), raw[offset:offset+size])
        box = im.point(lambda x: 255 if x>64 else 0).getbbox()
        if not box or box[0]<60 or box[2]>1020 or box[1]<80 or box[3]>1620:
            raise ValueError(f'Caption {len(boxes)+1} outside review margins: {box}')
        boxes.append(box)
    return boxes

def validate_decode(log, timings):
    counts = re.findall(r'frame=\s*(\d+)', log)
    video = next((line for line in log.splitlines() if 'Video: h264' in line), '')
    audio = next((line for line in log.splitlines() if 'Audio: aac' in line), '')
    if (not counts or len(timings) != 15 or any(t <= 0 for t in timings)
            or int(counts[-1]) != round(sum(timings) * 30)
            or '1080x1920' not in video or '30 fps' not in video or '48000 Hz' not in audio):
        raise ValueError('Check stream format or duration')
    return int(counts[-1])


def review(folder):
    video = folder / 'The-Desert-Coast.mp4'
    edit = json.loads((folder / 'edit.json').read_text())
    if hashlib.sha256(video.read_bytes()).hexdigest() != edit['sha256']:
        raise ValueError('Unexpected video digest')
    log = subprocess.run([media.executable('ffmpeg'), '-hide_banner', '-xerror',
                          '-i', str(video), '-af', 'volumedetect', '-f', 'null', '-'],
                         check=True, capture_output=True, text=True).stderr
    stats = [line.strip() for line in log.splitlines() if
             any(key in line for key in ('Duration:', 'Video: h264', 'Audio: aac', 'volume:', 'frame='))]
    print(*stats[-7:], sep='\n')
    frames = validate_decode(log, edit['timings'])
    sheet = Image.new('RGB', (1080,1152))
    start = 0
    for i, duration in enumerate(edit['timings']):
        path = media.sample_frame(video, folder, start + duration/2, f'frame-{i}.png')
        with Image.open(path) as im:
            sheet.paste(im.resize((216,384)), (216*(i%5),384*(i//5)))
        start += duration
    sheet.save(folder/'contact-sheet.jpg',quality=94)
    boxes = caption_boxes(folder)
    print('Caption bounds verified', len(boxes))
    (folder/'decode.json').write_text(json.dumps(dict(sha256=edit['sha256'], frames=frames, streams=stats,
                                                    caption_boxes=boxes),indent=2))

if __name__ == '__main__':
    review(Path('data/sandlight'))
