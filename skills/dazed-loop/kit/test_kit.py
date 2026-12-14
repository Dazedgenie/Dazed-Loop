"""Checks for dazed_kit.py, run inside Blender.

Run: blender -b --factory-startup -P kit/test_kit.py
 or: python kit/test_kit.py   (with the `bpy` wheel from PyPI installed)
Exits 1 if any check fails.
"""
import math
import os
import sys
import tempfile
import traceback
from pathlib import Path

import bpy  # first: the PyPI bpy wheel only provides bmesh after bpy loads
import bmesh
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dazed_kit as kit  # noqa: E402


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def mesh_from(name, build):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    build(bm)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def cube(name="cube", size=1.0):
    return mesh_from(name, lambda bm: bmesh.ops.create_cube(bm, size=size))


def sphere(name="sphere", r=1.0, segs=32, rings=16):
    return mesh_from(name, lambda bm: bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=r))


def patch(name="patch", n=6, size=1.0, bulge=0.15):
    """A gently curved quad patch facing +Z: a plate's outer surface."""
    def build(bm):
        bmesh.ops.create_grid(bm, x_segments=n, y_segments=n, size=size / 2)
        for v in bm.verts:
            v.co.z = bulge * (1 - (v.co.x / (size / 2)) ** 2)
    return mesh_from(name, build)


def sharp_edges(ob):
    a = ob.data.attributes.get("sharp_edge")
    return sum(1 for d in a.data if d.value) if a else 0


def manifold(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    ok = all(e.is_manifold for e in bm.edges)
    bm.free()
    return ok


# ------------------------------------------------------------------ checks

def check_shade_by_angle():
    fresh()
    c = kit.shade_by_angle(cube())
    assert sharp_edges(c) == 12, f"cube should have 12 hard edges, got {sharp_edges(c)}"
    s = kit.shade_by_angle(sphere())
    assert sharp_edges(s) == 0, f"sphere should have no hard edges, got {sharp_edges(s)}"
    assert all(p.use_smooth for p in s.data.polygons)


def check_plate_stack_is_solid_and_crisp():
    fresh()
    p = kit.plate_stack(patch(bulge=0.0), thickness=0.04)
    assert not p.modifiers, "stack should be applied"
    assert manifold(p), "plate should be a closed solid"
    me = p.data
    assert me.has_custom_normals, "plate should carry hardened custom normals"
    # the big outer face must shade flat: corner normals of the top faces agree
    top = [poly for poly in me.polygons if poly.normal.z > 0.99 and poly.center.z > -0.001]
    assert top, "no top faces"
    worst = 0.0
    for poly in top:
        for li in poly.loop_indices:
            n = Vector(me.corner_normals[li].vector)
            worst = max(worst, n.angle(poly.normal))
    assert math.degrees(worst) < 2, f"flat top face normals bend {math.degrees(worst):.1f} deg"
    zs = [v.co.z for v in me.vertices]
    assert abs(max(zs)) < 1e-4 and abs(min(zs) + 0.04) < 0.005, "plate should grow 0.04 inward from its outer face"


def check_plate_from_faces_sits_outside():
    fresh()
    body = sphere("body", r=1.0)
    faces = [f.index for f in body.data.polygons if f.center.x > 0.5 and abs(f.center.z) < 0.4]
    pl = kit.plate_from_faces(body, faces, "chest_plate", thickness=0.03, layer=0)
    pl2 = kit.plate_from_faces(body, faces[: len(faces) // 2], "chest_plate_2", thickness=0.03, layer=1)
    for ob in (pl, pl2):
        assert manifold(ob), f"{ob.name} not closed"
        rmin = min(v.co.length for v in ob.data.vertices)
        assert rmin > 0.995, f"{ob.name} dips into the body ({rmin:.3f})"
    r1 = max(v.co.length for v in pl.data.vertices)
    r2 = max(v.co.length for v in pl2.data.vertices)
    assert r2 > r1, "layer 1 should sit above layer 0"
    # vertex group input works too
    vg = body.vertex_groups.new(name="belly")
    vg.add([v.index for v in body.data.vertices if v.co.x < -0.6], 1.0, 'REPLACE')
    pl3 = kit.plate_from_faces(body, "belly", "belly_plate", thickness=0.03)
    assert len(pl3.data.polygons) > 0


def check_rigid_bind_and_weight_report():
    fresh()
    bpy.ops.object.armature_add()
    arm = bpy.context.view_layer.objects.active
    p = kit.rigid_bind(kit.plate_stack(patch(), 0.04), arm, "Bone")
    rep = kit.weight_report(p)
    assert rep["unweighted"] == 0 and not rep["groups_without_bone"], rep
    # a vertex with no group shows up as unweighted
    p.vertex_groups["Bone"].remove([0])
    assert kit.weight_report(p)["unweighted"] == 1


def check_paint_unwrap_bake():
    fresh()
    ob = cube("painted")
    kit.paint_regions(ob, lambda poly: (1, 1, 1, 1) if poly.normal.z > 0.5 else (0.02, 0.02, 0.02, 1))
    uv = kit.unwrap(ob, seam_angle=60)
    assert uv is not None and len(uv.data) == len(ob.data.loops)
    out = os.path.join(tempfile.mkdtemp(), "col.png")
    img = kit.bake_colours(ob, out, size=128)
    assert os.path.exists(out)
    px = list(img.pixels)
    lum = [px[i] for i in range(0, len(px), 4)]
    white = sum(1 for v in lum if v > 0.8)
    black = sum(1 for v in lum if v < 0.2)  # 0.02 linear is about 0.15 in the sRGB image
    mid = sum(1 for v in lum if 0.2 <= v <= 0.8)
    assert white > 0 and black > 0, f"bake missing a colour (white {white}, black {black})"
    assert mid < 0.05 * len(lum), f"too many blurred pixels: {mid}/{len(lum)}"


def check_repair_and_remesh_chain():
    fresh()
    # generated-style mess: two overlapping triangulated spheres, a duplicate vertex
    a = sphere("blob", r=1.0, segs=48, rings=24)
    b = sphere("blob2", r=0.6, segs=24, rings=12)
    b.location = (0.9, 0, 0)
    bm = bmesh.new()
    bm.from_mesh(a.data)
    m = b.matrix_world
    bm2 = bmesh.new()
    bm2.from_mesh(b.data)
    bm2.transform(m)
    tmp = bpy.data.meshes.new("t")
    bm2.to_mesh(tmp)
    bm2.free()
    bm.from_mesh(tmp)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.to_mesh(a.data)
    bm.free()
    bpy.data.objects.remove(b)
    rep = kit.repair(a)
    assert rep["verts_after"] <= rep["verts_before"]
    res = kit.remesh_chain(a, target_faces=2000)
    assert res["step"] in ("quadriflow", "voxel+quadriflow"), res
    assert res["quads"] > 0.9 and 1000 < res["faces"] < 4000, res
    assert manifold(a)


def check_remesh_chain_voxel_path():
    # A generator's mesh often has a stray fin (three faces on one edge):
    # QuadriFlow refuses it, so the chain must close it with the voxel step
    # and then succeed. (The "fix poles" case, where QuadriFlow refused a
    # TRELLIS.2 character after a plain voxel step, isn't reproduced here.)
    fresh()
    a = sphere("blob", r=1.0, segs=48, rings=24)
    bm = bmesh.new()
    bm.from_mesh(a.data)
    bm.edges.ensure_lookup_table()
    e = next(e for e in bm.edges if len(e.link_faces) == 2)
    tip = next(v for v in e.link_faces[0].verts if v not in e.verts)
    fin = bm.verts.new(tip.co * 1.05)   # a small fin just off the surface
    bm.faces.new((e.verts[0], e.verts[1], fin))
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.to_mesh(a.data)
    bm.free()
    assert not manifold(a)
    res = kit.remesh_chain(a, target_faces=2000)
    assert res["step"] == "voxel+quadriflow", res
    assert res["quads"] > 0.9 and manifold(a), res


def check_flow_smooth():
    # QuadriFlow's lines wobble; flow_smooth straightens them and keeps the
    # vertices on the original surface without changing connections.
    fresh()
    a = sphere("blob", r=1.0, segs=48, rings=24)
    bmesh_tri = bmesh.new()
    bmesh_tri.from_mesh(a.data)
    bmesh.ops.triangulate(bmesh_tri, faces=bmesh_tri.faces)
    bmesh_tri.to_mesh(a.data)
    bmesh_tri.free()
    res = kit.remesh_chain(a, target_faces=2000, smooth=False)
    edges = sorted(tuple(sorted(e.vertices)) for e in a.data.edges)
    src = sphere("src", r=1.0, segs=96, rings=48)
    out = kit.flow_smooth(a, src)
    assert out["wobble"][1] <= out["wobble"][0], out
    assert sorted(tuple(sorted(e.vertices)) for e in a.data.edges) == edges, "connections changed"
    radii = [v.co.length for v in a.data.vertices]
    assert max(abs(r - 1.0) for r in radii) < 0.02, (min(radii), max(radii))
    assert "src" in bpy.data.objects and len(bpy.data.objects) == 2
    fresh()
    b = sphere("blob", r=1.0, segs=48, rings=24)
    res = kit.remesh_chain(b, target_faces=2000)
    assert "smooth" in res and res["quads"] > 0.9, res
    assert len(bpy.data.objects) == 1, [o.name for o in bpy.data.objects]


def check_rigify_headless():
    fresh()
    meta, rig = kit.rigify_human()
    defs = kit.deform_bones_only(rig)
    assert len(defs) > 50 and all(n.startswith("DEF-") for n in defs), len(defs)


def check_gltf_keeps_hard_normals():
    fresh()
    kit.plate_stack(patch(), 0.04)
    out = os.path.join(tempfile.mkdtemp(), "plate.glb")
    bpy.ops.export_scene.gltf(filepath=out, export_normals=True)
    fresh()
    bpy.ops.import_scene.gltf(filepath=out)
    ob = next(o for o in bpy.data.objects if o.type == 'MESH')
    assert ob.data.has_custom_normals, "custom normals lost through glTF"


def _camera(kind='PERSP', yaw=0.0):
    sc = bpy.context.scene
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    cam.data.type = kind
    cam.rotation_euler = (math.radians(90), 0, math.radians(yaw))  # looks along +Y
    cam.location = (0, -6, 0)
    sc.collection.objects.link(cam)
    sc.camera = cam
    sc.render.resolution_x, sc.render.resolution_y = 800, 600
    return cam


def check_frame_report_and_fit():
    # A tall box seen from the front: the report finds the crop without a
    # render, and fit_camera centres it at the asked fill, for both camera kinds.
    for kind in ('PERSP', 'ORTHO'):
        fresh()
        box = cube("box", 1.0)
        box.scale = (0.5, 0.5, 3.0)
        box.location = (2.0, 0, 0)
        cam = _camera(kind)
        cam.data.ortho_scale = 3.0
        rows = kit.frame_report([box], cam)
        assert rows[0]["cropped"], (kind, rows[0])
        assert rows[-1]["name"] == "ALL"
        res = kit.fit_camera([box], cam, fill=0.8)
        assert res["in_frame"] and not res["cropped"], (kind, res)
        x0, y0, x1, y1 = res["pixels"]
        assert abs((y1 - y0) / 600 - 0.8) < 0.02, (kind, res)   # tall side fills 80%
        assert abs((x0 + x1) / 2 - 400) < 2 and abs((y0 + y1) / 2 - 300) < 2, (kind, res)
        exact = kit.frame_report([box], cam, exact=True)[0]
        assert exact["pixels"] == res["pixels"] or exact["frame_coverage"] <= res["frame_coverage"] + 1e-6


def check_fingerprint():
    fresh()
    a = cube("a")
    f0 = kit.fingerprint(a)
    assert f0 == kit.fingerprint(a)
    a.data.vertices[0].co.x += 0.001
    assert kit.fingerprint(a) != f0


def check_round_step():
    import json
    out = tempfile.mkdtemp()
    fresh()
    with kit.round_step(out, 1, rationale="first", preview_kwargs={"size": 64, "samples": 1,
                        "views": (("front", 0),)}) as rs:
        cube("body")
        with open(rs.path("notes.txt"), "w") as f:
            f.write("hi")
    r1 = os.path.join(out, "round_1")
    for n in ("model.blend", "model.glb", "preview_front.png", "notes.txt"):
        assert os.path.isfile(os.path.join(r1, n)), n
    assert "_preview_cam" not in bpy.data.objects and bpy.context.scene.camera is None
    # an existing round is never overwritten
    try:
        with kit.round_step(out, 1):
            pass
        raise AssertionError("round 1 was overwritten")
    except FileExistsError:
        pass
    # a failed build publishes nothing and leaves round 1 alone
    try:
        with kit.round_step(out, 2, rationale="broken", preview=False) as rs:
            with open(rs.path("half.txt"), "w") as f:
                f.write("x")
            raise ValueError("boom")
    except ValueError:
        pass
    assert not os.path.exists(os.path.join(out, "round_2"))
    assert not any(n.startswith(".round_2") for n in os.listdir(out))
    assert os.path.isfile(os.path.join(r1, "model.glb"))
    log = [json.loads(l) for l in open(os.path.join(out, "rounds.jsonl"))]
    assert [e["ok"] for e in log] == [True, False], log
    assert log[0]["tris"] == 12 and log[0]["meshes"]["body"]["fingerprint"]
    assert log[1]["error"] == "ValueError: boom"


CHECKS = [v for k, v in sorted(globals().items()) if k.startswith("check_")]


def main():
    failed = 0
    for fn in CHECKS:
        try:
            fn()
            print(f"ok   {fn.__name__}")
        except Exception:  # noqa: BLE001
            failed += 1
            print(f"FAIL {fn.__name__}")
            traceback.print_exc()
    print(f"{len(CHECKS) - failed}/{len(CHECKS)} passed (Blender {bpy.app.version_string})")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
