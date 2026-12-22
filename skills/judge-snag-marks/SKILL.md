---
name: judge-snag-marks
description: "Optional extra judge step for the dazed loop: the judge circles each gap on its pictures, snag_marks.py puts the circles on the model in 3D as snagtag snags, and the builder fixes from them and closes each one. Use in a judged round of the dazed loop when the snagtag add-on is installed, or when the user asks for the judge's marks on the model."
license: MIT
---

# Judge marks on the model (snagtag)

An extra step in each judged round of `dazed-loop`, after `dazed_reconcile.py` (section 5) and before the builder starts the next round. The judge's circles go onto the model in 3D as [snagtag](https://github.com/hurfy/snagtag) snags, so the builder can see where each gap is. The words stay the handoff; the mark only says where.

## What you need

- Blender 5.1 or newer, with snagtag 0.1.1 or newer installed (Preferences > Get Extensions > Install from Disk, with the zip from its Releases page).
- With no Blender installed: `pip install "bpy>=5.1"`, `git clone https://github.com/hurfy/snagtag`, and pass `--snagtag <clone>/src`. On a Linux machine with no GPU, `apt-get install -y libegl1 mesa-vulkan-drivers` lets `snagtag.show()` render.
- `snag_marks.py`, beside this file.

If snagtag is missing, ask the user before installing it, or skip this step and hand over the words alone. The loop works without it.

## 1. Pictures for the judge

- Besides the four-view sheet, give the judge one picture per view at 1024 px (`front.png`, `side.png`, `back.png`, `threequarter.png`) and any close-ups.
- The render script saves the camera of each picture: `snag_marks.write_cameras("cameras.json", {"front.png": cam, ...}, (1024, 1024))`.
- Attach every picture at full size. One outside judge, given a folder instead, shrank the views to a 256 px sheet and its preference flipped.
- Make close-ups of small parts yourself; the judge may have no way to crop.

## 2. The judge prompt

Add this after the `verdict.json` form:

> For every gap you can point at, also add `"mark": {"picture": "<view>.png", "circle": [cx, cy, r]}`: a circle that tightly encloses the fault on that view's own picture, in pixels with the origin at the top-left. The words must still say where and what to fix without the picture.

## 3. Place the marks (main session, after reconcile)

With installed Blender:

```
blender -b model.blend --python snag_marks.py -- verdict_final.json cameras.json round_N/marked.blend
```

With `pip install bpy`:

```
python -I snag_marks.py -- model.blend verdict_final.json cameras.json round_N/marked.blend --snagtag <clone>/src
```

Use `verdict_final.json`, not the raw verdict, so gaps the measurements dropped are not marked. The script writes `marked.blend`, snagtag's own `marked.snags/snags.json`, and `marked_snags.json`, which lists the surface point under each circle's centre and whether the centre looks through an opening.

## 4. The builder

- Works from `marked.blend`. Before fixing a gap: `snagtag.find()`, `snagtag.get("S1", detail=True)`, `snagtag.show("S1")`, and `snagtag.show("S1", orbit=45)` to see the mark from the side.
- The fault is at the **centre dot** (stroke 2). `get()` prints only a stroke's first and last point, which for the circle is a point on its rim.
- When a snag says its centre looks through an opening, fill the opening and never move geometry seen only through it. The script only notices an opening when the ray meets the inside of a surface or nothing at all. A separate inner layer that faces the camera is not flagged, so check with `orbit` before moving anything.
- Close each fixed snag: `snagtag.update("S1", status="closed", message="what was done")`. Snags still open go into the next judge's prompt.
- Report per round: snags placed, closed and reopened.

## Does it help?

Not proven yet. We planted six faults in a finished character and gave one builder the judge's words and another the words plus marks, one round each, with two different judges:

| | Words only | Words and marks |
|---|---|---|
| Judge A: error left at a hole in the skirt | 3.83 mm | **1.44 mm** |
| Judge A: surface moved outside the faults | 0.41% | **0.13%** |
| Judge B: error left at the same hole | **0.27 mm** | 20.3 mm |
| Judge B: surface moved outside the faults | **0.13%** | 0.60% |

- In judge B's round the marks builder looked through the hole, took the inner skirt layer for the fault and pulled it out. The centre dot and the opening warning were added after that, and have not been through a new comparison.
- The bigger gap was the judges: they found three and two of the six planted faults. A mark cannot help with a fault nobody saw.

One run per arm, so treat it as a hint. Keep score in your own loops.

What each arm cost (builders were Opus 5.5 at default effort):

| | Words only | Words and marks |
|---|---|---|
| Judge A's round: time | 7.6 min | 9.3 min |
| Judge A's round: builder tokens | 165,548 | 161,732 |
| Judge B's round: time | 5.2 min | 7.6 min |
| Judge B's round: builder tokens | 139,482 | 152,457 |

Judge A was Opus 5.5 (44 s, 76,486 tokens) and judge B was Codex Astra 6.2 at low effort (30 s, 94,341 tokens in with 80,314 cached, 637 out). The marks builder was slower both times.

## Licence

Snagtag is a separate add-on by hurfy under GPL-3.0. It is called here as an installed tool, and none of its code is copied into this repository.
