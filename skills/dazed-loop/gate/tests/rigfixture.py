"""A skinned test limb for the deformation and topology tests: a closed
cylinder along +Y with two bones (upper from 0 to 0.5 m, lower from 0.5 to
1 m), written as a .glb with pygltflib. Options make it good or bad."""
import numpy as np
import pygltflib as G


def limb(path, rings=21, sides=16, radius=0.08, blend=0.12, piece=None, piece_bone=None, uv=False, socket=None, outward=False):
    """blend: half-width in metres of the weight ramp round the joint (0 = hard
    0/1 split). piece: None, or a loose band (inner radius, y0, y1) round the
    joint, weighted wholly to piece_bone, or like the skin under it when None.
    socket: None, or (name, y): an extra node at height y, a child of the lower
    bone and not in the skin (like the body's Socket_HatBand under Head).
    outward: wind the faces counter-clockwise seen from outside, as glTF wants
    (the default keeps the old inward winding the deform tests were made on)."""
    ys = np.linspace(0, 1, rings)
    a = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    V = [[radius * np.sin(t), y, radius * np.cos(t)] for y in ys for t in a]
    F = []
    for i in range(rings - 1):
        for j in range(sides):
            p, q = i * sides + j, i * sides + (j + 1) % sides
            F += [[p, q + sides, q], [p, p + sides, q + sides]]
    n = len(V)
    V += [[0, 0, 0], [0, 1, 0]]
    for j in range(sides):
        F.append([n, j, (j + 1) % sides])
        top = (rings - 1) * sides
        F.append([n + 1, top + (j + 1) % sides, top + j])
    V = np.array(V, float)
    def ramp(y):
        return np.clip((y - 0.5 + blend) / (2 * blend), 0, 1) if blend > 0 else (y > 0.5).astype(float)
    w1 = ramp(V[:, 1])
    W = np.c_[1 - w1, w1]
    if piece:
        r0, y0, y1 = piece
        pv, pf = [], []
        for k, y in enumerate((y0, y1)):
            for t in a:
                pv.append([r0 * 1.0 * np.sin(t), y, r0 * np.cos(t)])
        for k, y in enumerate((y0, y1)):
            for t in a:
                pv.append([(r0 + 0.01) * np.sin(t), y, (r0 + 0.01) * np.cos(t)])
        m = len(V)
        s = sides
        for j in range(s):
            jn = (j + 1) % s
            ib, it, ob, ot = 0, s, 2 * s, 3 * s
            pf += [[m + ib + j, m + ib + jn, m + it + jn], [m + ib + j, m + it + jn, m + it + j]]
            pf += [[m + ob + j, m + ot + jn, m + ob + jn], [m + ob + j, m + ot + j, m + ot + jn]]
            pf += [[m + ib + j, m + ob + jn, m + ib + jn], [m + ib + j, m + ob + j, m + ob + jn]]
            pf += [[m + it + j, m + it + jn, m + ot + jn], [m + it + j, m + ot + jn, m + ot + j]]
        V = np.vstack([V, pv]); F += pf
        if piece_bone is None:
            pr = ramp(np.array(pv)[:, 1]); pw = np.c_[1 - pr, pr]
        else:
            pw = np.zeros((len(pv), 2)); pw[:, piece_bone] = 1
        W = np.vstack([W, pw])
    F = np.array(F, np.uint32)
    if outward:
        F = np.ascontiguousarray(F[:, ::-1])
    J = np.tile(np.array([0, 1, 0, 0], np.uint16), (len(V), 1))
    W4 = np.c_[W, np.zeros((len(V), 2))].astype(np.float32)
    UV = np.c_[(np.arctan2(V[:, 0], V[:, 2]) / (2 * np.pi)) % 1, V[:, 1]].astype(np.float32)
    ibm = np.stack([np.eye(4), np.eye(4), np.eye(4)]).astype(np.float32)
    ibm[1][1, 3] = -0.5  # bones' heads at y = 0, 0.5 and 1 (column-major below)
    ibm[2][1, 3] = -1.0
    blobs = [V.astype(np.float32).tobytes(), F.tobytes(), J.tobytes(), W4.tobytes(),
             np.ascontiguousarray(ibm.transpose(0, 2, 1)).tobytes(), UV.tobytes()]
    offs, buf = [], b""
    for b in blobs:
        offs.append(len(buf)); buf += b + b"\0" * ((4 - len(b) % 4) % 4)
    bvs = [G.BufferView(buffer=0, byteOffset=o, byteLength=len(b)) for o, b in zip(offs, blobs)]
    acc = [G.Accessor(bufferView=0, componentType=G.FLOAT, count=len(V), type=G.VEC3,
                      min=V.min(0).tolist(), max=V.max(0).tolist()),
           G.Accessor(bufferView=1, componentType=G.UNSIGNED_INT, count=F.size, type=G.SCALAR),
           G.Accessor(bufferView=2, componentType=G.UNSIGNED_SHORT, count=len(V), type=G.VEC4),
           G.Accessor(bufferView=3, componentType=G.FLOAT, count=len(V), type=G.VEC4),
           G.Accessor(bufferView=4, componentType=G.FLOAT, count=3, type=G.MAT4),
           G.Accessor(bufferView=5, componentType=G.FLOAT, count=len(V), type=G.VEC2)]
    attrs = G.Attributes(POSITION=0, JOINTS_0=2, WEIGHTS_0=3)
    if uv:
        attrs.TEXCOORD_0 = 5
    nodes = [G.Node(name="mesh", mesh=0, skin=0), G.Node(name="upper", children=[2]),
             G.Node(name="lower", translation=[0, 0.5, 0], children=[3]),
             G.Node(name="tip", translation=[0, 0.5, 0])]
    if socket:
        nodes.append(G.Node(name=socket[0], translation=[0, socket[1] - 0.5, 0]))
        nodes[2].children = [3, 4]
    g = G.GLTF2(
        scene=0, scenes=[G.Scene(nodes=[0, 1])],
        nodes=nodes,
        meshes=[G.Mesh(primitives=[G.Primitive(attributes=attrs, indices=1)])],
        skins=[G.Skin(joints=[1, 2, 3], inverseBindMatrices=4)],
        accessors=acc, bufferViews=bvs, buffers=[G.Buffer(byteLength=len(buf))])
    g.set_binary_blob(buf)
    g.save_binary(str(path))
