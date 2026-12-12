#!/usr/bin/env python3
"""Powder-Doser Workflow 1: pick the auger out of its holder, place it in a box, and grade the
run. Repeat for 30 runs at each of 3 box spots to measure repeatability and accuracy (PR #83).

    python auger_test.py --dry-run --spot 1 --runs 3 --go --yes   # simulated arm and camera
    ~/piper-venv/bin/python auger_test.py --spot 1                 # on mpzy: look and plan only
    ~/piper-venv/bin/python ~/arm_power.py run -- \\
        ~/piper-venv/bin/python auger_test.py --spot 1 --runs 30 --go

Without --go nothing moves: it looks, plans, prints the plan and saves results/plan.jpg.

Back to the clips: --back-to-clips makes each run a round trip: clips -> box, a pause of
settings.BOX_PAUSE_S, then it picks the auger up out of the box (by the same white part) and
pushes it back down into the clips, slowly and with no spike check (contact expected), lets go
and rises. --from-box does only that return, for an auger already lying in the box. Each checks
the camera first: the clamp's own tags (settings.HOLDER_CLIP_TAGS) show only when the clips
are empty.
For the first runs on the real arm, --until above (stop over the auger) and --until grasp
(close on it and let go, no pull) check the setup one step at a time.

With nobody at the keyboard (an @claude run), add --yes --reset-s 15: every suggested grade is
taken, and between runs the arm waits 15 s at READY for the auger to be put back. Files on the
Pi steer it instead of the keyboard (see REMOTE below): HOLD pauses before the next run, STOP
finishes and parks, and after a stop the arm holds until RECOVER (back up and park) or STOP
(leave it holding) appears.

Currents (LIMITS.md): this script sets no current limit; the arm's own protections do. It
stops a move only on a spike where nothing should touch the arm (a joint's current jumping by
more than settings.SPIKE_A), or a stall (a joint far behind its target). The pull out of the
clips expects contact, so it has no spike check. Every move logs each joint's highest current
and biggest jump to results/currents.csv, and every reading to results/traces/. --spike-a and
--grip-effort-nm try other spike checks and another squeeze for a session, without editing
settings.py.

One run:
  1. LOOK   a still from mpzy's camera; find the holder and the box by their AprilTags.
  2. PLAN   every pose and path, checked before the arm moves: reach, J1's range, J6's 90 deg
            window, the keep-out boxes (the A1 mini) and the table.
  3. PICK   above the auger, open, straight down, close, check the fingers stopped on the
            tube, pull straight up out of the clips (slowly), check it is still held.
  4. PLACE  carry it over the box at a safe height, straight down, open, straight up, READY.
  5. GRADE  a suggested grade from what happened; the operator confirms or changes it.
  6. LOG    a row in results/results.csv, and the before and after stills.

Grades (PR #83):
  A  found, picked up out of the holder and placed in the box
  B  found and picked up, but not placed in the box
  C  found, but not picked up
  D  not found (the holder's tags weren't seen, or the gripper closed on nothing)
  F  the test failed completely (no safe plan, an arm fault, ...)
"""
import argparse
import csv
import datetime as dt
import math
import os
import sys
import time

import arm as A
import kinematics as K
import settings as S
import vision as V

HERE = os.path.dirname(os.path.abspath(__file__))
# REMOTE: files that steer a --yes session in place of the keyboard (touch / rm them over SSH).
HOLD, STOP, RECOVER = "/tmp/auger_test.hold", "/tmp/auger_test.stop", "/tmp/auger_test.recover"
TUBE_READING = S.GRIPPER_CLOSED_READING_MM + S.AUGER_TUBE_DIAMETER_MM
FIELDS = ["time_utc", "session", "spot", "run", "grade", "suggested", "why", "note",
          "holder_x", "holder_y", "holder_z", "holder_yaw", "holder_fit_px",
          "box_x", "box_y", "box_z", "box_yaw", "box_fit_px",
          "grip_closed_mm", "grip_after_pull_mm", "grip_before_release_mm",
          "auger_in_box_x", "auger_in_box_y", "auger_in_box_yaw", "seconds",
          "image_before", "image_after", "back_grade", "back_why", "grip_in_box_mm"]


class PlanError(Exception):
    """No safe way to do this run; the message says why. Nothing has moved."""


# ---------------------------------------------------------------- 1. LOOK
class Eyes:
    """The camera (or, with --dry-run, the simulated cell's) and what it last saw."""

    def __init__(self, args, sim=None):
        self.sim, self.args = sim, args
        if sim:
            self.camera = sim.camera
        else:
            self.camera = V.Camera.load()
            if self.camera is None and args.go:
                raise SystemExit(f"no {S.CALIBRATION_FILE}: run calibrate.py first (README)")
            if self.camera is None:
                print(f"WARNING: no {S.CALIBRATION_FILE} yet, so positions are settings.py's "
                      "rough guess of the camera: fine for checking the tags are seen, not for "
                      "moving", flush=True)
                self.camera = V.Camera.nominal()
        self.known_z = {}  # each object's height from its last look with 2+ tags
        self.found_once = None  # --look-once: (holder, box) from the first run's look
        if len(S.HOLDER_TAGS) == 1:  # one tag can't give the holder's height: settings.py does
            self.known_z["holder"] = S.HOLDER_AXIS_HEIGHT_MM
        if S.BOX_ON_TABLE:  # the box's height is known, so its tags fit only x, y and yaw
            self.known_z["box"] = S.BOX_FLOOR_MM

    def look(self, name):
        """(holder, box, detections, image): where the holder and the box are (None if not
        seen), from a new still. A 1600 px copy with the tags marked is kept as
        results/images/<name>.jpg (the full 12 MP still would fill the Pi's card)."""
        path = os.path.join(self.args.results, "images", f"{name}.jpg")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        image = self.sim.capture() if self.sim else V.capture("/tmp/powder_doser_w1_still.jpg")
        det = V.detect(image)
        V.annotate(image, det, self.camera, path=path)
        found = {}
        for key, tags, size in (("holder", S.HOLDER_TAGS, S.HOLDER_TAG_SIZE_MM),
                                ("box", S.BOX_TAGS, S.BOX_TAG_SIZE_MM)):
            f = V.locate(det, tags, size, self.camera, self.known_z.get(key))
            if f is not None and len(f.tags) >= 2:
                self.known_z[key] = f.z
            found[key] = f
        return found["holder"], found["box"], det, image

    def auger_in_box(self, det, box):
        """Where the auger's own tag (settings.AUGER_TAG) is in the box frame: (x, y, yaw) of
        the auger's middle and direction, or None if there's no auger tag or it wasn't seen."""
        if not S.AUGER_TAG or S.AUGER_TAG["id"] not in det or box is None:
            return None
        tag = {S.AUGER_TAG["id"]: S.AUGER_TAG["pos"]}
        z = box.z + S.BOX_LEDGE_MM + S.AUGER_TUBE_DIAMETER_MM / 2  # lying on the box's ledges
        f = V.locate(det, tag, S.AUGER_TAG["size_mm"], self.camera, z)
        if f is None:
            return None
        c, s = math.cos(math.radians(box.yaw)), math.sin(math.radians(box.yaw))
        dx, dy = f.x - box.x, f.y - box.y
        return c * dx + s * dy, -s * dx + c * dy, K.wrap90(f.yaw - box.yaw)


# ---------------------------------------------------------------- 2. PLAN
def nudged(p, obj):
    """p (a grasp or release point on obj, arm frame) moved settings.REACH_SHIFT_MM across
    obj's long axis, away from the arm's base (toward it when negative)."""
    a = obj.axis()
    c = [-a[1], a[0], 0.0]  # across the object, level
    if c[0] * p[0] + c[1] * p[1] < 0:  # pointing away from the base
        c = [-v for v in c]
    return K.add(p, c, S.REACH_SHIFT_MM)


class Plan:
    """Every pose and path of one run, worked out and checked before anything moves.
    back: also the return, out of the box and back into the clips (from_box: only that)."""

    def __init__(self, holder, box, ready, back=False, from_box=False):
        up = [0.0, 0.0, 1.0]
        self.back = back or from_box
        # The pick: the fingers close across the auger, at GRASP_OFFSET_MM from its middle.
        self.grasp = nudged(holder.to_arm((S.GRASP_OFFSET_MM, 0.0, 0.0)), holder)
        self.pick_yaw = K.wrap90(holder.yaw + 90.0)
        # Carry height: the auger's lowest point (its gear) CARRY_CLEARANCE_MM above the
        # clips' tops and the box's rim.
        top = max(self.grasp[2] + S.HOLDER_CLIP_TOP_ABOVE_AXIS_MM,
                  box.z + S.BOX_WALL_HEIGHT_MM)
        self.carry_z = top + S.CARRY_CLEARANCE_MM + S.AUGER_GEAR_DIAMETER_MM / 2
        above_grasp = K.add(self.grasp, up, S.APPROACH_MM)
        pulled = K.add(self.grasp, up, S.PULL_MM)
        carry_pick = [self.grasp[0], self.grasp[1], max(self.carry_z, above_grasp[2])]
        try:
            q = K.ik(carry_pick, self.pick_yaw)
            self.to_pick = K.joint_line(ready, q)
            self.down_fast = K.line(q, carry_pick, above_grasp, self.pick_yaw, self.pick_yaw)
            self.down_slow = K.line(self.down_fast[-1], above_grasp, self.grasp, self.pick_yaw,
                                    self.pick_yaw)
            q_grasp = self.down_slow[-1]
            self.pull = K.line(q_grasp, self.grasp, pulled, self.pick_yaw, self.pick_yaw)
            self.lift = K.line(self.pull[-1], pulled, carry_pick, self.pick_yaw, self.pick_yaw)
        except K.IKError as e:
            raise PlanError(f"the pick: {e}")
        # What the gripper holds: the auger's axis in the flange frame (toward its gear end).
        R, _ = K.tool(q_grasp)
        axis = holder.axis()
        self.carried = ([sum(R[i][k] * axis[i] for i in range(3)) for k in range(3)],
                        S.GRASP_OFFSET_MM)
        # The place: the auger along the box, its middle RELEASE_SHIFT_MM from the box's middle
        # toward tag 49, its gear RELEASE_HEIGHT_MM above the floor. The fingers close across
        # the box.
        self.place_yaw = K.wrap90(box.yaw + 90.0)
        middle = nudged(box.to_arm((S.RELEASE_SHIFT_MM, 0.0,
                                    S.RELEASE_HEIGHT_MM + S.AUGER_GEAR_DIAMETER_MM / 2)), box)
        try:
            self.release = list(middle)
            for _ in range(3):  # the TCP holds the auger GRASP_OFFSET_MM from its middle
                q = K.ik(self.release, self.place_yaw, q)
                d = self.auger_axis(q)
                self.release = K.add(middle, d, S.GRASP_OFFSET_MM)
            q_release = K.ik(self.release, self.place_yaw, q)
            if abs(K.dot(self.auger_axis(q_release), box.axis())) < math.cos(math.radians(5)):
                raise PlanError("the auger wouldn't line up with the box")
            above_box = K.add(self.release, up, S.APPROACH_MM)
            carry_box = [self.release[0], self.release[1], max(self.carry_z, above_box[2])]
            self.swing = K.swing(self.lift[-1], carry_pick, carry_box, self.pick_yaw,
                                 self.place_yaw)
            self.lower_fast = K.line(self.swing[-1], carry_box, above_box, self.place_yaw,
                                     self.place_yaw)
            self.lower_slow = K.line(self.lower_fast[-1], above_box, self.release,
                                     self.place_yaw, self.place_yaw)
            self.rise = K.line(self.lower_slow[-1], self.release, carry_box, self.place_yaw,
                               self.place_yaw)
            self.to_ready = K.joint_line(self.rise[-1], ready)
        except K.IKError as e:
            raise PlanError(f"the place: {e}")
        paths = [("READY to above the auger", self.to_pick, None),
                 ("down to the auger", self.down_fast + self.down_slow, None),
                 ("pulling the auger out", self.pull, self.carried),
                 ("lifting it", self.lift, self.carried),
                 ("carrying it to the box", self.swing, self.carried),
                 ("lowering it into the box", self.lower_fast + self.lower_slow, self.carried),
                 ("rising from the box", self.rise, None),
                 ("back to READY", self.to_ready, None)]
        if from_box:
            paths = []
        if self.back:
            paths += self.plan_back(box, ready, from_box, carry_box, carry_pick, above_grasp,
                                    holder)
        # Check every path: the table, the keep-out boxes, J1's range, J6's window.
        try:
            for name, path, carrying in paths:
                K.check_path(path, name, carrying, every=2)
        except K.IKError as e:
            raise PlanError(str(e))
        # The open fingers must fit inside the box if they go below its rim.
        tips_z = self.release[2] - (S.FINGERTIP_MM - S.TCP_MM)
        width = S.AUGER_TUBE_DIAMETER_MM + S.OPEN_FOR_RELEASE_MM + 2 * S.FINGER_THICKNESS_MM
        if tips_z < box.z + S.BOX_WALL_HEIGHT_MM and width > S.BOX_INSIDE_MM[1]:
            raise PlanError(f"the open fingers ({width:.0f} mm across) won't fit in the box "
                            f"({S.BOX_INSIDE_MM[1]:.0f} mm inside): lower OPEN_FOR_RELEASE_MM")
        self.ready = ready

    def plan_back(self, box, ready, from_box, carry_box, carry_pick, above_grasp, holder):
        """The return: down to the auger lying in the box (its middle AUGER_IN_BOX_MM along
        the box toward tag 49, its gear end toward tag 37), close, lift it out, carry it over
        the clips, and push it down into them along the pull's path, backwards: the TCP ends
        exactly where the pick closed on it. Then open, rise, READY. Returns the paths to
        check, as (name, path, carried)."""
        up = [0.0, 0.0, 1.0]
        level = S.BOX_LEDGE_MM + S.AUGER_TUBE_DIAMETER_MM / 2  # the axis, lying level
        self.box_grasp = nudged(box.to_arm((S.AUGER_IN_BOX_MM - S.GRASP_OFFSET_MM, 0.0, level)),
                                box)
        above = K.add(self.box_grasp, up, S.APPROACH_MM)
        carry = [above[0], above[1], max(self.carry_z, above[2])]
        yaw = self.place_yaw
        try:
            if from_box:
                self.to_box_auger = K.joint_line(ready, K.ik(carry, yaw))
            else:
                self.to_box_auger = K.line(self.rise[-1], carry_box, carry, yaw, yaw)
            self.down_box_fast = K.line(self.to_box_auger[-1], carry, above, yaw, yaw)
            self.down_box_slow = K.line(self.down_box_fast[-1], above, self.box_grasp, yaw, yaw)
            q_box = self.down_box_slow[-1]
            self.lift_box = K.line(q_box, self.box_grasp, above, yaw, yaw)
            self.lift_box_fast = K.line(self.lift_box[-1], above, carry, yaw, yaw)
            self.swing_back = K.swing(self.lift_box_fast[-1], carry, carry_pick, yaw,
                                      self.pick_yaw)
            # Down at full speed (spike check on) until the tube's bottom is 5 mm above the
            # clips' arms, then slowly into them with no spike check.
            near = K.add(self.grasp, up, S.HOLDER_CLIP_TOP_ABOVE_AXIS_MM
                         + S.AUGER_TUBE_DIAMETER_MM / 2 + 5.0)
            self.lower_clips = K.line(self.swing_back[-1], carry_pick, near, self.pick_yaw,
                                      self.pick_yaw)
            self.push_in = K.line(self.lower_clips[-1], near, self.grasp, self.pick_yaw,
                                  self.pick_yaw)
            self.rise_clips = K.line(self.push_in[-1], self.grasp, above_grasp, self.pick_yaw,
                                     self.pick_yaw)
            self.back_to_ready = K.joint_line(self.rise_clips[-1], ready)
        except K.IKError as e:
            raise PlanError(f"back to the clips: {e}")
        # What the gripper holds now: the auger's gear end toward tag 37 (the box's -x).
        R, _ = K.tool(q_box)
        gear = [-v for v in box.axis()]
        self.carried_back = ([sum(R[i][k] * gear[i] for i in range(3)) for k in range(3)],
                             S.GRASP_OFFSET_MM)
        R, _ = K.tool(self.push_in[-1])
        d = [K.dot(R[i], self.carried_back[0]) for i in range(3)]
        if K.dot(d, holder.axis()) < math.cos(math.radians(5)):
            raise PlanError("back to the clips: the auger wouldn't line up with the clips, gear "
                            "end toward the far clip")
        c = self.carried_back
        return [("to the auger in the box", self.to_box_auger, None),
                ("down to the auger in the box", self.down_box_fast + self.down_box_slow, None),
                ("lifting it out of the box", self.lift_box + self.lift_box_fast, c),
                ("carrying it to the clips", self.swing_back, c),
                ("lowering it into the clips", self.lower_clips + self.push_in, c),
                ("rising from the clips", self.rise_clips, None),
                ("back to READY from the clips", self.back_to_ready, None)]

    def auger_axis(self, q):
        R, _ = K.tool(q)
        return [K.dot(R[i], self.carried[0]) for i in range(3)]

    def summary(self):
        q_grasp, q_rel = self.down_slow[-1], self.lower_slow[-1]
        lines = [
            f"  grasp   TCP ({self.grasp[0]:.0f}, {self.grasp[1]:.0f}, {self.grasp[2]:.0f}) mm, "
            f"J1 {q_grasp[0]:.1f}, J5 {q_grasp[4]:.1f}, J6 {q_grasp[5]:.1f}",
            f"  release TCP ({self.release[0]:.0f}, {self.release[1]:.0f}, "
            f"{self.release[2]:.0f}) mm, J1 {q_rel[0]:.1f}, J5 {q_rel[4]:.1f}, J6 {q_rel[5]:.1f}",
            f"  carried {self.carry_z:.0f} mm up (TCP)"]
        if self.back:
            q = self.down_box_slow[-1]
            p = self.box_grasp
            lines.append(f"  pick in the box TCP ({p[0]:.0f}, {p[1]:.0f}, {p[2]:.0f}) mm, "
                         f"J1 {q[0]:.1f}, J5 {q[4]:.1f}, J6 {q[5]:.1f}; then pushed into the "
                         "clips at the grasp")
        return "\n".join(lines)


# ---------------------------------------------------------------- 3-4. PICK and PLACE
def moved(arm, result, rec, step):
    """True if a move finished; else record why it stopped and return False."""
    if result is None:
        return True
    kind, why = result
    rec["why"] = f"{step}: {why}"
    if kind == "fault":
        rec["fault"] = True
    return False


def back_up(arm, rec):
    """After a failed pick or place, or a stop: open the gripper, go straight up, then back to
    READY. Both moves are checked first; if either isn't safe, or one stops, it records a
    fault and the arm stays holding. True once at READY."""
    q = arm.joints()
    p = K.tcp(q)
    up = None
    try:  # straight up, if the arm is in one of this script's poses (else it can't be lined up)
        path = K.line(q, p, [p[0], p[1], p[2] + S.APPROACH_MM], K.finger_yaw(q), K.finger_yaw(q))
        if max(abs(a - b) for a, b in zip(path[0], q)) < 2.0:
            K.check_path(path, "going straight up")
            up = path
    except K.IKError:
        pass
    top = up[-1] if up else q
    try:
        if up is None and p[2] < 120:
            raise K.IKError("the gripper is low and not in a pose this script can go straight "
                            "up from")
        K.check_path(K.joint_line(top, arm.ready), "back to READY")
    except K.IKError as e:
        rec["fault"], rec["why"] = True, rec.get("why", "") + f"; not backing up: {e}"
        return False
    arm.gripper_to(TUBE_READING + S.OPEN_FOR_RELEASE_MM)
    for path, label in ((up, "straight up"), ([top, arm.ready], "back to READY")):
        result = arm.follow(path, label) if path else None
        if result:
            rec["fault"], rec["why"] = True, rec.get("why", "") + f"; then {result[1]}"
            return False
    return True


def pick(arm, plan, rec, args, snap=None):
    """Step 3: True if the auger came out of the holder in the gripper. With --until above or
    --until grasp it stops early (rec["practice"]), and the caller backs it up to READY.
    snap(label): take a still there (the practice stops)."""
    if not moved(arm, arm.follow(plan.to_pick, "above the auger"), rec, "going to the auger"):
        return False
    arm.gripper_to(TUBE_READING + S.OPEN_FOR_GRASP_MM)
    if args.until == "above":
        if snap:
            snap("above")
        ask("Above the auger, gripper open. Check the fingers are lined up to close across the "
            "tube, one each side. Enter = back to READY: ", args)
        rec["practice"], rec["why"] = True, "stopped above the auger (--until above)"
        return False
    for path, label, speed in ((plan.down_fast, "down", S.MOVE_MM_S),
                               (plan.down_slow, "down to the auger", S.APPROACH_MM_S)):
        if not moved(arm, arm.follow(path, label, speed), rec, label):
            return False
    if args.until == "grasp" and snap:
        snap("low")  # the open fingers around the tube, before they close
    # The sleeves hold the tube in a recess, so they close as far as they go: on nothing they
    # shut (arm.shut_mm, the same close made at READY), on the tube they stop short of that.
    rec["grip_closed_mm"] = w = arm.gripper_to(S.GRIP_CLOSE_TO_MM)
    print(f"gripper closed at {w:.2f} mm (shut on nothing: {arm.shut_mm:.2f}), "
          f"currents {currents_now(arm, 'gripper closed')}", flush=True)
    if args.until == "grasp" and snap:
        snap("grasp")
    # The gripper's readings are only notes: it carries on to the box whatever they say (Chris,
    # 2026-12-04: he watches, and grades from what he sees).
    if w < arm.shut_mm + S.NOTHING_MM:  # shut: nothing between the sleeves?
        rec["closed_on_nothing"] = True
        print("  (the reading says it closed on nothing: carrying on anyway)", flush=True)
    if w > TUBE_READING + S.GRIP_TOLERANCE_MM:  # on something much wider: don't pull it up
        rec["why"] = f"the fingers stopped at {w:.1f} mm, not on the tube ({TUBE_READING:.1f})"
        return False
    rec["closed_on_auger"] = True
    if args.until == "grasp":
        rec["practice"], rec["why"] = True, f"closed on the tube at {w:.1f} mm (expected " \
            f"{TUBE_READING:.1f}), then let go (--until grasp)"
        return False
    # Squeezing a tube the clips hold strains the arm if the fingers are a little off its
    # middle (runs 3 and 4: J5 over its limit before the pull moved). So ease off: the sleeves
    # still cage the tube and lift it out of the clips, and squeeze again once it's free.
    w = arm.gripper_to(w + S.EASE_FOR_PULL_MM)
    print(f"eased to {w:.2f} mm for the pull, currents {currents_now(arm, 'gripper eased')}",
          flush=True)
    # The one move that is meant to push on something: no spike check, so each joint pulls as
    # hard as the arm allows. The stall check still stops it if the auger won't come.
    if not moved(arm, arm.follow(plan.pull, "pull out of the clips", S.PULL_MM_S,
                                 contact=True), rec, "pulling out of the clips"):
        return False
    rec["grip_after_pull_mm"] = w = arm.gripper_to(S.GRIP_CLOSE_TO_MM)
    print(f"gripper closed again at {w:.2f} mm, currents "
          f"{currents_now(arm, 'gripper closed again')}", flush=True)
    if w < arm.shut_mm + S.NOTHING_MM:
        rec["lost_while_pulling"] = True
        print("  (the reading says the auger stayed in the clips: carrying on anyway)", flush=True)
    rec["grip_closed_mm"] = w  # place() notes slips against this
    return True


def currents_now(arm, step):
    """The six joints' currents now (A, J1-J6), for the log, and kept in arm.moves for
    results/currents.csv (the arm stands still: no spike check)."""
    amps = arm.amps()
    arm.moves.append({"step": step, "peak": [abs(a) for a in amps], "jump": None, "spike": None})
    return f"(A, J1-J6) {A.slashed(amps, '{:+.1f}')}"


def holding(w, rec):
    """Still holding the tube: the gripper hasn't shut further than where it closed on it (it
    shuts if the tube slips out)."""
    return w >= rec["grip_closed_mm"] - S.SLIP_MM


def place(arm, plan, rec):
    """Step 4: True if the auger was carried to the box and let go there."""
    for path, label, speed in ((plan.lift, "lift", S.MOVE_MM_S),
                               (plan.swing, "carry to the box", S.MOVE_MM_S),
                               (plan.lower_fast, "lower", S.MOVE_MM_S),
                               (plan.lower_slow, "lower into the box", S.APPROACH_MM_S)):
        if not moved(arm, arm.follow(path, label, speed), rec, label):
            return False
        w = arm.gripper_mm()
        if not holding(w, rec) and not rec.get("slipped"):
            rec["slipped"] = f"the reading says it slipped during '{label}' ({w:.1f} mm)"
            print(f"  ({rec['slipped']}: carrying on anyway)", flush=True)
    rec["grip_before_release_mm"] = arm.gripper_mm()
    arm.gripper_to(TUBE_READING + S.OPEN_FOR_RELEASE_MM)
    rec["released"] = True
    steps = [(plan.rise, "rise from the box")]
    if not plan.back:  # with the return, it picks the auger up again from above the box
        steps.append((plan.to_ready, "to READY"))
    for path, label in steps:
        if not moved(arm, arm.follow(path, label), rec, label):
            rec["stop_after"] = True  # let go in the box, but stuck on the way back
            return True
    rec["at_ready"] = not plan.back
    return True


def back_to_clips(arm, plan, back):
    """The return: down to the auger in the box, close, lift it out, carry it over the clips,
    push it down into them (slowly, no spike check: the clips' arms have to spread), let go,
    rise and go back to READY. back: this leg's record. True once back at READY."""
    for path, label, speed in ((plan.to_box_auger, "over the auger in the box", S.MOVE_MM_S),
                               (plan.down_box_fast, "down", S.MOVE_MM_S)):
        if not moved(arm, arm.follow(path, label, speed), back, label):
            return False
    arm.gripper_to(TUBE_READING + S.OPEN_FOR_GRASP_MM)
    if not moved(arm, arm.follow(plan.down_box_slow, "down to the auger in the box",
                                 S.APPROACH_MM_S), back, "down to the auger in the box"):
        return False
    back["grip_in_box_mm"] = w = arm.gripper_to(S.GRIP_CLOSE_TO_MM)
    print(f"gripper closed in the box at {w:.2f} mm (shut on nothing: {arm.shut_mm:.2f}), "
          f"currents {currents_now(arm, 'gripper closed in the box')}", flush=True)
    if w < arm.shut_mm + S.NOTHING_MM:
        back["closed_on_nothing"] = True
        print("  (the reading says it closed on nothing: carrying on anyway)", flush=True)
    if w > TUBE_READING + S.GRIP_TOLERANCE_MM:
        back["why"] = f"the fingers stopped at {w:.1f} mm in the box, not on the tube"
        return False
    for path, label, speed in ((plan.lift_box, "lift out of the box", S.APPROACH_MM_S),
                               (plan.lift_box_fast, "lift", S.MOVE_MM_S),
                               (plan.swing_back, "carry to the clips", S.MOVE_MM_S),
                               (plan.lower_clips, "lower over the clips", S.MOVE_MM_S)):
        if not moved(arm, arm.follow(path, label, speed), back, label):
            return False
    back["lifted"] = True
    w = arm.gripper_mm()
    if w < arm.shut_mm + S.NOTHING_MM:
        back["lost"] = True
        print(f"  (the reading says it lost the auger on the way ({w:.1f} mm): carrying on "
              "anyway)", flush=True)
    # The pull, backwards: contact expected, so no spike check; the stall check stays.
    if not moved(arm, arm.follow(plan.push_in, "push into the clips", S.PULL_MM_S,
                                 contact=True), back, "pushing into the clips"):
        return False
    back["pushed_in"] = True
    print(f"in the clips, currents {currents_now(arm, 'pushed into the clips')}", flush=True)
    arm.gripper_to(TUBE_READING + S.OPEN_FOR_GRASP_MM)
    back["let_go"] = True
    for path, label in ((plan.rise_clips, "rise from the clips"),
                        (plan.back_to_ready, "to READY")):
        if not moved(arm, arm.follow(path, label), back, label):
            return False
    return True


def suggest_back(back, clips_empty):
    """(grade, reason) for the return leg, on the same A-F as the pick and place: A = out of
    the box and into the clips. clips_empty: the clamp's own tags showed in the still after
    (None = no still)."""
    if back.get("fault"):
        return "F", back.get("why", "fault")
    if not back.get("tried"):
        return "F", back.get("why", "the return didn't start")
    if back.get("closed_on_nothing") and not back.get("lifted"):
        return "C", "the gripper's reading says it closed on nothing in the box"
    if not back.get("lifted"):
        return "C", back.get("why", "not picked up out of the box")
    if back.get("lost"):
        return "B", "the gripper's reading says it lost the auger on the way to the clips"
    if not back.get("pushed_in"):
        return "B", back.get("why", "not pushed into the clips")
    if clips_empty:
        return "B", "pushed down, but the clamp's tags show: the auger isn't in the clips"
    return "A", "picked up out of the box and pushed into the clips" + (
        "" if clips_empty is None else " (the clamp's tags hidden after)")


# ---------------------------------------------------------------- 5. GRADE
def suggest(rec):
    """(grade, reason) from what happened in the run."""
    if rec.get("from_box") and rec.get("back_grade"):  # only the return was run
        return rec["back_grade"], "back to the clips: " + rec["back_why"]
    if rec.get("fault") and not rec.get("released"):
        return "F", rec.get("why", "fault")
    if not rec.get("found"):
        return "D", rec.get("why", "not found")
    # The gripper's readings grade the run, though it carries on to the box whatever they say.
    if rec.get("closed_on_nothing"):
        return "D", "the gripper's reading says it closed on nothing (it carried on anyway)"
    if not rec.get("picked"):
        return "C", rec.get("why", "not picked up")
    if rec.get("lost_while_pulling"):
        return "C", "the gripper's reading says the auger stayed in the clips (it carried on anyway)"
    if not rec.get("released"):
        return "B", rec.get("why", "not placed")
    if rec.get("slipped"):
        return "B", rec["slipped"] + " (it carried on anyway)"
    where = rec.get("auger_in_box")
    if where is not None:
        x, y, _ = where
        if abs(x) > (S.BOX_INSIDE_MM[0] - S.AUGER_LENGTH_MM) / 2 + 3 or \
                abs(y) > (S.BOX_INSIDE_MM[1] - S.AUGER_GEAR_DIAMETER_MM) / 2 + 3:
            return "B", f"the auger's tag says it lies {x:+.0f}, {y:+.0f} mm off the box's middle"
    return "A", "picked up and let go over the box" + (
        "" if where is None else f", lying {where[0]:+.1f}, {where[1]:+.1f} mm off its middle")


def ask(prompt, args, default=""):
    if args.yes:
        print(prompt + (f"{default}  (--yes)" if default else "(--yes)"), flush=True)
        return default
    try:
        return input(prompt).strip()
    except EOFError:
        return "q"


def grade(rec, args):
    g, why = suggest(rec)
    rec["suggested"], rec["why"] = g, why
    answer = ask(f"run {rec['run']}: suggested {g} ({why}).\n  Enter = {g}, or type "
                 "A/B/C/D/F and an optional note: ", args, "")
    letter = answer[:1].upper()
    rec["grade"] = letter if letter in "ABCDF" and letter else g
    rec["note"] = answer[1:].strip() if letter in "ABCDF" and letter else answer
    return rec["grade"]


# ---------------------------------------------------------------- 6. LOG
def log(rec, args):
    path = os.path.join(args.results, "results.csv")
    new = not os.path.exists(path)
    fields = FIELDS
    if not new:  # an older file keeps its own columns
        with open(path, newline="") as f:
            fields = next(csv.reader(f), FIELDS) or FIELDS
    row = {k: rec.get(k, "") for k in FIELDS}
    for key, obj in (("holder", rec.get("holder_found")), ("box", rec.get("box_found"))):
        if obj is not None:
            row.update({f"{key}_x": f"{obj.x:.2f}", f"{key}_y": f"{obj.y:.2f}",
                        f"{key}_z": f"{obj.z:.2f}", f"{key}_yaw": f"{obj.yaw:.2f}",
                        f"{key}_fit_px": f"{obj.fit_px:.2f}"})
    if rec.get("auger_in_box"):
        row.update(dict(zip(("auger_in_box_x", "auger_in_box_y", "auger_in_box_yaw"),
                            (f"{v:.2f}" for v in rec["auger_in_box"]))))
    for k in ("grip_closed_mm", "grip_after_pull_mm", "grip_before_release_mm", "seconds",
              "grip_in_box_mm"):
        if isinstance(row[k], float):
            row[k] = f"{row[k]:.2f}"
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, fields, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerow(row)
    log_currents(rec, args)


def log_currents(rec, args):
    """results/currents.csv: one row per move of the run, with the highest current each joint
    drew during it, the biggest jump in it, and the spike check it was held to (blank for the
    pull, which has none), plus the currents just after the gripper closed, eased and closed
    again (the arm stood still). results/traces/<run>.csv: every reading of every move, about
    50 a second. The data for setting the spike check (LIMITS.md)."""
    path = os.path.join(args.results, "currents.csv")
    new = not os.path.exists(path)
    blank = [""] * 6
    with open(path, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["time_utc", "session", "spot", "run", "step"]
                       + [f"j{i}_a" for i in range(1, 7)]
                       + [f"jump_j{i}_a" for i in range(1, 7)]
                       + [f"spike_j{i}_a" for i in range(1, 7)] + ["grip_effort_nm"])
        run = f"{rec['run']}-practice" if rec.get("practice") else rec["run"]
        for m in rec.get("moves", []):
            w.writerow([rec["time_utc"], rec["session"], rec["spot"], run, m["step"]]
                       + [f"{a:.2f}" for a in m["peak"]]
                       + ([f"{a:.2f}" for a in m["jump"]] if m["jump"] else blank)
                       + ([f"{v:g}" for v in m["spike"]] if m["spike"] else blank)
                       + [f"{S.GRIP_EFFORT_NM:g}"])
    if rec.get("trace"):
        name = f"spot{rec['spot']}_run{rec['run']:02d}"
        name += "_practice.csv" if rec.get("practice") else ".csv"
        os.makedirs(os.path.join(args.results, "traces"), exist_ok=True)
        with open(os.path.join(args.results, "traces", name), "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["step", "t_s"] + [f"q{i}_deg" for i in range(1, 7)]
                       + [f"target{i}_deg" for i in range(1, 7)]
                       + [f"j{i}_a" for i in range(1, 7)])
            for row in rec["trace"]:
                w.writerow(row[:2] + [f"{v:.2f}" for v in row[2:]])


def next_run_number(args):
    path = os.path.join(args.results, "results.csv")
    if not os.path.exists(path):
        return 1
    with open(path, newline="") as f:
        runs = [int(r["run"]) for r in csv.DictReader(f) if r["spot"] == args.spot]
    return max(runs, default=0) + 1


# ---------------------------------------------------------------- one run, and the session
def one_run(arm, eyes, n, args, session):
    t0 = time.time()
    rec = {"time_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "session": session, "spot": args.spot, "run": n, "from_box": args.from_box}
    arm.moves.clear()  # this run's moves: peak currents and jumps (results/currents.csv)
    arm.trace.clear()  # and every reading (results/traces/)
    name = f"spot{args.spot}_run{n:02d}"
    if eyes.found_once:  # --look-once: where the first run saw them
        holder, box = eyes.found_once
        det = {}
    else:
        holder, box, det, _ = eyes.look(name + "_before")
        for _ in range(2 if args.yes else 0):  # someone's arm in the way? look again
            if holder is not None and box is not None:
                break
            print(f"didn't see the {'holder' if holder is None else 'box'} (tags {sorted(det)}): "
                  "looking again in 5 s", flush=True)
            time.sleep(5)
            holder, box, det, _ = eyes.look(name + "_before")
        rec["image_before"] = f"images/{name}_before.jpg"
        if args.look_once and holder is not None and box is not None:
            eyes.found_once = holder, box
    rec.update(holder_found=holder, box_found=box)
    rec["at_ready"] = True  # until the arm moves
    if holder is None:
        rec["why"] = f"the holder's tags weren't seen (saw tags {sorted(det)})"
    elif box is None:
        rec["found"] = True
        rec["fault"], rec["why"] = True, f"the box's tags weren't seen (saw tags {sorted(det)})"
    else:
        rec["found"] = True
        warn_if_moved(holder, box, args)
        try:
            plan = Plan(holder, box, arm.ready, args.back_to_clips, args.from_box)
        except PlanError as e:
            rec["fault"], rec["why"] = True, f"no safe plan: {e}"
            plan = None
        empty = [t for t in S.HOLDER_CLIP_TAGS if t in det]  # the clamp's own tags in view
        if plan and det and not eyes.sim:
            if args.from_box and not empty:
                rec["fault"], plan = True, None
                rec["why"] = (f"the clamp's tags {S.HOLDER_CLIP_TAGS} are hidden: is the auger "
                              "still in the clips? (--from-box picks it up out of the box)")
            elif not args.from_box and empty:
                rec["fault"], plan = True, None
                rec["why"] = f"the clips look empty (the clamp's tags {empty} show)"
        if plan:
            rec["at_ready"] = False
            if args.from_box:
                rec["picked"] = rec["released"] = True  # (by hand: graded on the return only)
            else:
                rec["picked"] = pick(arm, plan, rec, args,
                                     lambda label: eyes.look(f"{name}_{label}"))
                if rec["picked"]:
                    place(arm, plan, rec)
            if plan.back and rec.get("released") and not rec.get("stop_after") \
                    and not rec.get("at_ready"):
                if not args.from_box:
                    print(f"in the box: waiting {S.BOX_PAUSE_S:g} s", flush=True)
                    time.sleep(S.BOX_PAUSE_S)
                back = rec["back"] = {"tried": True}
                rec["at_ready"] = back_to_clips(arm, plan, back)
                if not rec["at_ready"] and not back.get("fault"):
                    rec["at_ready"] = back_up(arm, back)
                if back.get("fault"):
                    rec["fault"] = rec["stop_after"] = True
            if not rec.get("at_ready") and not rec.get("fault") and not rec.get("stop_after"):
                rec["at_ready"] = back_up(arm, rec)
    rec["seconds"] = time.time() - t0
    rec["moves"], rec["trace"] = list(arm.moves), list(arm.trace)
    if rec["at_ready"]:  # a still of how it ended (the arm is back at READY)
        rec["ready_at"] = time.time()  # the reset time counts from here
        _, box_after, det_after, _ = eyes.look(name + "_after")
        rec["image_after"] = f"images/{name}_after.jpg"
        rec["auger_in_box"] = eyes.auger_in_box(det_after, box_after or box)
        rec["clips_empty"] = (None if eyes.sim else
                              any(t in det_after for t in S.HOLDER_CLIP_TAGS))
    if "back" in rec:
        g, why = suggest_back(rec["back"], rec.get("clips_empty"))
        rec["back_grade"], rec["back_why"] = g, why
        rec["grip_in_box_mm"] = rec["back"].get("grip_in_box_mm", "")
        print(f"back to the clips: suggested {g} ({why})", flush=True)
    return rec


def warn_if_moved(holder, box, args):
    for what, f, (x, y, _) in (("holder", holder, S.HOLDER_EXPECTED),
                               (f"box (spot {args.spot})", box, S.SPOTS.get(args.spot, (0, 0, 0)))):
        off = math.hypot(f.x - x, f.y - y)
        if off > S.SPOT_TOLERANCE_MM:
            print(f"NOTE: the {what} is {off:.0f} mm from where settings.py expects it", flush=True)


def recover(arm, args):
    """After a stop: the arm holds where it is. If the operator agrees, open the gripper, go
    straight up, back to READY and park, so arm_power.py can switch it off (exit 0). Else
    leave it holding, motors on (exit 1): the PiPER has no brakes."""
    if not arm.enabled:  # never switched on: arm_power.py checks it is parked before cutting
        return 0
    arm.hold()
    print(f"holding at {A.UD.fmt(arm.joints())}, motors on", flush=True)
    try:
        if args.yes:  # nobody at the keyboard: a person decides, through the REMOTE files
            answer = wait_for_word(10 * 60)
        else:
            answer = ask("Clear what stopped it. Enter = open the gripper, go straight up, "
                         "back to READY and park; q = leave it holding: ", args)
    except KeyboardInterrupt:
        answer = "q"
    if answer.lower().startswith("q"):
        print("left holding, motors on: the relay stays on. Run this script again later to "
              "recover, or hold the arm and use the E-stop", flush=True)
        return 1
    rec = {}
    if back_up(arm, rec):
        try:
            arm.park()
            return 0
        except A.ArmError as e:
            rec["why"] = str(e)
    print(f"couldn't park: {rec.get('why')}. Holding, motors on", flush=True)
    arm.hold()
    return 1


def wait_for_word(timeout_s):
    """--yes after a stop: wait for RECOVER ("" = back up and park) or STOP ("q" = leave it
    holding). Leaves it holding if neither appears within timeout_s."""
    print(f"waiting up to {timeout_s / 60:.0f} min for {RECOVER} (back up and park) or {STOP} "
          "(leave it holding)", flush=True)
    t_end = time.time() + timeout_s
    while time.time() < t_end:
        if os.path.exists(STOP):
            return "q"
        if os.path.exists(RECOVER):
            os.remove(RECOVER)
            return ""
        time.sleep(0.5)
    return "q"


def between_runs(args, ready_at):
    """--yes: wait until args.reset_s after the arm got back to READY (ready_at) for the auger
    to be put back, then while HOLD exists. False if STOP appeared (finish and park)."""
    left = max(0.0, ready_at + args.reset_s - time.time())
    print(f"reset: auger back in its holder, box empty, stand clear ({left:.0f} s more)",
          flush=True)
    time.sleep(left)
    said = False
    while os.path.exists(HOLD) and not os.path.exists(STOP):
        if not said:
            print(f"holding at READY until {HOLD} is removed", flush=True)
            said = True
        time.sleep(0.5)
    return not os.path.exists(STOP)


def recover_only(args, sim):
    """--recover: take over an arm a stopped run left holding, and park it. Where its rest is
    isn't known any more, so it lands on arm_home.json's typical rest (J2 -1.9, J3 +2.1); if
    the real rest is higher, the landing stops on it and disables there, as Up_and_Down.py does."""
    arm = A.connect(args.dry_run, sim, args.can)
    if not all(arm.piper.GetArmEnableStatus()):
        print("the motors aren't all on, so there is nothing to recover (arm_power.py run "
              "switches the power off if the arm is parked)", flush=True)
        return 0
    q = arm.joints()
    arm.enabled, arm.widened = True, True
    arm.rest = [0.0, -1.9, 2.1, S.J4_DEG, 24.0, S.PARK_J6_DEG]
    arm.ready = A.UD.level([0.0, S.READY_LIFT_DEG, -S.READY_LIFT_DEG, S.J4_DEG, 24.0,
                            S.PARK_J6_DEG])
    print(f"arm holding at {A.UD.fmt(q)}", flush=True)
    return recover(arm, args)


def plan_only(eyes, args, ready):
    holder, box, det, image = eyes.look("plan")
    print(f"tags seen: {sorted(det)}")
    print(f"holder: {holder}")
    print(f"box:    {box}")
    empty = [t for t in S.HOLDER_CLIP_TAGS if t in det]
    print(f"the clips look {'empty' if empty else 'full'} (the clamp's tags seen: {empty})")
    marks = []
    if holder and box:
        try:
            plan = Plan(holder, box, ready, args.back_to_clips, args.from_box)
            print("plan OK:\n" + plan.summary())
            marks = [("grasp", plan.grasp, (0, 0, 255)), ("release", plan.release, (255, 0, 0))]
            if plan.back:
                marks.append(("pick in box", plan.box_grasp, (0, 200, 255)))
        except PlanError as e:
            print(f"NO SAFE PLAN: {e}")
    path = os.path.join(args.results, "plan.jpg")
    V.annotate(image, det, eyes.camera, marks, path)
    print(f"annotated still: {path}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__.split("\n", 1)[1])
    ap.add_argument("--spot", default="1", help="which box spot this is (a key of settings.SPOTS)")
    ap.add_argument("--runs", type=int, default=1, help="how many runs this session")
    ap.add_argument("--go", action="store_true", help="move the arm (without it: look and plan)")
    ap.add_argument("--until", choices=("above", "grasp"),
                    help="first runs: stop above the auger, or after closing on it (no pull), "
                         "then back to READY and park. Not graded or logged")
    ap.add_argument("--back-to-clips", action="store_true",
                    help="a round trip: clips -> box, then pick it up out of the box and push "
                         "it back into the clips")
    ap.add_argument("--from-box", action="store_true",
                    help="only the return: the auger lies in the box; pick it up and push it "
                         "into the clips")
    ap.add_argument("--recover", action="store_true",
                    help="after a stop left the arm holding (motors on): go straight up, back "
                         "to READY and park it, so arm_power.py can switch it off")
    ap.add_argument("--yes", action="store_true",
                    help="don't ask: take every suggested grade (for --dry-run, tests and "
                         "@claude runs; see REMOTE)")
    ap.add_argument("--look-once", action="store_true",
                    help="look for the holder and box only before the first run: they stay put, and each look is a ~15 s still")
    ap.add_argument("--reset-s", type=float, default=0.0,
                    help="with --yes: seconds to wait at READY between runs for the reset")
    ap.add_argument("--spike-a", metavar="J1,J2,J3,J4,J5,J6",
                    help="this session's spike check (A): how far a joint's current may jump "
                         "where nothing should touch the arm, in place of settings.SPIKE_A "
                         f"({A.slashed(S.SPIKE_A, '{:g}')}). See LIMITS.md")
    ap.add_argument("--grip-effort-nm", type=float,
                    help="this session's gripper effort (piper_sdk's 0-5), in place of "
                         f"settings.GRIP_EFFORT_NM ({S.GRIP_EFFORT_NM:g})")
    ap.add_argument("--dry-run", action="store_true",
                    help="simulated arm and camera (sim.py): no CAN, no camera")
    ap.add_argument("--results", default=os.path.join(HERE, S.RESULTS_DIR))
    ap.add_argument("--can", default="can0")
    ap.add_argument("--sim", default="", help=argparse.SUPPRESS)  # tests: "missing", "stuck", "nobox"
    args = ap.parse_args()
    if args.until:
        args.runs = 1
    if args.spot not in S.SPOTS:
        raise SystemExit(f"--spot must be one of {sorted(S.SPOTS)} (settings.SPOTS)")
    if args.spike_a:  # this session only: settings.py stays as it is
        try:
            spike = tuple(float(v) for v in args.spike_a.split(","))
        except ValueError:
            spike = ()
        if len(spike) != 6 or not all(0 < v <= 10 for v in spike):
            raise SystemExit("--spike-a takes six values in (0, 10] A, J1 to J6")
        S.SPIKE_A = spike
    if args.grip_effort_nm is not None:
        if not 0 < args.grip_effort_nm <= 5:
            raise SystemExit("--grip-effort-nm must be in (0, 5], piper_sdk's range")
        S.GRIP_EFFORT_NM = args.grip_effort_nm
    os.makedirs(args.results, exist_ok=True)
    if args.until and (args.back_to_clips or args.from_box):
        raise SystemExit("--until is for the pick out of the clips only")

    sim = None
    if args.dry_run:
        S.REACH_SHIFT_MM = 0.0  # the simulated arm goes exactly where it's sent
        import sim as simulation
        sim = simulation.SimCell(args.spot, auger="missing" if "missing" in args.sim else
                                 "box" if args.from_box else "holder",
                                 stuck="stuck" in args.sim,
                                 box=False if "nobox" in args.sim else None)
        print("DRY RUN: simulated arm and camera")
    if args.recover:
        return recover_only(args, sim)
    eyes = Eyes(args, sim)
    arm = A.connect(args.dry_run, sim, args.can)
    q0 = arm.joints()
    ready = A.UD.level([q0[0], S.READY_LIFT_DEG, -S.READY_LIFT_DEG, S.J4_DEG, q0[4], S.PARK_J6_DEG])
    if not args.go:
        plan_only(eyes, args, ready)
        print("read-only (no --go): nothing was sent to the arm")
        return 0

    session = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%SZ")
    first = next_run_number(args)
    print(f"session {session}: spot {args.spot}, runs {first} to {first + args.runs - 1}")
    print(f"currents: no limit from this script (the arm's own protections); spike check (A, "
          f"J1-J6) {A.slashed(S.SPIKE_A, '{:g}')}, not during the pull; stall {S.LAG_DEG:g} deg; "
          f"gripper effort {S.GRIP_EFFORT_NM:g}", flush=True)
    if ask("The arm will rise from its rest to READY. Workspace clear, someone at the E-stop? "
           "Enter = go, q = quit: ", args).lower().startswith("q"):
        return 0
    rc = 1
    if args.yes and not args.dry_run:
        for f in (HOLD, STOP, RECOVER):  # nothing left over from an earlier session
            if os.path.exists(f):
                os.remove(f)
    try:
        arm.start()
        arm.shut_mm = arm.gripper_to(S.GRIP_CLOSE_TO_MM)  # the grasp's close, on nothing
        print(f"gripper shut on nothing at {arm.shut_mm:.2f} mm", flush=True)
        for n in range(first, first + args.runs):
            if n > first:
                if S.BETWEEN_RUNS == "park":
                    arm.park()
                if args.yes:
                    if not between_runs(args, rec.get("ready_at", time.time())):
                        print("STOP file: finishing", flush=True)
                        break
                else:
                    answer = ask(f"Reset: auger back in its holder, box empty, stand clear. "
                                 f"Enter = run {n}, q = finish: ", args)
                    if answer.lower().startswith("q"):
                        break
                if sim:
                    sim.reset()
                if S.BETWEEN_RUNS == "park":
                    arm.start()
            print(f"---- run {n} (spot {args.spot})", flush=True)
            rec = one_run(arm, eyes, n, args, session)
            if rec.get("practice"):  # --until: not a graded run, but its currents are kept
                print(f"practice run: {rec['why']}", flush=True)
                log_currents(rec, args)
                if not rec["at_ready"]:
                    raise A.ArmError(rec["why"])
                continue
            g = grade(rec, args)
            log(rec, args)
            print(f"run {n}: {g}  ({rec['why']}), {rec['seconds']:.0f} s", flush=True)
            if not rec["at_ready"]:  # carry on only from READY
                raise A.ArmError(f"run {n} didn't end back at READY: {rec['why']}")
        arm.park()
        rc = 0
    except A.ArmError as e:
        print(f"STOPPED: {e}", flush=True)
        rc = recover(arm, args)
    except KeyboardInterrupt:
        print("Ctrl-C", flush=True)
        rc = recover(arm, args)
    finally:
        if sim:
            arm.piper.close()
    print(f"results: {os.path.join(args.results, 'results.csv')} (python report.py)", flush=True)
    return rc


if __name__ == "__main__":
    sys.exit(main())
