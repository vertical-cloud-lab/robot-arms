# Push policies in the twin: planners, scripts, learned policies and SmolVLA (PR 77, 2026-12-30)

The task is "push the black clip off the front edge", run in clips_off_plate's MuJoCo twin. It is
simulation only: nothing here connects to a Pi, the arm or the printer.

```shell
pip install mujoco numpy trimesh shapely scipy networkx pillow torch   # torch: bc, distilled
python baselines.py scripted 40 ; PUSH_MAX_STEPS=150 python baselines.py scripted 20 hard
#   and planner, planner_wide, planner_close, random (hard runs: PUSH_MAX_STEPS=150 for every method)
python bc_train.py && python baselines.py bc 40                          # DAgger imitation of the sweep
python distill_planner.py collect 200 && python distill_planner.py train && python distill_planner.py eval 40
# SmolVLA, in its own venv: pip install "lerobot[smolvla]==0.7.1" mujoco shapely trimesh networkx pyopengl
MUJOCO_GL=egl python smolvla_run.py 40 10 ; MUJOCO_GL=egl python smolvla_run.py 20 10 hard
python summary.py                                                        # -> docs/summary.json, the table
MUJOCO_GL=egl python render.py planner_wide 0 docs/planner_wide_ep0.gif
```

## The task (`push_env.py`)

- **Physics.** clips_off_plate's: clip 2's sliced mesh (loose), the plate 8.2 mm below the
  arm's model, the table, a 0.5 ms timestep.
- **The pusher** is the closed pair of auger sleeves with the closing line at 90°, which gives
  a flat 48 mm face pushing −Y.
- **A step** moves the tips by up to 8 mm in X and Y, at push height (lowest corner 2.5 mm
  above the plate) or travel height (30 mm).
- **Every pose** goes through Print Removal's IK and keep-out checks. A step that fails is
  refused and the sleeves stay put. A descent that lands on the clip stops at 2 N and goes back
  up; that also counts as refused. Without that stop, the kinematic tool used to crush the clip
  out sideways.
- **Randomised per episode:** friction (plate 0.25–0.45, PLA 0.30–0.50) and an aim error up to
  3 mm.
- **Starts:** every method gets the same starts and seeds:
  - **main:** 40 starts, clip centre X 50–165, Y 25–75, any yaw;
  - **hard:** 20 starts, Y 75–125.
- **Success:** the clip goes off the front edge (Y < 0) and lands on the table. Going off any
  other edge, or running out of steps, is a failure. The budget is 60 steps on the main set and
  150 on the hard set, the same for every method.

## Results

| Method | Needs | Time per decision | Main (Y 25–75) | Hard (Y 75–125) |
|---|---|---|---|---|
| **Planner choosing the closing line** (60–160°), 32 simulated pushes per decision, any direction | the twin and the clip's pose | 40 s per push (including a trip to the ready pose to turn) | 28/40 (70%) | **4/20 (20%)** |
| **Wide planner**: sampling MPC in the twin, 24 simulated pushes per decision, from any side | the twin and the clip's pose | 19 s per push (plan and execute, 1 core) | **29/40 (72%)**, 95% CI 57–84 | 0/20 |
| Planner: the same, 16 pushes from behind only | the twin and the clip's pose | 13 s per push | 25/40 (62%) | 0/20 |
| Scripted sweep (what took clip 1 off on issue 119) | the clip's pose | < 1 ms | 23/40 (57%), 42–71 | 0/20 |
| DAgger imitation of the sweep (2×64 MLP) | the clip's pose; 220 sim episodes, 90 s of training | < 1 ms | 23/40 (57%) | 0/20 |
| Distilled planner (2×64 MLP imitating the wide planner) | the clip's pose; 200 planner episodes (323 pushes) | < 1 ms per push | 20/40 (50%) | 0/20 |
| SmolVLA base (450M), zero-shot | front and wrist images, joint state | 2.0 s per 50-action chunk (4 CPU threads), re-planned every 10 steps | 3/40 (8%), 3–20 | 0/20 |
| Random steps (the floor) | nothing | – | 0/40 | 0/20 |

**What the numbers say:**
- **The wide planner beats the sweep on 6 of the same starts and never loses to one** (sign
  test p ≈ 0.03).
- **Most of the sweep's failures are reach.** On 14 of the 40 main starts the clip never moved,
  because the keep-outs stop the sleeves getting behind it (near X 50–70, and past X 150).
- **The wide planner gets round that by pushing from the side.** Its own failures are 4 clips
  pushed off the left edge, and some that ran out of steps.
- **The DAgger student copies the sweep exactly,** with the same 23 starts. It needs no
  planning, but it can't beat its teacher.
- **The distilled planner gets 20 where the planner gets 29.** The planner picks among
  near-equivalent pushes almost at random, and averaging those choices blurs them. It would
  need far more than 323 examples, or a multimodal head.
- **SmolVLA zero-shot:**
  - Its targets wander ±40–70 mm.
  - About 40 of its 60 steps are refused by the keep-outs.
  - It lands the sleeves on the clip in 34 of 40 episodes.
  - The clip never moved in 30 of 40.
  - Its 3 successes were on starts near the front edge that the sweep also clears.
  - So it isn't following the instruction: 3/40 is barely above the random floor (0/40). It
    was trained on SO-100 arms with other cameras; there is no
    right way to map that to the PiPER, and `smolvla_run.py` documents the plain one used here.
- **The hard set needs a different closing line.** With the closing line at 90°, the sleeves'
  back can't get behind a clip whose back edge is past Y ≈ 100, and pushing from the side
  doesn't help: a two-push lookahead with the closing line still at 90° (`planner_two`) cleared
  0 of 20 too.
- **Letting the planner choose the closing line** (`planner_close`, 60–160°, the sleeves'
  footprint turned with it) **walks those clips forward** at an angle, as `clip_sim` found for
  clip 2, and then sweeps them. It cleared 4 of 20 hard starts. 4 more went off a side edge, 5 never
  moved (the planner found no legal push and stopped), and most of the rest slid toward +X
  without getting nearer the front. On the main set it matches the wide planner
  (70% vs 72%, 2 wins and 3 losses on the same starts). Every other method, given the same 150
  steps, still clears 0 of 20.

**The best method's GIF** (wide planner, start 0):

![wide planner, start 0](docs/planner_wide_ep0.gif)

**The worst model-driven one** (SmolVLA, start 0), showing the model's own inputs, the front
and wrist cameras:

![SmolVLA, start 0](docs/smolvla_episode0.gif)

The closing-line planner walking a hard-set clip (start 11, from Y 92) and then sweeping it:

![planner choosing the closing line, hard start 11](docs/planner_close_hard11.gif)

A wide-planner failure is in `docs/planner_wide_ep2_fail.gif`: the clip is turned and shuffled
toward the front, but runs out of steps at Y ≈ 21.

## Files

- `push_env.py`: the task.
- `baselines.py`: the scripted, planner, wide planner, closing-line planner, two-push planner,
  random and bc runners.
- `bc_train.py`, `distill_planner.py`: the learned policies.
- `smolvla_run.py`: SmolVLA, closed loop.
- `summary.py`: the table.
- `render.py`: GIFs.
- `docs/policy_*.json`: every episode (start, outcome, trace).
- `docs/summary.json`: the table's data.
- `docs/bc_policy.pt`, `docs/distilled_policy.pt`: the trained weights (state dicts).
- `docs/distill_data.json`: the planner's pushes.
