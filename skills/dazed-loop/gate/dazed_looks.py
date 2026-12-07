#!/usr/bin/env python3
"""dazed_looks.py - measure what the judge used to eyeball.

Runs after dazed_gate.py, by the loop's main session, never the builder.
No Blender: the .glb is rasterised in numpy straight onto the sheet's pixel
grid, so nothing depends on a camera, a light or a render engine.

What it measures (all deterministic):
  - Colour regions: each sheet pixel and each model pixel is sorted into the
    palette's colours; per colour, the overlap (IoU) inside the part of the
    view where both the sheet and the model have a figure. Outline errors are
    the gate's, so they never count here. Gives the measured colour score.
  - Change since the previous round: the share of each view, and of each gate
    part box, whose colour or surface direction changed. Settles "nothing
    changed" and "fixed"/"still there" claims.
It also draws two pictures for the judge that need no lights:
  - flat_colour.png: unlit base colour at the sheet's scale, beside the sheet.
  - grey_noshadow.png: one grey material lit from the viewer with no cast
    shadows, so a shadow can't be judged as a shape.

usage: dazed_looks.py MODEL.glb SHEET.png LOOKS_CONFIG.json OUT_DIR [--prev PREV_OUT_DIR]
                      [--gate-report gate_report.json]

Writes looks_report.json, flat_colour.png, grey_noshadow.png,
colour_regions.png (sheet classes | model classes | disagreement) and, with
--prev, changes.png. Keeps state.npz in OUT_DIR for the next round's --prev.
Exit 0 always unless the inputs are bad (2); it scores, it does not gate.
"""
import json, os, sys
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
import trimesh  # only for normals when a .glb has none

UP = np.array([0.0, 1.0, 0.0])
# glTF: Y up, the model faces +Z. Image u axis per view; depth axis is u x up.
VIEW_U = {"front": (1, 0, 0), "back": (-1, 0, 0), "side": (0, 0, -1), "left": (0, 0, -1), "right": (0, 0, 1)}


# ---------- colour ----------
def srgb_to_lab(rgb):
    c = np.asarray(rgb, float) / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = c @ M.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def hex_rgb(h):
    h = h.lstrip("#")
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)]


def palette_classes(cfg):
    """Palette colours -> classes. Colours closer than merge_de become one
    class (a painted shade and its base are one region)."""
    pal = json.load(open(cfg["palette"])) if isinstance(cfg["palette"], str) else cfg["palette"]
    skip = set(cfg.get("skip_colours", ["background"]))
    names = [k for k in pal if k not in skip]
    labs = srgb_to_lab(np.array([hex_rgb(pal[k]) for k in names]))
    groups = {g: list(v) for g, v in cfg.get("groups", {}).items()}
    grouped = {n for v in groups.values() for n in v}
    for i, n in enumerate(names):
        if n in grouped:
            continue
        for g, members in groups.items():
            j = names.index(members[0])
            if np.linalg.norm(labs[i] - labs[j]) < cfg.get("merge_de", 8.0):
                members.append(n); break
        else:
            groups[n] = [n]
    cls = list(groups)
    member_of = np.array([cls.index(next(g for g, v in groups.items() if n in v)) for n in names])
    return cls, names, labs, member_of


def classify(rgb, mask, labs, member_of, l_weight, max_de):
    """Nearest palette colour (lightness down-weighted, painted shading moves L
    most). -1 outside the mask or where nothing is close (ink lines, glints)."""
    out = np.full(mask.shape, -1, int)
    lab = srgb_to_lab(rgb[mask])
    w = np.array([l_weight, 1.0, 1.0])
    d = np.sqrt((((lab[:, None, :] - labs[None]) * w) ** 2).sum(-1))
    k = d.argmin(1)
    ok = d[np.arange(len(k)), k] <= max_de
    vals = np.where(ok, member_of[k], -1)
    out[mask] = vals
    return out


# ---------- the model ----------
def _acc(g, blob, idx):
    a = g.accessors[idx]
    bv = g.bufferViews[a.bufferView]
    comp = np.dtype({5126: np.float32, 5123: np.uint16, 5121: np.uint8, 5125: np.uint32}[a.componentType])
    n = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}[a.type]
    start = (bv.byteOffset or 0) + (a.byteOffset or 0)
    stride = bv.byteStride or n * comp.itemsize
    out = np.array(np.ndarray((a.count, n), comp, buffer=blob, offset=start, strides=(stride, comp.itemsize)), float)
    if a.normalized and comp != np.float32:
        out /= np.iinfo(comp).max
    return out


def _local(nd):
    if nd.matrix:
        return np.array(nd.matrix, float).reshape(4, 4).T
    x, y, z, w = nd.rotation or [0, 0, 0, 1]
    R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                  [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                  [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    m = np.eye(4); m[:3, :3] = R * np.array(nd.scale or [1, 1, 1], float); m[:3, 3] = nd.translation or [0, 0, 0]
    return m


def load_model(path):
    """Every primitive's triangles in world space (rest pose), with per-corner
    UV, normal and colour source: base-colour texture x factor x COLOR_0."""
    from pygltflib import GLTF2
    import io
    g = GLTF2().load(path)
    blob = g.binary_blob()
    images = {}
    def image(ti):
        if ti not in images:
            im = g.images[g.textures[ti].source]
            bv = g.bufferViews[im.bufferView]
            data = blob[(bv.byteOffset or 0):(bv.byteOffset or 0) + bv.byteLength]
            images[ti] = np.asarray(Image.open(io.BytesIO(data)).convert("RGB"), float)
        return images[ti]
    tris, uvs, nrm, src, textures = [], [], [], [], []
    def walk(i, parent):
        nd = g.nodes[i]
        T = parent @ _local(nd)
        if nd.mesh is not None:
            for p in g.meshes[nd.mesh].primitives:
                V = _acc(g, blob, p.attributes.POSITION)
                F = _acc(g, blob, p.indices).reshape(-1, 3).astype(int) if p.indices is not None else np.arange(len(V)).reshape(-1, 3)
                Vw = V @ T[:3, :3].T + T[:3, 3]
                N = _acc(g, blob, p.attributes.NORMAL) if p.attributes.NORMAL is not None else None
                if N is None:
                    N = trimesh.Trimesh(Vw, F, process=False).vertex_normals
                else:
                    N = N @ np.linalg.inv(T[:3, :3]).T
                N = N / (np.linalg.norm(N, axis=1, keepdims=True) + 1e-12)
                uv = _acc(g, blob, p.attributes.TEXCOORD_0) if p.attributes.TEXCOORD_0 is not None else np.zeros((len(V), 2))
                col = _acc(g, blob, p.attributes.COLOR_0)[:, :3] if p.attributes.COLOR_0 is not None else None
                tex, factor = None, np.ones(3)
                if p.material is not None:
                    pbr = g.materials[p.material].pbrMetallicRoughness
                    if pbr is not None:
                        factor = np.array((pbr.baseColorFactor or [1, 1, 1, 1])[:3], float)
                        if pbr.baseColorTexture is not None:
                            tex = image(pbr.baseColorTexture.index)
                textures.append(tex)
                # glTF stores linear factors and colours; bring them to sRGB like a renderer shows them
                lin2s = lambda c: np.where(c > 0.0031308, 1.055 * np.clip(c, 0, None) ** (1 / 2.4) - 0.055, 12.92 * c)
                tris.append(Vw[F]); nrm.append(N[F]); uvs.append(np.c_[uv[:, 0], 1 - uv[:, 1]][F])
                src.append(dict(tex=len(textures) - 1, factor=factor if tex is not None else lin2s(factor),
                                vcol=None if col is None else lin2s(col)[F] * 255.0, n=len(F)))
        for c in nd.children or []:
            walk(c, T)
    sc = g.scenes[g.scene or 0]
    for r in sc.nodes:
        walk(r, np.eye(4))
    return np.concatenate(tris), np.concatenate(uvs), np.concatenate(nrm), src, textures


def corner_colours(uvs, src, textures):
    """Which colour source each face uses."""
    return np.concatenate([np.full(s["n"], i) for i, s in enumerate(src)])


def sample(tex, uv):
    h, w = tex.shape[:2]
    x = np.clip((uv[:, 0] % 1.0) * w - 0.5, 0, w - 1)
    y = np.clip((1.0 - (uv[:, 1] % 1.0)) * h - 0.5, 0, h - 1)
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    x1, y1 = np.minimum(x0 + 1, w - 1), np.minimum(y0 + 1, h - 1)
    fx, fy = (x - x0)[:, None], (y - y0)[:, None]
    return (tex[y0, x0] * (1 - fx) * (1 - fy) + tex[y0, x1] * fx * (1 - fy)
            + tex[y1, x0] * (1 - fx) * fy + tex[y1, x1] * fx * fy)


def rasterise(P, depth, shape):
    """P: (F,3,2) pixel coords, depth (F,3). Returns face id and barycentrics
    per pixel (z-buffered, nearest wins)."""
    H, W = shape
    zbuf = np.full(shape, -np.inf)
    fid = np.full(shape, -1, int)
    bary = np.zeros(shape + (3,))
    lo = np.floor(P.min(1)).astype(int); hi = np.ceil(P.max(1)).astype(int)
    for f in range(len(P)):
        x0, y0 = max(lo[f, 0], 0), max(lo[f, 1], 0)
        x1, y1 = min(hi[f, 0], W - 1), min(hi[f, 1], H - 1)
        if x1 < x0 or y1 < y0:
            continue
        (ax, ay), (bx, by), (cx, cy) = P[f]
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-12:
            continue
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        l0 = ((by - cy) * (xs - cx) + (cx - bx) * (ys - cy)) / den
        l1 = ((cy - ay) * (xs - cx) + (ax - cx) * (ys - cy)) / den
        l2 = 1 - l0 - l1
        inside = (l0 >= -1e-6) & (l1 >= -1e-6) & (l2 >= -1e-6)
        if not inside.any():
            continue
        z = l0 * depth[f, 0] + l1 * depth[f, 1] + l2 * depth[f, 2]
        win = inside & (z > zbuf[y0:y1 + 1, x0:x1 + 1])
        if not win.any():
            continue
        zb = zbuf[y0:y1 + 1, x0:x1 + 1]; zb[win] = z[win]
        fb = fid[y0:y1 + 1, x0:x1 + 1]; fb[win] = f
        bb = bary[y0:y1 + 1, x0:x1 + 1]; bb[win] = np.stack([l0, l1, l2], -1)[win]
    return fid, bary


def render_view(tris, uvs, nrm, face_src, src, textures, view, scale, origin, shape, mirror=False):
    """Orthographic, unlit. Returns (mask, rgb albedo 0-255, normal toward
    viewer). origin = (u, y) in metres at pixel (0, bottom)."""
    eu = np.array(VIEW_U[view], float) * (-1 if mirror else 1)
    w = np.cross(eu, UP)  # toward the viewer
    H, W = shape
    u = tris @ eu; v = tris @ UP; d = tris @ w
    P = np.stack([(u - origin[0]) * scale, H - (v - origin[1]) * scale], -1)
    fid, bary = rasterise(P, d, shape)
    mask = fid >= 0
    f = fid[mask]; b = bary[mask]
    rgb = np.zeros((mask.sum(), 3))
    for i, s in enumerate(src):
        sel = face_src[f] == i
        if not sel.any():
            continue
        if textures[s["tex"]] is not None:
            uv = (uvs[f[sel]] * b[sel][..., None]).sum(1)
            rgb[sel] = sample(textures[s["tex"]], uv) * s["factor"]
        elif s["vcol"] is not None:
            rgb[sel] = (s["vcol"][f[sel] - (face_src == i).argmax()] * b[sel][..., None]).sum(1)
        else:
            rgb[sel] = 255.0 * s["factor"]
    n = (nrm[f] * b[..., None]).sum(1)
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    out = np.zeros(shape + (3,)); out[mask] = rgb
    nout = np.zeros(shape + (3,)); nout[mask] = np.stack([n @ eu, n @ UP, n @ w], -1)
    return mask, np.clip(out, 0, 255), nout


# ---------- the sheet ----------
def sheet_views(img, n_views, bg_de):
    a = np.asarray(img.convert("RGB"), float)
    border = np.concatenate([a[:4].reshape(-1, 3), a[-4:].reshape(-1, 3), a[:, :4].reshape(-1, 3), a[:, -4:].reshape(-1, 3)])
    bg = np.median(border, 0)
    de = np.linalg.norm(srgb_to_lab(a) - srgb_to_lab(bg), axis=-1)
    fg = ndimage.binary_opening(ndimage.binary_closing(de > bg_de, iterations=2), iterations=1)
    lab, n = ndimage.label(fg)
    sizes = np.bincount(lab.ravel()); sizes[0] = 0
    keep = np.argsort(sizes)[::-1][:n_views]
    views = []
    for k in keep:
        m = ndimage.binary_fill_holes(lab == k)
        ys, xs = np.nonzero(m)
        views.append(dict(mask=m, top=ys.min(), bottom=ys.max(), x0=xs.min(), x1=xs.max()))
    return a, sorted(views, key=lambda v: v["x0"])


def iou(a, b):
    u = (a | b).sum()
    return float((a & b).sum() / u) if u else 1.0


# ---------- main ----------
def main(model, sheet, cfg_path, out, prev=None, gate_report=None):
    cfg = json.load(open(cfg_path))
    base = os.path.dirname(os.path.abspath(cfg_path))
    if isinstance(cfg.get("palette"), str) and not os.path.isabs(cfg["palette"]):
        cfg["palette"] = os.path.join(base, cfg["palette"])
    os.makedirs(out, exist_ok=True)
    names = cfg["views"]
    img = Image.open(sheet).convert("RGB")
    a, views = sheet_views(img, len(names), cfg.get("bg_de", 10.0))
    H, W = a.shape[:2]
    tris, uvs, nrm, src, textures = load_model(model)
    face_src = corner_colours(uvs, src, textures)
    lo = tris.reshape(-1, 3).min(0); hi = tris.reshape(-1, 3).max(0)
    height = hi[1] - lo[1]
    fr = views[names.index("front")]
    scale = (fr["bottom"] - fr["top"] + 1) / height
    cls, pnames, labs, member_of = palette_classes(cfg)
    lw, mx = cfg.get("l_weight", 0.5), cfg.get("max_de", 30.0)

    flat = np.zeros_like(a); grey = np.zeros_like(a)
    model_mask = np.zeros((H, W), bool); normals = np.zeros((H, W, 3))
    sheet_cls = np.full((H, W), -1, int); model_cls = np.full((H, W), -1, int)
    report = dict(model=os.path.basename(model), classes=cls, class_members={c: [p for p, m in zip(pnames, member_of) if cls[m] == c] for c in cls},
                  views={}, parts={})
    for name, v in zip(names, views):
        sm = v["mask"]
        best = None
        for mirror in ([False, True] if name in ("side", "left", "right") else [False]):
            eu = np.array(VIEW_U[name], float) * (-1 if mirror else 1)
            u = tris.reshape(-1, 3) @ eu
            origin = np.array([(u.min() + u.max()) / 2 - ((v["x0"] + v["x1"] + 1) / 2) / scale,
                               lo[1] - (H - 1 - v["bottom"]) / scale])
            r = render_view(tris, uvs, nrm, face_src, src, textures, name, scale, origin, (H, W), mirror)
            sc = iou(r[0], sm)
            if best is None or sc > best[0]:
                best = (sc, mirror, r)
        sil, mirror, (mm, rgb, nv) = best
        model_mask |= mm
        flat[mm] = rgb[mm]; normals[mm] = nv[mm]
        # shadow-free grey: light from the viewer, a little from above-left
        L = np.array([-0.35, 0.45, 0.82]); L /= np.linalg.norm(L)
        shade = 0.25 + 0.75 * np.clip(nv @ L, 0, 1)
        grey[mm] = (np.stack([shade[mm]] * 3, -1) * 210)
        both = ndimage.binary_erosion(sm & mm, iterations=cfg.get("erode_px", 2))
        sc_ = classify(a, both, labs, member_of, lw, mx)
        mc_ = classify(rgb, both, labs, member_of, lw, mx)
        sheet_cls[both] = sc_[both]; model_cls[both] = mc_[both]
        valid = both & (sc_ >= 0) & (mc_ >= 0)
        per = {}
        for k, c in enumerate(cls):
            s_, m_ = valid & (sc_ == k), valid & (mc_ == k)
            if s_.sum() + m_.sum() == 0:
                continue
            per[c] = dict(iou=round(iou(s_, m_), 4), sheet_px=int(s_.sum()), model_px=int(m_.sum()))
        area = sum(p["sheet_px"] for p in per.values()) or 1
        agree = float((sc_[valid] == mc_[valid]).mean()) if valid.any() else 0.0
        weighted = sum(p["iou"] * p["sheet_px"] for p in per.values()) / area
        report["views"][name] = dict(silhouette_iou=round(sil, 4), mirrored=bool(mirror), pixel_agreement=round(agree, 4),
                                     colour_iou_weighted=round(weighted, 4), classes=per,
                                     box_px=[int(v["x0"]), int(v["top"]), int(v["x1"]), int(v["bottom"])])
    report["info"] = dict(px_per_m=round(scale, 2), sheet_size=[W, H], model_height_m=round(float(height), 4))

    # per part colour agreement, in the gate's part boxes when it gives them
    boxes = {}
    if gate_report and os.path.exists(gate_report):
        gr = json.load(open(gate_report))
        for k, p in gr.get("parts", {}).items():
            boxes[k] = p["box_px"]
        for k, g in gr.get("gates", {}).items():
            if "box_px" in g:
                boxes[k.replace("part_", "", 1)] = g["box_px"]
    for k, (x0, y0, x1, y1) in cfg.get("part_boxes", {}).items():
        boxes[k] = [x0, y0, x1, y1]
    for k, (x0, y0, x1, y1) in boxes.items():
        s_, m_ = sheet_cls[y0:y1, x0:x1], model_cls[y0:y1, x0:x1]
        valid = (s_ >= 0) & (m_ >= 0)
        if valid.sum() < 20:
            continue
        report["parts"][k] = dict(box_px=[x0, y0, x1, y1], colour_agreement=round(float((s_[valid] == m_[valid]).mean()), 4))

    # the measured colour score. Per view, 0 is what a model painted all in the
    # sheet's main colour would get (needs no calibration) and full is
    # score.full (weighted colour IoU); views are averaged.
    sc = cfg.get("score", {})
    full = sc.get("full", 0.85)
    per_view = []
    for n in names:
        v = report["views"][n]
        area = sum(c["sheet_px"] for c in v["classes"].values()) or 1
        base = max(c["sheet_px"] for c in v["classes"].values()) / area if v["classes"] else 0.0
        base = base * base  # all-main-colour model: IoU = share, weighted by share
        v["one_colour_baseline"] = round(base, 4)
        per_view.append(float(np.clip((v["colour_iou_weighted"] - base) / max(full - base, 1e-6), 0, 1)))
    report["colour_score"] = dict(value=round(float(np.mean(per_view)) * sc.get("max", 2.0), 2), max=sc.get("max", 2.0),
                                  per_view={n: round(p, 3) for n, p in zip(names, per_view)}, full=full)

    # change since the previous round
    state = dict(flat=flat.astype(np.uint8), normals=normals.astype(np.float16), mask=model_mask)
    if prev and os.path.exists(os.path.join(prev, "state.npz")):
        p = np.load(os.path.join(prev, "state.npz"))
        if p["flat"].shape == flat.shape:
            ch = change_maps(p, state, cfg)
            report["changes"] = summarise_changes(ch, views, names, boxes)
            vis = np.asarray(img, float) * 0.35 + 255 * 0.4
            vis[ch["colour"]] = (255, 80, 200); vis[ch["form"]] = (40, 200, 255); vis[ch["outline"]] = (255, 210, 0)
            Image.fromarray(vis.astype(np.uint8)).save(os.path.join(out, "changes.png"))
    np.savez_compressed(os.path.join(out, "state.npz"), **state)

    bgc = np.array([200, 200, 200.0])
    Image.fromarray(np.where(model_mask[..., None], flat, bgc).astype(np.uint8)).save(os.path.join(out, "flat_colour.png"))
    Image.fromarray(np.where(model_mask[..., None], grey, bgc).astype(np.uint8)).save(os.path.join(out, "grey_noshadow.png"))
    save_classes(a, sheet_cls, model_cls, cls, labs, member_of, os.path.join(out, "colour_regions.png"), report)
    json.dump(report, open(os.path.join(out, "looks_report.json"), "w"), indent=1)
    print(json.dumps(dict(colour_score=report["colour_score"]["value"],
                          views={n: report["views"][n]["colour_iou_weighted"] for n in names},
                          changed={n: c["changed_frac"] for n, c in report.get("changes", {}).get("views", {}).items()})))
    return report


def change_maps(p, s, cfg):
    c = cfg.get("change", {})
    both = p["mask"] & s["mask"]
    de = np.linalg.norm(srgb_to_lab(p["flat"].astype(float)) - srgb_to_lab(s["flat"].astype(float)), axis=-1)
    dot = (p["normals"].astype(float) * s["normals"].astype(float)).sum(-1)
    return dict(colour=both & (de > c.get("colour_de", 10.0)),
                form=both & (dot < np.cos(np.radians(c.get("normal_deg", 8.0)))),
                outline=p["mask"] ^ s["mask"], any_mask=p["mask"] | s["mask"])


def summarise_changes(ch, views, names, boxes):
    def frac(sl):
        area = max(ch["any_mask"][sl].sum(), 1)
        anyc = ch["colour"][sl] | ch["form"][sl] | ch["outline"][sl]
        return dict(changed_frac=round(float(anyc.sum() / area), 4), colour_frac=round(float(ch["colour"][sl].sum() / area), 4),
                    form_frac=round(float(ch["form"][sl].sum() / area), 4), outline_frac=round(float(ch["outline"][sl].sum() / area), 4))
    out = dict(views={}, parts={})
    for n, v in zip(names, views):
        out["views"][n] = frac(np.s_[:, max(v["x0"] - 20, 0):v["x1"] + 21])
    for k, (x0, y0, x1, y1) in boxes.items():
        out["parts"][k] = frac(np.s_[y0:y1, x0:x1])
    return out


def save_classes(a, sheet_cls, model_cls, cls, labs, member_of, path, report):
    # each class drawn in its first palette colour
    from_lab = {}
    pal_rgb = []
    for k in range(len(cls)):
        i = int(np.argmax(member_of == k))
        L, A, B = labs[i]
        fy = (L + 16) / 116; fx = fy + A / 500; fz = fy - B / 200
        xyz = np.array([fx, fy, fz]); xyz = np.where(xyz ** 3 > 0.008856, xyz ** 3, (xyz - 16 / 116) / 7.787) * [0.95047, 1, 1.08883]
        rgb = xyz @ np.linalg.inv(np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])).T
        rgb = np.where(rgb > 0.0031308, 1.055 * np.clip(rgb, 0, None) ** (1 / 2.4) - 0.055, 12.92 * rgb)
        pal_rgb.append(np.clip(rgb * 255, 0, 255))
    pal_rgb = np.array(pal_rgb)
    def paint(c):
        o = np.full(c.shape + (3,), 235.0); o[c >= 0] = pal_rgb[c[c >= 0]]; o[c == -1] = 235; return o
    s, m = paint(sheet_cls), paint(model_cls)
    diff = np.full(a.shape, 235.0)
    both = (sheet_cls >= 0) & (model_cls >= 0)
    diff[both & (sheet_cls == model_cls)] = (190, 190, 190)
    diff[both & (sheet_cls != model_cls)] = (230, 30, 30)
    ys, xs = np.nonzero((sheet_cls >= 0) | (model_cls >= 0))
    if len(ys):
        sl = np.s_[max(ys.min() - 10, 0):ys.max() + 10, max(xs.min() - 10, 0):xs.max() + 10]
        s, m, diff = s[sl], m[sl], diff[sl]
    canvas = np.concatenate([s, m, diff], 0).astype(np.uint8)
    im = Image.fromarray(canvas); d = ImageDraw.Draw(im)
    h = s.shape[0]
    for i, t in enumerate(["sheet colours", "model colours", "red: different colour"]):
        d.text((6, i * h + 4), t, fill=(0, 0, 0))
    im.save(path)


if __name__ == "__main__":
    args = sys.argv[1:]
    prev = gr = None
    if "--prev" in args:
        i = args.index("--prev"); prev = args[i + 1]; del args[i:i + 2]
    if "--gate-report" in args:
        i = args.index("--gate-report"); gr = args[i + 1]; del args[i:i + 2]
    if len(args) != 4:
        print(__doc__); sys.exit(2)
    main(*args, prev=prev, gate_report=gr)
