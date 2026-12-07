"""The gate passes a model that matches its sheet, fails one that does not,
and holds its pass marks: once locked, nothing an agent edits can loosen them.

Run: python tests/test_gate.py   (needs numpy, Pillow, pygltflib, trimesh, scipy)
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import trimesh
from PIL import Image, ImageDraw

GATE = Path(__file__).resolve().parent.parent / "dazed_gate.py"
W, H, D = 0.5, 1.8, 0.3  # box "model", metres
PX = 200  # sheet pixels per metre


def sheet(path):
    """Four views of the box on black: front, left, back, right."""
    im = Image.new("RGB", (1600, 500), (0, 0, 0))
    d = ImageDraw.Draw(im)
    for i, w in enumerate((W, D, W, D)):
        cx = 200 + i * 400
        d.rectangle([cx - w * PX / 2, 460 - H * PX, cx + w * PX / 2 - 1, 459], fill=(150, 110, 80))
    im.save(path)


def config(path, **dims):
    cfg = {
        "mesh": {"max_tris": 100, "require_closed": True, "max_bodies": 1},
        "dims": {"height_m": H, "height_tol_m": 0.02, "ground_tol_m": 0.01, "centre_tol_m": 0.02},
        "silhouette": {"views": ["front", "left", "back", "right"], "bg_threshold": 14,
                       "min_iou": {"default": 0.95},
                       "parts": {"views": ["front"], "pad_frac": 0.1, "pad_px": 4, "min_iou": 0.9,
                                 "list": [{"name": "top", "band_m": [1.4, 1.8]}]}},
        "topology": {"require_uv": False},
        "deform": {"none": "a box: no rig"},
        "done": {"total_min": 8.0, "total_max": 10, "category_min_frac": 0.5},
    }
    cfg["dims"].update(dims)
    path.write_text(json.dumps(cfg))


def box_glb(path, scale_x=1.0):
    m = trimesh.creation.box(extents=(W * scale_x, H, D))
    m.apply_translation((0, H / 2, 0))
    m.export(path)


def run(*args):
    return subprocess.run([sys.executable, str(GATE), *map(str, args)], capture_output=True, text=True)


def edit(path, fn):
    data = json.loads(path.read_text())
    fn(data)
    path.write_text(json.dumps(data))


class GateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.sheet = self.tmp / "sheet.png"
        self.cfg = self.tmp / "gate.json"
        self.glb = self.tmp / "ok.glb"
        sheet(self.sheet)
        config(self.cfg)
        box_glb(self.glb)

    def lock(self):
        r = run("--lock", self.cfg, self.sheet)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return json.loads(r.stdout)["locked_hash"]

    def gate(self, glb=None, *extra):
        return run(glb or self.glb, self.sheet, self.cfg, self.tmp / "out", *extra)

    def report(self):
        return json.loads((self.tmp / "out" / "gate_report.json").read_text())

    def test_matching_model_passes(self):
        h = self.lock()
        r = self.gate()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        rep = self.report()
        self.assertGreater(rep["gates"]["iou_front"]["value"], 0.95)
        self.assertIn("part_top_front", rep["gates"])
        self.assertEqual(rep["locked_hash"], h)
        self.assertEqual(rep["locks"], 1)

    def test_too_wide_model_fails(self):
        self.lock()
        box_glb(self.tmp / "wide.glb", scale_x=1.4)
        r = self.gate(self.tmp / "wide.glb")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("iou_front", self.report()["failed"])
        card = (self.tmp / "out" / "gate_card.md").read_text()
        self.assertIn("FAIL", card)
        self.assertRegex(card, r"- iou_front: [0-9.]+ \(needs >= 0.95\): raise by")
        self.assertIn("gate_card.md", r.stdout)

    def test_unlocked_config_is_refused(self):
        self.assertEqual(self.gate().returncode, 2)

    def test_calibration_runs_unlocked_but_never_passes(self):
        r = self.gate(None, "--calibrate")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        rep = self.report()
        self.assertTrue(rep["calibration"])
        self.assertEqual(rep["failed"], [])

    def test_lock_needs_done_marks(self):
        edit(self.cfg, lambda c: c.pop("done"))
        r = run("--lock", self.cfg, self.sheet)
        self.assertEqual(r.returncode, 2)
        self.assertIn("done marks", r.stdout)

    def test_locked_config_cannot_be_loosened(self):
        self.lock()
        edit(self.cfg, lambda c: c["silhouette"]["min_iou"].update(default=0.5))
        self.assertEqual(self.gate().returncode, 2)

    def test_done_marks_cannot_be_lowered(self):
        self.lock()
        edit(self.cfg, lambda c: c["done"].update(total_min=6.0))
        self.assertEqual(self.gate().returncode, 2)

    def test_removing_the_lock_is_refused(self):
        self.lock()
        edit(self.cfg, lambda c: c.pop("locked_hash"))
        self.assertEqual(self.gate().returncode, 2)

    def test_redrawn_sheet_is_refused(self):
        self.lock()
        im = Image.open(self.sheet)
        ImageDraw.Draw(im).rectangle([0, 0, 20, 20], fill=(150, 110, 80))
        im.save(self.sheet)
        r = self.gate()
        self.assertEqual(r.returncode, 2)
        self.assertIn("sheet", r.stdout)

    def test_side_configs_are_locked_too(self):
        (self.tmp / "reconcile.json").write_text(json.dumps({"category_max": {"form": 2.5}}))
        self.lock()
        (self.tmp / "reconcile.json").write_text(json.dumps({"category_max": {"form": 1.0}}))
        r = self.gate()
        self.assertEqual(r.returncode, 2)
        self.assertIn("reconcile.json", r.stdout)

    def test_second_lock_is_refused(self):
        self.lock()
        edit(self.cfg, lambda c: c["silhouette"]["min_iou"].update(default=0.5))
        self.assertEqual(run("--lock", self.cfg, self.sheet).returncode, 2)
        self.assertEqual(run("--lock", self.cfg, self.sheet, "--relock", "--reason", "too hard").returncode, 2)

    def test_approved_relock_is_logged(self):
        first = self.lock()
        edit(self.cfg, lambda c: c["silhouette"]["min_iou"].update(default=0.9))
        r = run("--lock", self.cfg, self.sheet, "--relock", "--approved-by", "msg 123", "--reason", "sheet error")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        log = [json.loads(l) for l in (self.tmp / "gate_lock_log.jsonl").read_text().splitlines()]
        self.assertEqual([e.get("relock_of") for e in log], [None, first])
        self.assertEqual(log[1]["approved_by"], "msg 123")
        self.assertEqual(self.gate().returncode, 0)
        self.assertEqual(self.report()["locks"], 2)

    def done(self, verdict):
        return run("--done", self.cfg, self.sheet, verdict, self.tmp / "out" / "gate_report.json")

    def test_done_from_verdict_final_json(self):
        self.lock()
        self.assertEqual(self.gate().returncode, 0)
        v = self.tmp / "verdict_final.json"
        good = {"scores": {"form": 2.0, "colour": 1.75, "finish": 1.25, "face": 1.25, "paws": 1.25, "appeal": 0.75},
                "total": 8.25, "total_max": 10.0}
        v.write_text(json.dumps(good))
        self.assertEqual(self.done(v).returncode, 0)
        v.write_text(json.dumps(dict(good, total=7.75)))
        self.assertEqual(self.done(v).returncode, 1)
        weak = json.loads(json.dumps(good)); weak["scores"]["face"] = 0.5
        v.write_text(json.dumps(weak))
        r = self.done(v)
        self.assertEqual(r.returncode, 1)
        self.assertIn("face", r.stdout)

    def test_done_from_scores_line(self):
        self.lock()
        self.gate()
        v = self.tmp / "verdict.md"
        v.write_text("GAPS: none\nSCORES: form=2.00/2.5 colour=1.75/2 finish=1.25/1.5 face=1.25/1.5 "
                     "paws=1.25/1.5 appeal=0.75/1 total=8.25/10\n")
        self.assertEqual(self.done(v).returncode, 0)
        v.write_text("SCORES: form=1/1 total=3.4/4\n")
        self.assertEqual(self.done(v).returncode, 1)

    def test_lock_needs_topology_and_deform_blocks(self):
        edit(self.cfg, lambda c: c.pop("deform"))
        r = run("--lock", self.cfg, self.sheet)
        self.assertEqual(r.returncode, 2)
        self.assertIn("deform", r.stdout)

    def test_done_reports_four_separate_criteria(self):
        self.lock()
        self.gate()
        v = self.tmp / "verdict.md"
        v.write_text("SCORES: form=2.5/2.5 total=9/10\n")
        out = json.loads(self.done(v).stdout)
        self.assertEqual(sorted(out["criteria"]), ["deformation", "looks", "silhouette", "topology"])
        self.assertTrue(all(c["passed"] for c in out["criteria"].values()))
        self.assertIn("the user", out["next"])

    def test_great_looks_do_not_make_up_for_bad_topology(self):
        edit(self.cfg, lambda c: c["topology"].update(max_sliver_frac=-1))  # every model fails topology
        self.lock()
        self.assertEqual(self.gate().returncode, 1)
        rep = self.report()
        self.assertFalse(rep["criteria"]["topology"]["passed"])
        self.assertTrue(rep["criteria"]["silhouette"]["passed"])
        v = self.tmp / "verdict.md"
        v.write_text("SCORES: form=2.5/2.5 total=10/10\n")
        r = self.done(v)
        self.assertEqual(r.returncode, 1)
        out = json.loads(r.stdout)
        self.assertFalse(out["criteria"]["topology"]["passed"])
        self.assertTrue(out["criteria"]["looks"]["passed"])

    def test_done_needs_a_passing_gate_under_this_lock(self):
        self.lock()
        v = self.tmp / "verdict.md"
        v.write_text("SCORES: form=2.5/2.5 total=9/10\n")
        self.assertEqual(self.done(v).returncode, 1)  # no gate run yet
        self.gate()
        self.assertEqual(self.done(v).returncode, 0)
        edit(self.cfg, lambda c: c["done"].update(total_min=5))
        self.assertEqual(self.done(v).returncode, 2)


    # --stage shape: the early gate on the grey mesh, before re-unwrap and bake
    def test_shape_stage_skips_uv_gates_and_never_counts_as_done(self):
        edit(self.cfg, lambda c: c["topology"].update(require_uv=True))  # the box has no UVs yet
        self.lock()
        self.assertEqual(self.gate().returncode, 1)  # the full gate wants UVs
        self.assertIn("topo_uv_present", self.report()["failed"])
        r = self.gate(None, "--stage", "shape")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(r.stdout)["next"], "bake")
        rep = self.report()
        self.assertEqual(rep["stage"], "shape")
        self.assertFalse([k for k in rep["gates"] if k.startswith("topo_uv_")])
        v = self.tmp / "verdict.md"
        v.write_text("SCORES: form=2.5/2.5 total=9/10\n")
        r = self.done(v)
        self.assertEqual(r.returncode, 1)
        self.assertIn("shape-stage", r.stdout)

    def test_shape_stage_fail_goes_back_to_generation(self):
        self.lock()
        wide = self.tmp / "wide.glb"
        box_glb(wide, scale_x=1.4)
        r = self.gate(wide, "--stage", "shape")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(json.loads(r.stdout)["next"], "back to generation")

    def test_shape_stage_lets_an_unrigged_mesh_wait_for_deformation(self):
        edit(self.cfg, lambda c: c.update(deform={"joints": [], "poses": []}))  # rigged asset, no rig yet
        self.lock()
        self.assertEqual(self.gate().returncode, 1)  # the full gate fails rig_present
        r = self.gate(None, "--stage", "shape")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        crit = self.report()["criteria"]["deformation"]
        self.assertIsNone(crit["passed"])
        self.assertIn("rigging", crit["note"])

    def test_shape_stage_still_needs_the_lock(self):
        self.assertEqual(self.gate(None, "--stage", "shape").returncode, 2)

if __name__ == "__main__":
    unittest.main(verbosity=2)
