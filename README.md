# Dazed Loop

An agent skill that builds a 3D model in Blender to match a drawn model sheet, by measuring the sheet first and checking the model against those measurements every round.

It is for people who **cannot generate a mesh**: no image-to-3D model on your machine and none through an API. Everything is built by Blender Python script from the sheet's numbers.

![Giant crab: the approved front drawing, the model at round 9, and the model at round 20](examples/giant-crab.jpg)

*The giant crab. Top: the approved drawing. Middle: the model at round 9. Bottom: the model at round 20.*

## What it has made

Everything in this section was built by script with this loop. No mesh was generated, and only the realistic man starts from an existing body.

This page shows the highlights. **[The full gallery](examples/README.md)** has more test objects, the weaker results included, and **[the telemetry](examples/telemetry.md)** has each run's time, tokens, gate results and scores, round by round.

### Treasure chests: four sets of models, one hour each

One drawing, four separate runs, each with a different planner and builder. A hard-surface prop like this suits the loop best.

![The chest's target sheet, then four finished chests from the front, close up on the lock, and from the back](examples/chests.jpg)

| Planner | Builder | Score | Judged rounds | Time used | Triangles |
|---|---|---|---|---|---|
| Opus 5.6 | Sonnet 5.6 | **9.42** | 8 | 54 min | 19,444 |
| Opus 5.6 | Sonnet 5.5 | 8.92 | 14 | 57 min | 19,172 |
| Opus 5.5 | Sonnet 5.6 | 8.35 | 9 | 49 min | 19,732 |
| Opus 5.5 | Sonnet 5.5 | 7.92 | 9 | 54 min | 16,678 |

Scores are out of 10, and 8 is the loop's done mark. At the end, fresh Codex Astra 6.2 judges scored all four without knowing which models made them; each score is the average of three judges.

It is one run per pairing and not a clean race. The winner's main session also sent its builder six fix lists, and the 5.6 plans used a texture twice as wide.

### Seahorses: the same test on an organic shape

![The seahorse's target sheet, then four finished seahorses from the front, close up on the head, and from behind](examples/seahorses.jpg)

These are harder: the best three scored about 6.6 out of 10, too close to separate on points. When a judge saw all four side by side it ranked them in the same order four times out of four: Opus 5.6 with Opus 5.6 first, then Opus 5.6 with Sonnet 5.6, Opus 5.5 with Opus 5.5, and Opus 5.5 with Sonnet 5.5.

### The test objects

| Object | Best score | Judged by | Time | Triangles |
|---|---|---|---|---|
| [Treasure chest](examples/README.md#treasure-chests) (4 runs) | 7.92 to 9.42 | Astra 6.2 medium | 1 h each | 16,678 to 19,732 |
| [Seahorse](examples/README.md#seahorses) (4 runs) | 5.59 to 6.69 | Astra 6.2 medium | 1 h each | 23,760 to 24,816 |
| [Snail](examples/README.md#snails) (4 runs) | 4.03 to 6.87 | Opus 5.6 high | 1 h each | 22,502 to 24,776 |
| [Owl](examples/README.md#two-owls-from-one-sheet) (2 runs) | 6.22 and 6.94 | Astra 6.2 medium | 1 h each | 16,148 and 19,652 |
| [Realistic man](examples/README.md#realistic-man) (starts from a free base body) | 6.74 | Opus 5.6 high | 2 h | 37,791 |
| [Red fox](examples/README.md#red-fox) | 6.00 | Astra 6.2 low | 1 h 42 min | 12,344 |
| [Deckhand](examples/README.md#deckhand) | 5.47 | Opus 5.6 high | 1 h | 29,570 |
| [Mecha](examples/README.md#mecha) | 5.33 | Opus 5.5 medium | about 2 h 20 min | 27,988 |
| [Horse](examples/README.md#horse) | 4.6 | Opus 5.5 medium | 1 h 46 min | 16,000 |

**Only compare scores that share a judge.** Astra gave the realistic man's first round 6.23 and Opus gave the same pictures 5.23. The runs also span three weeks in December 2026 while the loop itself was changing.

### What these runs taught us

- **The planner matters most.** The pairs with an Opus 5.6 planner came out ahead on all three objects we tested that way. Its first rough model of the chest, already textured, scored 8.5 or more before the builder changed anything.
- **More rounds help less than you would think.** The seahorses barely moved after round four, even over fourteen rounds.
- **Keep the best round, not the last.** Later rounds often go backwards, and two judges can differ by 0.25 on the very same file.
- **Hard surfaces are easier than bodies.** Fur, hair, faces and hands are where the points go.

### The realistic man

![A realistic man in a grey t-shirt and navy shorts, rounds 2 to 5, with close-ups of the head](examples/realistic-man.jpg)

**This one did not start from nothing.** It begins with the free CC0 MakeHuman base body, which scripts then reshape to match the pictures. The pictures were made with an image model, so he isn't a real person.

### Giant octopus

The target sheet on top, then round 8 beside the final round from four cameras.

![Giant octopus: target sheet, round 8 and the final round](examples/giant-octopus.png)

### Legendary turtles

Two turtles from the same kit. Each row shows the original drawing, an early round and a late round.

![Two legendary turtles, each shown as drawing, early round and late round](examples/legendary-turtles.jpg)

### The fleet

Twenty-one ships, from a longboat to a war galleon.

![A line-up of twenty-one scripted ships with their names](examples/fleet.png)

## Results will vary

The crab, octopus, turtles and fleet are from a project that has run the loop many times. Your first model will not look like the crab at round 20.

The loop gets better as its two stores grow:

- **The lessons book** records every trap that cost a round, so the next plan steps around it.
- **The recipe library** records how each solved part was built, so the next model reuses it instead of working it out again.

A new project starts with both empty. Expect more rounds and lower scores at first, and expect both to improve as you add to them. The models you pick, the effort you give them, the quality of your sheet and the time you allow all change the result too.

## How it works

1. **Ask.** You pick the planner, builder and judge models, their effort, and how long to run.
2. **Target.** One orthographic sheet: front, side and back at one scale. You supply it, or the agent makes one with an image tool and you approve it.
3. **Measure.** A script reads the sheet and records widths and depths at stations up the model, plus garments, palette and swatches.
4. **Plan.** A planner picks a build route for each part, lists the views the sheet does not show, blocks the model out in boxes, and writes a build plan with a pass test per part.
5. **Build.** A builder scripts the model from the plan and the measurements. Nothing is shaped by eye.
6. **Gate.** A script measures the exported model against the sheet and gives four separate pass boxes: silhouette, topology, deformation and looks. A fail goes straight back to the builder with a one-page fix list. No judge sees a model that fails.
7. **Judge.** A fresh judge with no history scores only what needs eyes: form, paint, face, hands and feet, appeal. Colour is measured, and where the judge and a measurement disagree, the measurement wins.
8. **Repeat** until all four boxes pass and you say yes, the loop stalls, or time runs out. Solved parts are saved as recipes, and each run leaves a one-page summary the next run starts from.

## Measuring the sheet

Before any modelling, a script lays stations across the drawing and records where each one meets the outline. The model is built from those numbers. This is the crab's front view with its stations drawn on.

![The crab drawing with measurement stations: a bounding box, a grid of station lines and a dot where each line meets the outline](examples/measure-lines.png)

## The overlay check

Every round, the model is rendered from the same views as the sheet and laid over it. Blue is model outside the drawing. Orange is drawing outside the model. Each view and each part (head, hands, each limb) gets its own overlap score, so a miss is a number and a place, not an opinion.

## What you need

- An agent that can run shell commands and start subagents (written for Claude Code; other agents that read `SKILL.md` files should work).
- Blender, or Python with `pip install bpy`.
- Python with `pip install numpy pillow pygltflib trimesh scipy`, for the measuring script and the gate.
- Optional: an image generation tool, for making the sheet and extra views. Without one, the agent hands you the prompts and waits.

## The gate

`skills/dazed-loop/gate/` holds the scripts that decide pass or fail. They read the exported `.glb` and the sheet, need no Blender, and run in about a second.

| Box | Question | Checked by |
|---|---|---|
| Silhouette | Does the outline match the sheet? | `dazed_gate.py`: overlap per view and per part, height, feet, centring |
| Topology | Is the mesh built cleanly? | `dazed_topology.py`: holes, slivers, poles, loops across each joint, UVs |
| Deformation | Does it bend properly? | `dazed_deform.py`: test poses and every animation clip; stretch, joint volume, clipping, stray weights |
| Looks | Does it look right? | The judge, plus colour measured by `dazed_looks.py` |

Each box has to pass on its own. A great score in one never makes up for a fail in another.

Two rules keep the numbers honest:

- **Pass marks are locked at plan time.** The gate hashes its config, the sheet and its own scripts, and refuses to run if any of them changes. An agent that cannot reach a mark has to stop and show you. Only you can approve a new lock.
- **Measurements overrule the judge.** `dazed_reconcile.py` drops a judge's outline complaint on a part that measures as passing, and rejects a "fixed" or "nothing changed" claim that the measured change contradicts.

`gate/README.md` documents every check and config field. Check the scripts on your machine with `python skills/dazed-loop/gate/tests/test_gate.py` (and `test_card.py`, `test_looks.py`, `test_deform_topology.py`).

## The judge's marks on the model (optional)

`skills/judge-snag-marks/` is a second, smaller skill that adds a step after the judge. The judge circles each gap on its pictures, and `snag_marks.py` puts the circles on the model in 3D as [snagtag](https://github.com/hurfy/snagtag) snags. The builder can look at each one from any side, and closes it when it is fixed.

It needs Blender 5.1 or newer and the snagtag add-on, which is hurfy's work under GPL-3.0 and is installed separately. The loop runs fine without it.

It is **not proven yet**. In our two test rounds marks helped once and hurt once, and the judges missing faults was the bigger problem. The numbers are in [its SKILL.md](skills/judge-snag-marks/SKILL.md).

Check it with `python skills/judge-snag-marks/tests/test_snag_marks.py --snagtag <snagtag clone>/src` (needs `pip install "bpy>=5.1"`).

## The free kit

`skills/dazed-loop/kit/dazed_kit.py` is a small library the builder calls from its Blender scripts. It uses only Blender's own features (no paid add-ons) and every function runs in background mode:

| Box it helps | Functions | What they do |
|---|---|---|
| Looks, silhouette | `plate_stack`, `plate_from_faces`, `shade_by_angle` | Armour and mech plates as separate stacked pieces with thickness, bevels and hardened normals, so they shade crisp instead of crumpled |
| Looks | `paint_regions`, `unwrap`, `bake_colours` | Colour boundaries as mesh edges (sharp, never blurred), Minimum Stretch UVs, a clean Cycles bake |
| Topology | `repair`, `remesh_chain` | Clean up a messy mesh and turn it into quads (QuadriFlow, with a voxel remesh fallback) |
| Deformation | `rigid_bind`, `weight_report`, `rigify_human` | Rigid parts on one bone, catch vertices automatic weights missed, a Rigify rig without the viewport |
| Every edit | `edit_step` | Prints whether the mesh is still closed and what changed after each edit, and undoes the edit if it opened holes, flipped faces or touched another part |

Check it on your Blender with `blender -b --factory-startup -P skills/dazed-loop/kit/test_kit.py` (or `python skills/dazed-loop/kit/test_kit.py` with `pip install bpy`).

## Install

Copy the `skills/dazed-loop` folder into your skills folder, for example `~/.claude/skills/dazed-loop` for Claude Code. Copy `skills/judge-snag-marks` too if you want the judge's marks. The repository is also laid out as a Claude Code plugin.

Then ask for it by name:

> Run a dazed loop on this sheet. It's a 175 cm pirate captain.

## Your project's rules

The skill's defaults suit a stylised, toon-shaded game character. Put your own rules in your project's instruction file (`CLAUDE.md`, `AGENTS.md`) and they win over the defaults:

- units and which way the model faces on export
- the skeleton your animations use
- triangle budgets
- art style and shader
- where models, recipes and the lessons file live

## Credits

The stall rules, and the scored fresh-judge round the rubric grew from, are adapted from [achimala/dream-loop](https://github.com/achimala/dream-loop), MIT License, Copyright (c) 2026 Anshu Chimala.

The mesh fingerprint, the bend test and the surface triage rule are ideas from [raydeStar/reference-asset-compiler](https://github.com/raydeStar/reference-asset-compiler), MIT License, Copyright (c) 2026 Ayric. The idea of checking and undoing each edit comes from [sculta](https://github.com/wrong-nebula/sculta); no code from it is used.

The marks step works with [hurfy/snagtag](https://github.com/hurfy/snagtag), GPL-3.0, called as an installed add-on. None of its code is included here.

## License

MIT. See [LICENSE](LICENSE).
