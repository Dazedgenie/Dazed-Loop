# Flat-lit clay paint test (cobalt dragon)

Goal: repaint the 12 cobalt body views exactly as the 2026-12-06 mesh-paint job did, changing ONE thing: the clay
pictures. The new clay in `in/` is lit evenly from every direction (no sun), so shading no longer depends on the
camera. We want to know if the painted views then agree better in brightness. Scratch branch: never merge it.

## Rules
- One GPU job at a time on this PC. Before starting, check nvidia-smi and the ComfyUI queue. If another job is
  running (Trellis, Direct3D, anything using over ~3 GB that is not an idle ComfyUI), stop and report; do not start.
- Do not stop or restart any program you did not start. If ComfyUI on 8188 is not running, report and stop.
- Image generation is Flux 3 Klein in the D: ComfyUI only. No Codex, no other models.

## Steps
1. Use the SAME script, prompts and settings as the earlier body job in
   `D:\ComfyUI_windows_portable\_mesh_paint\` (paint.py / check.py there: img2img, clay as start latent, denoise 0.8,
   16 steps euler/simple cfg 1, 1024x1024, clay + design flattened on mid-grey as references; front-side views use
   design_front, rear views use design_back and the rear prompt with "seen from behind, no face, no eyes").
   Work on copies in a new folder `D:\ComfyUI_windows_portable\_mesh_paint\flat_clay\`; leave the originals untouched.
   Point the copies at this folder's `in/` clay pictures. If the earlier prompt mentions the lighting of the clay,
   keep the prompt as it was: the only change is the clay files.
2. Seeds, one picture per view (the seeds the earlier job picked):
   front 1, front_right 1, left 2, back_right 1, back 1, back_left 1, right 2, front_left 2, top_front 1,
   top_back 1, under_front 2, under_back 2.
3. Run check.py on each (outline overlap with its clay, pass at 0.93). The new clay is closer to the background
   grey in places, so if the clay mask breaks, say so and report the numbers rather than changing the paint.
   If a view fails, try the other seed (1 or 2) once and note it.
4. Save `paint_<view>.png` (12 files, 1024x1024) plus `checks.json`, `REPORT.md` (what was run, exact prompt text
   used per view group, anything that differed from the earlier job) and `telemetry.md` (per step: wall time,
   seconds per picture, peak VRAM, model, tool calls, tokens if available) into `transfer/flat_clay/out/`.
5. Commit and push to this branch (`claude/project-thread-izna86`). Then stop.
