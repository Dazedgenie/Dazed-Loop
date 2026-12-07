#!/usr/bin/env python3
"""dazed_deform.py - does the model bend properly? One of the four separate
acceptance checks (silhouette, topology, deformation, looks).

Poses the rig through the config's test poses and samples every animation
clip in the .glb, skinning the mesh with linear blend skinning as the game
does. Deterministic, no Blender. dazed_gate.py runs it when gate_config.json
has a "deform" block and files every number under the deformation criterion;
run it alone to look at one model:

usage: dazed_deform.py MODEL.glb GATE_CONFIG.json OUT_DIR

Per pose and per clip frame, against the rest pose:
  edge strain      how far each edge stretched or squashed (max(L/L0, L0/L)); the 99th
                   percentile and the worst edge, with the bone it sits on
  joint volume     volume of the patch round each listed joint, measured from the joint's
                   head; a collapsing elbow or a candy-wrapper twist drops it
  flipped faces    share of faces whose normal turned past 90 degrees (crumpling)
  clipping         vertices pushed inside a part of the body they don't bend with (a
                   forearm into the chest, a thigh into the belly); bones within two steps
                   of each other in the skeleton are allowed to meet. Counted only where
                   the rest pose was clear.
  pieces           for each loose piece (armour, belt, hat), how far it lifted off what it
                   sat on, and how many of its vertices sank inside what it sat on
Once per model:
  weights          vertices with no weight, and vertices weighted to a bone far away
  front_matches_rig  toe and eye bones point the way deform.front says (else hinge poses
                   bend backwards)
  bones_present    required bones are in the skin

Writes deform_report.json and deform_poses.png (front and side per pose: red is
stretch past the limit, magenta is clipping, yellow is a piece lifted off).
"""
import json, os, sys
import numpy as np
import trimesh
from PIL import Image, ImageDraw
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dazed_gate import _acc, _node_local, _quat_mat, _trs, load_model  # noqa: E402

DEFAULTS = {
    "required_bones": [],
    "joints": [],                 # bones whose heads bend; joint volume is checked round each
    "poses": [],                  # [{"name", "rot": {bone: [axis | "hinge", degrees]}}]
    "front": [0, 0, 1],           # which way the model faces; Godot-style models face [0, 0, -1]
    "clips": "all",               # "all", a list of clip names, or []
    "clip_frames": 8,
    "max_edge_strain_p99": 1.35,
    "max_edge_strain": 4.0,
    "min_joint_volume": 0.8,
    "max_joint_volume": 1.25,
    "max_flipped_frac": 0.01,
    "max_clip_verts": 0,
    "clip_near_frac": 0.03,       # nearest other-part vertex closer than this share of height
    "clip_depth_frac": 0.004,     # and this far inside its surface counts as clipping
    "attach_frac": 0.006,         # a piece vertex this close to another part (or one median edge) sits on it
    "max_gap_frac": 0.01,         # a sitting vertex may lift this share of height
    "max_piece_clip_verts": 0,
    "stray_frac": 0.2,            # weight >= 0.1 on a bone farther than this share of height is stray
    "max_stray_verts": 0,
    "max_unweighted_verts": 0,
}


# ---------- skeleton ----------
class Rig:
    def __init__(self, rig, front=(0, 0, 1)):
        self.r = rig
        self.g = rig["gltf"]
        self.front = np.array(front, float)
        self.rest = {i: _node_local(n) for i, n in enumerate(self.g.nodes)}
        self.joints = list(rig["skin"].joints)
        self.name = {j: self.g.nodes[j].name for j in self.joints}
        self.idx = {v: k for k, v in self.name.items()}
        self.Wr = self.world(self.rest)
        js = set(self.joints)
        self.pj = {j: rig["parent"][j] for j in self.joints if rig["parent"].get(j) in js}
        self.kids = {j: [c for c in (self.g.nodes[j].children or []) if c in js] for j in self.joints}

    def world(self, local):
        cache = {}
        def W(i):
            if i not in cache:
                cache[i] = (W(self.r["parent"][i]) if i in self.r["parent"] else np.eye(4)) @ local[i]
            return cache[i]
        return {i: W(i) for i in range(len(self.g.nodes))}

    def head(self, j, Wd=None):
        return (Wd or self.Wr)[j][:3, 3]

    def hops(self, a, b, limit=2):
        """Steps between two joints in the tree, up to limit (limit+1 when farther)."""
        def up(j):
            out = [j]
            while j in self.pj and len(out) <= limit:
                j = self.pj[j]; out.append(j)
            return out
        ua, ub = up(a), up(b)
        best = limit + 1
        for i, x in enumerate(ua):
            if x in ub:
                best = min(best, i + ub.index(x))
        return best

    def pose_locals(self, rotations):
        """rotations: {bone: (axis, degrees)}; axis is a world vector or "hinge"
        (square to the bone and the front). Turns about the bone's head."""
        local = dict(self.rest)
        for j in self.joints:
            n = self.name[j]
            if n not in rotations:
                continue
            ax, deg = rotations[n]
            R3 = self.Wr[j][:3, :3]
            R3 = R3 / np.linalg.norm(R3, axis=0)
            if isinstance(ax, str) and ax == "hinge":
                kid = (self.kids[j] or [None])[0]
                d = (self.head(kid) - self.head(j)) if kid is not None else R3[:, 1]
                ax = np.cross(d, self.front)
            ax = np.array(ax, float); ax /= np.linalg.norm(ax)
            h = np.radians(deg) / 2
            Rw = _quat_mat([*(ax * np.sin(h)), np.cos(h)])
            Rl = np.eye(4); Rl[:3, :3] = R3.T @ Rw @ R3
            local[j] = self.rest[j] @ Rl
        return local

    def skin(self, V, local):
        Wp = self.world(local)
        M = np.stack([Wp[j] @ self.r["ibm"][k] for k, j in enumerate(self.joints)])
        Vh = np.c_[V, np.ones(len(V))]
        out = np.zeros_like(Vh)
        for c in range(self.r["J"].shape[1]):
            out += self.r["W"][:, c:c + 1] * np.einsum("nij,nj->ni", M[self.r["J"][:, c]], Vh)
        return out[:, :3], Wp


# ---------- animation clips ----------
def _slerp(q0, q1, t):
    d = float(np.dot(q0, q1))
    if d < 0:
        q1, d = -q1, -d
    if d > 0.9995:
        q = q0 + t * (q1 - q0)
    else:
        th = np.arccos(d)
        q = (np.sin((1 - t) * th) * q0 + np.sin(t * th) * q1) / np.sin(th)
    return q / np.linalg.norm(q)


def clip_frames(rig, model_path, which, n_frames):
    """[(clip, time, local)] for n_frames evenly over each clip."""
    g = rig.g
    blob = g.binary_blob()
    out = []
    for a in g.animations or []:
        if which != "all" and a.name not in which:
            continue
        chans = []
        t_end = 0.0
        for ch in a.channels:
            s = a.samplers[ch.sampler]
            ts = _acc(g, blob, s.input).ravel().astype(float)
            vs = _acc(g, blob, s.output).astype(float)
            if s.interpolation == "CUBICSPLINE":
                vs = vs[1::3]
            chans.append((ch.target.node, ch.target.path, ts, vs, s.interpolation))
            t_end = max(t_end, ts[-1])
        for k in range(n_frames):
            t = t_end * k / max(n_frames - 1, 1)
            trs = {}
            for node, path, ts, vs, interp in chans:
                if path not in ("translation", "rotation", "scale"):
                    continue
                i = int(np.clip(np.searchsorted(ts, t, side="right") - 1, 0, len(ts) - 1))
                if i + 1 < len(ts) and interp != "STEP":
                    u = (t - ts[i]) / max(ts[i + 1] - ts[i], 1e-9)
                    v = _slerp(vs[i], vs[i + 1], u) if path == "rotation" else vs[i] + u * (vs[i + 1] - vs[i])
                else:
                    v = vs[i]
                trs.setdefault(node, {})[path] = v
            local = dict(rig.rest)
            for node, p in trs.items():
                n = g.nodes[node]
                local[node] = _trs(np.array(p.get("translation", n.translation or [0, 0, 0]), float),
                                   np.array(p.get("rotation", n.rotation or [0, 0, 0, 1]), float),
                                   np.array(p.get("scale", n.scale or [1, 1, 1]), float))
            out.append((a.name or f"clip{len(out)}", round(t, 3), local))
    return out


# ---------- measuring one pose ----------
class Model:
    def __init__(self, V, F, rig, d):
        self.d, self.rig = d, Rig(rig, d["front"])
        key = np.round(V / 1e-6).astype(np.int64)
        _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
        self.first, self.Vraw = first, V
        self.P0 = V[first]
        self.F = inv.ravel()[F]
        self.F = self.F[(self.F[:, 0] != self.F[:, 1]) & (self.F[:, 1] != self.F[:, 2]) & (self.F[:, 0] != self.F[:, 2])]
        self.height = float(V[:, 1].max() - V[:, 1].min())
        J, W = rig["J"][first], rig["W"][first]
        self.dom = np.array(self.rig.joints)[J[np.arange(len(J)), W.argmax(1)]]
        self.E = np.unique(np.sort(np.r_[self.F[:, [0, 1]], self.F[:, [1, 2]], self.F[:, [2, 0]]], 1), axis=0)
        self.L0 = np.linalg.norm(self.P0[self.E[:, 0]] - self.P0[self.E[:, 1]], axis=1)
        m = trimesh.Trimesh(self.P0, self.F, process=False)
        self.comp = trimesh.graph.connected_component_labels(m.face_adjacency, node_count=len(self.F))
        vcomp = np.full(len(self.P0), -1)
        vcomp[self.F.ravel()] = np.repeat(self.comp, 3)
        self.vcomp = vcomp
        sizes = np.bincount(self.comp)
        self.body = int(sizes.argmax())
        self.n0 = self.normals(self.P0)
        self.fn0 = self.face_normals(self.P0)
        self.joints = self.joint_patches()
        self.adj = {}
        uniq = np.unique(self.dom)
        for a in uniq:
            self.adj[a] = np.array([b for b in uniq if self.rig.hops(a, b) <= 2])
        self.rest_clip = self.clipping(self.P0, self.n0)
        self.rest_piece = self.piece_state(self.P0, self.n0)

    def normals(self, P):
        return trimesh.Trimesh(P, self.F, process=False).vertex_normals

    def face_normals(self, P):
        return np.cross(P[self.F[:, 1]] - P[self.F[:, 0]], P[self.F[:, 2]] - P[self.F[:, 0]])

    def joint_patches(self):
        out = {}
        for name in self.d["joints"]:
            j = self.rig.idx.get(name)
            if j is None or not self.rig.kids.get(j):
                continue
            h = self.rig.head(j)
            ax = self.rig.head(self.rig.kids[j][0]) - h
            blen = np.linalg.norm(ax); ax /= max(blen, 1e-9)
            mine = np.isin(self.dom, [j, self.rig.pj.get(j, j)])
            tv = (self.P0 - h) @ ax
            radial = np.linalg.norm((self.P0 - h) - np.outer(tv, ax), axis=1)
            ring = mine & (np.abs(tv) <= 0.15 * blen)
            radius = float(np.median(radial[ring])) if ring.sum() >= 3 else 0.25 * blen
            inside = mine & (np.linalg.norm(self.P0 - h, axis=1) <= 2 * radius)
            faces = np.all(inside[self.F], 1)
            if faces.sum() >= 8:
                out[name] = (j, faces)
        return out

    def patch_volume(self, P, faces, ref):
        a, b, c = (P[self.F[faces, k]] - ref for k in range(3))
        return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6)

    def clipping(self, P, N):
        """Per vertex: True when it sits inside a part it doesn't bend with."""
        near = self.d["clip_near_frac"] * self.height
        depth = self.d["clip_depth_frac"] * self.height
        out = np.zeros(len(P), bool)
        partner = np.full(len(P), -1)
        for b, adj in self.adj.items():
            mine = np.nonzero(self.dom == b)[0]
            other = np.nonzero(~np.isin(self.dom, adj))[0]
            if not len(mine) or not len(other):
                continue
            dist, k = cKDTree(P[other]).query(P[mine], distance_upper_bound=near)
            hit = np.isfinite(dist)
            u = other[k[hit]]
            v = mine[hit]
            inside = ((P[v] - P[u]) * N[u]).sum(1) < -depth
            out[v[inside]] = True
            partner[v[inside]] = self.dom[u[inside]]
        return out, partner

    def piece_state(self, P, N):
        """For loose pieces: distance to the nearest vertex of another part, and inside flags."""
        piece = (self.vcomp != self.body) & (self.vcomp >= 0)
        if not piece.any():
            return None
        tree = cKDTree(P)
        idx = np.nonzero(piece)[0]
        k = min(32, len(P))
        dist, nb = tree.query(P[idx], k=k)
        diff = self.vcomp[nb] != self.vcomp[idx][:, None]
        first = diff.argmax(1)
        found = diff[np.arange(len(idx)), first]
        d = np.where(found, dist[np.arange(len(idx)), first], np.inf)
        u = nb[np.arange(len(idx)), first]
        ins = found & (((P[idx] - P[u]) * N[u]).sum(1) < -self.d["clip_depth_frac"] * self.height)
        # fall back to an exact search for vertices whose 32 nearest were all their own piece
        for i in np.nonzero(~found)[0]:
            others = np.nonzero(self.vcomp != self.vcomp[idx[i]])[0]
            if len(others):
                dd = np.linalg.norm(P[others] - P[idx[i]], axis=1)
                d[i] = dd.min()
        return dict(idx=idx, d=d, inside=ins)

    def measure(self, P, Wd):
        d, rep, why = self.d, {}, []
        L = np.linalg.norm(P[self.E[:, 0]] - P[self.E[:, 1]], axis=1)
        ok = self.L0 > 1e-9
        r = np.ones(len(L)); r[ok] = L[ok] / self.L0[ok]
        strain = np.maximum(r, 1 / np.maximum(r, 1e-9))
        p99 = float(np.percentile(strain[ok], 99)) if ok.any() else 1.0
        w = int(strain.argmax())
        rep["edge_strain_p99"] = round(p99, 3)
        rep["edge_strain_max"] = round(float(strain[w]), 3)
        rep["worst_edge_bone"] = self.rig.name[int(self.dom[self.E[w, 0]])]
        if p99 > d["max_edge_strain_p99"]:
            why.append(f"edge strain p99 {p99:.2f} > {d['max_edge_strain_p99']}")
        if strain[w] > d["max_edge_strain"]:
            why.append(f"an edge on {rep['worst_edge_bone']} strained {strain[w]:.2f} > {d['max_edge_strain']}")
        jv = {}
        for name, (j, faces) in self.joints.items():
            v0 = self.patch_volume(self.P0, faces, self.rig.head(j))
            v1 = self.patch_volume(P, faces, self.rig.head(j, Wd))
            ratio = v1 / v0 if abs(v0) > 1e-12 else 1.0
            jv[name] = round(ratio, 3)
            if not d["min_joint_volume"] <= ratio <= d["max_joint_volume"]:
                why.append(f"{name} volume x{ratio:.2f}")
        rep["joint_volume"] = jv
        fn = self.face_normals(P)
        flipped = float(((fn * self.fn0).sum(1) < 0).mean())
        rep["flipped_frac"] = round(flipped, 5)
        if flipped > d["max_flipped_frac"]:
            why.append(f"{flipped:.1%} of faces flipped")
        N = self.normals(P)
        clip, partner = self.clipping(P, N)
        new = clip & ~self.rest_clip[0]
        rep["clip_verts"] = int(new.sum())
        pairs = {}
        for v in np.nonzero(new)[0]:
            key = f"{self.rig.name[int(self.dom[v])]} into {self.rig.name[int(partner[v])]}"
            pairs[key] = pairs.get(key, 0) + 1
        rep["clip_pairs"] = dict(sorted(pairs.items(), key=lambda kv: -kv[1])[:5])
        if new.sum() > d["max_clip_verts"]:
            why.append(f"{int(new.sum())} vertices clip ({', '.join(rep['clip_pairs'])})")
        lifted = np.zeros(len(P), bool)
        piece_clip = np.zeros(len(P), bool)
        if self.rest_piece is not None:
            ps = self.piece_state(P, N)
            r0 = self.rest_piece
            # a vertex sits on a part when it is within one typical edge of it (vertex to vertex)
            sit = r0["d"] <= max(d["attach_frac"] * self.height, float(np.median(self.L0)))
            gap = np.where(sit, ps["d"] - r0["d"], 0.0)
            rep["piece_gap_max_m"] = round(float(gap.max()) if len(gap) else 0.0, 4)
            lifted[r0["idx"][gap > d["max_gap_frac"] * self.height]] = True
            if lifted.any():
                worst = r0["idx"][int(gap.argmax())]
                why.append(f"a piece lifted {gap.max():.3f} m off ({self.rig.name[int(self.dom[worst])]})")
            pc = ps["inside"] & ~r0["inside"]
            piece_clip[r0["idx"][pc]] = True
            rep["piece_clip_verts"] = int(pc.sum())
            if pc.sum() > d["max_piece_clip_verts"]:
                why.append(f"{int(pc.sum())} piece vertices sank in")
        rep["ok"] = not why
        rep["why"] = why
        return rep, dict(strain=strain, clip=new, lifted=lifted | piece_clip)

    def weights(self):
        d = self.d
        W, J = self.rig.r["W"][self.first], self.rig.r["J"][self.first]
        s = W.sum(1)
        unweighted = int((s < 1e-3).sum())
        stray = 0
        lim = d["stray_frac"] * self.height
        heads = {j: self.rig.head(j) for j in self.rig.joints}
        for c in range(J.shape[1]):
            sel = W[:, c] >= 0.1
            if not sel.any():
                continue
            for jk in np.unique(J[sel, c]):
                j = self.rig.joints[jk]
                rows = np.nonzero(sel & (J[:, c] == jk))[0]
                a = heads[j]
                b = heads[self.rig.kids[j][0]] if self.rig.kids.get(j) else a
                ab = b - a
                t = np.clip(((self.P0[rows] - a) @ ab) / max(ab @ ab, 1e-12), 0, 1)
                dist = np.linalg.norm(self.P0[rows] - (a + np.outer(t, ab)), axis=1)
                stray += int((dist > lim).sum())
        return dict(value=dict(unweighted=unweighted, stray=stray),
                    ok=bool(unweighted <= d["max_unweighted_verts"] and stray <= d["max_stray_verts"]))


def tile(P, F, marks, strain, lim, front=(0, 0, 1), size=260):
    """Front and side views side by side; in the side view the model faces left."""
    f = np.array(front, float); f /= np.linalg.norm(f)
    right = np.cross([0, 1, 0], f)                     # the model's left, seen from its front
    side = np.c_[-(P @ f), P[:, 1], P @ right]         # screen x = -forward, depth toward the viewer
    face = np.c_[-(P @ right), P[:, 1], P @ f]         # look at the model's front
    a = _view(face, F, marks, strain, lim, size)
    b = _view(side, F, marks, strain, lim, size)
    out = Image.new("RGB", (2 * size, size))
    out.paste(a, (0, 0)); out.paste(b, (size, 0))
    return out


def _view(P, F, marks, strain, lim, size):
    """One orthographic view down -Z, painter's order, lit from the viewer."""
    lo, hi = P.min(0), P.max(0)
    s = (size - 20) / max(hi[1] - lo[1], hi[0] - lo[0], 1e-9)
    img = Image.new("RGB", (size, size), (28, 28, 32))
    dr = ImageDraw.Draw(img)
    fn = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-20)
    order = np.argsort(P[F].mean(1)[:, 2])
    fs = strain[F].max(1) if strain.ndim == 1 else strain
    for f in order:
        if fn[f, 2] <= 0:
            continue
        g = int(70 + 160 * fn[f, 2])
        col = (g, g, g)
        if marks["clip"][F[f]].any():
            col = (230, 60, 230)
        elif marks["lifted"][F[f]].any():
            col = (240, 210, 40)
        elif fs[f] > lim:
            col = (235, 60, 50)
        pts = [((P[i, 0] - (lo[0] + hi[0]) / 2) * s + size / 2, size - 10 - (P[i, 1] - lo[1]) * s) for i in F[f]]
        dr.polygon(pts, fill=col)
    return img


def facing(rig):
    """Which way the skeleton faces, from toe/ball bones ahead of their foot and
    eye bones ahead of the head (horizontal, unit), or None when it can't tell."""
    v = np.zeros(3)
    for j in rig.joints:
        n = rig.name[j].lower()
        p = rig.pj.get(j)
        if p is None:
            continue
        if any(k in n for k in ("ball", "toe", "eye")) and "leaf" not in n:
            d = rig.head(j) - rig.head(p)
            v += d * np.array([1, 0, 1])
    if np.linalg.norm(v) < 1e-6:
        return None
    return v / np.linalg.norm(v)


def check(V, F, rig, cfg, out=None):
    """Returns (gates, info) for the deformation criterion."""
    dcfg = cfg.get("deform", {})
    if "none" in dcfg:
        return {"deform_none": dict(value=dcfg["none"], ok=True)}, {}
    d = dict(DEFAULTS); d.update(dcfg)
    gates, info = {}, {}
    if rig is None:
        gates["rig_present"] = dict(value=False, ok=False, why='no skin in the .glb; an unrigged model needs "deform": {"none": "<why>"} in the locked config')
        return gates, info
    missing = [n for n in d["required_bones"] if n not in rig["names"]]
    gates["bones_present"] = dict(value=missing, ok=not missing)
    m = Model(V, F, rig, d)
    info["joint_patches"] = sorted(m.joints)
    info["rest_clip_verts"] = int(m.rest_clip[0].sum())
    gates["weights"] = m.weights()
    fc = facing(m.rig)
    if fc is not None:
        agree = float(np.dot(fc, np.array(d["front"], float)))
        gates["front_matches_rig"] = dict(value=[round(x, 3) for x in fc], config_front=d["front"], ok=bool(agree > 0),
                                          why=None if agree > 0 else "toes and eyes point the other way: set deform.front, or every hinge pose bends backwards")
    for name in d["joints"]:
        if name not in m.joints:
            gates[f"joint_{name}"] = dict(value=None, ok=False, why="joint missing, a leaf, or too few faces round its head")
    tiles = []
    runs = [(p["name"], m.rig.pose_locals({k: (v[0], v[1]) for k, v in p["rot"].items()})) for p in d["poses"]]
    if d["clips"]:
        for clip, t, local in clip_frames(m.rig, None, d["clips"], d["clip_frames"]):
            runs.append((f"clip_{clip}@{t:g}", local))
    clips = {}
    for name, local in runs:
        Praw, Wd = m.rig.skin(V, local)
        P = Praw[m.first]
        rep, marks = m.measure(P, Wd)
        if name.startswith("clip_"):
            c = name.split("@")[0]
            cur = clips.get(c)
            score = (not rep["ok"], rep["edge_strain_p99"])
            if cur is None or score > cur[0]:
                clips[c] = (score, name, rep, P, marks)
        else:
            gates[f"pose_{name}"] = rep
            tiles.append((name, P, marks, rep["ok"]))
    for c, (_, name, rep, P, marks) in clips.items():
        rep = dict(rep, worst_frame=name.split("@")[1])
        gates[c] = rep
        tiles.append((name, P, marks, rep["ok"]))
    if out and tiles:
        ims = []
        for name, P, marks, ok in tiles:
            im = tile(P, m.F, marks, _vertex_strain(m, P), d["max_edge_strain_p99"], d["front"])
            ImageDraw.Draw(im).text((4, 3), name, fill=(120, 230, 120) if ok else (255, 90, 90))
            ims.append(im)
        per = 4
        sheet = Image.new("RGB", (520 * min(per, len(ims)), 260 * ((len(ims) + per - 1) // per)))
        for i, im in enumerate(ims):
            sheet.paste(im, ((i % per) * 520, (i // per) * 260))
        sheet.save(os.path.join(out, "deform_poses.png"))
    return gates, info


def _vertex_strain(m, P):
    L = np.linalg.norm(P[m.E[:, 0]] - P[m.E[:, 1]], axis=1)
    r = np.where(m.L0 > 1e-9, L / np.maximum(m.L0, 1e-12), 1.0)
    s = np.maximum(r, 1 / np.maximum(r, 1e-9))
    v = np.ones(len(P))
    np.maximum.at(v, m.E[:, 0], s); np.maximum.at(v, m.E[:, 1], s)
    return v


def main(model, cfg_path, out):
    cfg = json.load(open(cfg_path))
    V, F, rig = load_model(model)
    os.makedirs(out, exist_ok=True)
    gates, info = check(V, F, rig, cfg, out)
    rep = dict(model=os.path.basename(model), passed=all(g["ok"] for g in gates.values()),
               failed=[k for k, g in gates.items() if not g["ok"]], gates=gates, info=info)
    json.dump(rep, open(os.path.join(out, "deform_report.json"), "w"), indent=2, default=str)
    print(json.dumps(dict(passed=rep["passed"], failed=rep["failed"])))
    sys.exit(0 if rep["passed"] else 1)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        print(__doc__); sys.exit(2)
    main(*sys.argv[1:])
