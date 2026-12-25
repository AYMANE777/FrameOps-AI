"""Original directed episode. Render locally through the production ComfyUI adapter."""
from pathlib import Path
import json,time
from content_system.cinematic import require_cuda,graph,fingerprint,cached_asset
from content_system.providers import gpu_slot,resource_monitor,comfy_image
from content_system.store import Store,digest
root=Path('data/sandlight').resolve()
look="Cinematic stylized 3D animated feature film still, beautiful sculpted expressive forms, tactile miniature craftsmanship, painterly textures, dramatic volumetric light, deep petrol blue shadows and honey amber highlights, 35mm lens, intricate details, filmic contrast, vertical portrait composition. "
tower="a lone tall ivory cylindrical lighthouse with a scarlet red metal lantern roof and a black balcony on a high dune in a vast sea of orange sand dunes"
keeper="a solitary elderly Arab lighthouse keeper with a short ivory beard, strong nose, dark brown skin, weathered face, indigo blue turban and long indigo robe"
shots=[
("He built a lighthouse.", "Dramatic low angle hero shot of "+tower+", glowing bright at twilight. Rippling sand in foreground, windblown dust, stars overhead."),
("The nearest ocean was nine hundred miles away.", "Extreme aerial establishing view looking down across vast empty golden Saharan sand dunes and their long shadows. Tiny "+tower+" near center. Late afternoon."),
("Every evening, as the village went dark,", "Blue hour among flat roofed ochre adobe homes of a desert village, glowing windows and tiny oil lamps blinking out, distant dunes, quiet alleys, aerial view."),
("the old keeper climbed a hundred steps,", "Rear view of "+keeper+" climbing steep spiral iron stairs inside the circular stone tower, narrow window shafts of golden light, dramatic upward perspective."),
("and lit a lamp that nobody needed.", "Close shot of "+keeper+" gazing intently at a glowing brass oil lantern, warm firelight reflected in his eyes inside a lighthouse at midnight."),
("At least, that's what the villagers thought.", "Two skeptical adult desert merchants in cream robes and ochre turbans sharing a laugh in a mud brick market, expressive eyebrows, medium two shot, warm morning."),
("Then, one afternoon, the sky turned brown.", "Spectacular landscape, a massive rolling wall of turbulent dark ochre dust fills the sky over a small sunlit mudbrick Saharan town. Airborne sand swirling over rooftops. Wide panoramic view in a historical adventure film, volumetric dusk light, detailed realistic CGI, atmospheric perspective."),
("The wind erased every footprint in minutes.", "Extreme macro photograph looking straight down at a single fresh boot print in fine windblown golden desert sand. The entire frame is filled with orange sand. Beautiful detailed ridges and tiny grains streaming across the footprint."),
("Out in the storm, a caravan had lost its way.", "Dramatic silhouettes of a caravan of travelers riding camels nearly obscured by a furious swirling brown dusty desert sandstorm. Near zero visibility in fog of dark orange airborne sand. Golden backlight. Desert survival, low angle."),
("Their guide stopped. He'd seen a flash.", "Extreme close up of a young desert caravan guide, amber turban and ochre scarf wrapped across his nose, focused brown eyes, blowing sand, a spark of light reflected in his eyes."),
("Then another. Three seconds apart.", "One intense horizontal golden lighthouse beam piercing a dense dark amber sandstorm, light source barely visible far away on a dune, dramatic atmospheric scattering, tiny silhouettes in foreground."),
("They followed those flashes all the way home.", "Rear wide shot of a caravan of camels and robed travelers descending a dune towards glowing lights of an adobe town, "+tower+" in distance, beautiful sunset after storm."),
("At dawn, those same merchants came back with timber.", "A group of desert village craftsmen in linen robes arriving with heavy wooden beams and ropes at the foot of a white round masonry tower, golden dawn."),
("They built a second lighthouse. Then a third.", "An ivory white lighthouse with a red lantern roof under construction surrounded by wooden scaffolding and tiny workers perched on platforms in golden desert sand, adobe village, morning sky, heroic low angle."),
("And that is how a desert got its own coastline.", "Majestic aerial panorama across infinite golden desert sand dunes at deep blue twilight. A long winding line of separate tall white lighthouses with bright golden lamps on distant dune peaks stretches to the horizon, like a necklace of glowing lights. One lighthouse close in foreground, others far away. Tiny caravan follows the path of light. Stars overhead.")
]


def generate():
    require_cuda()
    root.mkdir(parents=True, exist_ok=True)
    store = Store('data/runtime.sqlite')
    try:
        for index, (_, prompt) in enumerate(shots):
            workflow = graph('z-image-text.json')
            workflow['7']['inputs'].update(width=720, height=1280)
            storm = index == 6
            workflow['8']['inputs']['seed'] = 76251 if storm else 217830 + index
            # The landscape replaces a face-like cloud from the first pass.
            full = prompt if storm else look + prompt
            path = root / f'{index:02}.png'
            key = fingerprint([full, workflow] if storm else [look, prompt, workflow])

            def create(out):
                start = time.monotonic()
                with gpu_slot(store), resource_monitor() as resources:
                    comfy_image(workflow, full, out, store, allow_reduction=False)
                resources.update(seconds=round(time.monotonic()-start, 2),
                                 prompt=full, sha=digest(out))
                out.with_suffix('.metrics.json').write_text(json.dumps(resources, indent=2))
                print(index, resources['seconds'], resources['peak_gpu_mib'], flush=True)

            cached_asset(path, key, create)
    finally:
        store.close()


if __name__ == '__main__':
    generate()
