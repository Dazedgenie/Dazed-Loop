"""paint_packed2.py <full|s75> <seed> <denoise> <refs: all|design>   (retry: the first try stayed clay grey)
Packed six-view test (MIKU idea): one FLUX 3 Klein image-to-image pass over in/packed_clay_<tag>.png, same recipe as
paint_o4.py (denoise 0.8, 16 steps euler/simple cfg 1). References: the packed clay canvas, design_front, design_back.
Waits for an empty ComfyUI queue. Writes out/packed_paint_<tag>_s<seed>[_mpN].png and prints one JSON line."""
import json, os, shutil, subprocess, sys, threading, time, urllib.request, urllib.error
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__))
COMFY = os.environ.get('COMFY', os.path.join(HERE, '..', '..', 'ComfyUI'))
API = 'http://127.0.0.1:8188'
tag, seed = sys.argv[1], int(sys.argv[2]); DENOISE = float(sys.argv[3]); refs = sys.argv[4]; mp = 1.0
text = open(os.path.join(HERE, 'prompt_packed2.txt' if refs == 'design' else 'prompt_packed.txt'), encoding='utf-8').read().strip()
IN = os.path.join(COMFY, 'input', 'o4_packed'); os.makedirs(IN, exist_ok=True)
clay = f'packed_clay_{tag}.png'; shutil.copy(os.path.join(HERE, 'in', clay), os.path.join(IN, clay))
for d in ('design_front', 'design_back'):
    im = Image.open(os.path.join(HERE, 'in', d + '.png')).convert('RGBA'); bg = Image.new('RGBA', im.size, (128, 128, 128, 255)); bg.alpha_composite(im); bg.convert('RGB').save(os.path.join(IN, d + '_grey.png'))
g = {
    '1': {'class_type': 'UNETLoader', 'inputs': {'unet_name': 'flux3-image-klein-int8-convrot.safetensors', 'weight_dtype': 'default'}},
    '2': {'class_type': 'CLIPLoader', 'inputs': {'clip_name': 'qwen3vl_4b_int8_convrot.safetensors', 'type': 'flux3', 'device': 'default'}},
    '3': {'class_type': 'VAELoader', 'inputs': {'vae_name': 'flux2-vae.safetensors'}},
    '4': {'class_type': 'CLIPTextEncode', 'inputs': {'clip': ['2', 0], 'text': text}},
    '32': {'class_type': 'ConditioningZeroOut', 'inputs': {'conditioning': ['4', 0]}},
    '11': {'class_type': 'LoadImage', 'inputs': {'image': 'o4_packed/' + clay}},
    '12': {'class_type': 'LoadImage', 'inputs': {'image': 'o4_packed/design_front_grey.png'}},
    '13': {'class_type': 'LoadImage', 'inputs': {'image': 'o4_packed/design_back_grey.png'}},
    '17': {'class_type': 'ReferenceMultiLatent', 'inputs': {
        'positive': ['4', 0], 'negative': ['32', 0], 'vae': ['3', 0], 'resolution': 'resize', 'resolution.megapixels': mp,
        **({'images.image0': ['12', 0], 'images.image1': ['13', 0]} if refs == 'design' else {'images.image0': ['11', 0], 'images.image1': ['12', 0], 'images.image2': ['13', 0]})}},
    '44': {'class_type': 'VAEEncode', 'inputs': {'pixels': ['11', 0], 'vae': ['3', 0]}},
    '7': {'class_type': 'KSampler', 'inputs': {
        'model': ['1', 0], 'positive': ['17', 0], 'negative': ['17', 1], 'latent_image': ['44', 0],
        'seed': seed, 'steps': 16, 'cfg': 1.0, 'sampler_name': 'euler', 'scheduler': 'simple', 'denoise': DENOISE}},
    '8': {'class_type': 'VAEDecode', 'inputs': {'samples': ['7', 0], 'vae': ['3', 0]}},
    '9': {'class_type': 'SaveImage', 'inputs': {'images': ['8', 0], 'filename_prefix': f'o4_packed/{tag}_{seed}'}},
}
def get(p): return json.loads(urllib.request.urlopen(API + p).read())
while True:  # never jump ahead of another thread's job
    q = get('/queue')
    if not q['queue_running'] and not q['queue_pending']: break
    time.sleep(3)
peak = [0]; stop = [False]
def sample():
    while not stop[0]:
        try:
            v = int(subprocess.run(['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'], capture_output=True, text=True).stdout.split()[0]); peak[0] = max(peak[0], v)
        except Exception: pass
        time.sleep(0.5)
threading.Thread(target=sample, daemon=True).start(); t = time.time()
try:
    pid = json.loads(urllib.request.urlopen(urllib.request.Request(API + '/prompt', json.dumps({'prompt': g}).encode(), {'Content-Type': 'application/json'})).read())['prompt_id']
except urllib.error.HTTPError as e:
    stop[0] = True; sys.exit(e.read().decode()[:3000])
while True:
    h = get(f'/history/{pid}').get(pid)
    if h:
        if h['status'].get('status_str') == 'error': stop[0] = True; sys.exit('ERROR ' + json.dumps(h['status'])[:3000])
        if h['status'].get('completed'): break
    if time.time() - t > 1500: stop[0] = True; sys.exit('TIMEOUT after 25 min; interrupt it with POST /interrupt')
    time.sleep(0.5)
dt = time.time() - t; stop[0] = True
im = h['outputs']['9']['images'][0]; src = os.path.join(COMFY, 'output', im['subfolder'], im['filename'])
out = os.path.join(HERE, 'out', f'packed2_{tag}_s{seed}_d{DENOISE:g}_{refs}.png')
os.makedirs(os.path.dirname(out), exist_ok=True); shutil.copy(src, out); os.remove(src)
line = {'tag': tag, 'seed': seed, 'denoise': DENOISE, 'refs': refs, 'size': list(Image.open(out).size), 'seconds': round(dt, 1), 'peak_vram_mib': peak[0], 'out': out}
open(os.path.join(HERE, 'out', 'log.jsonl'), 'a').write(json.dumps(line) + '\n'); print(json.dumps(line), flush=True)
