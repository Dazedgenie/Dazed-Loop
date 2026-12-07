"""The topology and deformation checks tell a good limb from a bad one.

Run: python tests/test_deform_topology.py   (needs numpy, Pillow, pygltflib, trimesh, scipy)
The limb (tests/rigfixture.py) is a closed cylinder with an upper and a lower
bone meeting at y = 0.5 m.
"""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
from rigfixture import limb  # noqa: E402
import dazed_deform  # noqa: E402
import dazed_topology  # noqa: E402
from dazed_gate import load_model  # noqa: E402

CFG = {"mesh": {"require_closed": True},
       "topology": {"joints": ["lower"], "require_uv": False},
       "deform": {"required_bones": ["upper", "lower"], "joints": ["lower"], "clips": [],
                  "poses": [{"name": "bend_45", "rot": {"lower": [[1, 0, 0], 45]}}]}}


class Limbs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())

    def model(self, name, **kw):
        p = self.tmp / f"{name}.glb"
        limb(p, **kw)
        return load_model(str(p))

    def deform(self, name, cfg=CFG, **kw):
        V, F, rig = self.model(name, **kw)
        return dazed_deform.check(V, F, rig, cfg)[0]

    def topo(self, name, **kw):
        V, F, rig = self.model(name, **kw)
        return dazed_topology.check(V, F, rig, None, CFG)[0]

    def test_smooth_weights_bend_cleanly(self):
        g = self.deform("smooth")
        self.assertTrue(all(x["ok"] for x in g.values()), g)

    def test_hard_weights_crumple(self):
        g = self.deform("hard", blend=0)
        self.assertFalse(g["pose_bend_45"]["ok"])
        self.assertGreater(g["pose_bend_45"]["flipped_frac"], 0.005)

    def test_armour_weighted_like_the_skin_stays_on(self):
        g = self.deform("armour_ok", piece=(0.081, 0.42, 0.48))
        self.assertTrue(g["pose_bend_45"]["ok"], g["pose_bend_45"])

    def test_armour_on_the_wrong_bone_sinks_in(self):
        g = self.deform("armour_sinks", piece=(0.081, 0.42, 0.48), piece_bone=1)
        self.assertGreater(g["pose_bend_45"]["piece_clip_verts"], 0)
        self.assertFalse(g["pose_bend_45"]["ok"])

    def test_armour_left_on_the_parent_lifts_off(self):
        g = self.deform("armour_lifts", piece=(0.081, 0.62, 0.68), piece_bone=0)
        self.assertGreater(g["pose_bend_45"]["piece_gap_max_m"], 0.01)
        self.assertFalse(g["pose_bend_45"]["ok"])

    def test_missing_bone_fails(self):
        cfg = dict(CFG, deform=dict(CFG["deform"], required_bones=["upper", "elbow_twist"]))
        self.assertFalse(self.deform("smooth2", cfg=cfg)["bones_present"]["ok"])

    def test_unrigged_needs_a_reason(self):
        V, F, _ = self.model("norig")
        self.assertFalse(dazed_deform.check(V, F, None, CFG)[0]["rig_present"]["ok"])
        self.assertTrue(dazed_deform.check(V, F, None, {"deform": {"none": "prop"}})[0]["deform_none"]["ok"])

    def test_clean_limb_has_clean_topology(self):
        g = self.topo("clean")
        self.assertTrue(all(x["ok"] for x in g.values()), {k: x for k, x in g.items() if not x["ok"]})

    def test_too_few_loops_at_the_joint(self):
        g = self.topo("coarse", rings=5)
        self.assertFalse(g["joint_loops_lower"]["ok"])

    def test_non_manifold_and_degenerate_faces(self):
        V, F, rig = self.model("nm")
        F2 = np.vstack([F, F[:1][:, [0, 2, 1]] * 0 + [F[0, 0], F[0, 1], len(V)]])
        V2 = np.vstack([V, V[F[0, 0]] + [0, 0, 0.2]])
        F3 = np.vstack([F2, [[F[1, 0], F[1, 0], F[1, 1]]]])
        g = dazed_topology.check(V2, F3, None, None, CFG)[0]
        self.assertGreater(g["non_manifold_edges"]["value"], 0)
        self.assertFalse(g["non_manifold_edges"]["ok"])


class UVs(unittest.TestCase):
    def grid(self, n=8):
        xs = np.linspace(0, 1, n + 1)
        P = np.array([[x, y, 0] for y in xs for x in xs], float)
        F = []
        for j in range(n):
            for i in range(n):
                a = j * (n + 1) + i
                F += [[a, a + 1, a + n + 2], [a, a + n + 2, a + n + 1]]
        return P, np.array(F)

    def run_uv(self, P, F, uv):
        g = {}
        dazed_topology.uv_checks(F, P, uv, dict(dazed_topology.DEFAULTS), g)
        return g

    def test_clean_uvs_pass(self):
        P, F = self.grid()
        g = self.run_uv(P, F, P[:, :2] * 0.9 + 0.05)
        self.assertTrue(all(x["ok"] for x in g.values()), g)

    def test_stretched_uvs_fail(self):
        P, F = self.grid()
        uv = P[:, :2] * [0.9, 0.2] + 0.05   # 4.5:1 squash
        self.assertFalse(self.run_uv(P, F, uv)["uv_stretch_frac"]["ok"])

    def test_folded_uvs_fail(self):
        P, F = self.grid()
        uv = P[:, :2].copy() * 0.9 + 0.05
        uv[:, 0] = np.where(P[:, 0] > 0.5, 0.05 + 0.9 * (1.0 - P[:, 0]), uv[:, 0])  # right half folds back
        g = self.run_uv(P, F, uv)
        self.assertFalse(g["uv_flipped_frac"]["ok"])
        self.assertFalse(g["uv_overlap_frac"]["ok"])

    def test_uvs_outside_the_square_fail(self):
        P, F = self.grid()
        self.assertFalse(self.run_uv(P, F, P[:, :2] * 1.5)["uv_outside_frac"]["ok"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
