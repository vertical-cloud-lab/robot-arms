# Figures: how impedance control works on the PiPER (issue #121)

`python make_figures.py` regenerates all four (`--no-gif` skips the GIF). It needs numpy,
matplotlib and pillow, and it never talks to the arm.

- `impedance_loop.png`: MIT mode as a block diagram. The driver measures joint position and
  speed and commands torque, `τ = kp(q* − q) + kd(q̇* − q̇) + t_ref`, so the stiffness is
  imposed from position, not measured from current. A side box shows the opposite approach
  (admittance), which needs a force sensor the PiPER doesn't have.
- `stiffness_measure.png`: (a) how you'd measure the stiffness you actually got, K = ΔF / Δx
  (**simulated**, illustrative numbers); (b) real motor current from the 10 Dec cycle test:
  normal pushes into the clips (legs 2, 4, 6) against leg 8, which pushed onto a clip.
  Position control held within 0.19° while J2's torque rose by about 7.6 N·m.
- `piper_sensing.png`: everything the PiPER reports over CAN (piper_sdk 0.6.2), what it
  doesn't have (no joint torque sensors, no wrist force/torque sensor, no IMU), and what
  the cell adds (cameras and AprilTags).
- `spring_vs_position.gif`: a 1-D cartoon (illustrative numbers). The surface is 0.6 mm
  higher than planned; position control pushes until the protective stop trips, and a
  1 N/mm spring presses with under 1 N.
- `data/push_currents_20261210.csv`: the push steps behind panel (b), copied out of PR #83's
  traces (`session-20261210/cycles/traces`). If those traces are present, or
  `WF1_TRACES=<folder>` is set, the script rebuilds the CSV from them first.
