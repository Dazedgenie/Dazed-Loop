# quad_retopology (vendored)

Four scripts from [YILING0013/quad-retopology](https://github.com/YILING0013/quad-retopology),
commit 6a7879a (2026-12-10), MIT licence (see LICENSE). Unchanged copies.

The kit uses only `retopo_optimize.run`: after QuadriFlow, it slides each vertex
along the original surface to straighten wobbly edge lines and unfold bad quads,
without changing which vertices connect. `dazed_kit.flow_smooth` wraps it.

To update, copy the same four files from a newer commit and rerun `kit/test_kit.py`.
