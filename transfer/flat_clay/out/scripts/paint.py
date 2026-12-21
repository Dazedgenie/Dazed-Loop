"""paint.py <view> <seed> <mode ref|i2i> <denoise> <prompt file> <out png>
FLUX 3 Klein colouring of a clay render, two references (clay + design). Adapted copy of _codex_mecha/run_klein.py.
mode=ref: empty latent + references. mode=i2i: clay render VAE-encoded as the init latent with <denoise>, plus references.
Prints one JSON line: seconds, peak VRAM MiB (nvidia-smi sampled every 0.5 s)."""
import json, os, shutil, subprocess, sys, threading, time, urllib.request, urllib.error
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
COMFY = r'D:\ComfyUI_windows_portable\ComfyUI'
API = 'http://127.0.0.1:8188'
view, seed, mode, denoise, pfile, outpng = sys.argv[1], int(sys.argv[2]), sys.argv[3], float(sys.argv[4]), sys.argv[5], sys.argv[6]
BACK = {'back', 'back_right', 'back_left', 'top_back', 'under_back'}
design = 'design_back' if view in BACK else 'design_front'
text = open(pfile, encoding='utf-8').read().strip()

IN = os.path.join(COMFY, 'input', 'mesh_paint_flat'); os.makedirs(IN, exist_ok=True)
clay = f'clay_{view}.png'
Image.open(os.path.join(HERE, 'in', clay)).convert('RGB').save(os.path.join(IN, clay))
dflat = design + '_grey.png'
if not os.path.exists(os.path.join(IN, dflat)):  # flatten RGBA design onto plain mid-grey
    d = Image.open(os.path.join(HERE, 'in', design + '.png')).convert('RGBA')
    bg = Image.new('RGBA', d.size, (128, 128, 128, 255)); bg.alpha_composite(d); bg.convert('RGB').save(os.path.join(IN, dflat))

g = {
    '1': {'class_type': 'UNETLoader', 'inputs': {'unet_name': 'flux3-image-klein-int8-convrot.safetensors', 'weight_dtype': 'default'}},
    '2': {'class_type': 'CLIPLoader', 'inputs': {'clip_name': 'qwen3vl_4b_int8_convrot.safetensors', 'type': 'flux3', 'device': 'default'}},
    '3': {'class_type': 'VAELoader', 'inputs': {'vae_name': 'flux2-vae.safetensors'}},
    '4': {'class_type': 'CLIPTextEncode', 'inputs': {'clip': ['2', 0], 'text': text}},
    '32': {'class_type': 'ConditioningZeroOut', 'inputs': {'conditioning': ['4', 0]}},
    '11': {'class_type': 'LoadImage', 'inputs': {'image': 'mesh_paint_flat/' + clay}},
    '12': {'class_type': 'LoadImage', 'inputs': {'image': 'mesh_paint_flat/' + dflat}},
    '17': {'class_type': 'ReferenceMultiLatent', 'inputs': {
        'positive': ['4', 0], 'negative': ['32', 0], 'vae': ['3', 0], 'resolution': 'resize', 'resolution.megapixels': 1.0,
        'images.image0': ['11', 0], 'images.image1': ['12', 0]}},
    '7': {'class_type': 'KSampler', 'inputs': {
        'model': ['1', 0], 'positive': ['17', 0], 'negative': ['17', 1], 'latent_image': ['44', 0],
        'seed': seed, 'steps': 16, 'cfg': 1.0, 'sampler_name': 'euler', 'scheduler': 'simple', 'denoise': 1.0}},
    '8': {'class_type': 'VAEDecode', 'inputs': {'samples': ['7', 0], 'vae': ['3', 0]}},
    '9': {'class_type': 'SaveImage', 'inputs': {'images': ['8', 0], 'filename_prefix': f'mesh_paint_flat/{view}_{seed}'}},
}
if mode == 'i2i':
    g['44'] = {'class_type': 'VAEEncode', 'inputs': {'pixels': ['11', 0], 'vae': ['3', 0]}}
    g['7']['inputs']['denoise'] = denoise
else:
    g['44'] = {'class_type': 'EmptyFlux2LatentImage', 'inputs': {'width': 1024, 'height': 1024, 'batch_size': 1}}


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
try:
    os.remove(src)  # keep ComfyUI/output small
except OSError:
    pass
print(json.dumps({'view': view, 'seed': seed, 'mode': mode, 'denoise': denoise if mode == 'i2i' else 1.0,
                  'prompt': os.path.basename(pfile), 'seconds': round(dt, 1), 'peak_vram_mib': peak[0], 'out': outpng}), flush=True)
