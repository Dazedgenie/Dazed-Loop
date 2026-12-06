# Telemetry: mech clay paint with FLUX 3 Klein (Kyle's PC, 2026-12-06)

Model doing the work: Claude (Opus, low effort), one session, no subagents. Token counts aren't available inside the session.
GPU: 16 GB card. ComfyUI 127.0.0.1:8188, queue empty at start. VRAM before = 10597 MiB (models already resident).
Peak VRAM is from nvidia-smi sampled every 0.5 s during each job.

| step | start (local, UTC-5) | wall | s/picture | peak VRAM MiB | tool calls | result |
|---|---|---|---|---|---|---|
| 1 GPU and queue check | 17:37 | 2 s | - | 10597 | 1 | idle |
| 2 first attempt: no project-file tool | 17:37 | 1 min | - | - | 4 | blocked, reported |
| 2b shallow clone of the transfer branch, copy inputs | 17:38 | 63 s | - | - | 2 | 15 files |
| 3 find runner, write paint.py / check.py (copies, originals untouched) | 17:39 | ~2 min | - | - | 6 | ok |
| 4a front, references only (brief's method), seeds 1,2 | 17:40 | 47 s | 24.2 / 22.8 | 12253 | 1 | IoU 0.808 / 0.838: fail |
| 4b front, fallback (a) img2img denoise 0.8, seeds 1,2 | 17:42 | 46 s | 23.2 / 22.8 | 12253 | 2 | IoU 0.957 / 0.947: pass |
| 5 check fix: clay mask tolerance | 17:43 | ~3 min | - | - | 4 | see note |
| 6 face and chest accent analysis (front) | 17:46 | ~3 min | - | - | 4 | see checks / report |
| 7 11 remaining views x 2 seeds, img2img 0.8 | 17:47 | ~9 min | 22.8-23.9 | 12253 | 1 | all 22 pass (min 0.9425) |
| 8 pick best seed, sheet, checks.json | 17:57 | ~1 min | - | - | 4 | 12/12 pass |
| 9 commit and push to the transfer branch | 17:59 | see report | - | - | 2 | - |

Totals: 26 Klein pictures, about 10 minutes of GPU time (~23.3 s each at 1024x1024, 16 steps). No approval waits.

Note on the check: the clay renders' lit faces are nearly the background grey (179), so a tolerance of 14 cut the clay
silhouette into pieces (front: 185k px instead of 297k). The clay render's background is perfectly flat (±1 dither), so the clay
mask uses tolerance 1. The painted picture's background is generated and noisy, so its mask uses 14. With the broken mask every
picture scored ~0.55-0.60. The reported numbers use the fixed masks.

## Follow-up: rear views and saturated front (17:54-17:59 local)

| step | start | wall | s/picture | peak VRAM MiB | tool calls | result |
|---|---|---|---|---|---|---|
| GPU and queue check, rear prompt, head-cyan check script | 17:52 | ~2 min | - | 10597 | 2 | old back 182 / top_back 97 cyan px in head region |
| 4 rear views x seeds 1,2, img2img 0.8, rear prompt | 17:54 | 3.1 min | 22.9-24.3 | 12261 | 1 | all pass (0.940-0.980), 0 head cyan on all 8 |
| front saturated, seeds 3,4 | 17:57 | 47 s | 24.3 / 22.8 | 12253 | (same call) | IoU 0.970 / 0.944 |
| eye check, swap files, checks.json, sheet | 17:59 | ~2 min | - | - | 4 | no face on any back view |

10 more Klein pictures, about 4 minutes of GPU time. No extra seeds were needed. No approval waits.
