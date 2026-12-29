# Top camera housing: Pi 5 + Camera Module 3 Wide on the wall-side top rail (#119)

A Raspberry Pi 5 and a Camera Module 3 Wide that hang from the middle of the enclosure's
wall-side top rail and look 65° down into the cell. That is the top camera of PR #9's layout 4
(`robot-arm/enclosure/cameras/` on `claude/issue-229-20261001-2322`). The rail is #38's ¾ in
Sch 40 PVC, 26.67 mm OD.

**Gravity sets the angle, not friction.** Two snap clips go on the rail. Each carries an M4 bolt,
and the body swings on the two bolt shanks. The body's centre of mass (body, Pi 5 with Active
Cooler, camera) sits 53 mm straight under that pivot when the lens points 65° down, so the body
hangs at that angle. Bolt friction can hold it at most ±0.7° away. If the body turned on the
pipe instead, friction could hold it ±4.4° away.

![Location](1-location.png)
![Balance](6-balance.png)

## Parts

| Printed (one A1 mini plate, no supports; printed 2026-12-29 in black PLA Basic) | Qty |
|---|---|
| [`models/body.stl`](models/body.stl): Pi plate, camera shelf at 25°, pivot barrel. 18 × 121 mm footprint, 66 mm tall, 35 g | 1 |
| [`models/rail-clip.stl`](models/rail-clip.stl): snap clip, Ø27.0 bore, M4 pivot hole, #6 pin hole. 3.9 g | 2 |

| Hardware | Qty |
|---|---|
| Raspberry Pi 5 with Active Cooler; Camera Module 3 Wide; Pi 5 camera cable (22-pin to 15-pin, 200 mm) | 1 each |
| M2.5 × 8–10 screws (Pi), threaded into 2.2 mm pilots in the pads | 4 |
| M2 × 6 self-tapping screws (camera), into 1.8 mm pilots | 4 |
| M4 × 30 socket head + M4 nyloc nut (pivots) | 2 each |
| #6 × ½ in pan head (pins each clip to the rail; optional but recommended) | 2 |
| USB-C 27 W supply, one zip tie | 1 each |

![Parts](2-parts.png)
![Body dimensions](3-body-dims.png)
![Clip dimensions](4-clip-dims.png)
![Assembly](5-assembly.png)

## Assembly

1. **Camera.** Plug the cable's 15-pin end into the camera. Screw the camera under the shelf with
   the four M2 screws, connector edge at the shelf's free end. Fold the cable back over the shelf.
2. **Pi.** Screw the Pi onto the four pads, component side out. Put the PCIe edge up (toward the
   barrel) and the USB-C edge to the side. Plug the cable's 22-pin end into a CAM/DISP port, running
   it up the side of the board.
3. **Pivots.** Put an M4 × 30 through each clip, with the nyloc on the inside, tight against the
   clip. Slide the barrel onto one shank, then the other shank into the barrel's other end. About
   16 mm of each shank ends up inside the barrel. The body should swing freely.
4. **Rail.** From inside the cell, push both clips onto the middle of the wall-side top rail, with
   their openings facing into the cell. Drill a ~2.5 mm pilot through each clip's crown hole and
   drive a #6 × ½ in, so the clips can't slide apart. If the canvas is draped over the rail there,
   fold it back under the clips.
5. **Cable.** Plug in USB-C. Run the cable straight up and zip-tie it to the rail beside the clip,
   leaving a loose loop, so it doesn't pull the body.
6. **Check.** Tap the body and let it settle. The plate's back face should hang plumb, which means
   the camera is at 65°. Then calibrate as in #24, starting from
   [`top_camera_pose.json`](top_camera_pose.json), the nominal pose. If the picture comes out upside
   down, use `--rotation 180`.

## Numbers (`build.py` → [`results.json`](results.json))

- **Swinging mass: 114 g.** That's the body 35 g, the Pi 5 with Active Cooler 66 g (PR #10's
  figure), the camera 4 g, the USB-C plug 6 g and screws 3 g. Bambu's slice gives the body 35.0 g;
  `build.py` estimated 34.6 g.
- **Tilt at rest: 65.0° by design.**
  - If the Pi's centre of mass is 1.5 mm off my estimate: 64.0° to 66.0°.
  - If the plastic is ±25 % off: 64.5° to 65.5°.
  - Without the Active Cooler the balance moves, so re-run `build.py` for a bare Pi.
- **Lens: (615, 0, 1105) mm in the arm's frame,** looking (−0.42, 0, −0.91). That is 71 mm lower
  and 10 mm nearer the wall than PR #9's nominal (605, 0, 1175), at the same 65° tilt, because the
  Pi hangs above the camera. I haven't re-run PR #9's coverage for the lower lens.
- **Clearances checked in CAD:**
  - Nothing intersects: the Pi, camera, clips, pipe and body, with the body swung ±15°.
  - No part of the housing or the Pi is inside the camera's 99° × 67° view.
  - The lowest point is 1103 mm above the plywood, 214 mm above the arm's highest reach (889 mm).

## Printing ([`slice_a1mini.py`](slice_a1mini.py) → [`report.json`](report.json), [`plate_view.py`](plate_view.py))

**Printed on 2026-12-29 in black PLA**, as asked for on #119:

- [`top_camera_A1mini_PLA.3mf`](top_camera_A1mini_PLA.3mf) ([`report_PLA.json`](report_PLA.json)), from
  `python slice_a1mini.py --bambu ~/bambu/squashfs-root --material pla`. It slices to **1 h 31 min, 44.9 g**
  of Bambu PLA Basic (AMS A3), on the Textured PEI plate at 65 °C, with Bambu Studio 02.09.02.65's CLI.
- Sent to the A1 mini from Studio's GUI. [`print-20261229/`](print-20261229/) has the camera frames,
  the Send dialog, the 3MF Studio uploaded and [`print.json`](print-20261229/print.json).

The first plate, [`top_camera_A1mini_PETG.3mf`](top_camera_A1mini_PETG.3mf), was **1 h 53 min, 42.7 g**
of white PETG Basic (AMS A4), on the Textured PEI plate at 70 °C. It was never printed.

- **Settings:** 0.20 mm layers, Bambu Studio 02.08.02.61 CLI for PETG and 02.09.02.65 for PLA. The body gets 3 walls, 25 % infill
  and a 5 mm brim, because it stands 66 mm tall on a thin profile. The clips get 4 walls and 40 %
  infill.
- **No supports.** Every part is a 2.5D profile standing on the bed. The pads and bosses have 45°
  chamfers under them, and the vents have pointed ends. Bambu's support check ran on all three
  objects and flagged none.

![Plate](plate.png)

To regenerate everything: `python build.py && xvfb-run -a python render.py`, then
`python slice_a1mini.py --bambu ~/bambu/squashfs-root && xvfb-run -a python plate_view.py`.
You'll need `trimesh`, `manifold3d`, `shapely`, `pyvista`, `matplotlib` and `scipy`.

**Printed once (2026-12-29, black PLA); not yet fitted or tested.**
