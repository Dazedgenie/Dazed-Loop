"""The fail card lists every failing gate with its number, mark, gap and hint,
flags near misses and regressions, and stays short enough for a small builder.

Run: python tests/test_card.py   (standard library only)
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dazed_card import card  # noqa: E402


def report(gates, passed=False):
    return {"model": "cow.glb", "passed": passed, "gates": gates,
            "criteria": {"silhouette": {"passed": False}, "topology": {"passed": False},
                         "deformation": {"passed": True}, "looks": {"passed": None}}}


COW = {
    "iou_front": dict(value=0.873, limit=0.88, ok=False, criterion="silhouette"),
    "iou_left": dict(value=0.914, limit=0.92, ok=False, criterion="silhouette"),
    "iou_back": dict(value=0.95, limit=0.88, ok=True, criterion="silhouette"),
    "part_head_front": dict(value=0.70, limit=0.85, ok=False, box_px=[1, 2, 3, 4], criterion="silhouette"),
    "height": dict(value=1.55, target=1.5, tol=0.02, ok=False, criterion="silhouette"),
    "loose_parts": dict(value=1, limit=1, ok=True, criterion="topology"),
    "feet_on_ground": dict(value=0.002, ok=True, criterion="silhouette"),
    "topo_sliver_frac": dict(value=0.0296, limit=0.03, ok=True, criterion="topology"),
    "topo_uv_stretch_frac": dict(value=0.08, limit=0.03, ok=False, criterion="topology"),
    "topo_joint_loops_knee_l": dict(value=1.9, limit=2, ok=False, criterion="topology"),
    "deform_pose_knees": dict(ok=False, why=["knee_l volume x0.71"], worst_edge_bone="knee_l", criterion="deformation"),
}


class Card(unittest.TestCase):
    def test_every_failure_with_its_gap(self):
        c = card(report(COW))
        self.assertIn("FAIL: 7 gate(s) failed", c)
        self.assertIn("- iou_front: 0.873 (needs >= 0.88): raise by 0.007", c)
        self.assertIn("- topo_uv_stretch_frac: 0.08 (limit <= 0.03): lower by 0.05", c)
        self.assertIn("- topo_joint_loops_knee_l: 1.9 (needs >= 2): raise by 0.1", c)
        self.assertIn("- height: 1.55 vs 1.5 +/- 0.02: lower by 0.03", c)
        self.assertIn("knee_l volume x0.71", c)
        self.assertIn("[box [1, 2, 3, 4]]", c)
        self.assertIn("Try: add seams", c)

    def test_worst_first_within_a_criterion(self):
        c = card(report(COW))
        self.assertLess(c.index("part_head_front"), c.index("iou_front"))

    def test_near_misses_listed_passes_far_from_the_mark_not(self):
        c = card(report(COW))
        near = c.split("## Near misses")[1]
        self.assertIn("topo_sliver_frac", near)
        self.assertNotIn("iou_back", c)
        self.assertNotIn("loose_parts", c)   # one body at a limit of one is normal
        tight = card(report({"height": dict(value=1.519, target=1.5, tol=0.02, ok=True, criterion="silhouette"),
                             "dims_ok": dict(value=1.49, target=1.5, tol=0.02, ok=True, criterion="silhouette")}, passed=True))
        self.assertIn("- height: 1.519 vs 1.5 +/- 0.02: 0.001 to spare", tight)
        self.assertNotIn("dims_ok", tight)

    def test_regressions_against_last_round(self):
        prev = report(dict(COW, topo_uv_stretch_frac=dict(value=0.02, limit=0.03, ok=True),
                           iou_back=dict(value=0.8, limit=0.88, ok=False)))
        c = card(report(COW), prev)
        self.assertIn("- Broke (passed last round): topo_uv_stretch_frac", c)
        self.assertIn("- Fixed: iou_back", c)

    def test_long_reports_stay_short(self):
        many = {f"part_p{i}_front": dict(value=0.5, limit=0.85, ok=False, criterion="silhouette") for i in range(200)}
        c = card(report(many))
        self.assertIn("160 more failing gates", c)
        self.assertLess(len(c.encode()), 8000)

    def test_pass(self):
        c = card(report({"iou_front": dict(value=0.99, limit=0.88, ok=True, criterion="silhouette")}, passed=True))
        self.assertIn("PASS: every gate passed", c)


if __name__ == "__main__":
    unittest.main()
