# Fire-safety upgrades for the cell: where each part comes from

![Each part travels from its store into the cell and is put in place](fire-safety-upgrades.gif)

The stores are on the left and the cell is on the right. Each part travels from its store into
the cell and is put in place, in the order of the recommendations on
[#99](https://github.com/vertical-cloud-lab/robot-arms/issues/99#issuecomment-7356766877):

1. **Pad.** The printer, the AMS lite and the power strip come off the plywood. A cement-board
   pad goes down, and they go back on it, a few inches further from the canvas.
2. **Canvas, option A.** The cloth comes down and is sprayed off the table, away from the arm
   and electronics. It is weighed before and after; a gain of 10–20% of its dry weight means the
   treatment took. Then it goes back up.
   **Option B.** The canvas comes off and inherently flame-retardant muslin goes up instead.
3. **Paint.** The printer, the pad and loose things come off the table. The arm stays bolted
   down. Tape goes around its foot, the camera-post foot and on the PVC rails. Two coats are
   rolled on, with drying between them, then everything goes back.
4. **New wood.** FRT plywood for the hutch in #2 (deck, side and back panels, spine) or any new
   shelf.

It ends on what the parts cost.

| Step | Part | Source | Price | Where it goes |
|---|---|---|---|---|
| 1 | USG Durock ½″ cement board, 3 × 5 ft | [Home Depot](https://www.homedepot.com/p/USG-Durock-Brand-1-2-in-x-3-ft-x-5-ft-Cement-Board-with-EdgeGuard-172954/304163165) | $15.85 | Cut to about 28 × 31 in, under the A1 mini, the AMS lite and the power strip |
| 2A | Rosco Flamex NF, 1 gal | [Full Compass](https://www.fullcompass.com/prod/186607-rosco-laboratories-flamex-nf-1-gallon-of-flamex-nf-flame-retardant-for-natural-fibers) | $69.50 | On the cotton canvas, sprayed or dipped |
| 2B | Poly Muslin IFR, 122″ white, 3–4 yd | [Gastage](https://www.gastage.com/muslin/ifr-muslin/poly-muslin-ifr-white) | $24.79/yd | In place of the canvas |
| 3 | Firetect WT-102, 1 gal | [Home Depot](https://www.homedepot.com/p/Firetect-WT-102-1-gal-White-Flat-Latex-Intumescent-Fireproofing-Flame-Retardant-Paint-Coating-for-Wood-102W-1/307899625) | $73.90 | Two coats of about 8 wet mils on the plywood. The underside and the table's legs need it only if the table is an open frame |
| 4 | FRT plywood, ¾″ 4 × 8 | [Home Depot 97874](https://homedepot.com/p/3-4-in-x-4-ft-x-8-ft-CDX-5-Ply-Interior-Fire-Rated-Fir-Pressure-Treated-Plywood-97874/203482483) | No US price found; CAD 112–135 at BMR and Kent | New wood only |

Steps 1–3 come to $159.25 with the spray, or $164–189 with the muslin, before tax and shipping.
Prices are the search snapshots from #99 (2 Dec 2026), so check them before ordering. The
animation leaves out the smoke alarm for the back top rail, since no product was picked for it.

**What's drawn to scale and what isn't.**
- **To scale:** the plywood (48 × 48 × ¾ in) and the 48 in PVC cube, from the as-built record
  in #38. The canvas is drawn on the three sides the front camera sees.
- **Simplified:** the printer, the AMS lite, the arm, the tool rack and the camera-post foot.
  They are placed after the camera still from 30 Oct.
- **A suggestion:** the pad's size, chosen to cover the printer, the AMS lite and the power strip.
- **A sketch:** the hutch is a front view of the option in #2, not its cut list.

## Regenerating

```bash
pip install pillow imageio-ffmpeg   # imageio-ffmpeg only if ffmpeg isn't on PATH
python animate.py                   # fire-safety-upgrades.gif, ~20 s on 4 cores
python animate.py --stills 12,40    # PNG stills at those times (s), in the current directory
python animate.py --mp4             # also an MP4 (gitignored; upload video to YouTube, not here)
```

The three store colours are the first three slots of a colour-blind-safe categorical palette.
Red (a hazard) and green (done) always come with an icon and a label.
