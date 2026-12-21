"""brightness.py: per-view luminance of the painted body, old (2026-12-06, sun-lit clay) vs new (flat clay)."""
import json, sys
import numpy as np
from PIL import Image
sys.path.insert(0, '.')
from check import sil
V = ['front','front_right','left','back_right','back','back_left','right','front_left','top_front','top_back','under_front','under_back']
def stats(clay, paint):
    c = np.asarray(Image.open(clay).convert('RGB'), float); p = np.asarray(Image.open(paint).convert('RGB'), float)
    m = sil(c, 1)
    lum = p @ [0.299, 0.587, 0.114]
    blue = m & (p[..., 2] > p[..., 0] + 25) & (p[..., 2] > p[..., 1] + 10)
    hsv = np.asarray(Image.open(paint).convert('HSV'), float)
    return {'body_lum': round(float(lum[m].mean()), 1), 'blue_lum': round(float(lum[blue].mean()), 1),
            'blue_sat': round(float(hsv[..., 1][blue].mean()), 1), 'blue_frac': round(float(blue.sum() / m.sum()), 3)}
out = {}
for v in V:
    out[v] = {'old': stats(f'../in/clay_{v}.png', f'../out/paint_{v}.png'), 'new': stats(f'in/clay_{v}.png', f'out/paint_{v}.png')}
summ = {}
for k in ['body_lum', 'blue_lum', 'blue_sat']:
    for g in ['old', 'new']:
        a = np.array([out[v][g][k] for v in V])
        summ[f'{k}_{g}'] = {'mean': round(a.mean(), 1), 'std': round(a.std(), 2), 'range': round(a.max() - a.min(), 1)}
print(json.dumps({'views': out, 'spread_across_views': summ}, indent=1))
