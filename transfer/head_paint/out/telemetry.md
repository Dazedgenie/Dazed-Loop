# head_paint telemetry (PC run, 2026-12-07 UTC)

Machine: Kyle's PC, RTX 16 GB (16311 MiB), ComfyUI portable at 127.0.0.1:8188 (already running; no settings changed, nothing installed).
Model: FLUX 3 Klein int8 (flux3-image-klein-int8-convrot) + qwen3vl_4b_int8_convrot + flux2-vae. img2img, denoise 0.8, 16 steps euler/simple, cfg 1, 1024x1024, 3 references.

| step | start (UTC) | wall | notes |
|---|---|---|---|
| pre-checks (nvidia-smi 1270 MiB used / 0 %, queue empty) | 00:20:45 | ~0.5 min | no other job running |
| pull branch claude/project-thread-r5i99f, inspect inputs | 00:21 | ~1 min | reused the clone in _mesh_paint/transfer |
| adapt paint.py / check.py from mesh_paint job | 00:22 | ~2 min | 3 references (clay, normal, design head crop) instead of 2 |
| test picture front s1 | 00:23:37 | 60.4 s gen (62.6 s incl. load) | IoU 0.935, two symmetric cyan eyes; first call includes model load |
| batch 19 pictures | 00:24:40 | 12.1 min | 34.0-39.4 s each |
| checks, seed pick, sheet | 00:37 | ~4 min | IoU mask fix (see below), pair rule |

Per picture: 20 pictures, total generation 751.9 s, mean 37.6 s (36.4 s excluding the first, which loaded the models), min 34.0 s, max 60.4 s.
Peak VRAM (nvidia-smi, sampled every 0.5 s): 13685 MiB of 16311.
After the run ComfyUI keeps the Klein models cached (~11.0 GB in use while idle); I left that alone (no process killed).

Tool calls (this PC session, to the push): ~45. Tokens: not visible to me on this machine.
Approval waits: none.

Checks note: the brief's IoU rule (4-corner background, painted tolerance 14) failed on views whose bottom corners are body, not background
(front painted corner was cobalt blue). check.py now takes the background from the two top corners and treats only border-connected
background-coloured pixels as background. Remaining IoU misses (front 0.874, front_right 0.877, front_left 0.701) are silver chest plates painted
in the background grey with no edge between them; the colour-free outline check (share of clay outline with a painted edge within 3 px) is
0.87-0.98 for all 20 pictures.
