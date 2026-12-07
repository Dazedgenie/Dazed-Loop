#!/usr/bin/env python3
"""dazed_gate.py - deterministic pass/fail gates for a dazed-loop model.

Runs outside the builder. Reads a .glb, the target sheet and a frozen gate
config; writes gate_report.json and gate_overlay.png. Exit code 0 = all hard
gates pass (judge may run), 1 = a gate failed (no judge), 2 = setup error
(config hash mismatch, bad input).

No Blender needed: numpy + Pillow + pygltflib + trimesh.

usage: dazed_gate.py MODEL.glb SHEET.png GATE_CONFIG.json OUT_DIR [--calibrate] [--stage shape]
       dazed_gate.py --lock GATE_CONFIG.json SHEET.png   (after the user has seen it)
       dazed_gate.py --lock GATE_CONFIG.json SHEET.png --relock --approved-by LINK --reason TEXT
       dazed_gate.py --done GATE_CONFIG.json SHEET.png VERDICT GATE_REPORT.json

Pass marks are locked once and only the user changes them. --lock needs a "done"
block in the config (the judge's done marks) and hashes the config, the sheet,
looks_config.json, reconcile.json and palette.json if they sit beside it, and
the gate scripts. It writes gate_lock.json beside the config and a line
in gate_lock_log.jsonl. Every run exits 2 when nothing was locked or any of
those files changed; --calibrate runs unlocked for the block-out and never
passes. A second lock is refused unless it is a --relock carrying the user's OK.
--done decides done from verdict_final.json (dazed_reconcile.py) or a verdict
.md with a SCORES line, and the gate report, against the locked marks:
exit 0 done, 1 not done, 2 lock missing or broken.

--stage shape is the early gate of a local-gen loop: run it on the grey
mesh right after the reduce, before any re-unwrap, bake or sharpen. It checks
silhouette, mesh hygiene and the topology gates that need no UVs, and
deformation when the mesh is already rigged. UV gates (and deformation of a
mesh not yet rigged) wait for the full gate after the bake. A shape-stage
pass lets the bake start; it never counts toward done (--done refuses its
report). A shape-stage fail goes back to generation, not to a bake.

Done needs four separate passes: silhouette (overlap per view and per part,
size), topology (dazed_topology.py: clean mesh, joint loops, UVs), deformation
(dazed_deform.py: the rig posed and every clip sampled) and looks (the judge,
with measured colour). One never makes up for another, and the user's eye is the
last word. The report files every gate under its criterion.

Writes gate_report.json, gate_card.md (every failure on one page, for the
builder), gate_overlay.png and, when parts are configured,
gate_parts.png (and deform_poses.png with a deform block). Needs numpy, Pillow, pygltflib, trimesh and scipy.
"""
import datetime, hashlib, json, re, sys, os
import numpy as np
from PIL import Image, ImageDraw
from pygltflib import GLTF2
import trimesh
from scipy import ndimage


# ---------- glTF loading ----------
def _acc(g, blob, idx):
    a = g.accessors[idx]
    bv = g.bufferViews[a.bufferView]
    comp = np.dtype({5126: np.float32, 5123: np.uint16, 5121: np.uint8, 5125: np.uint32}[a.componentType])
    n = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}[a.type]
    start = (bv.byteOffset or 0) + (a.byteOffset or 0)
    stride = bv.byteStride or n * comp.itemsize
    out = np.ndarray((a.count, n), comp, buffer=blob, offset=start, strides=(stride, comp.itemsize))
    return np.array(out)


def _node_local(nd):
    if nd.matrix:
        return np.array(nd.matrix, float).reshape(4, 4).T
    t = np.array(nd.translation or [0, 0, 0], float)
    q = np.array(nd.rotation or [0, 0, 0, 1], float)
    s = np.array(nd.scale or [1, 1, 1], float)
    return _trs(t, q, s)


def _quat_mat(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def _trs(t, q, s):
    m = np.eye(4)
    m[:3, :3] = _quat_mat(q) * s
    m[:3, 3] = t
    return m


def load_model(path):
    g = GLTF2().load(path)
    blob = g.binary_blob()
    prims = [p for m in g.meshes for p in m.primitives]
    verts, faces, joints, weights = [], [], [], []
    off = 0
    for p in prims:
        v = _acc(g, blob, p.attributes.POSITION).astype(float)
        f = _acc(g, blob, p.indices).reshape(-1, 3).astype(np.int64)
        verts.append(v); faces.append(f + off); off += len(v)
        if p.attributes.JOINTS_0 is not None:
            joints.append(_acc(g, blob, p.attributes.JOINTS_0).astype(int))
            weights.append(_acc(g, blob, p.attributes.WEIGHTS_0).astype(float))
    V, F = np.vstack(verts), np.vstack(faces)
    rig = None
    if g.skins and joints:
        sk = g.skins[0]
        parent = {c: i for i, n in enumerate(g.nodes) for c in (n.children or [])}
        rig = dict(gltf=g, skin=sk, parent=parent,
                   ibm=_acc(g, blob, sk.inverseBindMatrices).reshape(-1, 4, 4).transpose(0, 2, 1),
                   J=np.vstack(joints), W=np.vstack(weights),
                   names=[g.nodes[j].name for j in sk.joints])
    return V, F, rig


# ---------- rig posing (linear blend skinning, same as the game) ----------
def pose_verts(V, rig, rotations, front=(0, 0, 1)):
    """rotations: {bone: (axis, degrees)}; axis is a WORLD vector, or "hinge"
    for the axis square to the bone and to the model's front (a forward bend).
    Rotations turn about the bone's head, like posing in Blender."""
    g, sk = rig["gltf"], rig["skin"]
    rest_local = {i: _node_local(n) for i, n in enumerate(g.nodes)}
    def world_of(local):
        cache = {}
        def W(i):
            if i not in cache:
                cache[i] = (W(rig["parent"][i]) if i in rig["parent"] else np.eye(4)) @ local[i]
            return cache[i]
        return W
    Wr = world_of(rest_local)
    local = dict(rest_local)
    for i, n in enumerate(g.nodes):
        if n.name not in rotations:
            continue
        ax, deg = rotations[n.name]
        R3 = Wr(i)[:3, :3]
        R3 = R3 / np.linalg.norm(R3, axis=0)
        if ax == "hinge":
            kid = (n.children or [None])[0]
            d = (Wr(kid)[:3, 3] - Wr(i)[:3, 3]) if kid is not None else R3[:, 1]
            ax = np.cross(d, front)
        ax = np.array(ax, float); ax /= np.linalg.norm(ax)
        h = np.radians(deg) / 2
        Rw = _quat_mat([*(ax * np.sin(h)), np.cos(h)])
        Rl = np.eye(4); Rl[:3, :3] = R3.T @ Rw @ R3   # world rotation expressed in bone frame
        local[i] = rest_local[i] @ Rl
    Wp = world_of(local)
    M = np.stack([Wp(j) @ rig["ibm"][k] for k, j in enumerate(sk.joints)])
    Vh = np.c_[V, np.ones(len(V))]
    out = np.zeros_like(Vh)
    for c in range(rig["J"].shape[1]):
        out += rig["W"][:, c:c + 1] * np.einsum("nij,nj->ni", M[rig["J"][:, c]], Vh)
    return out[:, :3]


# ---------- silhouettes ----------
def raster(P2, F, size, scale, origin):
    """P2: (n,2) metres; origin = metres at image (0, bottom). y up."""
    w, h = size
    img = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(img)
    px = (P2 - origin) * scale
    px[:, 1] = h - px[:, 1]
    for tri in px[F]:
        d.polygon([tuple(p) for p in tri], fill=255)
    return np.array(img) > 0


def sheet_views(sheet, n_views, thresh):
    """Split the sheet into its views by connected shapes (views may overlap
    each other's columns, e.g. A-pose arms). Each mask is full sheet size."""
    a = np.asarray(Image.open(sheet).convert("L"), float)
    lab, n = ndimage.label(ndimage.binary_closing(a > thresh, iterations=2))
    sizes = np.bincount(lab.ravel()); sizes[0] = 0
    keep = np.argsort(sizes)[::-1][:n_views]
    views = []
    for k in keep:
        m = ndimage.binary_fill_holes(lab == k)
        ys, xs = np.nonzero(m)
        views.append(dict(mask=m, top=ys.min(), bottom=ys.max(), cx=(xs.min() + xs.max()) / 2))
    return sorted(views, key=lambda v: v["cx"])


def iou(a, b):
    return float((a & b).sum() / max((a | b).sum(), 1))


# ---------- per-part crops ----------
def part_scores(view, m, ref, P, origin, scale, h, rig, parts, gates, crops):
    """Score each part inside its own box, so a small part (a hand, a handle)
    that stays wrong is not hidden by a good whole-model score. The box comes
    from the model's vertices for that part (dominant bone, or a height band
    for unrigged props), padded, and the same box is cut from the reference."""
    if not parts:
        return
    px = (P - origin) * scale
    px[:, 1] = h - px[:, 1]
    dom = rig["J"][np.arange(len(rig["J"])), rig["W"].argmax(1)] if rig else None
    for p in parts["list"]:
        if view not in p.get("views", parts["views"]):
            continue
        if "bones" in p and rig:
            ids = [rig["names"].index(b) for b in p["bones"] if b in rig["names"]]
            sel = np.isin(dom, ids)
        elif "band_m" in p:  # unrigged part: a height band in metres
            y0, y1 = p["band_m"]
            sel = (P[:, 1] >= y0) & (P[:, 1] <= y1)
        else:
            continue
        if sel.sum() < 3:
            continue
        x0, y0 = px[sel].min(0); x1, y1 = px[sel].max(0)
        pad = parts["pad_frac"] * max(x1 - x0, y1 - y0) + parts["pad_px"]
        x0, y0 = int(max(x0 - pad, 0)), int(max(y0 - pad, 0))
        x1, y1 = int(min(x1 + pad, m.shape[1])), int(min(y1 + pad, m.shape[0]))
        a, b = m[y0:y1, x0:x1], ref[y0:y1, x0:x1]
        score = iou(a, b)
        lim = p.get("min_iou", parts["min_iou"])
        gates[f"part_{p['name']}_{view}"] = dict(value=round(score, 4), limit=lim, ok=bool(score >= lim),
                                                 box_px=[x0, y0, x1, y1])
        crops.append((f"{p['name']} {view} {score:.2f}", a, b, score >= lim))


def save_crops(crops, path, tile=160):
    rows = []
    for label, a, b, ok in crops:
        rgb = np.zeros(a.shape + (3,), np.uint8)
        rgb[a & b] = (230, 230, 230); rgb[a & ~b] = (60, 120, 255); rgb[~a & b] = (255, 150, 40)
        im = Image.fromarray(rgb); im.thumbnail((tile, tile))
        t = Image.new("RGB", (tile, tile + 18), (25, 25, 25)); t.paste(im, ((tile - im.width) // 2, 18))
        ImageDraw.Draw(t).text((4, 3), label, fill=(120, 230, 120) if ok else (255, 90, 90))
        rows.append(t)
    per = 8
    W = Image.new("RGB", (tile * min(per, len(rows)), (tile + 18) * ((len(rows) + per - 1) // per)), (0, 0, 0))
    for i, t in enumerate(rows):
        W.paste(t, ((i % per) * tile, (i // per) * (tile + 18)))
    W.save(path)


# ---------- main ----------
def config_hash(cfg):
    body = {k: v for k, v in cfg.items() if k != "locked_hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:16]


LOCK_FILE, LOCK_LOG = "gate_lock.json", "gate_lock_log.jsonl"
NEED_DONE = ("total_min", "total_max", "category_min_frac")
HERE = os.path.dirname(os.path.abspath(__file__))
SIDE_FILES = ("looks_config.json", "reconcile.json", "palette.json")
SCRIPTS = ("dazed_gate.py", "dazed_looks.py", "dazed_reconcile.py", "dazed_topology.py", "dazed_deform.py", "dazed_card.py")
# The four acceptance criteria. Each passes or fails on its own; one passing
# never makes up for another failing, and the user's eye is the last word.
CRITERIA = ("silhouette", "topology", "deformation", "looks")


def criterion_of(gate):
    if gate.startswith(("iou_", "part_")) or gate in ("height", "feet_on_ground", "centred_x"):
        return "silhouette"
    if gate.startswith("topo_") or gate in ("tri_budget", "closed", "winding", "loose_parts"):
        return "topology"
    if gate.startswith(("bend_", "deform_")) or gate == "bones_present":
        return "deformation"
    return "other"


def four_criteria(cfg):
    """A config locked with topology and deform blocks is judged on all four."""
    return "topology" in cfg and "deform" in cfg


def file_hash(path):
    data = open(path, "rb").read()
    if not path.lower().endswith((".png", ".jpg", ".jpeg")):
        data = data.replace(b"\r\n", b"\n")  # same hash on a Windows checkout
    return hashlib.sha256(data).hexdigest()[:16]


def lock_hashes(cfg_path, sheet):
    """Every file whose change could move a pass mark."""
    d = os.path.dirname(os.path.abspath(cfg_path))
    out = {"gate_config": config_hash(json.load(open(cfg_path))), "sheet": file_hash(sheet)}
    for f in SIDE_FILES:
        if os.path.exists(os.path.join(d, f)):
            out[f] = file_hash(os.path.join(d, f))
    for f in SCRIPTS:
        if os.path.exists(os.path.join(HERE, f)):
            out[f] = file_hash(os.path.join(HERE, f))
    return out


def combined(hashes):
    return hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()[:16]


def verify_lock(cfg_path, sheet, cfg):
    """None when the lock holds, else why not."""
    if not cfg.get("locked_hash"):
        return "gate config is not locked: dazed_gate.py --lock GATE_CONFIG.json SHEET.png"
    lp = os.path.join(os.path.dirname(os.path.abspath(cfg_path)), LOCK_FILE)
    if not os.path.exists(lp):  # a lock from before gate_lock.json covers the config only
        return None if cfg["locked_hash"] == config_hash(cfg) else "gate config changed since it was locked; ask the user"
    lk = json.load(open(lp))
    if lk.get("hash") != cfg["locked_hash"]:
        return "locked_hash does not match gate_lock.json; ask the user"
    now = lock_hashes(cfg_path, sheet)
    changed = sorted(k for k in set(lk["files"]) | set(now) if lk["files"].get(k) != now.get(k))
    return ("changed since the lock: " + ", ".join(changed) + "; ask the user") if changed else None


def lock(cfg_path, sheet, args):
    cfg = json.load(open(cfg_path))
    done = cfg.get("done", {})
    missing = [k for k in NEED_DONE if k not in done]
    if not four_criteria(cfg):
        print('the config needs a "topology" block and a "deform" block before it is locked, so done can '
              'require silhouette, topology, deformation and looks each on its own. An unrigged model '
              'says why: "deform": {"none": "static prop, no rig"}. See README.md.')
        sys.exit(2)
    if missing:
        print('the config needs the judge\'s done marks before it is locked, e.g. "done": '
              '{"total_min": 8.0, "total_max": 10, "category_min_frac": 0.5}; missing: ' + ", ".join(missing))
        sys.exit(2)
    lp = os.path.join(os.path.dirname(os.path.abspath(cfg_path)), LOCK_FILE)
    relock = "--relock" in args
    if cfg.get("locked_hash") or os.path.exists(lp):
        if not relock:
            print('already locked. Only the user changes pass marks: --relock --approved-by "<link to their message>" --reason "..."')
            sys.exit(2)
        if "--approved-by" not in args or "--reason" not in args:
            print("a relock needs --approved-by and --reason"); sys.exit(2)
    elif relock:
        print("nothing to relock"); sys.exit(2)
    prev = json.load(open(lp)).get("hash") if os.path.exists(lp) else cfg.get("locked_hash")
    cfg.pop("locked_hash", None)
    json.dump(cfg, open(cfg_path, "w"), indent=1)
    hashes = lock_hashes(cfg_path, sheet)
    h = combined(hashes)
    entry = dict(hash=h, at=datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                 files=hashes, done=done)
    if relock:
        entry.update(relock_of=prev, approved_by=args[args.index("--approved-by") + 1],
                     reason=args[args.index("--reason") + 1])
    cfg["locked_hash"] = h
    json.dump(cfg, open(cfg_path, "w"), indent=1)
    json.dump(entry, open(lp, "w"), indent=1)
    with open(os.path.join(os.path.dirname(lp), LOCK_LOG), "a") as f:
        f.write(json.dumps(entry, sort_keys=True) + "\n")
    print(json.dumps(dict(locked_hash=h, relock=relock, files=sorted(hashes), done=done)))


def lock_count(cfg_path):
    p = os.path.join(os.path.dirname(os.path.abspath(cfg_path)), LOCK_LOG)
    return sum(1 for _ in open(p)) if os.path.exists(p) else 0


def read_scores(path, cfg_path):
    """{category: (score, max)} plus "total", from verdict_final.json or a SCORES line."""
    if path.endswith(".json"):
        sys.path.insert(0, HERE)
        from dazed_reconcile import DEFAULTS
        cmax = dict(DEFAULTS["category_max"])
        rc = os.path.join(os.path.dirname(os.path.abspath(cfg_path)), "reconcile.json")
        if os.path.exists(rc):
            cmax.update(json.load(open(rc)).get("category_max", {}))
        v = json.load(open(path))
        out = {k: (float(v.get("scores", {}).get(k, 0)), float(m)) for k, m in cmax.items()}
        if "total" in v:
            out["total"] = (float(v["total"]), float(v.get("total_max", sum(cmax.values()))))
        return out
    line = next((l for l in open(path, encoding="utf-8").read().splitlines()
                 if l.strip().upper().startswith("SCORES")), None)
    if line is None:
        return {}
    return {k.strip().lower(): (float(a), float(b)) for k, a, b in
            re.findall(r"([A-Za-z_ ]+?)\s*=\s*([0-9.]+)\s*/\s*([0-9.]+)", line.split(":", 1)[1])}


def done(cfg_path, sheet, verdict, report_path):
    cfg = json.load(open(cfg_path))
    bad = verify_lock(cfg_path, sheet, cfg)
    if bad:
        print(json.dumps(dict(done=False, lock=bad))); sys.exit(2)
    if "done" not in cfg:
        print(json.dumps(dict(done=False, lock="the locked config has no done marks; ask the user to relock"))); sys.exit(2)
    d = cfg["done"]
    crit = {c: [] for c in CRITERIA}
    rep = json.load(open(report_path)) if os.path.exists(report_path) else {}
    if not rep:
        for c in CRITERIA[:3]:
            crit[c].append("no gate report")
    elif rep.get("locked_hash") != cfg["locked_hash"]:
        for c in CRITERIA[:3]:
            crit[c].append("the gate report was made under a different lock")
    else:
        for k in rep.get("failed", []):
            crit.setdefault(criterion_of(k), []).append(f"gate {k} failed")
        if rep.get("calibration"):
            crit["silhouette"].append("a calibration run never passes")
        if rep.get("stage") == "shape":
            for c in CRITERIA[:3]:
                crit[c].append("a shape-stage report (before the bake); run the full gate on the baked model")
    # looks: the judge's verdict (with the measured colour folded in by reconcile)
    sc = read_scores(verdict, cfg_path)
    if "total" not in sc:
        crit["looks"].append("no total in the verdict")
    else:
        got, top = sc["total"]
        if top != d["total_max"]:
            crit["looks"].append(f"verdict total is out of {top:g}, the lock says out of {d['total_max']:g}")
        if got < d["total_min"]:
            crit["looks"].append(f"total {got:g} < {d['total_min']:g}")
    for k, (g, m) in sc.items():
        if k != "total" and g < m * d["category_min_frac"]:
            crit["looks"].append(f"{k} {g:g}/{m:g} is under {d['category_min_frac']:g} of its max")
    legacy = not four_criteria(cfg)
    if legacy:  # locked before the four criteria: topology and deformation were never set
        for c in ("topology", "deformation"):
            crit[c].append("not in this lock (locked before the four criteria); relock with the user's OK")
    other = crit.pop("other", [])
    if other:
        crit["silhouette"] += other
    criteria = {c: dict(passed=not w, why_not=w) for c, w in crit.items()}
    all_pass = all(v["passed"] for v in criteria.values())
    why = [f"{c}: {w}" for c, v in criteria.items() for w in v["why_not"]]
    print(json.dumps(dict(done=all_pass, criteria=criteria, why_not=why, locked_hash=cfg["locked_hash"],
                          next="show the user the four boxes; their yes is the last word" if all_pass else "back to the builder",
                          scores={k: f"{g:g}/{m:g}" for k, (g, m) in sc.items()})))
    sys.exit(0 if all_pass else 1)


def main(model, sheet, cfg_path, out, calibrate=False, stage="full"):
    cfg = json.load(open(cfg_path))
    cfg_hash = config_hash(cfg)
    bad = None if calibrate else verify_lock(cfg_path, sheet, cfg)
    if bad:
        print(bad); sys.exit(2)
    locked = not calibrate
    os.makedirs(out, exist_ok=True)
    V, F, rig = load_model(model)
    mesh = trimesh.Trimesh(V, F, process=False)
    mesh.merge_vertices(merge_tex=True, merge_norm=True)
    gates, info = {}, {}

    # mesh hygiene
    t = cfg["mesh"]
    tris = len(F)
    gates["tri_budget"] = dict(value=tris, limit=t["max_tris"], ok=tris <= t["max_tris"])
    gates["closed"] = dict(value=bool(mesh.is_watertight), ok=bool(mesh.is_watertight) or not t["require_closed"])
    gates["winding"] = dict(value=bool(mesh.is_winding_consistent), ok=bool(mesh.is_winding_consistent))
    gates["loose_parts"] = dict(value=int(mesh.body_count), limit=t["max_bodies"], ok=bool(mesh.body_count <= t["max_bodies"]))

    # dimensions (glTF: Y up, +Z front)
    lo, hi = V.min(0), V.max(0)
    d = cfg["dims"]
    height = hi[1] - lo[1]
    gates["height"] = dict(value=round(height, 4), target=d["height_m"], tol=d["height_tol_m"],
                           ok=bool(abs(height - d["height_m"]) <= d["height_tol_m"]))
    gates["feet_on_ground"] = dict(value=round(lo[1], 4), ok=bool(abs(lo[1]) <= d["ground_tol_m"]))
    cx = (lo[0] + hi[0]) / 2
    gates["centred_x"] = dict(value=round(cx, 4), ok=bool(abs(cx) <= d["centre_tol_m"]))

    # silhouettes against the sheet, one shared scale from the front view
    s = cfg["silhouette"]
    views = sheet_views(sheet, len(s["views"]), s["bg_threshold"])
    front = views[s["views"].index("front")]
    scale = (front["bottom"] - front["top"]) / height  # px per metre, from the sheet's front height
    info["sheet_px_per_m"] = round(scale, 2)
    proj = {"front": (0, 1, False), "back": (0, 1, True), "left": (2, 1, False), "right": (2, 1, True)}
    canvas = None
    crops = []
    for name, v in zip(s["views"], views):
        a, b, flip = proj[name]
        P = np.c_[V[:, a] * (-1 if flip else 1), V[:, b]]
        h, w = v["mask"].shape
        # place feet on the sheet view's bottom and centre on the view's own box centre
        origin = np.array([(P[:, 0].min() + P[:, 0].max()) / 2 - v["cx"] / scale,
                           P[:, 1].min() - (h - 1 - v["bottom"]) / scale])
        m = raster(P, F, (w, h), scale, origin)
        score = iou(m, v["mask"])
        Pused, oused = P, origin
        if name in ("left", "right"):  # side views: accept the mirror the sheet drew
            P2 = P.copy(); P2[:, 0] *= -1
            origin2 = np.array([(P2[:, 0].min() + P2[:, 0].max()) / 2 - v["cx"] / scale, origin[1]])
            m2 = raster(P2, F, (w, h), scale, origin2)
            if iou(m2, v["mask"]) > score:
                m, score = m2, iou(m2, v["mask"])
                Pused, oused = P2, origin2
        part_scores(name, m, v["mask"], Pused, oused, scale, h, rig, s.get("parts"), gates, crops)
        lim = s["min_iou"].get(name, s["min_iou"]["default"])
        gates[f"iou_{name}"] = dict(value=round(score, 4), limit=lim, ok=bool(score >= lim))
        if canvas is None:
            canvas = np.zeros((h, w, 3), np.uint8)
        canvas[m & v["mask"]] = (230, 230, 230)
        canvas[m & ~v["mask"]] = (60, 120, 255)   # model outside drawing
        canvas[~m & v["mask"]] = (255, 150, 40)   # drawing outside model
    Image.fromarray(canvas).save(os.path.join(out, "gate_overlay.png"))
    if crops:
        save_crops(crops, os.path.join(out, "gate_parts.png"))

    # topology and deformation: their own scripts, their own criteria
    if "topology" in cfg:
        from dazed_topology import check as topo_check, load_uv
        tg, ti = topo_check(V, F, rig, load_uv(model), cfg)
        if stage == "shape":  # the bake re-unwraps: UVs are judged after it, by the full gate
            tg = {k: g for k, g in tg.items() if not k.startswith("uv_")}
            ti["waiting"] = "UV gates run in the full gate after the bake"
        gates.update({f"topo_{k}": g for k, g in tg.items()})
        info["topology"] = ti
    deform_waits = stage == "shape" and rig is None and "none" not in cfg.get("deform", {})
    if deform_waits:  # rigging needs no UVs, so rig before this gate when you can
        info["deformation"] = dict(waiting="not rigged yet: deformation runs in the full gate after rigging")
    elif "deform" in cfg:
        from dazed_deform import check as deform_check
        dg, di = deform_check(V, F, rig, cfg, out)
        gates.update({f"deform_{k}": g for k, g in dg.items()})
        info["deformation"] = di

    # rig bend tests (configs from before the deform block): whole-mesh volume
    # ratio against rest (closed mesh), max vertex move, flipped-face share
    if rig and cfg.get("bend") and "deform" not in cfg:
        b = cfg["bend"]
        rest_vol = abs(trimesh.Trimesh(V, F, process=False).volume)
        info["rig_bones"] = rig["names"]
        missing = [n for n in b["required_bones"] if n not in rig["names"]]
        gates["bones_present"] = dict(value=missing, ok=not missing)
        for pose in b["poses"]:
            P = pose_verts(V, rig, {k: (v[0], v[1]) for k, v in pose["rot"].items()})
            vol = abs(trimesh.Trimesh(P, F, process=False).volume)
            ratio = vol / rest_vol
            move = float(np.linalg.norm(P - V, axis=1).max())
            # signed self-intersection proxy: faces whose normal flipped against rest
            n0 = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
            n1 = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
            flipped = float(((n0 * n1).sum(1) < 0).mean())
            ok = b["min_volume_ratio"] <= ratio <= b["max_volume_ratio"] and flipped <= b["max_flipped_frac"]
            gates[f"bend_{pose['name']}"] = dict(volume_ratio=round(ratio, 4), max_move_m=round(move, 3),
                                                 flipped_frac=round(flipped, 5), ok=bool(ok))

    for k, g in gates.items():
        g["criterion"] = criterion_of(k)
    passed = all(g["ok"] for g in gates.values()) and not calibrate
    criteria = {}
    for c in CRITERIA[:3]:
        mine = [k for k, g in gates.items() if g["criterion"] == c]
        bad = [k for k in mine if not gates[k]["ok"]]
        criteria[c] = dict(passed=bool(mine) and not bad and not calibrate, failed=bad, checks=len(mine))
    if deform_waits:
        criteria["deformation"] = dict(passed=None, failed=[], checks=0, note=info["deformation"]["waiting"])
    criteria["looks"] = dict(passed=None, note="judged after the gate; dazed_gate.py --done decides it")
    report = dict(model=os.path.basename(model), config_hash=cfg_hash, config_locked=locked,
                  locked_hash=cfg.get("locked_hash") if locked else None, locks=lock_count(cfg_path),
                  calibration=calibrate, stage=stage, passed=passed, criteria=criteria,
                  failed=[k for k, g in gates.items() if not g["ok"]], gates=gates, info=info)
    rep_path = os.path.join(out, "gate_report.json")
    json.dump(report, open(rep_path, "w"), indent=2, default=str)
    from dazed_card import write as write_card  # the builder's fail card: every failure on one page
    card_path, _ = write_card(rep_path)
    print(json.dumps(dict(passed=passed, criteria={c: v["passed"] for c, v in criteria.items()},
                          failed=report["failed"], locked_hash=report["locked_hash"],
                          locks=report["locks"], calibration=calibrate, stage=stage, card=card_path,
                          next=(("bake" if passed else "back to generation") if stage == "shape"
                                else ("judge" if passed else "back to the builder"))), indent=None))
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["--lock"] and len(a) >= 3:
        lock(a[1], a[2], a[3:])
    elif a[:1] == ["--done"] and len(a) == 5:
        done(*a[1:5])
    elif len(a) >= 4 and not a[0].startswith("--") and " ".join(a[4:]) in (
            "", "--calibrate", "--stage shape", "--calibrate --stage shape", "--stage shape --calibrate"):
        main(*a[:4], calibrate="--calibrate" in a[4:], stage="shape" if "--stage" in a[4:] else "full")
    else:
        print(__doc__); sys.exit(2)
