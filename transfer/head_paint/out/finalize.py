"""finalize.py: score work/<view>_<seed>.png with check.py, pick the better seed per view, write out/paint_head_<view>.png,
out/paint_head_<view>_s<other seed>.png, out/checks.json, out/sheet.jpg. Seed pick: pass first (IoU >= 0.93, and for rear views
no cyan), then fewer cyan pixels for rear views, then higher IoU. Side pairs share seeds and prompts by construction."""
import json, os, shutil, sys
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check import check, SRC

VIEWS = ['front', 'front_right', 'left', 'back_right', 'back', 'back_left', 'right', 'front_left', 'top_front', 'top_back']
REAR = {'back', 'back_left', 'back_right', 'top_back'}
CYAN_MAX = 30  # px; stray specks below this are noise
logs = {}
for line in open('work/batch.log', encoding='utf-8-sig'):
    if line.startswith('{'):
        j = json.loads(line); logs[(j['view'], j['seed'])] = j
res = {}
PAIRS = [('front_left', 'front_right'), ('left', 'right')]
score = {}
for v in VIEWS:
    for s in (1, 2):
        r = check(v, f'work/{v}_{s}.png')
        r['pass'] = r['iou'] >= 0.93 and (v not in REAR or r['cyan_px'] <= CYAN_MAX)
        r['pass_outline'] = r['outline_agree'] >= 0.85 and (v not in REAR or r['cyan_px'] <= CYAN_MAX)
        r['seed'] = s; r['seconds'] = logs[(v, s)]['seconds']; r['peak_vram_mib'] = logs[(v, s)].get('peak_vram_mib')
        score[(v, s)] = r
pick = {}
for a, b in PAIRS:  # mirrored views share one seed; the 45-degree front pair must show eyes on both sides
    def key(s):
        ra, rb = score[(a, s)], score[(b, s)]
        eyes = a != 'front_left' or (ra['cyan_px'] > CYAN_MAX and rb['cyan_px'] > CYAN_MAX)
        return (eyes, ra['pass_outline'] and rb['pass_outline'], ra['iou'] + rb['iou'])
    pick[a] = pick[b] = max((1, 2), key=key)
for v in VIEWS:
    if v not in pick:
        k = (lambda s: (score[(v, s)]['pass'], -score[(v, s)]['cyan_px'], score[(v, s)]['iou'])) if v in REAR else (lambda s: (score[(v, s)]['pass'], score[(v, s)]['iou']))
        pick[v] = max((1, 2), key=k)
for v in VIEWS:
    best, other = score[(v, pick[v])], score[(v, 3 - pick[v])]
    shutil.copy(f'work/{v}_{best["seed"]}.png', f'out/paint_head_{v}.png')
    shutil.copy(f'work/{v}_{other["seed"]}.png', f'out/paint_head_{v}_s{other["seed"]}.png')
    res[v] = {'picked_seed': best['seed'], 'picked': best, 'other': other}
json.dump({'method': 'FLUX 3 Klein img2img: clay_head_<view> as start latent, denoise 0.8, 16 steps euler/simple cfg 1, 1024x1024; '
                     '3 references (clay, normal, design head crop front/back); prompts prompt_front/side/rear.txt',
           'model': 'flux3-image-klein-int8-convrot, qwen3vl_4b_int8_convrot, flux2-vae',
           'pass_rule': f'pass = silhouette IoU >= 0.93 (clay mask tol 1, painted mask tol 14, background colour from the two top corners, '
                        f'only border-connected pixels count as background); rear views also cyan_px <= {CYAN_MAX}. pass_outline = at least 0.85 of '
                        'the clay outline has a painted edge within 3 px (colour-free; the IoU mask leaks into silver plates painted in the background grey).',
           'pick_rule': 'front_left/front_right and left/right share one seed (front pair must show cyan eyes in both); rear views prefer no cyan; then higher IoU',
           'views': res}, open('out/checks.json', 'w'), indent=2)
T = 256
sheet = Image.new('RGB', (T * 10, T * 3 + 40), (40, 40, 40)); d = ImageDraw.Draw(sheet)
for i, v in enumerate(VIEWS):
    sheet.paste(Image.open(os.path.join(SRC, f'clay_head_{v}.png')).convert('RGB').resize((T, T), Image.LANCZOS), (i * T, 0))
    sheet.paste(Image.open(f'out/paint_head_{v}.png').convert('RGB').resize((T, T), Image.LANCZOS), (i * T, T))
    o = res[v]['other']['seed']
    sheet.paste(Image.open(f'out/paint_head_{v}_s{o}.png').convert('RGB').resize((T, T), Image.LANCZOS), (i * T, 2 * T))
    p = res[v]['picked']
    d.text((i * T + 4, 3 * T + 4), f"{v} pick s{p['seed']} IoU {p['iou']:.3f}", fill=(255, 255, 255))
    d.text((i * T + 4, 3 * T + 20), f"other s{o} IoU {res[v]['other']['iou']:.3f} cyan {p['cyan_px']} outl {p['outline_agree']:.2f}", fill=(200, 200, 200))
sheet.save('out/sheet.jpg', quality=88)
for v in VIEWS:
    p, o = res[v]['picked'], res[v]['other']
    print(f"{v:12s} pick s{p['seed']} iou {p['iou']} cyan {p['cyan_px']} outl {p['outline_agree']} pass {p['pass']}/{p['pass_outline']} {p['seconds']}s | s{o['seed']} iou {o['iou']} cyan {o['cyan_px']} pass {o['pass']}")
