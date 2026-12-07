"""run_all.py: paint all 12 views x 2 seeds, check each, keep the better seed as out/paint_<view>.png, write log.jsonl
and contact.jpg. Rear views must have no glow on the head. Run from this folder with ComfyUI on 8188 (Flux loaded on demand)."""
import json, os, subprocess, sys
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); PY = sys.executable
VIEWS = ['front', 'back', 'left', 'right', 'front_left', 'front_right', 'back_left', 'back_right', 'top_front', 'top_back', 'under_front', 'under_back']
REAR = {'back', 'back_left', 'back_right', 'top_back', 'under_back'}; SIDE = {'left', 'right'}
SEEDS = [int(s) for s in os.environ.get('SEEDS', '1,2').split(',')]
os.makedirs(os.path.join(HERE, 'out', 'all'), exist_ok=True); log = open(os.path.join(HERE, 'out', 'log.jsonl'), 'a')
best = {}
for v in VIEWS:
    pf = os.path.join(HERE, 'prompt_rear.txt' if v in REAR else 'prompt_side.txt' if v in SIDE else 'prompt_front.txt')
    for s in SEEDS:
        out = os.path.join(HERE, 'out', 'all', f'paint_{v}_s{s}.png')
        r = json.loads(subprocess.run([PY, os.path.join(HERE, 'paint_o4.py'), v, str(s), pf, out], capture_output=True, text=True, check=True).stdout.strip().splitlines()[-1])
        c = json.loads(subprocess.run([PY, os.path.join(HERE, 'check_o4.py'), v, out], capture_output=True, text=True, check=True).stdout)
        r.update(c); r['ok'] = c['iou'] >= 0.93 and not (v in REAR and c['glow_head_px'] > 30)
        log.write(json.dumps(r) + '\n'); log.flush(); print(json.dumps(r), flush=True)
        k = (r['ok'], c['iou'] - (0.002 * c['glow_head_px'] if v in REAR else 0))
        if v not in best or k > best[v][0]: best[v] = (k, out)
    Image.open(best[v][1]).save(os.path.join(HERE, 'out', f'paint_{v}.png'))
W = 256; sheet = Image.new('RGB', (W * 6, W * 4), (128, 128, 128))
for i, v in enumerate(VIEWS):
    for j, s in enumerate(SEEDS[:2]):
        p = os.path.join(HERE, 'out', 'all', f'paint_{v}_s{s}.png')
        if os.path.exists(p): sheet.paste(Image.open(p).convert('RGB').resize((W, W)), ((i % 6) * W, (i // 6 * 2 + j) * W))
sheet.save(os.path.join(HERE, 'out', 'contact.jpg'), quality=88)
print(json.dumps({'done': True, 'best': {v: os.path.basename(b[1]) for v, b in best.items()}}))
