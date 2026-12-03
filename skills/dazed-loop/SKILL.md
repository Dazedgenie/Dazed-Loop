---
name: dazed-loop
description: "Build a 3D character, body or prop in Blender to match a target sheet, with no generated mesh: ask the user for planner, builder and reviewer model, effort and run time, get or make the sheet, measure it, plan the build, build from the plan, then loop on overlay checks and a fresh judge. Use when the user asks for a 'dazed loop' or a model built to a picture and there is no image-to-3D generation to call on."
license: MIT
---

# dazed-loop

This is the **dazed loop**. It builds one model (a body, head, hair, hat, prop or whole character) by Blender Python script so that it matches a target sheet. Shape is checked by measurement before anyone judges looks.

**This is the loop for when nothing can be generated.** Use it only when there is no image-to-3D model to call on, locally or through an API. If you can generate a mesh, this is the wrong loop: a generated mesh gives you a 3D target and a different order of work. Do not mix generation steps into this one.

With no generated mesh there is no 3D target. The sheet is the only source of truth, and anything no view shows will be guessed. Most of this file exists to stop the guessing: measure the sheet, plan from the numbers, and ask for a missing view rather than invent it.

The order is fixed: ask, target, measure, plan (with a block-out), build from the plan, overlay and pose checks, judge, repeat, then save recipes.

## Before starting

- **Ask the user first, every time a loop starts, before any other work:**
  1. the planner's model and effort,
  2. the builder's model and effort,
  3. the reviewer's (judge's) model and effort,
  4. how long to run.
  Ask one question at a time, with a question tool if you have one, and offer their last choices for this kind of asset as the recommended option. Do not start on defaults or on what memory says they chose last time; wait for the answers. If they already gave all four in the request, use those and do not ask again; ask only for the ones missing. The usual split is a strong planner, a cheaper builder and a fairly strong judge (the judge is the quality gate), but the choice is theirs. If a model from a different family than the builder is available as judge, offer it: its verdict is more independent.
- Record the start time and stop at the time they gave. Report the models, efforts and time limit used in the hand-back.
- Subagents: this skill uses a planner (at the start and on a stall), a builder and a fresh judge each round, run on the models and efforts the user picked. If you cannot start subagents, say so before starting; the fresh judge is the part that matters most.
- Work in a `.model-loop/` folder (scratch, never committed; add it to `.gitignore`). Deliverables go to `models/<name>/` in the project unless the user names another place.
- **Project rules win.** Read the project's instruction file (`CLAUDE.md`, `AGENTS.md` or the like) and any memory you have for the user's standing rules: units, facing, skeleton, art style, budgets, folders. Where they differ from this file, they win.
- **Lessons book.** Keep a lessons file for the project (default `docs/loop-lessons.md`): one short entry per trap, with the kind of asset, the part, what went wrong, the fix, and how many times it has been seen. Read only the entries that match this asset's kind and parts, never the whole book. The lessons book and the recipe library are what make later loops better than early ones; when both are empty, tell the user to expect more rounds on this model.
- **Blender.** Use the installed Blender in background mode, or `pip install bpy` where there is none. On a machine with no display, render with Cycles on the CPU; Workbench and EEVEE need a display.
- **Free kit.** `kit/dazed_kit.py` beside this file holds tested building blocks that run in background mode on Blender 4.2 and newer (tested on 5.2.2), using only Blender's own features: hard-surface plates (`plate_stack`, `plate_from_faces`), hard edges by angle (`shade_by_angle`), crisp colour regions and baking (`paint_regions`, `unwrap`, `bake_colours`), mesh clean-up and quad remeshing (`repair`, `remesh_chain`), and rigging (`rigid_bind`, `weight_report`, `rigify_human`). Add its folder to `sys.path` in the build script and use it wherever a stage below names it. `kit/test_kit.py` checks it on the installed Blender. Blender 4.1 removed `use_auto_smooth`; a script that still sets it, even behind `hasattr`, leaves every hard corner shading smooth, so use `shade_by_angle` instead.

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
- **Mesh fingerprint.** Every build step hashes the vertex positions and face order of each object it must not change, before and after, and fails if a hash moves. Record the hashes in the round's report, so a later round can prove a fix to one part did not disturb another.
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

Write `overlay.py` once and reuse it unchanged so rounds compare like for like.

- Render the model orthographically from the front, side and back at exactly the target's pixel scale and position. Hide the arms in the side view when the sheet's side view cannot show them in pose.
- Lay each render half-transparent over the target. Colour the mismatch: blue where the model lies outside the drawing, orange where the drawing lies outside the model. Save `overlay.png`.
- Re-measure the model's silhouette at the same stations and write `overlay_report.md`: each view's overlap (intersection over union) and every station's error in centimetres, worst first.
- Look at `overlay.png` yourself. Fix the worst stations and rerun until shape passes: every station within 1 cm and each view at 97% overlap or better. Where the sheet's own views disagree, say so in the report instead of chasing both.
- **Pass marks are fixed before the first build.** The planner writes the shape marks (station error, overlap per view, any per-part marks, the triangle budget) and the done mark into `pass_marks.json` with the plan, shows them to the user, and records a hash of the file (and of the sheet and its measurements) in the plan. Every round checks the hash before scoring. No planner, builder or judge lowers a mark, drops a part, retraces the sheet or adds an exemption mid-run, even when the model cannot reach it: that is a stall to report, not a mark to move. Only the user changes a mark, and the change and their reason go in the plan and the next round's report.
- **Shading check.** Also render the four views with the project's shader (or a simple toon shader) on one plain light-grey material, and save `shading.png`. Any light band that makes a patch or blotch the sheet does not draw is a normals bug: fix it with the smooth-normals stage before the judge sees it.
- **Detail crops.** Render the face and one hand at 2x zoom from the front, and place them beside the matching crops of the sheet in `detail_crops.png`.
- **Texture check.** Render close-up crops of each textured area (patterned cloth, decals, the face, a few plates) beside the matching crops of the sheet in `texture_crops.png`, and render a UV checker pattern on the whole model in `uv_check.png` to show stretching and uneven density.
- **Pose test** (once the model is rigged). Pose it in four poses (a deep squat, both arms straight up, a strong twist at the waist, one leg raised high) and render each from the front and three-quarter view in `poses.png`. Then play three of the project's animations (a walk, a run and the biggest arm swing, such as a sword attack) and render four frames of each in `anim_frames.png`. Look for crumpling, clipping, plates passing through each other, stretched textures and parts left behind. Measure each pose against rest as well as looking at it: report the largest vertex move, any left/right bias, and the volume ratio at each bent joint. A ratio far below 1 is candy-wrapper collapse: fix the weights or the joint loops before the judge sees it.
- **Surface triage before fixes.** When a surface looks wrong, render it in unlit colour, clay, wireframe and material IDs before changing anything. A line that vanishes in clay is paint, not geometry; a gap that shows in clay cannot be painted over. Fix it in the stage that owns it.

Only a model that passes shape goes to the judge. Looks are not judged on a wrong shape.

## 5. The judge

A fresh subagent with no history each round, on the reviewer model and effort the user picked. Give it the four-view render (front, side, back, front three-quarter, fixed camera and light), the target, `overlay.png`, `overlay_report.md`, `shading.png`, `detail_crops.png`, `texture_crops.png`, `uv_check.png`, `poses.png` and `anim_frames.png` once they exist, the parts list with each part's pass test from `build_plan.md`, the previous round's render and verdict if any, and this:

> You are judging how close a 3D model is to its target sheet. Score:
> - **Shape (0-3):** silhouette and proportions in every view. Use the overlay and the station table; name the stations that are off and by how much.
> - **Build (0-3):** joints with loops that will bend, parts that lift off cleanly with whole surfaces under them, fitting rings and sockets present, triangle budget met, no holes or parts passing through each other. Check `poses.png` and `anim_frames.png` when given: any crumpling, clipping, plate passing through another, or part left behind is a gap. Hard-surface parts must be separate pieces with gaps to the frame, not one lofted skin with horizontal bands.
> - **Finish (0-3):** colour, painted texture and outline against the target and the project's look. Not plasticky, not noisy, not flat where the target is painted. Check `shading.png`: any blotch or patch in the light bands that the sheet does not draw is a gap. Colours must match the sheet's palette. Check `texture_crops.png` and `uv_check.png`: textures must be clean and as sharp as the sheet, with no stretching, blur next to sharp neighbours, or noise.
> - **Details (0-1):** everything small the target shows. Check `detail_crops.png`: the face's eyes, brows and facial hair read clearly at game size, fingers are separate, hair reads as clumps or curls and not as one mass, and patterned cloth is clean and not noisy.
> For every surface gap, say whether it is geometry or paint: a line that would vanish on a plain clay render is paint, and a gap that would still show in clay is geometry and cannot be painted over.
> Also check each part against its own pass test from the parts list, and say which parts pass and which fail.
> Give fractional scores, a total out of 10, and a complete list of gaps. Each gap must say where it is and what change would fix it. Do not soften it. If a previous verdict is given, stay consistent with it, and score lower if the model got worse. Judge only what you see in this round's pictures: do not carry a previous gap over without checking it is still there.

Tell the judge which station misses come from the sheet's own views disagreeing, so it doesn't keep asking for them.

**Round 1 only**, also give the judge the traps from the lessons book that match this kind of asset, as things to look for. Later judges get nothing from the lessons book, so they stay fresh.

**If the judge is an outside tool** (another vendor's model run from its own command line), put the round's pictures and the prompt in a new folder, then run it once per round with no history, read-only apart from a `verdict.md` it writes. Name the model explicitly on every run; never rely on the tool's default and never change the user's configuration for it. Report the model id with each verdict. If it reports a limit, tell the user what it said and use a subagent judge for that round.

## 6. Loop and exit

Address every gap, rerun the overlay check, judge again. Gaps that are about where vertices sit or values in the table go to the builder; gaps that are about how a part is built go to the planner first, which updates `build_plan.md` before the builder works on them. While the judge is looking at round N, the builder can already start round N+1 on the misses `overlay_report.md` names; it does not wait for the verdict to fix what the numbers already show.

**Every round, show the user a comparison picture**: the new round beside the round before it (round 1 beside the starting model, or the sheet when there is none), the same four views from the same cameras, each side labelled with its round, triangles and score. Save it as `round_N/compare.png` and show it with the round's score and one line on what changed.

- **Done:** score 8 or more, no category under half its maximum, and shape passes, all against the marks fixed at plan time. Work it out from the numbers in the verdict and the overlay report, not from a subagent's summary.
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
- Telemetry: tokens (total and new, split by planner, builder and judge), the planner's, builder's and judge's model and effort, the time limit set and the time used, rounds, how many times the planner was called, and how many pictures were generated.
- **Lessons.** For anything in this loop that cost a full round, caused a stall or was a false judge claim, add or update an entry in the lessons book (raise the count on an existing one rather than adding a twin). Say in the hand-back which lessons were used, which helped, and which were added.

## Credits

The judge's scoring rubric and the stall rules in sections 5 and 6 are adapted from [achimala/dream-loop](https://github.com/achimala/dream-loop), MIT License, Copyright (c) 2026 Anshu Chimala.
