"""check_o4.py <view> <painted png>: outline IoU against clay_<view>.png (clay tol 1, painted tol 14, bg from corners),
plus pale-blue glow pixels in the head band (top 22% of the clay outline) for rear-view face checks. Prints JSON."""
import json, os, sys, numpy as np
from PIL import Image
from scipy import ndimage
HERE = os.path.dirname(os.path.abspath(__file__)); SRC = os.environ.get('O4_IN', os.path.join(HERE, 'in'))
def sil(a, tol):
    bg = np.median(np.concatenate([a[:8, :8].reshape(-1, 3), a[:8, -8:].reshape(-1, 3), a[-8:, :8].reshape(-1, 3), a[-8:, -8:].reshape(-1, 3)]), 0)
    near = ndimage.binary_opening(np.abs(a - bg).max(2) <= tol, iterations=1)
    lab, _ = ndimage.label(near); edge = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    m = ndimage.binary_opening(~np.isin(lab, edge[edge > 0]), iterations=1)
    return ndimage.binary_fill_holes(m)
def check(view, painted):
    c = np.asarray(Image.open(os.path.join(SRC, f'clay_{view}.png')).convert('RGB'), float)
    p = np.asarray(Image.open(painted).convert('RGB'), float)
    sc, sp = sil(c, 1), sil(p, 14); iou = (sc & sp).sum() / max((sc | sp).sum(), 1)
    ys = np.where(sc.any(1))[0]; head = np.zeros_like(sc); head[ys.min():ys.min() + int(0.22 * (ys.max() - ys.min()))] = True
    r, g, b = p[..., 0], p[..., 1], p[..., 2]
    glow = ndimage.binary_opening((b > 170) & (b - r > 35) & (g > 150) & sc)
    return {'view': view, 'iou': round(float(iou), 4), 'glow_px': int(glow.sum()), 'glow_head_px': int((glow & head).sum())}
if __name__ == '__main__': print(json.dumps(check(sys.argv[1], sys.argv[2])))
