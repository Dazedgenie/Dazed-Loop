"""dazed_looks.py measures colour regions and change between rounds;
dazed_reconcile.py lets those measurements overrule the judge.

Run: python tests/test_looks.py   (needs numpy, Pillow, pygltflib, trimesh, scipy)
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import dazed_looks  # noqa: E402
from dazed_reconcile import reconcile  # noqa: E402

PX = 200  # sheet pixels per metre
RED, CREAM, BG = (170, 80, 40), (235, 200, 150), (205, 205, 205)


def model(path, top=RED, bottom=CREAM, split=0.9):
    """A 0.5 x 1.8 x 0.3 m box in two colours (vertex colours), glTF Y up."""
    parts = []
    for (y0, y1), col in (((0, split), bottom), ((split, 1.8), top)):
        b = trimesh.creation.box(extents=(0.5, y1 - y0, 0.3))
        b.apply_translation((0, (y0 + y1) / 2, 0))
        c = np.asarray(col) / 255.0  # glTF vertex colours are linear, as Blender writes them
        lin = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
        b.visual.vertex_colors = np.tile(list(np.round(lin * 255)) + [255], (len(b.vertices), 1)).astype(np.uint8)
        parts.append(b)
    trimesh.Scene(parts).export(path)


def sheet(path, split=0.9):
    """Front, side, back of the box, cream below `split` metres, red above."""
    im = Image.new("RGB", (1500, 450), BG)
    d = ImageDraw.Draw(im)
    for i, w in enumerate((0.5, 0.3, 0.5)):
        cx = 250 + i * 500
        x0, x1 = cx - w * PX / 2, cx + w * PX / 2 - 1
        d.rectangle([x0, 420 - 1.8 * PX, x1, 419], fill=RED)
        d.rectangle([x0, 420 - split * PX, x1, 419], fill=CREAM)
    im.save(path)


def palette(path):
    json.dump({"fur": "#aa5028", "cream": "#ebc896", "background": "#cdcdcd"}, open(path, "w"))


class Looks(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        palette(self.t / "palette.json")
        json.dump({"views": ["front", "side", "back"], "palette": "palette.json"}, open(self.t / "looks.json", "w"))
        sheet(self.t / "sheet.png")

    def run_looks(self, glb, out, prev=None):
        return dazed_looks.main(str(glb), str(self.t / "sheet.png"), str(self.t / "looks.json"), str(self.t / out),
                                prev=str(self.t / prev) if prev else None)

    def test_matching_colours_score_full(self):
        model(self.t / "good.glb")
        r = self.run_looks(self.t / "good.glb", "good")
        self.assertGreater(r["colour_score"]["value"], 1.9)
        for v in r["views"].values():
            self.assertGreater(v["silhouette_iou"], 0.95)

    def test_misplaced_colour_scores_lower(self):
        model(self.t / "bad.glb", split=0.3)  # cream band far too short
        r = self.run_looks(self.t / "bad.glb", "bad")
        self.assertLess(r["colour_score"]["value"], 1.0)

    def test_change_between_rounds(self):
        model(self.t / "a.glb")
        self.run_looks(self.t / "a.glb", "a")
        r = self.run_looks(self.t / "a.glb", "a2", prev="a")
        self.assertEqual(max(v["changed_frac"] for v in r["changes"]["views"].values()), 0.0)
        model(self.t / "b.glb", split=1.2)
        r = self.run_looks(self.t / "b.glb", "b", prev="a")
        self.assertGreater(r["changes"]["views"]["front"]["colour_frac"], 0.1)


class Reconcile(unittest.TestCase):
    looks = {"colour_score": {"value": 1.5},
             "parts": {"chest_front": {"colour_agreement": 0.93}, "paws_front": {"colour_agreement": 0.4}},
             "changes": {"views": {"front": {"changed_frac": 0.12}, "side": {"changed_frac": 0.0}},
                         "parts": {"chest_front": {"changed_frac": 0.2}, "paws_front": {"changed_frac": 0.0}}}}
    gate = {"gates": {"part_chest_front": {"pass": True}, "part_paws_front": {"pass": True}}}
    prev = {"scores": {"form": 1, "finish": 1, "face": 1, "paws": 1, "appeal": 1},
            "gaps": [{"id": 1, "part": "chest_front", "kind": "form"}, {"id": 2, "part": "paws_front", "kind": "paws"}]}

    def test_overrides(self):
        v = {"changed_since_previous": False,
             "scores": {"form": 1, "colour": 0.5, "finish": 1, "face": 1, "paws": 1, "appeal": 1},
             "previous_gaps": [{"id": 1, "status": "still there"}, {"id": 2, "status": "fixed"}],
             "gaps": [{"id": 1, "part": "chest_front", "kind": "outline"},
                      {"id": 2, "part": "chest", "kind": "colour"},
                      {"id": 3, "part": "paws_front", "kind": "colour"},
                      {"id": 4, "part": "paws_front", "kind": "paws"}]}
        r = reconcile(v, self.gate, self.looks, self.prev)
        rules = [o["rule"] for o in r["overrides"]]
        self.assertIn("no_change_claim", rules)
        self.assertIn("fixed_but_unchanged", rules)      # paws marked fixed, nothing moved there
        self.assertIn("outline_on_passing", rules)
        self.assertIn("colour_on_matching", rules)       # chest colours measure 0.93
        self.assertIn("colour_score", rules)             # judge 0.5, measured 1.5
        self.assertEqual([g["id"] for g in r["gaps"]], [3, 4])
        st = {g["id"]: g["status"] for g in r["previous_gaps"]}
        self.assertEqual(st, {1: "contested", 2: "still there"})
        self.assertEqual(r["scores"]["colour"], 1.5)
        self.assertEqual(r["total"], 6.5)
        self.assertIn("repeat_suspected", [f["rule"] for f in r["flags"]])


if __name__ == "__main__":
    unittest.main()
