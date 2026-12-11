# Sources for the #betterposter version

The poster carries no references or issue numbers (powder-doser PR 227: "Track that yourself
internally somewhere else. Don't muddy the poster"), so they are here. Times are Mountain Time
unless marked UTC.

## Words and numbers

| On the poster | Source |
|---|---|
| The billboard | Option 5 of the eight in `billboard-options.png`, picked by Chris on PR #102 (10 Dec 2026): "A $3k robot arm could take over repetitive lab tasks, so researchers can go home at night". The options grew from the base sentence in Sterling's request on PR #102, "A $3k robot arm, programmed by AI and guided by a camera, can take over repetitive lab tasks" |
| PiPER **$3,150** | AgileX PiPER quote, Sep 2025 ([borysgroup/aurora-cloud-infra#4](https://github.com/borysgroup/aurora-cloud-infra/issues/4)), the first draft's reference [1] |
| UR5e **≈ $35,000**, "$25k to $200k", "8 to 60 times" and the mosaic's prices | See [Arm prices](#arm-prices) below. 8 to 60 times is $25k and $200k over the PiPER's $3,150, rounded |
| "Auger, 3 December … gripped it 4 of 4 times, but a current limit stopped each pull" | Runs 1–4, evening of 3 Dec (4 Dec UTC), all graded C by Chris ([`results.csv`](https://github.com/vertical-cloud-lab/robot-arms/blob/909e075/PiPER%20Sandbox%20Scripts/Powder-Doser%20Workflow%201/session-20261204/results.csv), PR #83), as in `../data/auger-trials.csv`. J5 drew more than its 4.5 A limit in runs 3 and 4 |
| "Auger, 10 December … new current check: 3 of 3 into the box" (out of the clips and into the box) | Runs 5–7, 10 Dec 2026 21:21, 22:03 and 22:47 UTC, all graded A, 71, 81 and 80 s ([`results.csv`](https://github.com/vertical-cloud-lab/robot-arms/blob/46cd098/PiPER%20Sandbox%20Scripts/Powder-Doser%20Workflow%201/session-20261210/results.csv), PR #83). Before run 5 the fixed current limits were replaced by a check for sudden jumps in current (1 A), off during the pull. Run 6 gripped the white end of the auger; its black end landed short of the box's cavity (Chris, 22:24 UTC), so run 7 let go 10 mm further along. Run 7's A is the script's grade, which it asked Chris to confirm |
| "Now the arm moves the auger every time, but 3 runs can't show the 99 in 100" | Runs 5–7 above, against the lab's 99 % target below |
| "Next: 30 runs in a row, then a loop until it fails" (the loop puts the auger back into the clips) | PR #83, 10 Dec: the 30-run session the run 6 and 7 reports set up, and Josh's loop (22:13 UTC: drop the auger in the box, pick it up, put it back in the clips, and repeat "until failure") |
| "Chance a 50-step run finishes with no help": 95 % → 8 %, 98 % → 36 %, 99 % → 61 %, 99.9 % → 95 % | A 50-action run with no human help: p<sup>50</sup>, the series model (NIST/SEMATECH e-Handbook §8.1.8.2), as in the first draft's reliability chart |
| "Our target: 99% per step" | The lab's target in the PiPER reliability pre-registration, draft v2 (#21) |
| Josh's request | [#19](https://github.com/vertical-cloud-lab/robot-arms/issues/19), opened 9 Oct 2026: "use the PiPER's camera to see the tape. … Do you feel confident that you could control the arm to move and pick it ?", shortened with ellipses to "…use the PiPER's camera to see the tape … pick it?" for 21 pt (PR #102, 11 Dec) |
| Chris's first request | [PR #83, 3 Dec 2026 23:40 UTC](https://github.com/vertical-cloud-lab/robot-arms/pull/83): "I have the calibration card ready and I am waiting for you to grab it with the arm.", shortened to "I have the calibration card ready … grab it with the arm." for 21 pt |
| Clay's request | [PR #83, 10 Dec 2026 22:54 UTC](https://github.com/vertical-cloud-lab/robot-arms/pull/83) (3:54 pm), on the poster as "…pick it up from the box and put it in the clips." (until 11 Dec it also had "… it is off by about a centimeter…"): "run a test now where you pick it up from the box and put it in the clips. … it was a little bit too far/ not centered in the direction of the E-stop edge of the table (it is off by about a centimeter) in both cases so watch out for that and adjust as needed." It replaced Chris's request of 3 Dec ("…start a workflow of moving the auger from the clamps to the box"), at Chris's request on PR #102 |
| "Done, first try 😎" | Clay's test, 10 Dec 2026 23:25–23:27 UTC ([PR #83](https://github.com/vertical-cloud-lab/robot-arms/pull/83)): the arm picked the auger up out of the box and pushed it into the clips, graded A, 74 s ([`results.csv`](https://github.com/vertical-cloud-lab/robot-arms/blob/273902b/PiPER%20Sandbox%20Scripts/Powder-Doser%20Workflow%201/session-20261210/back-to-clips/results.csv)). It was the first box-to-clips run. The wording is Chris's on PR #102 (11 Dec 2026): "say that it completed the task on the first try with a cool sunglasses face emoji", shortened to fit the caption on one line |
| "Wrist cameras" | Two: the gripper mount carries an HQ Camera and a Camera Module 3 Wide on a Pi 5 (#4, PR #10). The poster said "two, on the gripper" under the name until 11 Dec |
| "Back camera" | The back camera (eufi), on the back-right post (#40, #61). The poster said "on the right-hand post" under the name until 11 Dec |
| Picture credit, "Photos, cropped: Szymanski 2023 (M. Sargent, Berkeley Lab), Dai 2024, MacLeod 2022, Vescovi 2023. CC BY 4.0." | The short form of the mosaic rows in [Pictures](#pictures) below (Vescovi 2023 is two photos) |
| Live-stream QR code | [*PiPER arm front cam Livestreams Playlist*](https://www.youtube.com/playlist?list=PLEplFHLNPMWo) on BYU VCL Hardware Streams (#61). Each broadcast gets a new link; the playlist keeps one. Checked over the YouTube Data API on 10 Dec 2026: public, 4 broadcasts, the latest ([`h5TJ0nLUljU`](https://www.youtube.com/watch?v=h5TJ0nLUljU)) live since 20 Nov 2026 15:28 UTC |
| Auger-video QR code | [`youtu.be/SLOu14lP1x4`](https://youtu.be/SLOu14lP1x4), *PiPER auger pick-and-place: autonomous runs vs teleop, 3 Dec 2026* (PR #83) |
| HIYER line | The template's sentence ("This work was performed in the High Impact BYU Experiential Research (HIYER) program within the BYU Department of Mechanical Engineering."), shortened to fit one line at 21 pt: "This work was done in the High Impact BYU Experiential Research (HIYER) program, BYU Mechanical Engineering." |
| Loan line | The first draft's acknowledgement, still in brackets until confirmed |

## Pictures

| File | Shows | Source |
|---|---|---|
| `images/cell-real.jpg` | The cell, front camera (mpzy), full 4608 × 2592 frame, 4 Dec 2026 01:05 UTC, columns 576 to 4608 | robot-arms `909e075` `PiPER Sandbox Scripts/Powder-Doser Workflow 1/session-20261204/fits/cell_0105utc.jpg` (`make_images.py`) |
| `images/cell-twin.jpg` | **Simulation.** The MuJoCo twin from the same camera, same crop | robot-arms `2600668` `PiPER Sandbox Scripts/Digital Twin` (PR #77), rendered by `twin/render_front.py` with the camera fit in `909e075` `…/Powder-Doser Workflow 1/calibration.json` |
| `images/chain-tape.jpg` | The arm over the tape roll, test 2, run 4, 16 Oct 2026 | `a84f477` `docs/static/images/tape_pick.jpg` (from [`M5MEyZLKfgI`](https://youtu.be/M5MEyZLKfgI)), cropped clear of the clip's labels |
| `images/chain-calibration.jpg` | The arm holding the calibration card before the front camera, 3 Dec 2026 | `909e075` `…/calibration-20261203/validate_poses.jpg`, first of four panels |
| `images/chain-auger.jpg` | The gripper closed on the auger, 3 Dec 2026. No longer on the poster | `909e075` `…/session-20261204/diag_closed.jpg` |
| `images/chain-clips.jpg` | Clay's test, 10 Dec 2026 23:27 UTC: the auger back in the clips, gear between them, pushed in by the arm; the box empty behind it. The green outlines and numbers are the camera's tag detections | `273902b` `…/session-20261210/back-to-clips/images/spot1_run01_after.jpg` (mpzy, 1600 × 900), box (590, 528, 1030, 796) (`make_images.py`) |
| `images/heads/*.jpg` | The authors: Josh (`jss265`), Chris (`chris-policky`), Clay (`claytonblodgett`) and Sterling (`sgbaird`) | Each one's GitHub profile photo, `https://github.com/<login>.png`, 460 × 460, downloaded 10 Dec 2026 at Chris's request on PR #102 |
| `../images/wrist-camera.jpg`, `../images/back-right-camera.jpg` | The wrist and back cameras' feeds | The first draft's camera row, cropped as it cropped them |
| `images/mosaic-alab.jpg` | A-Lab, Berkeley: a UR5e at the X-ray diffractometer | Szymanski, N. J. et al. *Nature* 624, 86–91 (2023), [doi:10.1038/s41586-023-06734-w](https://doi.org/10.1038/s41586-023-06734-w), Fig. 1, photo 3, box (1579, 751, 2144, 1103) of the 2151 × 1123 figure. Photo M. Sargent, Berkeley Lab. CC BY 4.0, cropped |
| `images/mosaic-liverpool.jpg` | Liverpool: the KUKA mobile arm reaching into an instrument | Dai, T. et al. *Nature* 635, 890–897 (2024), [doi:10.1038/s41586-024-08173-7](https://doi.org/10.1038/s41586-024-08173-7), Extended Data Fig. 1, right-hand gripper photo, box (1587, 686, 2123, 1148). CC BY 4.0, cropped |
| `images/mosaic-ada.jpg` | Ada, UBC: a UR5e between the N9 thin-film robot and the XRF microscope | MacLeod, B. P. et al. *Nat. Commun.* 13, 995 (2022), [doi:10.1038/s41467-022-28580-6](https://doi.org/10.1038/s41467-022-28580-6), Fig. 2a, box (0, 115, 1996, 956), below the publisher's labels. CC BY 4.0, cropped |
| `images/mosaic-polybot.jpg` | Polybot, Argonne: a UR5e beside a Chemspeed platform | Vescovi, R. et al. *Digital Discovery* 2, 1980–1998 (2023), [doi:10.1039/D3DD00142C](https://doi.org/10.1039/D3DD00142C); the label-free photo in Fig. 15 (left), from the source of [arXiv:2308.09793v2](https://arxiv.org/abs/2308.09793) (`Figs/polybot_for_rpl.pdf`). arXiv v2 is CC BY 4.0, cropped |
| `images/mosaic-argonne-rpl.jpg` | Argonne's Rapid Prototyping Lab: a PreciseFlex 400 on a 2 m rail | The same paper, Fig. 7 (left), label-free photo from the arXiv source (`Figs/layout.pdf`). CC BY 4.0, cropped |
| `images/mosaic-piper.jpg` | Ours: the PiPER in the cell | `909e075` `…/session-20261204/fits/cell_0105utc.jpg`, box (1660, 640, 3160, 1490) (`make_images.py`) |
| `../images/vcl_logo.png`, `../images/byu_logo.png` | Logos | powder-doser `5cf268a` `docs/poster/multi-doser/landscape-c/assets/` |
| `../fonts/PosterSans-*.woff2` | Lato 2.015, renamed as its licence requires (`../fonts/OFL-PosterSans.txt`) | powder-doser `5cf268a` `docs/poster/multi-doser/fonts/` |
| 😎 in Clay's caption | The system's colour emoji font, not a file here: Noto Color Emoji (SIL Open Font License 1.1) on the Linux runner that built `poster.pdf` | `.emoji` in `poster.html` |

## Arm prices

Prices are approximate US dollars for the arm alone, as compiled on 10 Dec 2026. Where no list
price exists the figure is an estimate and says so. The request on PR #102 suggested "~$50k for
UR"; the list prices found for a UR5e are $30,000 to $40,000, so the poster says ≈ $35,000.

| Arm | On the poster | Source |
|---|---|---|
| Universal Robots **UR5e** (A-Lab ×2, Ada, Polybot) | ≈ $35,000; "$35k", "2 × $35k" | Vention, "$34,527 USD" (arm, control box and pendant; listing now marked obsolete): [vention.com](https://vention.com/parts/universal-robots-ur5e-collaborative-robot-arm-2445). Standard Bots, "$30,000 to $40,000" (2025 reseller data): [standardbots.com](https://standardbots.com/articles/universal-robot-price) |
| KUKA **KMR iiwa** mobile manipulator (Liverpool) | "$65–200k" | A. Cooper in *BBC Science Focus*, 20 Oct 2020: "Mobile robots of this kind cost between £50,000 and £150,000" ([sciencefocus.com](https://www.sciencefocus.com/future-technology/kuka-mobile-robot)), converted at about $1.30 per pound and rounded. The LBR iiwa arm alone is "$60,000–$70,000" new ([standardbots.com](https://standardbots.com/articles/kuka-robot-pricing)). No KUKA list price was found. That the Dai et al. platform is a KMR iiwa is inferred from the same lab's Lunt et al., *Chem. Sci.* 15, 2456 (2024) |
| Precise Automation **PreciseFlex 400** on a 2 m rail (Argonne RPL) | "~$25k" | **Estimate.** No new list price was found; used units sell for €11,400 (2021 unit, machineseeker.com) to $18,995 (DOTmed). The "~" marks it |
| North Robotics **N9** (Ada) | "+" after $35k | No price was found anywhere (quote only), so the poster gives it no figure |
| AgileX **PiPER** (ours) | $3,150; "$3k" | The lab's quote ([borysgroup/aurora-cloud-infra#4](https://github.com/borysgroup/aurora-cloud-infra/issues/4)). For comparison, AgileX's own store lists the arm alone at US$1,999 ([global.agilex.ai](https://global.agilex.ai/products/piper-6-dof-robotic-arm)) and the US distributor at $3,500 plus $500 for the gripper ([roboticscenter.ai](https://www.roboticscenter.ai/store/product/agilex-agilex-piper)) |

Left out of the mosaic: Rainbow (NC State; *Nat. Commun.* 16, 7841, 2025), whose CC BY-NC-ND
licence forbids drawing a price tag on its photo; Lunt et al. (CC BY-NC 3.0, small photos); and
the AI-Chemist (USTC; *Natl. Sci. Rev.* 2022), whose photo is 346 px wide. Coscientist ran an
Opentrons OT-2 and Emerald Cloud Lab with no arm. Burger et al. (*Nature* 2020) and CRESt
(*Nature* 2025) are not open access, and ORGANA has no reuse licence.
