"""check.py <view> <painted png> : silhouette IoU and edge agreement against in/clay_<view>.png. Prints JSON."""
import json, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
TOL = 14  # max channel difference from the corner background colour


def sil(a, TOL=TOL):
    c = np.concatenate([a[:8, :8].reshape(-1, 3), a[:8, -8:].reshape(-1, 3), a[-8:, :8].reshape(-1, 3), a[-8:, -8:].reshape(-1, 3)])
    bg = np.median(c, 0)
    m = np.abs(a - bg).max(2) > TOL
    m = ndimage.binary_opening(m, iterations=1)
    return ndimage.binary_fill_holes(m)


def edges(a):
    lum = (a @ [0.299, 0.587, 0.114])
    lum = ndimage.gaussian_filter(lum, 1.0)
    mag = np.hypot(ndimage.sobel(lum, 0), ndimage.sobel(lum, 1))
    return mag


def check(view, painted):
    c = np.asarray(Image.open(os.path.join(HERE, 'in', f'clay_{view}.png')).convert('RGB'), float)
    p = np.asarray(Image.open(painted).convert('RGB'), float)
    assert c.shape == p.shape, (c.shape, p.shape)
    sc, sp = sil(c, 1), sil(p)  # clay is a clean render (dither +-1): tight tolerance; painted bg is noisy: 14
    iou = (sc & sp).sum() / max((sc | sp).sum(), 1)
    ec, ep = edges(c), edges(p)
    strong_c = ec > np.percentile(ec[sc], 90)
    strong_p = ep > np.percentile(ep[sp | sc], 80)
    near = ndimage.binary_dilation(strong_p, iterations=3)
    agree = (strong_c & near).sum() / max(strong_c.sum(), 1)
    return {'iou': round(float(iou), 4), 'edge_agree': round(float(agree), 4)}


if __name__ == '__main__':
    print(json.dumps(check(sys.argv[1], sys.argv[2])))

