# WRTG 316 research paper

> **Note:** this is a working draft, and the paper will be rewritten. Grey notes in square
> brackets in the PDF mark parts that are still to be written, and `CHECK` comments in the
> `.tex` files mark facts still to confirm.

The research report for WRTG 316, *When Is a Low-Cost Robot Arm Good Enough for a Self-Driving
Lab?*, drafted in the steering session WRTG-Paper-5
([#108](https://github.com/vertical-cloud-lab/robot-arms/issues/108)).

- `paper.tex` is the main file and inputs each part from `sections/`; `paper.pdf` is the built
  paper.
- `sources.tex` holds the IEEE reference entries, and `ieee-style/` builds the one-page IEEE
  citation-style page attached at the end.
- `figures/` holds Figure 1, reprinted from Harazono *et al.* (2024) under its CC BY-NC-ND 4.0
  license.
- `paper checklist.md` and `transfer summary.md` are planning notes from the session.

Build from this folder with `tectonic -X compile --synctex --keep-logs paper.tex`.
