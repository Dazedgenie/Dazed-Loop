# Flat-lit clay paint test (cobalt mecha body), 2026-12-21 02:13-02:22 UTC

Kyle's PC, D: ComfyUI (port 8188). Flux 3 Klein only. Scratch branch, never merge.

## What was run
- Copies of `_mesh_paint/paint.py`, `check.py`, `headcyan.py`, `prompt_a.txt`, `prompt_rear.txt` in
  `D:\ComfyUI_windows_portable\_mesh_paint\flat_clay\` (originals untouched). Changes to the copy of paint.py: ComfyUI path made
  absolute, and its ComfyUI input/output subfolder renamed `mesh_paint_flat` so the earlier job's files are not overwritten. Graph,
  prompts, settings unchanged.
- Settings: img2img, clay VAE-encoded as start latent, denoise 0.8, 16 steps euler/simple, cfg 1, 1024x1024, references = clay +
  design flattened on mid-grey (ReferenceMultiLatent). Models: flux3-image-klein-int8-convrot, qwen3vl_4b_int8_convrot, flux2-vae.
- Inputs: `transfer/flat_clay/in/` clay pictures. design_front/design_back and cameras.json are byte-identical to the earlier job's.
- Seeds as given: front 1, front_right 1, left 2, back_right 1, back 1, back_left 1, right 2, front_left 2, top_front 1,
  top_back 1, under_front 2, under_back 2. One picture each; all 12 passed, so no second seed was tried.

## Prompts used (exact text)
Front group (front, front_right, left, right, front_left, top_front, under_front, and under_back, see below), `prompt_a.txt`, design_front
(under_back: design_back):
> Colour the grey clay 3D model from the first image so it becomes the finished mecha from the second image: cobalt blue armour plates, dark gunmetal joints and inner frame, bright silver trim along plate edges, small cyan glowing eyes and a cyan chest light. Keep the exact outline, pose, camera angle and every edge of the clay model. Do not add, remove, move or reshape any part. Flat even studio lighting, no cast shadows, no reflections of a scene, clean flat colours with crisp plate borders, plain mid-grey background.

Rear group (back_right, back, back_left, top_back), `prompt_rear.txt`, design_back:
> Colour the grey clay 3D model from the first image so it becomes the REAR view of the finished mecha from the second image, seen from behind: cobalt blue armour plates, dark gunmetal joints and inner frame, bright silver trim along plate edges. This is the back of the robot: the back of the head is plain armour with no face, no eyes and no visor, and there are no chest lights. Small cyan thruster lights on the backpack only if the clay shows a thruster shape. Keep the exact outline, pose, camera angle and every edge of the clay model. Do not add, remove, move or reshape any part. Flat even studio lighting, no cast shadows, clean flat colours with crisp plate borders, plain mid-grey background.

## Results
Outline check (check.py unchanged, pass at IoU 0.93): **12/12 pass**, IoU 0.976-0.988 (earlier job 0.945-0.985).

| view | seed | IoU new (old) | edge agree new (old) | blue-plate luma new (old) |
|---|---|---|---|---|
| front | 1 | 0.982 (0.957) | 0.836 (0.755) | 80.3 (80.6) |
| front_right | 1 | 0.986 (0.985) | 0.976 (0.981) | 78.2 (87.8) |
| left | 2 | 0.981 (0.953) | 0.986 (0.969) | 81.3 (83.9) |
| back_right | 1 | 0.986 (0.971) | 0.988 (0.968) | 77.4 (86.2) |
| back | 1 | 0.984 (0.965) | 0.974 (0.960) | 79.6 (83.3) |
| back_left | 1 | 0.988 (0.980) | 0.979 (0.966) | 77.6 (80.8) |
| right | 2 | 0.988 (0.980) | 0.989 (0.964) | 83.0 (92.7) |
| front_left | 2 | 0.985 (0.977) | 0.982 (0.961) | 77.2 (85.9) |
| top_front | 1 | 0.983 (0.970) | 0.938 (0.946) | 78.0 (86.4) |
| top_back | 1 | 0.976 (0.945) | 0.975 (0.964) | 78.8 (82.4) |
| under_front | 2 | 0.981 (0.978) | 0.943 (0.977) | 78.6 (77.2) |
| under_back | 2 | 0.981 (0.977) | 0.963 (0.984) | 86.4 (84.0) |

**The question: do the views agree better in brightness?** Yes, moderately.
- Blue-plate brightness across the 12 views: std 3.81 -> **2.61** (-31%), range 15.5 -> **9.2**. Without under_back (the one view
  painted with the front prompt + back design) the new range is 5.8 (77.2-83.0).
- Whole-body brightness: std 5.09 -> 3.79, range 17.8 -> 14.8. Overall it is a bit darker (mean 85.2 -> 81.5): the sun-side
  views (front_right, right, front_left, top_front, back_right) lost their bright silver/blue glare and came down to match the rest.
- Blue saturation did not get more even (std 6.6 -> 7.6); its mean is unchanged (131.5).
- By eye (out/sheet_old_vs_new.jpg): new row is more uniform; no lit/unlit side visible in the plates.

## Differences from the earlier job / notes
- Clay mask did NOT break. The flat clay separates from the grey background better than the sun-lit clay (about 1.5k body pixels
  within 3 levels of the background vs about 25k before), so the clay silhouettes are fuller. Because of that the IoU numbers are
  not strictly like-for-like with the earlier job (different clay masks), but every view is higher.
- under_back: the earlier job's final pick used prompt_a (front prompt) with design_back, not the rear prompt. I kept that so only
  the clay changes. The brief says rear views use the rear prompt; if you want under_back on the rear prompt that is a 25 s rerun.
  headcyan on under_back: 242 cyan px in the "head" box (old pick: 159), likely backpack lights seen from below; the 4 rear-prompt
  views have 0 head cyan.
- First picture took 68 s (models loading cold, ComfyUI freshly started); the rest 23.9-25.0 s each.
- ComfyUI on 8188 was not running, so I started it headless (python_embeded, as run_nvidia_gpu.bat does) and stopped it afterwards.
