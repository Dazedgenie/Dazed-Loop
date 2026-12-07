"""paint.py <view> <seed> <prompt file> <out png>
FLUX 3 Klein img2img colouring of a head clay render (head_paint job). Adapted from _mesh_paint/paint.py.
Start latent: clay_head_<view>.png VAE-encoded, denoise 0.8, 16 steps euler/simple cfg 1, 1024x1024.
References (ReferenceMultiLatent, 3 images): clay_head_<view>, normal_head_<view>, design head crop
(design_head_front for front-side views, design_head_back for rear views), design flattened onto mid-grey.
Prints one JSON line: seconds, peak VRAM MiB (nvidia-smi sampled every 0.5 s)."""
import json, os, shutil, subprocess, sys, threading, time, urllib.request, urllib.error
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
COMFY = os.path.join(HERE, '..', 'ComfyUI')
SRC = os.environ.get('HEAD_IN', os.path.join(HERE, '..', '_mesh_paint', 'transfer', 'transfer', 'head_paint', 'in'))
API = 'http://127.0.0.1:8188'
DENOISE = 0.8
view, seed, pfile, outpng = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
BACK = {'back', 'back_right', 'back_left', 'top_back'}
design = 'design_head_back' if view in BACK else 'design_head_front'
text = open(pfile, encoding='utf-8').read().strip()

IN = os.path.join(COMFY, 'input', 'head_paint'); os.makedirs(IN, exist_ok=True)
clay, normal = f'clay_head_{view}.png', f'normal_head_{view}.png'
for f in (clay, normal):
    Image.open(os.path.join(SRC, f)).convert('RGB').save(os.path.join(IN, f))
dflat = design + '_grey.png'
if not os.path.exists(os.path.join(IN, dflat)):  # flatten RGBA design onto plain mid-grey
    d = Image.open(os.path.join(SRC, design + '.png')).convert('RGBA')
    bg = Image.new('RGBA', d.size, (128, 128, 128, 255)); bg.alpha_composite(d); bg.convert('RGB').save(os.path.join(IN, dflat))

g = {
    '1': {'class_type': 'UNETLoader', 'inputs': {'unet_name': 'flux3-image-klein-int8-convrot.safetensors', 'weight_dtype': 'default'}},
    '2': {'class_type': 'CLIPLoader', 'inputs': {'clip_name': 'qwen3vl_4b_int8_convrot.safetensors', 'type': 'flux3', 'device': 'default'}},
    '3': {'class_type': 'VAELoader', 'inputs': {'vae_name': 'flux2-vae.safetensors'}},
    '4': {'class_type': 'CLIPTextEncode', 'inputs': {'clip': ['2', 0], 'text': text}},
    '32': {'class_type': 'ConditioningZeroOut', 'inputs': {'conditioning': ['4', 0]}},
    '11': {'class_type': 'LoadImage', 'inputs': {'image': 'head_paint/' + clay}},
    '13': {'class_type': 'LoadImage', 'inputs': {'image': 'head_paint/' + normal}},
    '12': {'class_type': 'LoadImage', 'inputs': {'image': 'head_paint/' + dflat}},
    '17': {'class_type': 'ReferenceMultiLatent', 'inputs': {
        'positive': ['4', 0], 'negative': ['32', 0], 'vae': ['3', 0], 'resolution': 'resize', 'resolution.megapixels': 1.0,
        'images.image0': ['11', 0], 'images.image1': ['13', 0], 'images.image2': ['12', 0]}},
    '44': {'class_type': 'VAEEncode', 'inputs': {'pixels': ['11', 0], 'vae': ['3', 0]}},
    '7': {'class_type': 'KSampler', 'inputs': {
        'model': ['1', 0], 'positive': ['17', 0], 'negative': ['17', 1], 'latent_image': ['44', 0],
        'seed': seed, 'steps': 16, 'cfg': 1.0, 'sampler_name': 'euler', 'scheduler': 'simple', 'denoise': DENOISE}},
    '8': {'class_type': 'VAEDecode', 'inputs': {'samples': ['7', 0], 'vae': ['3', 0]}},
    '9': {'class_type': 'SaveImage', 'inputs': {'images': ['8', 0], 'filename_prefix': f'head_paint/{view}_{seed}'}},
}


def get(p):
    return json.loads(urllib.request.urlopen(API + p).read())


while True:  # never jump ahead of another thread's job
    q = get('/queue')
    if not q['queue_running'] and not q['queue_pending']:
        break
    time.sleep(3)

peak = [0]; stop = [False]
def sample():
    while not stop[0]:
        try:
            v = int(subprocess.run(['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'], capture_output=True, text=True).stdout.split()[0])
            peak[0] = max(peak[0], v)
        except Exception:
            pass
        time.sleep(0.5)
th = threading.Thread(target=sample, daemon=True); th.start()
t = time.time()
try:
    pid = json.loads(urllib.request.urlopen(urllib.request.Request(API + '/prompt', json.dumps({'prompt': g}).encode(), {'Content-Type': 'application/json'})).read())['prompt_id']
except urllib.error.HTTPError as e:
    stop[0] = True; sys.exit(e.read().decode()[:3000])
while True:
    h = get(f'/history/{pid}').get(pid)
    if h:
        if h['status'].get('status_str') == 'error':
            stop[0] = True; sys.exit('ERROR ' + json.dumps(h['status'])[:3000])
        if h['status'].get('completed'):
            break
    time.sleep(0.5)
dt = time.time() - t; stop[0] = True
im = h['outputs']['9']['images'][0]
src = os.path.join(COMFY, 'output', im['subfolder'], im['filename'])
os.makedirs(os.path.dirname(os.path.abspath(outpng)), exist_ok=True)
shutil.copy(src, outpng)
os.remove(src)  # keep ComfyUI/output small
print(json.dumps({'view': view, 'seed': seed, 'denoise': DENOISE, 'refs': [clay, normal, dflat],
                  'prompt': os.path.basename(pfile), 'seconds': round(dt, 1), 'peak_vram_mib': peak[0], 'out': outpng}), flush=True)
