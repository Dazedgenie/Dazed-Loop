---
name: dazed-loop
description: "Build a 3D character, body or prop in Blender to match a target sheet, with no generated mesh: ask the user for planner, builder and reviewer model, effort and run time, get or make the sheet, measure it, plan the build, build from the plan, then loop on overlay checks and a fresh judge. Use when the user asks for a 'dazed loop' or a model built to a picture and there is no image-to-3D generation to call on."
license: MIT
---

# dazed-loop

This is the **dazed loop**. It builds one model (a body, head, hair, hat, prop or whole character) by Blender Python script so that it matches a target sheet. Shape is checked by measurement before anyone judges looks.

**This is the loop for when nothing can be generated.** Use it only when there is no image-to-3D model to call on, locally or through an API. If you can generate a mesh, this is the wrong loop: a generated mesh gives you a 3D target and a different order of work. Do not mix generation steps into this one.

With no generated mesh there is no 3D target. The sheet is the only source of truth, and anything no view shows will be guessed. Most of this file exists to stop the guessing: measure the sheet, plan from the numbers, and ask for a missing view rather than invent it.

The order is fixed: ask, target, measure, plan (with a block-out and locked pass marks), build from the plan, the gate, looks measurements, judge, repeat, then save recipes.

## Before starting

- **Ask the user first, every time a loop starts, before any other work:**
  1. the planner's model and effort,
  2. the builder's model and effort,
  3. the reviewer's (judge's) model and effort,
  4. how long to run.
  Ask one question at a time, with a question tool if you have one, and offer their last choices for this kind of asset as the recommended option. Do not start on defaults or on what memory says they chose last time; wait for the answers. If they already gave all four in the request, use those and do not ask again; ask only for the ones missing. The usual split is a strong planner, a cheaper builder and a fairly strong judge (the judge is the quality gate), but the choice is theirs. If a model from a different family than the builder is available as judge, offer it: its verdict is more independent.
- Record the start time and stop at the time they gave. Report the models, efforts and time limit used in the hand-back.
- Subagents: this skill uses a planner (at the start and on a stall), a builder and a fresh judge each round, run on the models and efforts the user picked. If you cannot start subagents, say so before starting; the fresh judge is the part that matters most.
- **Keep the context lean.** Start every loop in a fresh thread, never in one that already did other work: a loop run in a reused thread re-reads all of that old history on every call, and in one measured run that was 92% of its tokens. The main session only orchestrates: it runs the gate, starts the judge, reports to the user and decides done or stall. All Blender work goes to the builder.
- **One builder for the whole loop.** Start the builder once and continue that same subagent each round, so it remembers its own earlier rounds. Each round it gets only the new gate card, `gate_overlay.png` and the judge's final verdict, not the whole history again.
- **Carry over the last two runs.** At the start, give the planner and builder the `run_summary.md` of the last two finished loops for the same kind of asset (character, building, prop) from `models/run-summaries/`, along with the matching lessons and recipes. Never pass a past run's transcript.
- Work in a `.model-loop/` folder (scratch, never committed; add it to `.gitignore`). Deliverables go to `models/<name>/` in the project unless the user names another place.
- **Project rules win.** Read the project's instruction file (`CLAUDE.md`, `AGENTS.md` or the like) and any memory you have for the user's standing rules: units, facing, skeleton, art style, budgets, folders. Where they differ from this file, they win.
- **Lessons book.** Keep a lessons file for the project (default `docs/loop-lessons.md`): one short entry per trap, with the kind of asset, the part, what went wrong, the fix, and how many times it has been seen. Read only the entries that match this asset's kind and parts, never the whole book. The lessons book and the recipe library are what make later loops better than early ones; when both are empty, tell the user to expect more rounds on this model.
- **Blender.** Use the installed Blender in background mode, or `pip install bpy` where there is none. On a machine with no display, render with Cycles on the CPU; Workbench and EEVEE need a display.
- **Free kit.** `kit/dazed_kit.py` beside this file holds tested building blocks that run in background mode on Blender 4.2 and newer (tested on 5.2.2), using only Blender's own features: hard-surface plates (`plate_stack`, `plate_from_faces`), hard edges by angle (`shade_by_angle`), crisp colour regions and baking (`paint_regions`, `unwrap`, `bake_colours`), mesh clean-up and quad remeshing (`repair`, `remesh_chain`, which merges seam-split vertices first and finishes with `flow_smooth` to straighten QuadriFlow's edge lines; pass `smooth=False` to skip it), and rigging (`rigid_bind`, `weight_report`, `rigify_human`). For rounds and cameras: wrap each round's build in `with kit.round_step(OUT, N, rationale=...)`, which saves `round_N/model.blend`, exports `round_N/model.glb`, renders four quick previews and logs the round in `rounds.jsonl` (triangles and a fingerprint per mesh), all only if the build succeeds; a failed round publishes nothing, leaves the last good round alone and logs the error, and a round number already used is refused. Inside a round, wrap each separate edit in `with kit.edit_step("cut the keyhole", lock)`: it prints one line saying whether the mesh is still closed and how its triangles, volume and size moved, and if the edit opened holes, flipped faces, emptied a mesh or touched a part it was not given, it puts every mesh back and raises with the reason and a point near the fault. Read that line before the next edit; do not render to find out. Use `allow="open"` where open edges are meant (cloth), and look objects up again by name after an undo. Before rendering a crop, pose or judge view, check the camera with `kit.frame_report(objects, cam)` (pixel box, coverage, cropped edges, no render) or set it with `kit.fit_camera(objects, cam, fill=0.8)`, so no render is spent on a cut-off part. Add its folder to `sys.path` in the build script and use it wherever a stage below names it. `kit/test_kit.py` checks it on the installed Blender. Blender 4.1 removed `use_auto_smooth`; a script that still sets it, even behind `hasattr`, leaves every hard corner shading smooth, so use `shade_by_angle` instead.
- **The gate.** `gate/` beside this file holds the scripts that decide pass or fail from measurements: `dazed_gate.py` (which runs `dazed_topology.py` and `dazed_deform.py`), `dazed_looks.py`, `dazed_reconcile.py` and `dazed_card.py`. They need no Blender: `pip install numpy pillow pygltflib trimesh scipy`. `gate/README.md` documents every check and config field, and `gate/tests/` checks the scripts on your machine. Nobody edits them during a loop.

## 1. The target

The target is one flat orthographic sheet: front, side and back of the model at the same scale on a plain background, in A-pose for a figure (arms 45 degrees out, palms down, feet flat).

- If the user supplied a sheet, use it. Save it as `.model-loop/target.png`.
- If not, make one with the image generation tool you have (see "Pictures from an image generator" below). Show the user the picture and get their OK before building on it.
- If you have no image tool, or it fails twice, hand the user the prompts plus every reference they name, and stop until the picture comes back. Never fall back to a paid image tool or an API key without their say.
- **Every view must show what only it can show.** A side view of a U-shaped building must show the depth of the wings; a back view must show the back of a coat. Check this before measuring, and ask for a better view rather than build on one that hides something.
- Look the sheet over before using it and list where its views disagree. For a pose or a width (an arm down in the side view, toes in the back view, a width the back does not share), the front view decides; tell the user in one line what you are ignoring. For a count or a feature (chimneys, windows, buttons, straps), fix the sheet with a new picture rather than build around it: a disagreement left in the sheet comes back every round as a gap nobody can close.

### Pictures from an image generator

Used for the target sheet, for a view the sheet lacks, and for painted textures.

1. Give the generator every reference picture the prompt names. A prompt that describes a reference instead of attaching it drifts.
2. One run per picture. Describe an orthographic model sheet: views in a row at one scale on one ground line, plain background, flat even light, no cast shadows, no text, no grid, clear gaps between the views. Four views (front, right, back, left) beat three unless one side mirrors the other.
3. A turnaround's side view will not hold an A-pose arm. Ask for the side view as its own picture with the arm described, or accept a hanging arm and use that view only for depths.
4. Keep a batch small (10 pictures or fewer), and stop if the tool reports a limit; tell the user what it said.
5. Look at every picture before using it, and show the user the ones you will build on.

## 2. Measure the drawing (before any modelling)

Write `measure.py` (Pillow and numpy, no Blender). It reads the target and writes `measurements.json` and `measure_lines.png`.

- **Clean each view first.** Strip guide lines, labels and ground lines, keep only the largest connected shape per view and fill its holes. Stray marks left in a view become false stations.
- **One shared scale.** Check that the model's height agrees across the views. If a view was drawn larger or smaller, rescale it to the front view before measuring and record the factor; never measure views at different scales.
- **Name the side view by what it shows.** A profile that faces screen-left is the **left** view. Record which side it is in `measurements.json`, so nothing one-sided (a sword, a pouch, a chimney) is built mirrored.
- **Scale.** Find the ground line and the top of the model in the front view. That distance is the stated height. If no height is stated, ask; an adult human figure defaults to 175 cm. Record centimetres per pixel and each view's centre line.
- **Outline.** Separate the figure from the background to get each view's silhouette. Measure to the OUTER edge of the ink line everywhere.
- **Level stations.** Horizontal lines at every 2.5% of the height, plus one at each landmark: crown, widest head, chin, neck base, shoulder top, armpit, chest, waist, hip, crotch, hem, knee, widest calf, ankle. At each, record from the front view the left and right edge of every part the line crosses, and from the side view the front and back edge. Width and depth give that station's cross-section.
- **Limb stations.** For an arm (or anything not upright), lines square to its own axis from joint to tip at every 5% of its length, plus armpit, elbow, wrist, knuckles and thumb root. Thickness from the front view; depth from whichever view shows it side on.
- **Hands, feet, small parts.** Length, widths and heights from the two views that show them.
- **Clothes are measured on their own.** A coat, skirt or cape gets its own silhouette and its own stations, taken from the garment's outline in each view, not the body's. Where a garment hangs free of the body (a coat below the chest, a hem, a cape), record that it hangs straight and how far it stands off the body. Write these to a separate `garments` block in `measurements.json`.
- **Detail sheet.** If there is a detail sheet (head, hands, hat, hair, swatches), measure it too. Record for the hair the outline in each view and roughly how many clumps or curls it has, and save each texture swatch (brocade, lace and so on) as its own cropped image in `.model-loop/swatches/`.
- **Palette.** Sample the sheet's main colours (skin, each cloth, hair, metal) away from the ink lines and shading, and write them to `palette.json`.
- Draw every station on a copy of the sheet (`measure_lines.png`) and look at it. A station that lands on the wrong part is a measuring bug: fix it now.
- **Show the user `measure_lines.png`** once it is right, with one line on any views you are ignoring. Keep building while they look.

A prop gets the same treatment with stations along its long axis.

## 2b. Plan the build

A planner subagent, on the model and effort the user picked, makes the hard decisions once so the builder only has to follow them. Give it the target, the detail sheet if any, `measurements.json`, `measure_lines.png`, `palette.json`, the swatches, this file's house rules and build stages, the project's Blender helper kit if it has one, and the recipe library.

The planner works in this order:

1. **Check the lessons book and the recipe library.** Give the planner the lessons that match this kind of asset; the plan names each lesson it plans around under Risks. For each part, look for a recipe that fits (see "Recipe library" below). A fitting recipe with a good score is reused as written, with only its numbers changed; the plan names the recipe it uses.
2. **Pick a route per part.** Decide part by part, not for the whole model, whether each part is **organic** (bodies, faces, cloth, hair, cables: built from station rings and the detail stages) or **hard-surface** (armour plates, weapons, buckles, buttons, boot soles, frames, pistons: built by the hard-surface route). Most models mix both. Where a part could reasonably go either way, ask the user before planning it.
3. **List hidden views.** Name every part or area the sheet does not show clearly (inner thighs, under a coat flap, the top of a hat, behind a pauldron, the soles), and the top-down shape of anything that is not round in plan (a building, a ship, a wide hat). For each, get a close-up or extra view (see "Pictures from an image generator"), and plan from that picture rather than letting the builder guess. Keep these in `.model-loop/extra_views/` and list them in the plan.
4. **Block out.** Build a rough version of the whole model from simple boxes, cylinders and blocks, one per planned part at its planned size and place, and run it through the overlay check. If the big shapes are off at this stage, fix the plan now. The block-out must reach 90% overlap in every view before the full plan is written.
5. **Write `build_plan.md`.** It covers:

- **Parts list.** Every object with its name, its route (organic or hard-surface), the recipe it uses if any, what it is built from (station rings, plates, a kit piece, clumps, cards) and its triangle budget; the budgets add up to the model's total.
- **Pass test per part.** For each part, what "done" looks like in checkable terms: its overlap in each view, the station errors allowed, the features it must show (a gap to the frame, a crease, a decal, a clump count). The judge scores each part against its own test.
- **Method per part.** How each part is built, in steps the builder can follow without judgement: which stations or `garments` stations it uses, where it hangs free of the body, and which kit functions to call.
- **Hair and feathers.** The number of clumps, and for each its root on the skull, direction, length, taper and curl, laid out so each view's outline matches the sheet; feather cards the same way.
- **Creases and edges.** Where hard edges stay after the smooth-normals stage (collars, cuffs, hems, boot tops) and where edge loops go.
- **Textures.** Which swatch goes on which part and at what scale, what the face decal holds, what the decal sheet holds for hard-surface parts (numbers, panel lines, bolts, warning marks), which parts glow, and the palette colour of every material. Colour is assigned per part or per decal, never by height band.
- **Rig.** The skeleton the model is rigged to (see the house rules), which bones each part follows, and which parts are rigid (attached whole to one bone) and which bend (weighted).
- **Risks.** The parts most likely to go wrong and what the overlay or judge should check on them first.

Read the plan before building. If it breaks a house rule or skips a part on the sheet, send it back to the planner once with the problem named. The builder follows the plan; if the plan cannot be followed as written, the builder notes why in the round log and the planner fixes the plan, rather than the builder improvising.

## 3. Build from the numbers

The builder, on the model and effort the user picked, writes the build script from `build_plan.md`. For organic parts the script reads `measurements.json` and places a ring at each station sized by the table; hard-surface parts follow the hard-surface route below. Nothing is shaped by eye. If the model is wrong at a station, correct the table or the code that reads it, never a hand nudge in the mesh.

House rules for every model. These are defaults for a stylised, toon-shaded game character; the project's own rules replace any of them.

- Blender Python only, rerunnable from nothing. Use the project's helper kit where a piece already exists.
- 1 unit = 1 m, feet or base at the origin, Z up. Check which way the game or engine expects the model to face before export.
- Parts that will be swapped are separate named objects, and what is under them is whole.
- For a character with swappable heads: the body ends in a flat round neck ring of 16 vertices with an empty `Socket_Neck` at its centre; heads start with the same ring. Heads share one skull above the brow so hair fits them all. Other fitting points are empties: `Socket_HatBand`, `Socket_Face`, `Socket_Chin`.
- Edge loops at every joint (three or more) and where clothing ends on skin.
- A triangle budget stated up front (base body 8-12k, dressed character up to 30k, unless the project says otherwise). The budget is a ceiling, not a target: do not spend triangles to reach it, and do not thin fingers, ears or other narrow parts to get under it.
- **Mesh fingerprint.** Every build step hashes the vertex positions and face order of each object it must not change, before and after, and fails if a hash moves. Use `kit.fingerprint(ob)`. Record the hashes in the round's report, so a later round can prove a fix to one part did not disturb another.
- Closed surfaces, no inside-out faces, nothing loose, nothing passing through itself.
- Textures are plain base colour; outline and banded shading belong to the shader, not the texture.
- **UVs.** Every part is unwrapped with even texture density across the model (no part much blurrier or sharper than its neighbours), seams placed where the sheet draws a line or where they will not be seen, and no stretched or overlapping islands except mirrored halves.
- **Rigged to the project's skeleton.** Characters are rigged to the skeleton the project's animations were made for. If the project does not say which, ask the user. Use the same bone names and rest pose, and place the joints where that skeleton expects them, so its animations play without retargeting. Rigid parts are parented whole to one bone (`rigid_bind`); only organic parts are weighted. After any automatic weighting, run `weight_report` and treat any unweighted vertex as a failed bind: Blender's automatic weights skip separate pieces and tiny meshes with only a warning.

### Build stages for detail (organic parts)

A toon shader's light bands show every bump in a mesh, and in a stylised look smooth, large shapes with painted detail are what read as quality. So detail comes from these stages, not from extra lumps in the geometry.

1. **Clothes from their own outline.** Build each garment from its `garments` stations. Use the body only to check nothing passes through; never shrinkwrap or fit a garment onto the body, or it will pinch at the waist and hunch where the drawing hangs straight.
2. **Smooth normals.** After the shape is built, make a smoothed copy of each object (a few levels of Smooth/Corrective Smooth, or a simple proxy) and copy its normals onto the real mesh with a Data Transfer modifier (custom normals, face-corner data), then apply it. Hard edges are kept only where the sheet draws a crease line (collars, cuffs, hems, boot tops).
3. **Hair as clumps, feathers as cards.** Build hair from tapered, curved tube clumps (about 15-30 for long curly hair, to match the clump count from the detail sheet), placed so each view's outline matches the sheet. Never one solid mass. Feathers and plumes are a few curved, tapered cards with a painted texture. Clumps overlap but are each closed and whole.
4. **Face painted on.** Eyes, brows, moustache, beard edges and mouth are a painted decal texture taken from the head view of the detail sheet (or a generated picture), projected from the front. Only what changes the silhouette is geometry: nose, ears, chin, cheekbones.
5. **Tiling textures from swatches.** Patterned cloth (brocade, lace, embroidery) uses the cropped swatches as clean repeating textures on the UVs, scaled to the size the sheet shows. Do not project view images onto patterned cloth; it comes out noisy.
6. **Palette check.** Base colours come from `palette.json`. After a render, sample the same regions and fix any colour off by more than a small amount (a brown coat must not come out near-black).

### Hard-surface route

For rigid parts: armour plates, mech panels, weapons, buckles, boot soles, frames and pistons. Lofting these through station rings gives a solid striped tube; build them as separate pieces instead.

1. **One object per piece.** Each plate, panel or rigid part is its own named object, as the planner's parts list sets out.
2. **Plates from two outlines.** Trace the piece's outline in the front view and extrude it through its depth, trace its outline in the side view and extrude that across, and keep only where the two overlap (a boolean intersect). Then add a bevel (two or three segments) so the edges catch the light, and apply it. For a plate that follows a body surface, copy those faces into their own plate with `plate_from_faces` (it insets the edge, lifts the plate by its layer and adds thickness, bevel and hardened normals); for a traced plate, `plate_stack` does the same on a thin patch.
3. **Frame underneath.** The mechanical frame (struts, pistons, cables, joint discs) is built from cylinders, discs and boxes, in the frame colour.
4. **Real gaps.** Plates sit off the frame and off each other by the gap the sheet shows, so the dark frame reads between them. Never merge plates into one skin. Where plates overlap like shingles (pauldrons, thighs, shins, feet), plan each as several stacked pieces from the start, each a layer above the one it covers.
5. **Sharp shading.** Hard-surface parts keep flat faces and sharp edges: `shade_by_angle` (about 30 degrees) and weighted normals (Weighted Normal modifier, Keep Sharp) instead of the smooth-normals stage. The kit's plates already have both.
6. **Details as decals.** Numbers, panel lines, bolts, warning stripes and markings go on as a decal texture, not geometry. Lights, eyes and glowing strips get an emissive material in the sheet's colour.
7. **Colour by part.** Each piece takes its colour from `palette.json` as a whole; two-colour plates use a decal or a material split along a line the sheet draws.

On organic parts too, a colour boundary the sheet draws sharp (a white chest, dark socks, eye whites) is an edge loop in the mesh with one colour each side (`paint_regions`), not a soft line in a texture. Bake it with `bake_colours` only when the game needs a texture; it bakes at twice the size and scales down, so the edge stays crisp.

## 4. Overlay check (every round, before the judge)

Write `overlay.py` once and reuse it unchanged so rounds compare like for like. It makes the pictures; the pass or fail decision belongs to the gate below, not to `overlay.py` or the builder.

### The gate (deterministic, outside the builder)

`gate/dazed_gate.py` reads the exported `.glb`, the target sheet and `gate_config.json`, and writes `gate_report.json`, `gate_card.md`, `gate_overlay.png` and `gate_parts.png`. It runs in about a second. Exit 0 means every gate passed, 1 means a gate failed, 2 means the lock is missing or broken (nothing was locked, `locked_hash` was removed, or the config, the sheet, `looks_config.json`, `reconcile.json`, `palette.json` or a gate script changed after the lock).

- **Four separate criteria.** Done is four boxes that each pass on their own; a great score in one never makes up for a fail in another, and the user's eye is the last word. **Silhouette:** overlap per view and per part, height, feet on the ground, centring. **Topology** (`dazed_topology.py`, run by the gate): triangle budget, closed mesh, winding, loose parts, non-manifold edges, slivers, poles, loops across each bending joint, and UVs (outside 0..1, flipped, folded, stretched). **Deformation** (`dazed_deform.py`, run by the gate): the rig posed through the config's test poses and every clip in the `.glb`; edge strain, volume round each joint, flipped faces, clipping into the body, armour lifting off or sinking in, stray weights. **Looks:** the judge plus measured colour. The gate report has a `criteria` block; show all four boxes each round.
- **Per-part crops.** A whole-view score flattens out while a small part stays wrong: one character scored 94-95% per view while its hands scored 64-78%. So the gate also scores each part in its own box against the same box cut from the sheet: head, torso, each arm, each hand, each leg, feet, and any prop part the plan names (a handle, a blade). Rigged parts are found by their dominant bone; unrigged ones by a height band in `gate_config.json`. Each part has its own pass mark (85% by default). `gate_parts.png` shows every crop with failing parts in red; tell the builder to work on the lowest-scoring part first.
- **Who runs it:** the loop's main session, after each build, never the builder subagent.
- **The config is set once.** The planner writes `gate_config.json` with `build_plan.md`: budgets, height, overlap per view, a `topology` block with the bending joints, a `deform` block with the required bones, joints, test poses and clips, and any views the sheet itself gets wrong, with the reason. Start from `gate/example_character.json`, and from `gate/example_base_body.json` for a humanoid rig, changing the bone names to your skeleton's. An unrigged prop writes `"deform": {"none": "<why>"}`. The gate refuses to lock a config without both blocks. Run the block-out with `--calibrate` and check the test poses once by eye in `deform_poses.png`: a wrong hinge sign bends a knee forwards and measures as broken. Calibrate the overlap, topology and deformation numbers to what a good model of this kind reaches, not to an ideal. The config also holds the judge's done marks: `"done": {"total_min": 8.0, "total_max": 10, "category_min_frac": 0.5}`. Show the config to the user with the plan, then the main session runs `python gate/dazed_gate.py --lock gate_config.json SHEET.png` and reports the printed lock hash with the plan. Never write `locked_hash` by hand.
- **Only the user changes a pass mark.** No planner, builder or judge lowers an overlap, part, topology, deformation or done mark, drops a part, raises the budget, redraws or recrops the sheet, edits `looks_config.json`, `reconcile.json`, `palette.json` or the gate scripts, or adds an exemption mid-run, even when the model cannot reach the mark: a mark the model cannot reach is a stall to show the user, not a mark to move. A change needs their OK, then `--lock gate_config.json SHEET.png --relock --approved-by "<their answer, quoted or linked>" --reason "..."`; a second lock without them is refused, and every relock is logged in `gate_lock_log.jsonl`. Never hand-edit `locked_hash`, `gate_lock.json` or the log, and never give a subagent the power to rerun `--lock`.
- A failed gate goes straight back to the builder with `gate_card.md`: every failure with its value, mark, gap, part and a hint, plus near misses. Give the card, not `gate_report.json`. From round 2 run `python gate/dazed_card.py OUT/gate_report.json --prev PREV_OUT/gate_report.json` so it also lists what broke since last round. A failed gate never goes to the judge, and it does not count as a judged round.

### Looks measurements (every round, after the gate)

Anything a script can measure is measured, never judged. After the gate passes, the main session runs `gate/dazed_looks.py` on the same `.glb`, with `looks_config.json` (the planner writes it with `gate_config.json`: the views, `palette.json`, and which palette colours are one region), `--gate-report` and `--prev` the last round's looks folder. It writes `looks_report.json` (colour regions per palette class, the measured colour score out of 2, and how much each view and gate part changed since the last round), `colour_regions.png`, `flat_colour.png`, `grey_noshadow.png` and `changes.png`. Give `colour_regions.png` to the builder with the gate card as part of the fix list.

### Pictures for the builder and the judge

- Render the model orthographically from the front, side and back at exactly the target's pixel scale and position. Hide the arms in the side view when the sheet's side view cannot show them in pose.
- Lay each render half-transparent over the target. Colour the mismatch: blue where the model lies outside the drawing, orange where the drawing lies outside the model. Save `overlay.png`.
- Re-measure the model's silhouette at the same stations and write `overlay_report.md`: each view's overlap (intersection over union) and every station's error in centimetres, worst first.
- Look at `overlay.png` yourself to find what to fix. Shape passes only when the gate says so. Where the sheet's own views disagree, that goes in `gate_config.json` at plan time, not in a round report.
- **Shading check.** The judge's form picture is `grey_noshadow.png` from `dazed_looks.py`: the mesh's own normals lit from the viewer, with no cast shadows, so a shadow can't be judged as a shape. Also render the four views with the project's shader (or a simple toon shader) on one plain light-grey material, with shadows off, and save `shading.png`. Any light band that makes a patch or blotch the sheet does not draw is a normals bug: fix it with the smooth-normals stage before the judge sees it.
- **Detail crops.** Render the face and one hand at 2x zoom from the front, and place them beside the matching crops of the sheet in `detail_crops.png`.
- **Texture check.** Render close-up crops of each textured area (patterned cloth, decals, the face, a few plates) beside the matching crops of the sheet in `texture_crops.png`, and render a UV checker pattern on the whole model in `uv_check.png` to show stretching and uneven density.
- **Pose test** (once the model is rigged). The deformation numbers come from the gate. For the judge's eyes, pose it in four poses (a deep squat, both arms straight up, a strong twist at the waist, one leg raised high) and render each from the front and three-quarter view in `poses.png`. Then play three of the project's animations (a walk, a run and the biggest arm swing, such as a sword attack) and render four frames of each in `anim_frames.png`. Give the builder `deform_poses.png` from the gate (red stretch, magenta clipping, yellow pieces lifted or sunk) with the gate card. A joint volume far below 1 is a pinch or candy-wrapper collapse; when that joint has enough loops (`topo_joint_loops_<bone>`), the weights are the cause, so fix the weights first.
- **Surface triage before fixes.** When a surface looks wrong, render it in unlit colour, clay, wireframe and material IDs before changing anything. A line that vanishes in clay is paint, not geometry; a gap that shows in clay cannot be painted over. Fix it in the stage that owns it.

Only a model that passes every gate goes to the judge. Looks are not judged on a wrong shape, and the judge does not re-measure what the gate measured.

## 5. The judge

A fresh subagent with no history each round, on the reviewer model and effort the user picked. Give it the four-view render (front, side, back, front three-quarter, fixed camera and light), the target, `gate_report.json` and `looks_report.json` as settled facts, `grey_noshadow.png`, `flat_colour.png`, `changes.png`, `shading.png`, `detail_crops.png`, `texture_crops.png`, `uv_check.png`, `poses.png` and `anim_frames.png` once they exist, the parts list with each part's pass test from `build_plan.md`, the previous round's render and verdict if any, and this:

> You are judging how close a 3D model is to its target sheet.
> The model has already passed a measured gate: silhouette overlap, size, triangle budget, closed mesh and bend poses. Those numbers are in `gate_report.json`; do not re-measure or re-score them. Score only what needs eyes.
> - **Build flags (not scored):** in `poses.png` and `anim_frames.png`, any clipping, plate passing through another, or part left behind; hard-surface parts that are one lofted skin instead of separate pieces with gaps. Each flag is a gap.
> Score five categories, each against its anchors (0 = missing or wrong, half = present but rough, full = reads like the sheet at game size). Use steps of 0.25.
> - **Form in grey (0-2.5), from `grey_noshadow.png` only (it has no cast shadows; a dark patch there is the surface turning away, not a shadow):** the shapes inside the outline. Muscle and fat masses where the sheet draws them, joints that flow (shoulders into the back, hips into the thighs, knees, ankles, tail or cape roots), no shelves, steps, boxy caps, rings or lumps the sheet does not draw. 0: parts read as separate primitives. Half: one mass, but two or more breaks are visible. Full: no breaks.
> - **Colour regions are measured** (`looks_report.json`, `colour_regions.png`): do not score them. Soft or hard region edges and brush strokes go under paint finish.
> - **Paint finish (0-1.5):** clean, sharp texture with the sheet's painted strokes (fur direction, cloth folds, wood grain only where drawn). No islands, blotches, stretching, noise, baked light, or flat fields where the sheet is painted. Check `texture_crops.png` and `uv_check.png`.
> - **Face (0-1.5), from `detail_crops.png`:** one clear eye per side with iris, pupil and catchlight; brows, nose, mouth and facial hair read at game size and match the sheet's expression.
> - **Hands and feet (0-1.5), from `detail_crops.png`:** separate fingers or toes in the sheet's count, thumb, claws or nails, wrist and ankle blending into the limb.
> - **Appeal (0-1):** whole model against the whole sheet at game size: proportions, pose, character. Score last.
> Hair, feathers, patterned cloth and plates count under the category they affect (form, colour, or finish).
> For every surface gap, say whether it is geometry or paint: a line that would vanish on a plain clay render is paint, and a gap that would still show in clay is geometry and cannot be painted over.
> Also check each part against its own pass test from the parts list, and say which parts pass and which fail.
> If a previous verdict is given, first go through each of its gaps and write `fixed` or `still there`, naming the view or crop you checked in this round's pictures. A gap you did not check this round is not carried over. `changes.png` shows what changed since the last round: look there before writing `still there` or saying nothing changed.
> Give each category's score with one line on why, and a complete list of gaps. Each gap must say where it is and what change would fix it. Do not soften it. If a previous verdict is given, stay consistent with it, and score lower if the model got worse. Judge only what you see in this round's pictures.
> Write `verdict.json` in the form `gate/README.md` gives: previous gaps with status, `changed_since_previous`, the five judged scores (`form`, `finish`, `face`, `paws` for hands and feet, `appeal`), parts, and gaps each with `part` from the gate's part names, `view` and `kind` (outline, form, colour, paint, face, paws or other). Measurements overrule it where they disagree.

The five judged categories add up to 8. The measured colour score out of 2 makes the total out of 10.

After the judge, the main session runs `gate/dazed_reconcile.py` on `verdict.json`, `gate_report.json`, `looks_report.json` and the last round's `verdict.json`. It overrules "nothing changed" and "fixed" claims that the measured change contradicts, drops outline gaps on parts whose gate crops pass and colour gaps where colours measure as matching, and puts in the measured colour score. Its `verdict_final.md` is what the builder gets and what the user sees. Report how many claims it overruled each round. For a `changed_still_there` flag, send one narrow look (that crop, that question). For a `repeat_suspected` flag, rerun the judge fresh before acting.

**Marks on the model (optional).** When the `judge-snag-marks` skill and the snagtag Blender add-on are both available, follow that skill here: the judge circles each gap on its pictures, and the circles go onto the model as snags the builder can look at from any side and close. Without them, the words alone are the handoff.

Use the cheapest judge that answers the question. A round that only fixed gate failures goes back through the gate, not the judge. When the builder needs eyes on one thing (a seam, a colour), it may ask for a narrow look: one crop and one question, at low effort, instead of a full judge run. Scale pictures for the judge to 1024 pixels on the long edge.

**Round 1 only**, also give the judge the traps from the lessons book that match this kind of asset, as things to look for. Later judges get nothing from the lessons book, so they stay fresh.

**If the judge is an outside tool** (another vendor's model run from its own command line), put the round's pictures and the prompt in a new folder, then run it once per round with no history, read-only apart from a `verdict.md` it writes. Name the model explicitly on every run; never rely on the tool's default and never change the user's configuration for it. Report the model id with each verdict. If it reports a limit, tell the user what it said and use a subagent judge for that round.

## 6. Loop and exit

Address every gap, rerun the gate and the overlay check, judge again. Gaps that are about where vertices sit or values in the table go to the builder; gaps that are about how a part is built go to the planner first, which updates `build_plan.md` before the builder works on them. While the judge is looking at round N, the builder can already start round N+1 on the near misses `gate_card.md` names; it does not wait for the verdict to fix what the numbers already show.

**Every round, show the user a comparison picture**: the new round beside the round before it (round 1 beside the starting model, or the sheet when there is none), the same four views from the same cameras, each side labelled with its round, triangles and score. Save it as `round_N/compare.png` and show it with the round's score, the four boxes, the lock hash and lock count from `gate_report.json` (name any change from the hash reported with the plan), and one line on what changed.

- **Done:** silhouette, topology, deformation and looks each pass on their own: the first three from the gate's `criteria`, looks when the total in `verdict_final.json` (the judged categories plus the measured colour score) is 8 out of 10 or more with no category under half its maximum. The main session decides this with `python gate/dazed_gate.py --done gate_config.json SHEET.png round_N/verdict_final.json OUT/gate_report.json`, which prints all four boxes, not from the builder's summary or the raw verdict. Exit 0 means "show the user the four boxes": their yes is the last word, and a model they reject is not done whatever the numbers say. A gap marked `contested` does not count toward a stall until a narrow look confirms it.
- **Stall approaching:** the best score has not risen a full point in two rounds, or the judge names the same gap twice running. Stop tweaking and send that part back to the planner with the judge's verdicts, the last two rounds' renders and `overlay_report.md`. The planner rethinks how the part is built (not where its vertices are) and rewrites its section of `build_plan.md`; the builder then rebuilds that part from the new plan. Give both the lessons that match that part. At this first stall, also ask the user whether to raise the builder's model or effort, rather than waiting for a third flat round.
- **Stalled:** the planner's rethink did not raise the score. Stop and show the user.
- **Time up:** stop at the time limit the user gave and show them what there is. Do not cut quality to finish inside it.

### Recipe library

Every solved part makes the next model easier. Recipes live in a folder in the project (default `model-recipes/`), one Markdown file per recipe (for example `curly-hair-clump.md`, `hanging-coat-skirt.md`, `rigid-plate-over-frame.md`, `shin-plate-with-piston.md`), plus a `README.md` index listing each recipe with one line on what it is for and its best score.

- **When to save.** At the end of a loop, save a recipe for each part that passed its own pass test and that no existing recipe covers, or that beat an existing recipe's score. Ask the user before saving, listing the parts, since the library is committed to the project.
- **What a recipe holds.** What the part is and its route (organic or hard-surface); the steps and kit functions that built it; the settings that mattered (station spacing, clump count, bevel width, gap size, normals method); any extra views it needed; its pass test; the model it came from, the judge's score for it and the round it passed; and what went wrong before it worked.
- **Updating.** When a reused recipe needed changes to pass, update the recipe and note the change with the model's name. A recipe that failed when reused gets a line saying where and why.

## 7. Hand back

One reply, leading with the result, with the pictures shown or attached:

- The final four-view sheet and the last `overlay.png`.
- The `.glb`, the `.blend`, the build scripts, `measurements.json` and `fit.md` (height, triangles per object, neck ring position and radius, every socket's position, head width, depth and height).
- Each round's score and what changed, and what still does not match.
- `build_plan.md` as it stood at the end, with a line on each time the planner changed it.
- `poses.png`, `anim_frames.png` and `texture_crops.png` from the last round.
- Which recipes the plan reused, and which recipes were added or updated (or are waiting on the user's OK).
- **Run summary.** Write `run_summary.md`, one page at most, to `models/run-summaries/<YYYY-MM-DD>-<name>.md`: the asset and its kind, the route and recipes used, the settings that worked (budget, texture size, rig, gate marks), what cost a round and how it was fixed, the judge's last gaps, and the final gate numbers and score. The next two loops of the same kind start from it.
- Telemetry: tokens (total and new, split by planner, builder and judge, with judge tokens per run, never summed across models), gate runs and how many failed, the lock hash and how many relocks the user approved, how many judge claims the measurements overruled, the planner's, builder's and judge's model and effort, the time limit set and the time used, rounds, how many times the planner was called, and how many pictures were generated.
- **Lessons.** For anything in this loop that cost a full round, caused a stall or was a false judge claim, add or update an entry in the lessons book (raise the count on an existing one rather than adding a twin). Say in the hand-back which lessons were used, which helped, and which were added.

## Credits

The stall rules in section 6, and the scored fresh-judge round the rubric in section 5 grew from, are adapted from [achimala/dream-loop](https://github.com/achimala/dream-loop), MIT License, Copyright (c) 2026 Anshu Chimala.

The mesh fingerprint, the bend test and the surface triage rule are ideas from [raydeStar/reference-asset-compiler](https://github.com/raydeStar/reference-asset-compiler), MIT License, Copyright (c) 2026 Ayric.
