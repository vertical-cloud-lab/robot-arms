# Can recent vision models find the clips, the housing and the sleeves? (PR 77, 2026-12-30)

This was run offline on frames already saved from issue 119's sessions. Nothing here connects
to a Pi, the arm or the printer. It all runs on CPU (4 cores, 16 GB).

```shell
pip install "transformers>=5.22" torch pillow scipy shapely numpy accelerate
python vision_bench.py owlv2,gdino,florence2,qwen3vl,molmo3   # -> docs/vision_bench.json
PART=clip2 python pose_fit.py frames/1816Z_front_before.jpg 711.7,593,758.3,613 clip2_1816
python backproj.py                                            # pixel -> plate mm through the calibration
```

## The frames and the ground truth (`frames/`, `vision_bench.py`)

| Frame | What's in it | Ground truth |
|---|---|---|
| `0413Z_front_before.jpg` | mpzy's calibrated front camera. Both clips sit where they were printed. | The sliced meshes projected through `front_camera_calibration.json`, using the camera's fitted plate pose. |
| `1816Z_front_before.jpg` | The front camera at 18:16. Clip 2 is on the plate's back corner on the arm side; clip 1 and the housing are on the table. | Boxes labelled by eye from a 3× zoom. |
| `0413Z_` / `1616Z_printer_camera_before.jpg` | The A1 mini's own camera, with both clips on the plate. | Labelled by eye. |
| `1818Z_printer_camera_before.jpg` | The A1 mini's camera with no clip in view. | Any clip found here is a false positive. |

- **Sources.** The frames come from issue 119's branches (`campaign/clips/`, `campaign/clips3/`
  and `campaign/clips4/`). The calibration is Print Removal's, on
  `claude/issue-119-20261230-1814` at `f189eae`.
- **Cropping.** The front frames are cropped to the printer and enlarged 2–4× before detection,
  because the clips are only about 25–45 px across in the full frame.
- **Queries:** "black plastic clip", "black camera housing" and "robot gripper".
- **Scoring.** Each model's top N answers are kept, where N is the number of true objects (1 for
  an empty frame). A true object counts as found if an answer's centre (or point) falls inside
  its box with a 15% margin, or the boxes overlap with IoU ≥ 0.3.

## Detection results

| Model | Licence | Found / 10 | False positives | s per query (4 CPU threads) | Clip 2 on the plate at 18:16? |
|---|---|---|---|---|---|
| OWLv2 base | Apache-2.0 | 6 | 5 | 6 | **no** (its top box is clip 1 on the table) |
| Qwen3-VL 2B Instruct (boxes as JSON) | Apache-2.0 | 6 | 3 | 16 (up to 60 on the full printer frame) | **no** (clip 1 on the table) |
| Molmo3 4B (points) | Apache-2.0 | 4 | 4 | 31 | **no** (points at clip 1 on the table) |
| Grounding DINO tiny | Apache-2.0 | 4 | 7 | 9 | **no** (boxes the gripper) |
| Florence-2 base | MIT | 1 | 6 | 11 | **no** |

`docs/vision_bench.json` has every answer. Its per-query `seconds` were taken while the CPU
was shared; the column above is from `docs/clean_timing_4threads.json`, with one query on the
18:16 crop. Matching uses optimal assignment (`vision_bench.py rescore`).

**What this shows:**
- **Black on black defeats them.** On the 18:16 frame, none of the models finds clip 2 on the
  dark plate. The clip that sits on the light wooden table is found every time.
- **"Black camera housing" never finds the housing.** OWLv2 even returns the housing when asked
  for a clip.
- **The printer camera is easier.** There, OWLv2 and Qwen3-VL find 3–4 of the 4 clips.
- **The same black object behind the bed** (a black printed part with prongs) is the top
  false positive on the empty frame for every model.
- **Molmo3 answers in the right place on the front frame.** At 04:13 it pointed at both
  clips. On the printer camera, though, it pointed at that same black part every time.

## Pose from CAD (`pose_fit.py`)

FoundationPose needs CUDA and its licence is non-commercial, so it was not run. In its place
is a classical fit that uses the same idea:
1. **SAM 2.1 tiny** (Apache-2.0) segments the clip from a box prompt. That takes 3–5 s on CPU.
2. **A grid search, then Nelder–Mead,** finds the plate (X, Y, yaw) whose projected silhouette
   of the clip's sliced mesh best matches the mask. The silhouette is the 10 mm prism projected
   through the calibrated camera. This takes about 100 s.

| Frame and clip | Fit | Truth | Error |
|---|---|---|---|
| 04:13, clip 1 | (122.8, 56.9), yaw −5.1° | (122.9, 58.0), 0° | **1.1 mm, 5°** |
| 04:13, clip 2 | (124.2, 116.8), yaw −4.2° | (122.9, 114.0), 0° | **3.1 mm, 4°** |
| 18:16, clip 2 | **(182.0, 143.1), yaw +46.9°** | unknown | silhouette IoU 0.65 |

**Clip 2 at 18:16, compared with the eye estimates:**
- Sterling: (175, 140).
- My reading of the photo for the simulation: (178, 150).
- The hand-drawn box's centre, back-projected: (178, 142).
- Issue 119's session: X 175–195, Y 145–170, so its centre is about (185, 157).

The fit agrees with the first three to within 4–8 mm and puts the clip about 15 mm in front of
the session's estimate. The yaw is the least certain part: the clip is about 45 px across and
partly over the edge.

**For the real arm:** the open-vocabulary detectors can't supply the prompt on the plate.
Prompt SAM 2.1 with the clip's last known pose, projected through the calibration (the box that
`gt.py` computes), and fit the mesh. That gives 1–3 mm at the front camera's resolution.

![SAM mask (red) and the fitted mesh outline (green), clip 2 at 18:16](docs/pose_clip2_1816.png)
