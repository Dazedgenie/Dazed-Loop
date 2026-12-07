"""check.py <view> <painted png>: silhouette IoU and edge agreement against clay_head_<view>.png, plus cyan pixel count.
Clay mask tolerance 1 (clean render background), painted mask tolerance 14 (noisy generated background). Prints JSON."""
import json, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.environ.get('HEAD_IN', os.path.join(HERE, '..', '_mesh_paint', 'transfer', 'transfer', 'head_paint', 'in'))
TOL = 14  # max channel difference from the corner background colour


def sil(a, TOL=TOL):
    # Head close-ups: the body fills the bottom corners, so the background colour comes from the two top corners only,
    # and only background-coloured pixels connected to the frame border count as background (silver plates that match
    # the grey background inside the head stay in the mask).
    bg = np.median(np.concatenate([a[:8, :8].reshape(-1, 3), a[:8, -8:].reshape(-1, 3)]), 0)
    near = ndimage.binary_opening(np.abs(a - bg).max(2) <= TOL, iterations=1)
    lab, _ = ndimage.label(near)
    edge = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    back = np.isin(lab, edge[edge > 0])
    m = ndimage.binary_opening(~back, iterations=1)
    return ndimage.binary_fill_holes(m)


def edges(a):
    lum = ndimage.gaussian_filter(a @ [0.299, 0.587, 0.114], 1.0)
    return np.hypot(ndimage.sobel(lum, 0), ndimage.sobel(lum, 1))


def check(view, painted):
    c = np.asarray(Image.open(os.path.join(SRC, f'clay_head_{view}.png')).convert('RGB'), float)
    p = np.asarray(Image.open(painted).convert('RGB'), float)
    assert c.shape == p.shape, (c.shape, p.shape)
    sc, sp = sil(c, 1), sil(p)
    iou = (sc & sp).sum() / max((sc | sp).sum(), 1)
    ec, ep = edges(c), edges(p)
    strong_c = ec > np.percentile(ec[sc], 90)
    strong_p = ep > np.percentile(ep[sp | sc], 80)
    agree = (strong_c & ndimage.binary_dilation(strong_p, iterations=3)).sum() / max(strong_c.sum(), 1)
    # colour-free outline check: clay silhouette border pixels (away from the frame) with a painted edge within 3 px
    rim = sc ^ ndimage.binary_erosion(sc); rim[:4] = rim[-4:] = False; rim[:, :4] = rim[:, -4:] = False
    pe = ep > np.percentile(ep, 85)
    outline = (rim & ndimage.binary_dilation(pe, iterations=3)).sum() / max(rim.sum(), 1)
    r, g, b = p[..., 0], p[..., 1], p[..., 2]
    cyan = ndimage.binary_opening((g > 130) & (b > 150) & (b - r > 50) & (g - r > 40) & sc)  # glow cyan; cobalt blue has low green
    return {'iou': round(float(iou), 4), 'edge_agree': round(float(agree), 4), 'outline_agree': round(float(outline), 4), 'cyan_px': int(cyan.sum())}


if __name__ == '__main__':
    print(json.dumps(check(sys.argv[1], sys.argv[2])))
