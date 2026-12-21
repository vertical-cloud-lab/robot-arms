# The motor's slot, as sliced (#94)

**The question.** The motor's 22 mm boss runs down a 22.3 mm slot in the plate's wall, only 0.15 mm wider than it on
each side. The arm lets the motor go 0.3 mm over its seat, so the motor has to slide the last bit down on its own
weight. A slot that prints tight would stop it, and no simulation would show that. Bambu Studio is the last place the
drawn 22.3 mm can change before the printer, so does the slicer keep it?

**The answer: yes, exactly.** [`slot_fit.py`](slot_fit.py) reads the G-code of both of Monday's plate slices: the
A1 mini's, and the H2D's on its left nozzle. In every one of the 71 layers of the straight slot, the gap the nozzle
leaves comes out at 22.30 mm, centred where it's drawn, to the 0.001 mm the G-code is written in. The lead-in at the
top matches too.

- **The bottom half of the round bore** comes out up to 0.085 mm narrower than drawn. That's the mesh's flat facets
  and the 0.2 mm layers. The boss doesn't touch it: the motor sits on the rails, with its boss in the middle of the
  bore.
- **The other faces the motor slides past come out as drawn too.** The outer rail's lip stands 0.20 mm off the
  motor's side (10 layers). Between the wall's back face and the stop behind the motor there is 0.70 mm to spare
  along its 44.5 mm body (the wall's back face in 170 runs, the stop's front face in 36).
- **The settings that could change it are off in both presets.** X-Y hole compensation and X-Y contour compensation
  are both 0, the outer wall is 0.42 mm, and the walls print inner first, then outer. Elephant-foot compensation (0
  on the A1 mini, 0.15 mm on the H2D) only touches the first layer, 24 mm below the slot.

![The slot in the G-code, layer by layer](slot_fit.png)

## So what's left is the printer

The slicer assumes each outer wall spreads exactly half its 0.42 mm line on each side of the nozzle's path. If the
plastic squashes out 0.15 mm further than that on each face, the boss's clearance is gone. Nothing here can see
that. The hand check in the runbook catches it: lower a motor into the printed plate, boss first, without pushing,
and it should slide down flush on its own weight
([Checks before the arm moves](../../README.md#checks-before-the-arm-moves)).

**If it sticks,** don't let the arm try.
- Sand the slot's two flat faces lightly, with fine sandpaper round a flat stick, a few strokes at a time, until the
  motor drops in. Leave the wall's back face alone: the motor's front face lands on it.
- Say so in the thread, with how tight it was, so that the next plate's slot can be drawn wider (`SLOT_W` in
  [`animate_station.py`](../../../animate_station.py)).
- Bambu Studio's X-Y compensation settings aren't a fix. Contour compensation moves every outer face of the plate,
  including the wall's outer faces under the clip's legs, so it changes the clip's fit too. Hole compensation
  doesn't reach the slot at all: above the bore's centre the slot is open at the top, so to the slicer it isn't a
  hole.

## How

For each layer, `slot_fit.py` takes the outer-wall runs along the slot's two flat faces: the straight runs across the
wall's thickness, clear of the 0.5 mm counterbore on the motor's side. The gap is the distance between the two runs,
less one outer-wall line width (half a line on each side). It places the plate on the bed from the 3MF's own mesh and
transforms, and compares each layer with the drawn slot at the middle of that layer.

```bash
python slot_fit.py      # both slices: slot_fit.json (every layer) and slot_fit.png
```

| File | What it is |
|---|---|
| [`slot_fit.py`](slot_fit.py) | Reads the slot out of the sliced G-code |
| [`slot_fit.json`](slot_fit.json) | Each slice's settings, the slot's width in every layer, as sliced and as drawn, and the lip, the wall's back face and the stop (`other_fits`) |
| [`slot_fit.png`](slot_fit.png) | The figure above |
