#!/usr/bin/env python3
"""dazed_topology.py - is the mesh built cleanly? One of the four separate
acceptance checks (silhouette, topology, deformation, looks).

Deterministic, no Blender. dazed_gate.py runs it when gate_config.json has a
"topology" block and files every number under the topology criterion; run it
alone to look at one model:

usage: dazed_topology.py MODEL.glb GATE_CONFIG.json OUT_DIR

What it measures (each with a limit in the config's "topology" block):
  non_manifold_edges   edges shared by three or more faces
  open_edges           edges on one face only (holes), when the config wants closed parts
  degenerate_tris      faces with (near) zero area
  duplicate_faces      the same three corners twice
  sliver_frac          share of surface in faces with a corner under min_angle_deg
  poles_6plus          quad-mesh vertices with six or more edges (glTF is triangles,
                       so quads are rebuilt from pairs that share their longest edge)
  joint_loops_<bone>   edge loops across a bending joint: the joint's band (a limb
                       diameter centred on the bone's head) over the edge spacing along
                       the bone; fewer than min_loops bends like a hinge
  joint_poles_<bone>   poles (3 or 5+ edges) inside that joint's band
  uv_present           the mesh has TEXCOORD_0
  uv_outside_frac      share of UV corners outside 0..1
  uv_flipped_frac      faces mirrored against the rest of their UV island
  uv_overlap_frac      share of UV texels covered twice by one island folding over itself
                       (stacked mirrored islands are allowed and reported apart)
  uv_stretch_frac      share of surface mapped more than max_uv_aniso:1 one way against the
                       other (stretched texels, the bake-streak cause)
"""
import json, os, sys
import numpy as np
import trimesh

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dazed_gate import _acc, _node_local  # noqa: E402

DEFAULTS = {
    "max_non_manifold_edges": 0,
    "max_open_edges": 0,          # only counted when mesh.require_closed
    "max_degenerate_tris": 0,
    "max_duplicate_faces": 0,
    "min_angle_deg": 4.0,
    "max_sliver_frac": 0.03,
    "max_poles_6plus": 12,
    "min_loops": 3.0,
    "band_radii": 1.0,            # joint band each side of the head, in limb radii (a bend spreads over about a diameter)
    "max_joint_poles": 2,
    "require_uv": True,
    "max_uv_outside_frac": 0.0,
    "max_uv_flipped_frac": 0.002,
    "max_uv_overlap_frac": 0.01,
    "max_uv_aniso": 3.0,          # a face stretched more than 3:1 one way against the other
    "max_uv_stretch_frac": 0.03,
    "uv_res": 512,
    "joints": [],                 # bones whose heads bend: elbows, knees, shoulders, hips, neck, spine
}


def load_uv(path):
    """TEXCOORD_0 per vertex in the same order dazed_gate.load_model stacks them, or None."""
    from pygltflib import GLTF2
    g = GLTF2().load(path)
    blob = g.binary_blob()
    out = []
    for m in g.meshes:
        for p in m.primitives:
            n = g.accessors[p.attributes.POSITION].count
            if p.attributes.TEXCOORD_0 is None:
                return None
            uv = _acc(g, blob, p.attributes.TEXCOORD_0).astype(float)
            if len(uv) != n:
                return None
            out.append(uv)
    return np.vstack(out) if out else None


def rest_heads(rig):
    """World rest position of every joint node, by name, and each joint's first child joint."""
    g = rig["gltf"]
    local = {i: _node_local(n) for i, n in enumerate(g.nodes)}
    cache = {}
    def W(i):
        if i not in cache:
            cache[i] = (W(rig["parent"][i]) if i in rig["parent"] else np.eye(4)) @ local[i]
        return cache[i]
    joints = set(rig["skin"].joints)
    heads, child = {}, {}
    for j in rig["skin"].joints:
        n = g.nodes[j]
        heads[n.name] = W(j)[:3, 3]
        kids = [c for c in (n.children or []) if c in joints]
        if kids:
            child[n.name] = g.nodes[kids[0]].name
    return heads, child


def tri_angles(P, F):
    a, b, c = P[F[:, 0]], P[F[:, 1]], P[F[:, 2]]
    def ang(u, v):
        cu = (u * v).sum(1) / np.maximum(np.linalg.norm(u, axis=1) * np.linalg.norm(v, axis=1), 1e-20)
        return np.degrees(np.arccos(np.clip(cu, -1, 1)))
    return np.c_[ang(b - a, c - a), ang(a - b, c - b), ang(a - c, b - c)]


def quad_valence(P, F):
    """Rebuild quads from triangle pairs that share their longest edge and lie
    nearly flat; return (valence per vertex, vertex is all-quad, quad share)."""
    e = np.sort(np.stack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]], 1), axis=2)  # (nf,3,2)
    L = np.linalg.norm(P[e[:, :, 0]] - P[e[:, :, 1]], axis=2)
    longest = L.argmax(1)
    key = e[np.arange(len(F)), longest]
    fn = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-20)
    order = np.lexsort((key[:, 1], key[:, 0]))
    k = key[order]
    same = np.all(k[1:] == k[:-1], 1)
    paired = np.zeros(len(F), bool)
    diag = []
    for i in np.nonzero(same)[0]:
        f0, f1 = order[i], order[i + 1]
        if paired[f0] or paired[f1] or (fn[f0] * fn[f1]).sum() < np.cos(np.radians(30)):
            continue
        paired[f0] = paired[f1] = True
        diag.append(key[f0])
    all_e = np.unique(e.reshape(-1, 2), axis=0)
    val = np.bincount(all_e.ravel(), minlength=len(P))
    if diag:
        d = np.array(diag)
        val = val - np.bincount(d.ravel(), minlength=len(P))
    unpaired = np.bincount(F[~paired].ravel(), minlength=len(P)) > 0
    used = np.bincount(F.ravel(), minlength=len(P)) > 0
    return val, used & ~unpaired, float(paired.mean())


def uv_checks(Fraw, Praw, uv, t, gates):
    """UV island = connected faces on the unmerged mesh (seams split vertices)."""
    raw = trimesh.Trimesh(Praw, Fraw, process=False)
    comp = trimesh.graph.connected_component_labels(raw.face_adjacency, node_count=len(Fraw))
    a, b, c = uv[Fraw[:, 0]], uv[Fraw[:, 1]], uv[Fraw[:, 2]]
    sa = ((b - a)[:, 0] * (c - a)[:, 1] - (b - a)[:, 1] * (c - a)[:, 0]) / 2
    area3 = raw.area_faces
    # outside 0..1
    out = float(((uv < -1e-4) | (uv > 1 + 1e-4)).any(1)[np.unique(Fraw)].mean())
    gates["uv_outside_frac"] = dict(value=round(out, 5), limit=t["max_uv_outside_frac"], ok=bool(out <= t["max_uv_outside_frac"]))
    # flipped against the island's majority
    flipped = 0
    for k in np.unique(comp):
        s = np.sign(sa[comp == k]); s = s[s != 0]
        if len(s):
            flipped += min((s > 0).sum(), (s < 0).sum())
    ff = flipped / len(Fraw)
    gates["uv_flipped_frac"] = dict(value=round(ff, 5), limit=t["max_uv_flipped_frac"], ok=bool(ff <= t["max_uv_flipped_frac"]))
    # stretch: how unevenly each face maps (the Jacobian's singular value ratio).
    # A stretched face smears its texels into streaks; a face that is only
    # bigger or smaller on the atlas (a head given more texels) is not stretch.
    ok3 = (area3 > 1e-12) & (np.abs(sa) > 1e-14)
    p0, p1, p2 = Praw[Fraw[ok3, 0]], Praw[Fraw[ok3, 1]], Praw[Fraw[ok3, 2]]
    e1, e2 = p1 - p0, p2 - p0
    x = e1 / np.linalg.norm(e1, axis=1, keepdims=True)
    y = e2 - (e2 * x).sum(1, keepdims=True) * x
    y /= np.maximum(np.linalg.norm(y, axis=1, keepdims=True), 1e-20)
    G = np.stack([np.c_[(e1 * x).sum(1), (e1 * y).sum(1)], np.c_[(e2 * x).sum(1), (e2 * y).sum(1)]], 2)  # cols: 3D edges in face frame
    U = np.stack([b[ok3] - a[ok3], c[ok3] - a[ok3]], 2)                                                  # cols: UV edges
    J = U @ np.linalg.inv(G)
    sv = np.linalg.svd(J, compute_uv=False)
    aniso = sv[:, 0] / np.maximum(sv[:, 1], 1e-20)
    w = area3[ok3]
    sf = float(w[aniso > t["max_uv_aniso"]].sum() / max(w.sum(), 1e-20)) if len(w) else 1.0
    gates["uv_stretch_frac"] = dict(value=round(sf, 4), limit=t["max_uv_stretch_frac"], aniso_limit=t["max_uv_aniso"],
                                    ok=bool(sf <= t["max_uv_stretch_frac"]))
    # overlaps: rasterise texel centres per face; a texel hit twice by one island is a fold
    R = int(t["uv_res"])
    hits = {}
    tri_px = np.stack([a, b, c], 1) * R
    for fi in range(len(Fraw)):
        T = tri_px[fi]
        x0, y0 = np.floor(T.min(0)).astype(int); x1, y1 = np.ceil(T.max(0)).astype(int)
        x0, y0 = max(x0, 0), max(y0, 0); x1, y1 = min(x1, R), min(y1, R)
        if x1 <= x0 or y1 <= y0:
            continue
        xs, ys = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
        p = np.c_[xs.ravel(), ys.ravel()]
        v0, v1 = T[1] - T[0], T[2] - T[0]
        den = v0[0] * v1[1] - v0[1] * v1[0]
        if abs(den) < 1e-12:
            continue
        d = p - T[0]
        u = (d[:, 0] * v1[1] - d[:, 1] * v1[0]) / den
        v = (v0[0] * d[:, 1] - v0[1] * d[:, 0]) / den
        inside = (u > 0) & (v > 0) & (u + v < 1)
        if not inside.any():
            continue
        idx = (p[inside, 1].astype(int) * R + p[inside, 0].astype(int))
        hits.setdefault(int(comp[fi]), []).append(idx)
    covered = np.zeros(R * R, np.int32)
    self_fold = 0
    for k, lst in hits.items():
        ids = np.concatenate(lst)
        cnt = np.bincount(ids, minlength=R * R)
        self_fold += int((cnt > 1).sum())
        covered += cnt > 0
    total = max(int((covered > 0).sum()), 1)
    of = self_fold / total
    gates["uv_overlap_frac"] = dict(value=round(of, 5), limit=t["max_uv_overlap_frac"], ok=bool(of <= t["max_uv_overlap_frac"]),
                                    stacked_islands_frac=round(float((covered > 1).sum() / total), 4))


def check(V, F, rig, uv, cfg):
    """Returns (gates, info). V, F as dazed_gate.load_model gives them (unmerged)."""
    t = dict(DEFAULTS); t.update(cfg.get("topology", {}))
    require_closed = cfg.get("mesh", {}).get("require_closed", True)
    gates, info = {}, {}
    m = trimesh.Trimesh(V, F, process=False)
    m.merge_vertices(merge_tex=True, merge_norm=True)
    P, M = m.vertices, m.faces

    # edges by face count
    e = np.sort(m.edges, 1)
    _, cnt = np.unique(e, axis=0, return_counts=True)
    nm = int((cnt > 2).sum()); op = int((cnt == 1).sum())
    gates["non_manifold_edges"] = dict(value=nm, limit=t["max_non_manifold_edges"], ok=bool(nm <= t["max_non_manifold_edges"]))
    if require_closed:
        gates["open_edges"] = dict(value=op, limit=t["max_open_edges"], ok=bool(op <= t["max_open_edges"]))
    else:
        info["open_edges"] = op
    area = m.area_faces
    deg = int((area < 1e-10).sum())
    gates["degenerate_tris"] = dict(value=deg, limit=t["max_degenerate_tris"], ok=bool(deg <= t["max_degenerate_tris"]))
    _, fc = np.unique(np.sort(M, 1), axis=0, return_counts=True)
    dup = int((fc - 1).sum())
    gates["duplicate_faces"] = dict(value=dup, limit=t["max_duplicate_faces"], ok=bool(dup <= t["max_duplicate_faces"]))
    ang = tri_angles(P, M)
    sl = float(area[ang.min(1) < t["min_angle_deg"]].sum() / max(area.sum(), 1e-20))
    gates["sliver_frac"] = dict(value=round(sl, 4), limit=t["max_sliver_frac"], ok=bool(sl <= t["max_sliver_frac"]))

    val, quad_v, quad_share = quad_valence(P, M)
    info["quad_share"] = round(quad_share, 3)
    quad_based = quad_share >= 0.6
    poles6 = int(((val >= 6) & quad_v).sum())
    if quad_based:
        gates["poles_6plus"] = dict(value=poles6, limit=t["max_poles_6plus"], ok=bool(poles6 <= t["max_poles_6plus"]))
    else:
        info["poles_6plus"] = "not a quad-based mesh (%.0f%% of faces pair into quads); pole checks skipped" % (100 * quad_share)

    # joints: edge loops and poles across each bending joint
    if rig and t["joints"]:
        heads, child = rest_heads(rig)
        # merged vertex -> dominant bone, by nearest original vertex
        dom_raw = np.array(rig["names"])[rig["J"][np.arange(len(rig["J"])), rig["W"].argmax(1)]]
        from scipy.spatial import cKDTree
        _, near = cKDTree(V).query(P)
        dom = dom_raw[near]
        parent_name = {}
        g = rig["gltf"]
        for j in rig["skin"].joints:
            pj = rig["parent"].get(j)
            if pj is not None:
                parent_name[g.nodes[j].name] = g.nodes[pj].name
        edges = np.unique(e, axis=0)
        for bone in t["joints"]:
            if bone not in heads or bone not in child:
                gates[f"joint_loops_{bone}"] = dict(value=None, ok=False, why="bone or its child joint is missing")
                continue
            h = heads[bone]; ax = heads[child[bone]] - h
            blen = float(np.linalg.norm(ax)); ax = ax / max(blen, 1e-9)
            near_bones = {bone, parent_name.get(bone)}
            tv = (P - h) @ ax
            radial = np.linalg.norm((P - h) - np.outer(tv, ax), axis=1)
            mine = np.isin(dom, list(near_bones))
            ring = mine & (np.abs(tv) <= 0.15 * blen)
            radius = float(np.median(radial[ring])) if ring.sum() >= 3 else 0.25 * blen
            band = t["band_radii"] * radius
            sel = mine & (np.abs(tv) <= band) & (radial <= 2.5 * radius)
            # edges touching the band, so a joint sparser than its band still measures
            both = (sel[edges[:, 0]] | sel[edges[:, 1]]) & mine[edges[:, 0]] & mine[edges[:, 1]]
            d = P[edges[both, 1]] - P[edges[both, 0]]
            dl = np.linalg.norm(d, axis=1); dt = np.abs(d @ ax)
            along = dt[dt > 0.7 * np.maximum(dl, 1e-12)]
            loops = float(2 * band / np.median(along)) if len(along) >= 3 else 0.0
            gates[f"joint_loops_{bone}"] = dict(value=round(loops, 2), limit=t["min_loops"], band_m=round(2 * band, 4),
                                                ok=bool(loops >= t["min_loops"]))
            if quad_based:
                jp = int((sel & quad_v & (val != 4)).sum())
                gates[f"joint_poles_{bone}"] = dict(value=jp, limit=t["max_joint_poles"], ok=bool(jp <= t["max_joint_poles"]))

    if uv is None:
        gates["uv_present"] = dict(value=False, ok=not t["require_uv"])
    else:
        gates["uv_present"] = dict(value=True, ok=True)
        uv_checks(F, V, uv, t, gates)
    return gates, info


def main(model, cfg_path, out):
    from dazed_gate import load_model
    cfg = json.load(open(cfg_path))
    V, F, rig = load_model(model)
    gates, info = check(V, F, rig, load_uv(model), cfg)
    os.makedirs(out, exist_ok=True)
    rep = dict(model=os.path.basename(model), passed=all(g["ok"] for g in gates.values()),
               failed=[k for k, g in gates.items() if not g["ok"]], gates=gates, info=info)
    json.dump(rep, open(os.path.join(out, "topology_report.json"), "w"), indent=2, default=str)
    print(json.dumps(dict(passed=rep["passed"], failed=rep["failed"])))
    sys.exit(0 if rep["passed"] else 1)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        print(__doc__); sys.exit(2)
    main(*sys.argv[1:])
