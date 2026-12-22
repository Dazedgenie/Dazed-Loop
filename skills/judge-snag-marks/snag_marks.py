"""snag_marks.py - turn the judge's circled gaps into snagtag snags on the model.

The judge circles each gap on one of its per-view pictures. This script puts
each circle onto the model in 3D as a snagtag "snag" (the circle, a dot at its
centre, and the gap's words as the first message), so the builder can call
snagtag.show() to see the judge's view with the mark on it, turn round it,
and close the snag with a reply when it is fixed.

Snagtag (https://github.com/hurfy/snagtag, GPL-3.0) is used as an installed
tool, never copied here. Only a person can make snags from its own API, so this
script writes them with snagtag's storage class, as its drawing tool does.

usage (Blender 5.1+, or bpy 5.1+ in the cloud):
  blender -b MODEL.blend --python snag_marks.py -- VERDICT.json CAMERAS.json OUT.blend
      [--object NAME] [--snagtag PATH_TO/snagtag/src] [--pictures-dir DIR]
  python -I snag_marks.py -- MODEL.blend VERDICT.json CAMERAS.json OUT.blend [...]

VERDICT.json: verdict.json from the judge. Each gap that carries a mark is
  turned into a snag:
    {"id": 3, "where": "...", "fix": "...",
     "mark": {"picture": "front.png", "circle": [cx, cy, r]}}
  circle is in pixels of that picture, origin top-left. Gaps without a mark
  are left as words only.
CAMERAS.json: the camera each judge picture was rendered with, keyed by the
  picture's file name, written by write_cameras() below from the render script:
    {"front.png": {"matrix_world": [16 numbers, row by row], "lens": 50,
      "sensor_width": 36, "sensor_fit": "AUTO", "type": "PERSP",
      "ortho_scale": 1.0, "clip_start": 0.05, "clip_end": 100, "resolution": [1024, 1024]}}
OUT.blend: the model with the snags in it. Snagtag also writes
  OUT.snags/snags.json beside it on save.

The circle and dot lie at the depth of the surface under the circle's centre
(or the nearest surface inside the circle when the centre looks through an
opening), so a nose or shoulder in front can't pull the mark off the fault. The report lists, for each snag, the surface point
under the circle centre and whether the centre ray passes through an opening
(it hits a back face first or exits through a hole): the builder must not move
geometry seen only through a hole (a builder once pulled the inner skirt layer,
seen through a hole, out onto the surface).
"""

import json
import math
import sys


def write_cameras(path, cameras, resolution):
    """Write CAMERAS.json. cameras: {picture file name: Blender camera object}."""
    out = {}
    for name, cam in cameras.items():
        m = cam.matrix_world
        d = cam.data
        out[name] = {
            "matrix_world": [m[r][c] for r in range(4) for c in range(4)],
            "lens": d.lens, "sensor_width": d.sensor_width, "sensor_height": d.sensor_height,
            "sensor_fit": d.sensor_fit, "type": d.type, "ortho_scale": d.ortho_scale,
            "clip_start": d.clip_start, "clip_end": d.clip_end, "resolution": list(resolution),
        }
    with open(path, "w") as f:
        json.dump(out, f, indent=1)


def _args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    opts = {"--object": None, "--snagtag": None, "--pictures-dir": None}
    pos = []
    i = 0
    while i < len(argv):
        if argv[i] in opts:
            opts[argv[i]] = argv[i + 1]
            i += 2
        else:
            pos.append(argv[i])
            i += 1
    return pos, opts


def _camera(bpy, spec):
    from mathutils import Matrix
    cd = bpy.data.cameras.new("snag_cam")
    cd.lens = spec.get("lens", 50.0)
    cd.sensor_width = spec.get("sensor_width", 36.0)
    cd.sensor_height = spec.get("sensor_height", 24.0)
    cd.sensor_fit = spec.get("sensor_fit", "AUTO")
    cd.type = spec.get("type", "PERSP")
    cd.ortho_scale = spec.get("ortho_scale", 1.0)
    cd.clip_start = spec.get("clip_start", 0.05)
    cd.clip_end = spec.get("clip_end", 100.0)
    ob = bpy.data.objects.new("snag_cam", cd)
    v = spec["matrix_world"]
    ob.matrix_world = Matrix([v[r * 4:r * 4 + 4] for r in range(4)])
    w, h = spec["resolution"]
    scene = bpy.context.scene
    scene.render.resolution_x, scene.render.resolution_y = w, h
    scene.render.pixel_aspect_x = scene.render.pixel_aspect_y = 1.0
    window = ob.calc_matrix_camera(bpy.context.evaluated_depsgraph_get(), x=w, y=h)
    view = ob.matrix_world.inverted()
    bpy.data.objects.remove(ob)
    bpy.data.cameras.remove(cd)
    return view, window, (w, h), spec.get("type", "PERSP")


def _ray(view, window, size, px, py):
    from mathutils import Vector
    w, h = size
    x = (px + 0.5) / w * 2 - 1
    y = 1 - (py + 0.5) / h * 2
    inv = (window @ view).inverted()
    a = inv @ Vector((x, y, -1, 1))
    b = inv @ Vector((x, y, 1, 1))
    a, b = a.xyz / a.w, b.xyz / b.w
    return a, (b - a).normalized()


def _note(gap):
    parts = [str(gap[k]) for k in ("where", "fix", "note") if gap.get(k)]
    head = f"Gap {gap.get('id', '?')}"
    if gap.get("part"):
        head += f" ({gap['part']}, {gap.get('kind', '')})"
    return head + ": " + " ".join(parts) + " The fault is at the centre dot of the circle."


def main():
    pos, opts = _args()
    import bpy
    if len(pos) == 4:
        bpy.ops.wm.open_mainfile(filepath=pos[0])
        pos = pos[1:]
    if len(pos) != 3:
        print(__doc__)
        sys.exit(2)
    verdict_path, cams_path, out_path = pos
    if opts["--snagtag"]:
        sys.path.insert(0, opts["--snagtag"])
    import snagtag
    try:
        snagtag.register()
    except ValueError:
        pass  # already registered as an installed extension
    from mathutils import Quaternion, Vector
    from mathutils.bvhtree import BVHTree
    from snagtag.core.view import Perspective, Stroke, Viewpoint
    from snagtag.storage import SnagStore

    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH" and o.visible_get()]
    if opts["--object"]:
        meshes = [bpy.data.objects[opts["--object"]]]
    dg = bpy.context.evaluated_depsgraph_get()
    trees = [(o, BVHTree.FromObject(o, dg)) for o in meshes]
    # BVHTree.FromObject works in object space: rays are moved into each object's space
    cams = json.load(open(cams_path))
    verdict = json.load(open(verdict_path))
    store = SnagStore()
    scene = bpy.context.scene
    report = []

    def cast(o_w, d_w):
        best = None
        for ob, tree in trees:
            inv = ob.matrix_world.inverted()
            o = inv @ o_w
            d = (inv.to_3x3() @ d_w).normalized()
            hit = tree.ray_cast(o, d, 1e6)
            if hit[0] is None:
                continue
            p = ob.matrix_world @ hit[0]
            n = (ob.matrix_world.to_3x3().inverted().transposed() @ hit[1]).normalized()
            dist = (p - o_w).length
            if best is None or dist < best[0]:
                best = (dist, p, n, ob)
        return best

    for gap in verdict.get("gaps", []):
        mark = gap.get("mark")
        if not mark:
            continue
        pic = mark["picture"].replace("\\", "/").split("/")[-1]
        spec = cams.get(pic) or cams.get(mark["picture"])
        if spec is None:
            report.append({"gap": gap.get("id"), "error": f"no camera for {mark['picture']}"})
            continue
        view, window, size, kind = _camera(bpy, spec)
        cx, cy, r = mark["circle"]
        world = view.inverted()
        eye = world.translation
        fwd = (world.to_3x3() @ Vector((0, 0, -1))).normalized()
        ring = [(cx + r * math.cos(2 * math.pi * k / 40), cy + r * math.sin(2 * math.pi * k / 40)) for k in range(41)]
        inner = [(cx + r * f * math.cos(a), cy + r * f * math.sin(a))
                 for f in (0.3, 0.6, 0.9) for a in [k * math.pi / 4 for k in range(8)]]
        depths, hits_obj = [], {}
        for px, py in [(cx, cy)] + inner + ring:
            o, d = _ray(view, window, size, px, py)
            hit = cast(o, d)
            if hit:
                hits_obj[hit[3].name] = hit[3]
                if (px, py) not in ring:
                    depths.append(hit[1].dot(fwd))
        o, d = _ray(view, window, size, cx, cy)
        centre_hit = cast(o, d)
        through = None
        if centre_hit:
            if centre_hit[2].dot(d) > 0:
                through = "back face first: looking through an opening"
        else:
            through = "centre ray hits nothing: an opening or off the model"
        # Lie at the fault's own surface: the centre's depth, or the nearest
        # surface inside the circle when the centre looks through an opening.
        # (Using the ring would let a nose or shoulder in front pull the mark off.)
        if centre_hit and not through:
            depth = centre_hit[1].dot(fwd)
        elif depths:
            depth = min(depths)
        else:
            depth = (eye + fwd * 2).dot(fwd)

        def at_depth(px, py):
            o, d = _ray(view, window, size, px, py)
            return tuple(o + d * ((depth - o.dot(fwd)) / d.dot(fwd)))

        rot = world.to_quaternion()
        vp = Viewpoint(
            perspective=Perspective.ORTHO if kind == "ORTHO" else Perspective.PERSP,
            location=tuple(centre_hit[1]) if centre_hit else tuple(eye + fwd * 2),
            rotation=(rot.w, rot.x, rot.y, rot.z),
            distance=centre_hit[0] if centre_hit else 2.0,
            lens=spec.get("lens", 50.0),
            view_matrix=tuple(view[r_][c] for r_ in range(4) for c in range(4)),
            window_matrix=tuple(window[r_][c] for r_ in range(4) for c in range(4)),
            size=tuple(size),
        )
        strokes = [
            Stroke(tuple(at_depth(px, py) for px, py in ring), 4.0, 0),
            Stroke((at_depth(cx, cy),), 10.0, 0),  # the centre dot
        ]
        objects = list(hits_obj.values()) or meshes[:1]
        snag = store.add(scene, objects, [vp], strokes, anchor=None)
        note = _note(gap)
        if through:
            note += f" Note: {through}; don't move geometry seen only through it."
        store.reply(snag.number, note)
        report.append({"gap": gap.get("id"), "snag": snag.name, "picture": pic,
                       "centre_surface": [round(v, 4) for v in centre_hit[1]] if centre_hit else None,
                       "centre_object": centre_hit[3].name if centre_hit else None,
                       "through_opening": bool(through)})
    bpy.ops.wm.save_as_mainfile(filepath=out_path)
    rep = out_path.rsplit(".", 1)[0] + "_snags.json"
    with open(rep, "w") as f:
        json.dump(report, f, indent=1)
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
