# The gate: dazed_gate.py

Deterministic pass/fail gates for a dazed-loop model. The loop's main session
runs it after every build, before any judge.

## Four separate acceptance criteria

A model can pass every number check and still look wrong, and the other way
round. So done is four boxes, and each must pass on its own; a great score in
one never makes up for a fail in another:

| Criterion | Question | Checked by |
|---|---|---|
| **silhouette** | does the outline match the sheet? | `dazed_gate.py`: overlap per view and per part, height, feet, centring |
| **topology** | is the mesh built cleanly? | `dazed_topology.py`: manifold edges, holes, degenerate and sliver faces, poles, loops across each joint, UVs (outside, flipped, folded, stretched), plus the gate's triangle budget, winding and loose parts |
| **deformation** | does it bend properly? | `dazed_deform.py`: test poses and every clip in the .glb, skinned like the game; edge strain, volume round each joint, flipped faces, clipping into the body, armour lifting off or sinking in, stray weights |
| **looks** | does it look right? | the judge plus measured colour (`dazed_looks.py`, `dazed_reconcile.py`) |

The user's eye is the last word: `--done` exit 0 means "show the user the four
boxes", not "shipped". The gate report has a `criteria` block (each with
`passed` and the gates that failed); every gate carries its `criterion`.
`--done` prints all four with their reasons.

A config is judged on all four when it has a `topology` block and a `deform`
block, and `--lock` refuses one without them. An unrigged model says why:
`"deform": {"none": "static prop, no rig"}`, which is locked like any other
mark. A config locked before this has its topology and deformation boxes
marked "not in this lock"; it needs a relock with the user's OK. Changing any
gate script changes the lock, so a loop already running keeps the copy of
the scripts it locked with. The builder never edits it, its
config, or its thresholds. Only a model that passes every gate goes to the
judge, and the judge then scores looks only (see `dazed-loop` section 4).

```sh
pip install numpy pillow pygltflib trimesh scipy   # all four checks; no Blender
python dazed_gate.py --lock gate_config.json SHEET.png   # once the user has seen it
python dazed_gate.py MODEL.glb SHEET.png gate_config.json OUT_DIR   # also writes gate_card.md
python dazed_gate.py --done gate_config.json SHEET.png round_N/verdict_final.json OUT_DIR/gate_report.json
```

Exit 0: every gate passed. Exit 1: a gate failed (back to the builder, no
judge). Exit 2: the lock is missing or broken, or bad arguments.
No Blender needed; about a second for a 5k-triangle character.

## The lock: only the user changes a pass mark

Agents that can't reach a mark have been seen lowering it. So the marks are
locked at plan time and the gate refuses to run on anything else:

1. The planner writes `gate_config.json` with the plan, including the judge's
   done marks: `"done": {"total_min": 8.0, "total_max": 10, "category_min_frac": 0.5}`.
   The block-out runs with `--calibrate`, which runs unlocked and never passes.
2. Once the user has seen it, `--lock gate_config.json SHEET.png` hashes the
   config, the sheet, `looks_config.json`, `reconcile.json` and `palette.json`
   if they sit beside the config, and the gate scripts (gate, looks,
   reconcile, topology, deform, card). It writes `locked_hash`,
   `gate_lock.json` and a line in `gate_lock_log.jsonl`, and prints the hash: post it in the thread with the plan.
3. Every run exits 2 when nothing was locked, `locked_hash` was removed, or
   any locked file changed (it names which). Each report carries
   `locked_hash` and `locks` (how many locks the log holds); round posts show
   both.
4. `--done` decides done from `verdict_final.json` (or a verdict `.md` with a
   `SCORES:` line) and the gate report, against the locked done marks: exit 0
   done, 1 not done, 2 lock broken. Nobody decides done from a summary.
5. A second `--lock` is refused. With the user's OK only:
   `--lock gate_config.json SHEET.png --relock --approved-by "<link to their message>" --reason "..."`.

Run `dazed_reconcile.py` with the `reconcile.json` beside the locked config
(or none), never a `--config` from elsewhere. A config locked before
`gate_lock.json` existed is checked as before (config only).

The lock makes loosening visible, not impossible: an agent that rewrites every
file at once could forge it. The hash posted with the plan is the anchor; a
round whose hash differs from it is the tell.

## What it checks

| Gate | How |
|---|---|
| `tri_budget`, `closed`, `winding`, `loose_parts` | mesh after merging UV-seam vertices |
| `height`, `feet_on_ground`, `centred_x` | bounding box, glTF Y up, +Z front |
| `iou_<view>` | the model's silhouette rasterised at the sheet's scale (from the front view's height) against each view's shape on the sheet |
| `part_<part>_<view>` | the same, inside a box around one part (dominant bone for rigged parts, `band_m` height band otherwise), cut from both model and sheet |
| `bones_present`, `bend_<pose>` | old configs (a `bend` block, no `deform` block): whole-mesh volume ratio, max move and share of flipped faces per pose |
| `topo_*` | `dazed_topology.py` (below) |
| `deform_*` | `dazed_deform.py` (below), and `deform_poses.png` |

Outputs: `gate_report.json` (every number, which gates failed, config hash
and whether it is locked), `gate_card.md` (below), `gate_overlay.png` (white agrees, blue is model
outside the sheet, orange is sheet outside the model) and `gate_parts.png`
(each part crop, failing ones labelled red).

## gate_card.md: every failure on one page, for the builder

The gate's stdout names the failed gates and nothing more, and
`gate_report.json` runs to 15-20 KB. A small-context builder either never
sees the numbers or spends its context reading them: the Qwen 4 cow missed
three marks by under 0.01 and only nudged radii, and the Qwen 4 human never
acted on the UV, joint-loop and deform failures. So every gate run also
writes `gate_card.md` (about 3 KB for the human's 17 failures) and prints its
path. Give the builder the card, not the report.

Per criterion, worst first: each failing gate with its value, the mark, how
far off and which way (`raise by 0.0073`), its part box or worst clip frame,
the picture to look at, and a one-line hint for that kind of gate. Then the
near misses (passing by under 2% of the mark, or under a tenth of a
tolerance; counts sitting at their limit are left out), so a fix elsewhere
doesn't quietly break them. Over 40 failures, the rest are counted, not listed.

```sh
python dazed_card.py OUT_DIR/gate_report.json --prev PREV_OUT/gate_report.json
```

With `--prev` it adds what broke since last round (passed then, fails now)
and what got fixed. The card only reads the report; the gate still decides.
It is locked with the other scripts. Tests: `python gate/tests/test_card.py`.

## The config

The planner writes `gate_config.json` with the build plan. Calibrate overlap
and bend numbers to what a good model of this kind reaches, not an ideal: a
decimated 5k character against a painted sheet tops out around 94-96% per
view. `example_character.json` is calibrated on the woodcutter villager
(Dec 2026): views 93.7-95.1%, parts 85%+ except the hands (64-78%, the
judge's "fist-like hands"), bends 0.96-1.00 volume.

Sheet views are found as the largest shapes on a dark background, ordered
left to right as listed in `silhouette.views`. Side views accept either
mirror.

## dazed_topology.py: is the mesh built cleanly?

`python dazed_topology.py MODEL.glb gate_config.json OUT_DIR` runs
it alone (the gate runs it for you). Limits live in the config's `topology`
block; defaults are in the script.

| Gate | What it measures | Default |
|---|---|---|
| `non_manifold_edges` | edges on three or more faces | 0 |
| `open_edges` | edges on one face (holes), when `mesh.require_closed` | 0 |
| `degenerate_tris`, `duplicate_faces` | zero-area faces, the same face twice | 0 |
| `sliver_frac` | share of surface in faces with a corner under `min_angle_deg` (4) | 0.03 |
| `poles_6plus` | quad-mesh vertices with six or more edges (quads rebuilt from triangle pairs sharing their longest edge; skipped when under 60% pair up, as on a raw generated mesh) | 12 |
| `joint_loops_<bone>` | loops across each bone in `joints`: a band one limb diameter wide round the bone's head, over the edge spacing along the bone | 3 |
| `joint_poles_<bone>` | poles (3 or 5+ edges) inside that band | 2 |
| `uv_present`, `uv_outside_frac` | TEXCOORD_0 exists; corners outside 0..1 | required, 0 |
| `uv_flipped_frac` | faces mirrored against the rest of their UV island | 0.002 |
| `uv_overlap_frac` | texels one island covers twice (a fold); stacked mirrored islands are fine and reported as `stacked_islands_frac` | 0.01 |
| `uv_stretch_frac` | share of surface mapped more than `max_uv_aniso` (3):1 one way against the other, the bake-streak cause; a face that is only bigger or smaller on the atlas is not stretch | 0.03 |

## dazed_deform.py: does it bend properly?

`python dazed_deform.py MODEL.glb gate_config.json OUT_DIR` runs it
alone. It poses the rig through the `deform.poses` (same form as the old
`bend` poses: `{bone: [axis or "hinge", degrees]}`, turning about the bone's
head) and samples `clip_frames` frames of every animation clip in the .glb
(`"clips": "all"`, a list of names, or `[]`). Per pose and per clip (its worst
frame), against the rest pose:

| Field | What it measures | Default limit |
|---|---|---|
| `edge_strain_p99`, `edge_strain_max` | max(L/L0, L0/L) per edge: the 99th percentile and the worst edge, with its bone | 1.35, 4.0 |
| `joint_volume` | volume of the patch round each bone in `joints` (two limb radii from its head), measured from the head, so rigid motion leaves it at 1; a pinching elbow or candy-wrapper twist drops it | 0.8 to 1.25 |
| `flipped_frac` | faces whose normal turned past 90 degrees | 0.01 |
| `clip_verts`, `clip_pairs` | vertices newly inside a part they don't bend with (bones more than two steps apart in the skeleton), by nearest vertex and its normal; contact already there at rest is not counted | 0 |
| `piece_gap_max_m` | for each loose piece (armour, belt, hat), how far a vertex that sat on another part lifted off it | 1% of height |
| `piece_clip_verts` | piece vertices newly sunk inside the part under them | 0 |

Once per model: `weights` (no-weight vertices, and vertices with 0.1 or more
on a bone farther than 20% of the height) and `bones_present`. A .glb with no
skin fails `rig_present` unless the config says `"deform": {"none": "<why>"}`.

`deform_poses.png` shows each pose and clip front and side: red is stretch
past the p99 limit, magenta clipping, yellow a piece lifted off or sunk in.
**Check the poses once by eye in it before trusting the numbers**: a hinge
sign that bends a knee forwards measures as a broken knee. `"hinge"` bends
toward `deform.front` (default `[0, 0, 1]`, the glTF convention). Models made
for Godot face `[0, 0, -1]`, so say so; the `front_matches_rig` gate fails when
toe, ball or eye bones point the other way from `front`, because every hinge
pose would then bend backwards. The side view always shows the model facing
left.

`example_base_body.json` has topology and deform blocks for the game's base
bodies (`pelvis`, `thigh_r`, T-pose rest with an `A_Pose` clip).

### Calibration (one game's base bodies, Dec 2026)

With `example_base_body.json` (front `[0, 0, -1]`; both bodies face -Z):

| | base_female | base_male |
|---|---|---|
| topology | fails only the knees: 1.9 loops (limit 2) | passes; knees 2.2 loops, elbows 3.7 |
| knees 60 | joint volume 0.80 | 0.77 |
| hips 60 | 0.80 | 0.85 |
| elbows 60, arms 90, arms down, twist 30, A-pose clip | pass | pass |

A smooth two-bone test limb keeps 0.90 of its joint volume at 45 degrees
and 0.65 at 90; a hard 0/1 weight split flips 1.3% of its faces at 45.

Also measured (clips and weights, which don't depend on `front`):
`body_bruiser.glb` (140k triangles, 2,720 pieces) takes about 10 s a pose and
has 2,126 vertices weighted to bones far away; `townsfolk.glb` (8 clips) takes
2.5 s, and its arms clip into the dress in every clip and the skirt stretches
on the walk.

Tests: `python gate/tests/test_deform_topology.py` (a skinned test limb in
`gate/tests/rigfixture.py`: smooth vs hard weights, armour on the right and wrong
bone, sparse joints, folded and stretched UVs).

## Known limits

- Clipping and piece checks use the nearest vertex and its normal, not exact
  triangle intersection: a coarse mesh can miss a shallow clip, and a very
  thin part (a cape edge) can read as clipping. Bones within two steps of
  each other are never tested against each other, so crossed thighs or an
  arm folded against its own shoulder are not caught.
- Joint volume is of an open patch measured from the joint's head; it ranks
  joints well but is not a true enclosed volume.
- Joint loops count edge spacing, which suits hand-built quad meshes; on a
  raw generated mesh treat it as a density check.
- The old bend check uses whole-mesh volume, which can miss collapse at one
  joint; configs with a `deform` block use per-joint volume instead.
- Bend poses use world axes or `"hinge"` (square to the bone and the front).
  Check a new rig's poses once by rendering them before trusting the numbers.
- A part's box comes from the model, padded; a part that is far out of place
  on the sheet can fall partly outside it.

# dazed_looks.py and dazed_reconcile.py: measurements overrule the judge

A judge is for what needs eyes. Anything a script can measure is measured,
and where the judge's verdict and a measurement disagree, the measurement
wins. Both scripts are run by the loop's main session, never the builder or
the judge, and neither is edited during a loop.

```sh
python dazed_looks.py MODEL.glb SHEET.png looks_config.json round_N/looks \
    --gate-report round_N/gate_report.json --prev round_N-1/looks
# ... judge writes round_N/judge/verdict.json ...
python dazed_reconcile.py round_N/judge/verdict.json round_N/gate_report.json \
    round_N/looks/looks_report.json round_N --prev round_N-1/judge/verdict.json
```

No Blender: `dazed_looks.py` rasterises the .glb in numpy straight onto the
sheet's pixel grid (unlit base colour from the texture, factor and vertex
colours; glTF Y up, front +Z), placed by each sheet view's box at one scale
from the front view. About 8 s for a 14k-triangle model on a 1774 px sheet.

| Output | What it is |
|---|---|
| `looks_report.json` | per view: silhouette IoU, colour IoU per palette class (inside the shared figure only, so outline errors stay the gate's), one-colour baseline; per gate part: colour agreement; `colour_score` out of 2; with `--prev`, `changes` per view and per part (colour, surface direction, outline) |
| `colour_regions.png` | sheet classes, model classes, and red where they differ |
| `flat_colour.png` | unlit base colour at sheet scale, for the judge's paint look |
| `grey_noshadow.png` | the mesh's own normals lit from the viewer, no cast shadows: the judge's form picture |
| `changes.png` | with `--prev`: pink colour changed, blue surface changed, yellow outline changed |
| `state.npz` | kept for the next round's `--prev` |

`looks_config.json` (the planner writes it with `gate_config.json`; lock it
the same way): `views` left to right as on the sheet, `palette`
(`palette.json` path or a dict), and `groups` naming which palette colours
are one region (a painted shade and its base, belly and muzzle cream).
Optional: `merge_de` (palette colours closer than this merge, 8), `l_weight`
(lightness weight when sorting pixels, 0.5: painted shading moves lightness
most), `max_de` (farther than this from every colour is ink, left out, 30),
`score.full` (weighted colour IoU that scores 2/2, 0.85), `change.colour_de`
(10) and `change.normal_deg` (8).

The colour score needs no calibration: per view, 0 is what a model painted
all in the sheet's main colour would get and full is `score.full`. On the
kangaroo's last round it scored 0.79/2 (front 0.50, side 0.55, back 0.78
weighted IoU): the narrow bib, the missing cream down the inner thighs and
belly, and the feet, which are the colour gaps the judges named.

## The judge's verdict.json

The judge no longer scores colour regions or outlines. Its prompt (in the
`dazed-loop` skill) ends with:

> Write verdict.json in this form, and nothing else counts:
> `{"previous_gaps": [{"id": 1, "status": "fixed|still there", "checked": "<picture and view>"}],`
> ` "changed_since_previous": true|false,`
> ` "scores": {"form": 0-2.5, "finish": 0-1.5, "face": 0-1.5, "paws": 0-1.5, "appeal": 0-1},`
> ` "parts": [{"part": "<name>", "pass": true|false, "reason": "..."}],`
> ` "gaps": [{"id": 1, "part": "<name>", "view": "front|side|back|threequarter", "kind": "outline|form|colour|paint|face|paws|other", "where": "...", "fix": "..."}]}`
> Part names come from this list: <the gate's part names>, whole, other.
> `colour` means a colour region in the wrong place or at the wrong width; soft or hard edges and brush strokes are `paint`.
> Colour regions and outlines are measured (looks_report.json, gate_report.json); don't score them.

## What reconcile overrules

| Rule | Judge said | Measured | Result |
|---|---|---|---|
| `no_change_claim` | nothing changed | a view changed 3% or more | changed |
| `fixed_but_unchanged` | previous gap fixed | its part changed 0.5% or less | still there |
| `outline_on_passing` | an outline gap | every gate crop of that part passes | gap dropped |
| `colour_on_matching` | a colour-region gap | part colour agreement 80% or more | gap dropped |
| `colour_score` | any colour score | `colour_score` | measured score used |

Flagged, not overruled: `changed_still_there` (a gap kept "still there" where
its part changed 3% or more: one narrow look, that crop and that question,
before it counts toward a stall) and `repeat_suspected` (every judged score
equals last round's though the model changed: rerun the judge fresh).
Thresholds can be set with `--config reconcile.json`.

`verdict_final.md` is what the builder gets and what decides done or stall,
with the total out of 10 (judged categories plus the measured colour).

Back-tested on saved rounds with `--render-diff` (per-view change from the
fixed-camera renders): kangaroo round 8's "looks the same" is overruled
(front 8.5% changed), and fox round 4 gets all 9 "still there" gaps marked
contested (front 21%, side 9% changed) and a `repeat_suspected` flag.

Tests: `python gate/tests/test_looks.py`.

## Known limits

- Placement is by each sheet view's box, so a model much wider or narrower
  than the sheet slides colours sideways a little; outline errors that big
  fail the gate first.
- Classes come from the palette. Painted highlights far from every palette
  colour are left out (`max_de`); if a region the sheet paints is missing
  from `palette.json`, add it before locking.
- Change by `--render-diff` is per view only; with `dazed_looks.py --prev`
  it is per gate part.

