"""Workflow 1.1's cycle test: workflow 1's (../Powder-Doser Workflow 1/cycle_test.py), with its
two legs moved quicker and more smoothly, and its contact steps under impedance control.

Everything that isn't a leg is workflow 1's own code, run unchanged: the command line, the
camera's look and centring, the rise from the rest and the park, the back-up after a stop, the
leg files and events.csv. What 1.1 changes (README.md):

- settings11.py: its base speed is workflow 1's 3x (the "should" speed), so --speeds "1:4" is 3x.
- Each leg is three or four moves instead of ten to fourteen: workflow 1's paths, joined with
  their corners rounded (motion.blend), timed as fast as the joints allow with bounded jerk
  (motion.time_path), streamed at 200 Hz. The last 30 mm into the clips or the box keep
  workflow 1's slow approach speed.
- The gripper opens on the way down, and stops waiting as soon as the fingers have stopped.
- In impedance control (--impedance joint, the default; impedance.py), with a spring of
  settings11.SPECS between where the gripper is told to be and where it is: closing on the tube
  and pulling it out of the clips (done as soon as it comes free), closing on it in the box and
  the first 25 mm of the lift, and the push into the clips, which ends when it is seated, or
  stops ("push") if the gear sits on a clip, without pressing harder than the spring's cap.
  --impedance off: those steps in position control, as workflow 1 does them.

Usage (as workflow 1's; never without someone at the arm, and see README.md's checklist first):
    python cycle_test.py --dry-run --go --yes --legs 4             # simulated arm and camera
    python cycle_test.py --dry-run --go --yes --legs 2 --gear-on-clip
    python cycle_test.py --go --legs 2 --impedance off              # 1.1's motion only
    python cycle_test.py --go --legs 2                              # and impedance control
"""
import argparse
import importlib.util
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WF1 = os.path.join(os.path.dirname(HERE), "Powder-Doser Workflow 1")
for p in (WF1, HERE):  # HERE first
    if p in sys.path:
        sys.path.remove(p)
    sys.path.insert(0, p)

import settings as S  # noqa: E402  (workflow 1's)
import settings11 as S11  # noqa: E402

S11.apply(S)  # before workflow 1's cycle_test reads its speeds (BASE)


def _load_wf1_cycle_test():
    spec = importlib.util.spec_from_file_location("wf1_cycle_test", os.path.join(WF1, "cycle_test.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["wf1_cycle_test"] = mod
    spec.loader.exec_module(mod)
    return mod


C = _load_wf1_cycle_test()  # workflow 1's cycle test

import arm as A  # noqa: E402  (workflow 1's)
import arm11  # noqa: E402
import kinematics as K  # noqa: E402
import motion as M  # noqa: E402
import sim as simulation  # noqa: E402  (workflow 1's)
import sim11  # noqa: E402

IMPEDANCE = None        # --impedance (None: settings11.IMPEDANCE_MODE)
GEAR_ON_CLIP = False    # --gear-on-clip (dry run)
P = M.Piece


def move(arm, pieces, label, carried=None, open_by=None):
    """One blended move of several of workflow 1's paths; raises Stopped as workflow 1's go()."""
    result = arm.move(pieces, label, carried=carried, open_by=open_by)
    if result:
        raise C.Stopped(*result)


def axis(yaw_deg):
    """The auger's axis (level), from the gripper's yaw across it."""
    a = math.radians(yaw_deg - 90.0)
    return (math.cos(a), math.sin(a))


def split_at_mm(path, mm):
    """path's first mm (TCP distance) and the rest, sharing the point between."""
    run, prev = 0.0, K.tcp(path[0])
    for i in range(1, len(path)):
        here = K.tcp(path[i])
        run += math.dist(prev, here)
        prev = here
        if run >= mm:
            return path[:i + 1], path[i:]
    return path, path[-1:]


def grip_check(arm, leg):
    """workflow 1's close_on_tube's checks, for the impedance step's before-hook: the reason not to
    go on, or None (and the first leg's reading kept as the tube's)."""
    why = []

    def check(w):
        leg["grip_closed_mm"] = w
        try:
            C.close_on_tube(_Read(arm, w), leg)
        except C.Stopped as e:
            why.append(e.why)
            return e.why
        if getattr(arm, "tube_mm", None) is None:
            arm.tube_mm = w
        return None
    return check, why


class _Read:
    """An arm whose gripper_to just reports w (the fingers already closed, under the spring), so
    workflow 1's close_on_tube makes its checks, word for word, on that reading."""

    def __init__(self, arm, w):
        self._arm, self._w = arm, w

    def gripper_to(self, *_):
        return self._w

    def __getattr__(self, name):
        return getattr(self._arm, name)

    def __setattr__(self, name, value):
        if name.startswith("_"):
            object.__setattr__(self, name, value)
        else:
            setattr(self._arm, name, value)


def contact(arm, path, label, mm_s, which, auger_axis, until, before=None, after=None,
            check=None, why=None, stop_kind=None):
    arm.gripper_finish()  # (a gripper move still going from the last move)
    result = arm.comply(path, label, mm_s, which, auger_axis, until=until, before=before,
                        after=after, before_check=check)
    if why:
        raise C.Stopped("grip", why[0])
    if result:
        # (workflow 1's stop kinds: "fault" holds for a person, any other backs up and parks)
        raise C.Stopped(stop_kind if stop_kind and result[0] != "fault" else result[0], result[1])
    return arm.contact[-1] if arm.contact else {}


def closer(arm):
    return lambda: arm11.GripperJob(arm, S.GRIP_CLOSE_TO_MM, expect_mm=getattr(arm, "tube_mm", None))


def opener(arm, reading):
    return lambda: arm11.GripperJob(arm, reading)


def leg_out(arm, plan, first, leg):
    """Clips -> box. first: from READY; else from just above the clips, where the last leg rose to
    with the gripper open."""
    arm.gripper_start(C.OPEN_GRASP)
    down = [P(plan.down_slow, S.APPROACH_MM_S, "down to the auger")]
    if first:
        down = [P(plan.to_pick, S.MOVE_MM_S, "above the auger"),
                P(plan.down_fast, S.MOVE_MM_S, "down")] + down
    move(arm, down, "down to the auger", open_by="down to the auger")
    check, why = grip_check(arm, leg)
    res = contact(arm, plan.pull, "pull out of the clips", S.PULL_MM_S, "pull", axis(plan.pick_yaw),
                  until="free" if arm.imp else "end", before=closer(arm), check=check, why=why)
    w = leg.get("grip_closed_mm")
    leg["pull_mm"] = res.get("progress_mm")
    leg["pull_peak_n"] = res.get("peak_spring_n")
    if w is not None and C.empty(arm, w):
        C.warn(f"the fingers closed on nothing in the clips ({w:.1f} mm; shut on nothing "
               f"{arm.shut_mm:.1f}): is the auger there?")
    leg["grip_after_pull_mm"] = g = arm.gripper_mm()
    if C.empty(arm, g) and not (w is not None and C.empty(arm, w)):
        C.warn(f"after the pull the fingers shut on nothing ({g:.1f} mm): the auger may have "
               "stayed in the clips")
    move(arm, [P(plan.lift, S.MOVE_MM_S, "lift"),  # (from where the pull came free)
               P(plan.swing, S.MOVE_MM_S, "carry to the box"),
               P(plan.lower_fast, S.MOVE_MM_S, "lower"),
               P(plan.lower_slow, S.APPROACH_MM_S, "lower into the box")],
         "carry to the box", carried=plan.carried)
    leg["grip_before_release_mm"] = arm.gripper_mm()
    arm.gripper_to(C.OPEN_RELEASE)
    leg["released_utc"] = C.utc()
    move(arm, [P(plan.rise, S.MOVE_MM_S, "rise from the box")], "rise from the box")


def leg_in(arm, plan, first_path, leg):
    """Box -> clips. first_path: from READY to over the auger in the box; else from above the box,
    where the last leg rose to."""
    arm.gripper_start(C.OPEN_GRASP)
    move(arm, [P(first_path or plan.to_box_auger, S.MOVE_MM_S, "over the auger in the box"),
               P(plan.down_box_fast, S.MOVE_MM_S, "down"),
               P(plan.down_box_slow, S.APPROACH_MM_S, "down to the auger in the box")],
         "down to the auger in the box", open_by="down to the auger in the box")
    check, why = grip_check(arm, leg)
    lift_slow, lift_rest = split_at_mm(plan.lift_box, S11.BOX_LIFT_MM)
    contact(arm, lift_slow, "lift out of the box", S.APPROACH_MM_S, "box", axis(plan.place_yaw),
            until="end", before=closer(arm), check=check, why=why, stop_kind="lift")
    w = leg.get("grip_closed_mm")
    if w is not None and C.empty(arm, w):
        C.warn(f"the fingers closed on nothing in the box ({w:.1f} mm; shut on nothing "
               f"{arm.shut_mm:.1f}): is the auger there?")
    move(arm, [P(lift_rest, S.APPROACH_MM_S, "lift out of the box"),
               P(plan.lift_box_fast, S.MOVE_MM_S, "lift"),
               P(plan.swing_back, S.MOVE_MM_S, "carry to the clips"),
               P(plan.lower_clips, S.MOVE_MM_S, "lower over the clips")],
         "carry to the clips", carried=plan.carried_back)
    leg["grip_before_release_mm"] = g = arm.gripper_mm()
    if C.empty(arm, g) and not C.STRICT:
        C.warn(f"the gripper is empty over the clips ({g:.1f} mm; shut on nothing "
               f"{arm.shut_mm:.1f}): not pushing; going on to the clips")
        arm.gripper_to(C.OPEN_GRASP)
        leg["released_utc"] = C.utc()
        move(arm, [P([arm.joints(), plan.rise_clips[-1]], S.MOVE_MM_S, "up from over the clips")],
             "up from over the clips")
        return
    # (impedance: the fingers let go while the spring holds it seated; position control: as
    # workflow 1, its current check first, so a bad push backs up with the auger still held)
    res = contact(arm, plan.push_in, "push into the clips", S.PULL_MM_S, "push",
                  axis(plan.pick_yaw), until="end",
                  after=opener(arm, C.OPEN_GRASP) if arm.imp else None, stop_kind="push")
    leg["push_peak_n"] = res.get("peak_spring_n")
    leg["push_kind"] = res.get("kind")
    if arm.imp is None:
        C.check_push(arm)  # workflow 1's current check (position control)
        arm.gripper_to(C.OPEN_GRASP)
    leg["released_utc"] = C.utc()
    move(arm, [P(plan.rise_clips, S.MOVE_MM_S, "rise from the clips")], "rise from the clips")


class SimCell(sim11.SimCell11):
    """--dry-run: workflow 1's simulated cell, with an arm that answers MIT-mode commands."""

    def __init__(self, *a, **k):
        k.setdefault("gear_on_clip", GEAR_ON_CLIP)
        super().__init__(*a, **k)


_ARM = None


def connect(dry_run=False, sim=None, can="can0"):
    global _ARM
    _ARM = arm11.connect(dry_run, sim, can, IMPEDANCE)
    return _ARM


_wf1_back_up = C.T.back_up


def back_up(arm, rec):
    """After a stop: workflow 1's back-up, at workflow 1's own 1x speeds, not 1.1's."""
    C.set_speed(1.0 / S11.SPEED_BASE)
    return _wf1_back_up(arm, rec)


def main():
    global IMPEDANCE, GEAR_ON_CLIP
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--impedance", choices=("joint", "cartesian", "off"), default=None,
                    help="the contact steps' control (default: settings11.IMPEDANCE_MODE)")
    ap.add_argument("--gear-on-clip", action="store_true",
                    help="--dry-run: the simulated auger's gear lands on a clip in the push")
    ours, rest = ap.parse_known_args()
    if "-h" in rest or "--help" in rest:
        print(__doc__)
        print("1.1's own options:\n  --impedance {joint,cartesian,off}\n  --gear-on-clip\n"
              "Workflow 1's options follow.\n")
    IMPEDANCE, GEAR_ON_CLIP = ours.impedance, ours.gear_on_clip
    sys.argv = [sys.argv[0]] + rest
    C.leg_out, C.leg_in = leg_out, leg_in
    A.connect = connect
    simulation.SimCell = SimCell
    C.T.back_up = back_up
    try:
        return C.main()
    finally:
        if _ARM is not None and _ARM.timing:
            print("1.1 moves (label, planned s, taken s):", flush=True)
            for row in _ARM.timing:
                print("  ", row, flush=True)
            for row in _ARM.contact:
                print("   contact:", row, flush=True)


if __name__ == "__main__":
    sys.exit(main())
