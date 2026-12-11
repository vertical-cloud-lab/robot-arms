# robot-arms

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25076907.svg)](https://doi.org/10.5281/zenodo.25076907)

6-DOF robot arm work at the Vertical Cloud Lab @ BYU: the AgileX PiPER cell, its wrist
cameras and mounts, the enclosure, and the reliability campaign.

This was split out of [vertical-cloud-lab/byu-vcl](https://github.com/vertical-cloud-lab/byu-vcl)
on 2026-10-09. The arm issues were transferred here, so their old byu-vcl links redirect.
The open pull requests were re-created here from the same branches, and the full commit
history for that work stays on the original branches in byu-vcl.

## PiPER sandbox

- [`PiPER Sandbox Scripts/Teleoperation/`](PiPER%20Sandbox%20Scripts/Teleoperation/):
  drive the PiPER from an SO-101 leader arm on your own computer, with live video. Clone,
  `pip install -r requirements.txt`, `python teleop.py`.
- [`PiPER Sandbox Scripts/Arm Control/`](PiPER%20Sandbox%20Scripts/Arm%20Control/): the
  shared files that power, move, park and simulate the arm (`arm_power.py`,
  `Up_and_Down.py`, `fake_piper.py`).

## Citation

Cite the software archive on Zenodo, [doi:10.5281/zenodo.25076907](https://doi.org/10.5281/zenodo.25076907). It's the concept DOI, which always resolves to the latest release. GitHub's **Cite this repository** button gives the same from [`CITATION.cff`](CITATION.cff).

```bibtex
@software{spiesman2026robotarms,
  title     = {Robot Arms: a low-cost arm cell for a self-driving lab, built in the open by students and AI agents},
  author    = {Spiesman, Josh and
               Policky, Chris and
               Blodgett, Clay and
               Baird, Sterling G.},
  year      = {2026},
  publisher = {Zenodo},
  doi       = {10.5281/zenodo.25076907},
  url       = {https://doi.org/10.5281/zenodo.25076907}
}
```
