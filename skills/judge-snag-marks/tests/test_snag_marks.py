"""Check snag_marks.py on this machine's Blender.

usage: python test_snag_marks.py [--snagtag PATH_TO/snagtag/src]      (pip install bpy)
   or: blender -b --factory-startup -P test_snag_marks.py -- [--snagtag PATH_TO/snagtag/src]

Builds a hollow ball with a hole in its front, marks one
spot on the outer ball and one through the hole, and checks where each snag
landed.
"""
import json
import math
import os
import sys
import tempfile

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import snag_marks


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=1.0, segments=64, ring_count=32)
    outer = bpy.context.object
    outer.name = "outer"
    # open a hole facing the camera (-Y), about 0.3 across from its middle
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="DESELECT")
    bpy.ops.object.mode_set(mode="OBJECT")
    for f in outer.data.polygons:
        f.select = f.center.y < 0 and math.hypot(f.center.x, f.center.z) < 0.3
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.delete(type="FACE")
    bpy.ops.object.mode_set(mode="OBJECT")
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    bpy.context.scene.collection.objects.link(cam)
    cam.location = (0, -5, 0)
    cam.rotation_euler = (math.pi / 2, 0, 0)
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 2.5
    bpy.context.view_layer.update()
    return cam


def main():
    argv = sys.argv[1:] if "--" not in sys.argv else sys.argv[sys.argv.index("--") + 1:]
    with tempfile.TemporaryDirectory() as tmp:
        cam = build()
        path = lambda n: os.path.join(tmp, n)
        snag_marks.write_cameras(path("cameras.json"), {"front.png": cam}, (1000, 1000))
        # 400 px per unit: (700, 500) is x = 0.5, z = 0; (500, 500) is the hole
        gaps = [
            {"id": 1, "part": "outer", "kind": "form", "where": "right side", "fix": "smooth it",
             "mark": {"picture": "front.png", "circle": [700, 500, 40]}},
            {"id": 2, "part": "outer", "kind": "form", "where": "hole", "fix": "fill it",
             "mark": {"picture": "front.png", "circle": [500, 500, 160]}},
            {"id": 3, "where": "words only", "fix": "no mark"},
        ]
        with open(path("verdict.json"), "w") as f:
            json.dump({"gaps": gaps}, f)
        sys.argv = ["snag_marks.py", "--", path("verdict.json"), path("cameras.json"), path("marked.blend")] + argv
        snag_marks.main()
        with open(path("marked_snags.json")) as f:
            report = json.load(f)
        assert [r["gap"] for r in report] == [1, 2], report
        x, y, z = report[0]["centre_surface"]
        assert abs(x - 0.5) < 0.01 and abs(z) < 0.01 and abs(y + math.sqrt(0.75)) < 0.02, report[0]
        assert report[0]["through_opening"] is False, report[0]
        assert report[1]["through_opening"] is True, report[1]
        assert os.path.exists(path("marked.blend")), "no marked.blend"
        assert os.path.exists(path("marked.snags/snags.json")), "no snags.json"
    print("snag_marks: all checks passed")


if __name__ == "__main__":
    main()
