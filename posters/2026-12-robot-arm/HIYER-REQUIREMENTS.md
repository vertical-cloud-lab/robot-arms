# HIYER poster requirements, and how this poster meets them

HIYER (ME 497R) gives two sets of instructions. Neither was in this repo before. Both came from
powder-doser, where Ethan's three-auger poster uses them:

- **The handout**, *Presenting your results*, ME 497R, August 2026, 3 pages:
  [`PosterHandout_v1.pdf`](https://github.com/user-attachments/files/35893777/PosterHandout_v1.pdf),
  attached on [powder-doser PR 227](https://github.com/vertical-cloud-lab/powder-doser/pull/227).
  Pages 1–2 are planning questions and a page for sketching visuals. Page 3 is the checklist below.
- **The PowerPoint template.** Its rules are written in the placeholders of the "3 columns"
  layout. Ethan's first draft
  ([`three-auger-poster-draft1.pptx`](https://github.com/vertical-cloud-lab/powder-doser/blob/dc01bae/docs/poster/three-auger/three-auger-poster-draft1.pptx),
  powder-doser #225) still carries that layout.

The handout isn't copied into this repo. The checklist is summarised here.

## Size, deadline and acknowledgement

- **Size is not confirmed.** The template's slide is 26.7 × 20 in, and HIYER told students that
  the slide is sized for how it will be printed. The template's notes say the columns are
  13.33 in wide, which makes the board **40 × 30 in** (the slide at 150 %). In the powder-doser
  poster review on 4 Dec (`docs/poster/2026-12-04-poster-review-transcript.md` there, [37:45]–[38:40]),
  Sterling asked for an e-mail to HIYER about the maximum length and width. No answer is
  recorded in either repo.
- This poster is **48 × 36 in**, the same 4 : 3 shape, so it scales to 40 × 30 in exactly
  (83.3 %) with no layout changes. See the type-size table below for what that does.
- **Deadline.** The file goes to BYU print services by the last day of class; posters are presented
  in finals week (15 Dec 2026 for this one, from #98).
- **HIYER must be acknowledged.** The template's wording: "This work was performed in the High
  Impact BYU Experiential Research (HIYER) program within the BYU Department of Mechanical
  Engineering." It also says to ask your professor what else to acknowledge, such as funding.

## Checklist (handout p. 3) against this poster

| Item | Status here |
|---|---|
| **Title** not in all caps | ✅ |
| Title broad enough for non-experts | ✅ No acronyms in it |
| Title about 72 pt (1 in capitals) | ✅ 90 pt at 48 × 36 in, 75 pt at 40 × 30 in |
| **Authors**: main contributor first | ❓ Josh Spiesman is first; confirm that's the main contributor |
| Professors at the end | ✅ Sterling G. Baird last |
| **Acknowledgements** bottom right | ✅ Position. ❌ HIYER sentence missing; funding is still `[FUNDING SOURCE]` |
| **References** bottom right, cited where used | ✅ [1]–[7], each cited in place; smaller type is allowed here |
| **Layout** read top-to-bottom, left-to-right | ✅ Three columns |
| Headings easy to find, about 44 pt | ✅ 54.6 pt (45.5 pt at 40 × 30 in) |
| Motivation / Introduction section | ✅ "The problem" |
| Methods / Approach section | ✅ "Our approach" |
| Results section | ✅ "Our experiments": first grasps, and 4 of 90 auger trials so far (#83) |
| **Conclusion** section that connects back to the motivation | ❌ None. The poster ends on the auger chart; nothing returns to the 99 % target |
| Background a single colour, enough contrast | ✅ Light grey with white cards; dark title band |
| Enough whitespace | ✅ |
| **Visuals** tell most of the message | ✅ |
| Each visual has a caption | ⚠️ Camera plan, cameras, grasps and reliability curve have one; the auger chart has a results line under it; the task-workflow strip has none |
| Data visuals have units and scales | ✅ Axes labelled in % and trial counts |
| **Text** in succinct bullets, no paragraphs over 4 sentences | ✅ |
| Body text about 32 pt | ✅ 33 pt at 48 × 36 in. ⚠️ 27.5 pt at 40 × 30 in |
| All text legible at print size | ⚠️ Smallest non-reference text: camera specs and notes 25.5 pt, grasp-failure caption 23.9 pt, QR labels 15 pt, auger results line 27 pt. At 40 × 30 in these are 21, 20 and 12.5 pt |

The template adds three rules the handout doesn't: title in **Title Case** (this title is in
sentence case), **one short sentence per section** with the section name in bold, and text of
"roughly **21 pt** font or larger". Sterling's advice in the 4 Dec review was to drop the
template itself but keep its slide size.

**The template's 21 pt is measured on its 26.7 × 20 in slide, not at print size** (checked on
11 Dec 2026, PR #102). Its own text boxes are set in slide points: the box that gives the rule is
21.33 pt, and the title box ("roughly 48 pt") is 48 pt. At 150 % those are 32 pt and 72 pt, the
handout's body and title sizes. So on a 40 × 30 in board the rule means about 32 pt, and on this
48 × 36 in poster about 38 pt.

**The #betterposter version (`betterposter/`, on the 26.7 × 20 in slide) meets it:** every line
is at least 21.1 pt on the page, the picture credit included, and its `build.py` fails on anything
under 21 pt (Chris's request on PR #102, 11 Dec 2026). The tables in this file are about the
48 × 36 in first draft in this folder, which wasn't changed.

## Type sizes at each print size

| Element | 48 × 36 in | 40 × 30 in | Handout asks |
|---|---|---|---|
| Title | 90 pt | 75 pt | ~72 pt |
| Section headings | 54.6 pt | 45.5 pt | ~44 pt |
| Body | 33 pt | 27.5 pt | ~32 pt |
| Captions | 30 pt | 25 pt | — |
| Smallest labels (specs, notes) | 25.5 pt | 21.3 pt | template: ≥ ~21 pt on the 26.7 × 20 in slide, ≈ 32 pt at 40 × 30 in |
| References | 19.5 pt | 16.3 pt | may be smaller |
