#!/usr/bin/env python3
"""Cycles until failure (PR #83, Clayton Blodgett, 2026-12-10): the arm moves the auger back and
forth between the clips and the box, over and over, until a person stops it. It counts the
legs. It doesn't grade them.

    ~/piper-venv/bin/python ~/arm_power.py run -- \\
        ~/piper-venv/bin/python cycle_test.py --go --video
    python cycle_test.py --dry-run --go --yes --legs 4      # simulated arm and camera

Before the first move it looks once. That one still finds the clamp and the box by their tags
and shows where the auger is: the clamp's own tags (settings.HOLDER_CLIP_TAGS) show only when
the clips are empty. It then plans every move with auger_test.Plan, the same paths and checks
as auger_test.py --back-to-clips, and saves plan.jpg. With --video it then records mpzy's
camera for the whole test, borrowed from the livestream, which shows its "Camera in use" card
until the test ends. Nothing else looks at the camera until then.

The legs, at the speeds in settings.py:
  OUT (clips -> box): down to the auger in the clips, close, ease, pull it out (slowly, no
      spike check), close again, carry it over the box, lower it, let go, rise, wait
      settings.BOX_PAUSE_S.
  IN  (box -> clips): over the auger in the box, down, close, lift it out, carry it over the
      clips, push it down into them (slowly, no spike check), let go, rise, wait
      settings.CLIPS_PAUSE_S.
No READY in between, no stills saved, no grades. The gripper's readings and each move's currents
are only written down (cycles.csv, moves.csv, traces/) for whoever goes through the video later.

Keeping the gear between the clips (Clayton, 2026-12-11; --no-centre turns it off). The first
cycle test's auger walked ~8 mm a cycle until its gear came down on the camera's clip. So between
legs the camera looks once (with --video, at the newest frame of the test's own recording, ~1 s):
  - after each drop, it finds the auger's black/white edge in the box, and the fingers then go
    down for it wherever along the box puts the gear GEAR_TARGET_MM along the clips (midway
    between them, over tag 40) once it's pushed in: at most CENTRE_MAX_SHIFT_MM from where
    they let go;
  - after each push, it reads the clips too, but only logs it: the gripper above hides the edge
    when the gear is midway (Centre, LEARN).
A leg it can't see (no clear edge) goes back down where the fingers let go, as before.

It finishes at the end of a leg (the auger let go, the arm risen), then goes to READY and parks,
when any of these happens:
  - STOP appears (touch /tmp/cycle_test.stop; the @claude run does when someone comments);
  - with --heartbeat-s, HEARTBEAT is older than that: whoever started it is gone;
  - --max-hours have passed, or --legs legs are done.
The arm's own checks still stop it at once (arm.py): a spike where nothing should touch the arm,
or a stall. Then it opens, goes straight up, back to READY and parks, as auger_test.py does. It
also stops that way if the fingers close more than GRIP_TOLERANCE_MM wider than they did on the
tube in leg 1 (and doesn't lift), or a push into the clips needs more than PUSH_EXTRA_A over the
first push on any joint (the auger's gear on a clip). An arm
fault (the E-stop, the arm's collision protection) leaves it holding for a person
(auger_test.recover: /tmp/auger_test.recover backs it up and parks it).
"""
import argparse
import csv
import datetime as dt
import gc
import math
import os
import signal
import statistics
import subprocess
import sys
import time

import arm as A
import auger_test as T
import settings as S
import vision as V

HERE = os.path.dirname(os.path.abspath(__file__))
STOP = "/tmp/cycle_test.stop"            # finish at the end of this leg and park
GO = "/tmp/cycle_test.go"                # --wait-go: start moving
HEARTBEAT = "/tmp/cycle_test.heartbeat"  # --heartbeat-s: touched by whoever is watching
OPEN_GRASP = T.TUBE_READING + S.OPEN_FOR_GRASP_MM
OPEN_RELEASE = T.TUBE_READING + S.OPEN_FOR_RELEASE_MM
LEG_FIELDS = ["leg", "cycle", "direction", "start_utc", "released_utc", "end_utc", "seconds",
              "grip_closed_mm", "grip_eased_mm", "grip_after_pull_mm", "grip_before_release_mm",
              "edge_mm", "gear_mm", "gear_off_mm", "pick_in_box_mm", "a_mm", "look_s", "stopped"]
FRAME_DELAY_S = 0.6  # after a leg ends, the newest video frame is this much later (the arm is still)


def utc(t=None):
    t = time.time() if t is None else t
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


class Stopped(Exception):
    """A move or a check stopped the test in the middle of a leg."""

    def __init__(self, kind, why):
        super().__init__(why)
        self.kind, self.why = kind, why  # kind: "stuck", "fault" or "grip"


# ---------------------------------------------------------------- the two legs
def go(arm, path, label, mm_s=S.MOVE_MM_S, contact=False):
    result = arm.follow(path, label, mm_s, contact)
    if result:
        raise Stopped(*result)


def close_on_tube(arm, leg):
    """Close on the tube. Fingers that stop much wider than they did on the tube at the start
    of the session closed on something else, or on an auger that isn't lying where it should
    (leg 9 of the first cycle test: 57.3 mm, against 37.4-37.9 on the tube): stop rather than
    pull. (TUBE_READING, the reading the settings expect, is 70.6; the sleeves hold the tube in
    a recess and read ~37.5, so that check alone let leg 9 through.)"""
    leg["grip_closed_mm"] = w = arm.gripper_to(S.GRIP_CLOSE_TO_MM)
    first = getattr(arm, "tube_mm", None)
    if w > T.TUBE_READING + S.GRIP_TOLERANCE_MM:
        raise Stopped("grip", f"the fingers stopped at {w:.1f} mm, much wider than the tube "
                              f"({T.TUBE_READING:.1f}): not pulling")
    if first is not None and w > first + S.GRIP_TOLERANCE_MM:
        raise Stopped("grip", f"the fingers stopped at {w:.1f} mm, {w - first:.1f} mm wider than "
                              f"on the tube in leg 1 ({first:.1f}): not lifting")
    if first is None:
        arm.tube_mm = w
    return w


def check_push(arm):
    """The push into the clips: a joint that needed more than settings.PUSH_EXTRA_A over the
    session's first push means the auger came down on something, most likely its gear on a clip
    (leg 8 of the first cycle test: J2 4.6 A and J5 4.4 A, against 2.4 and 1.0 on the first
    push). Stop: back up and park, rather than leave it crooked and try to pull it out again."""
    peak = arm.moves[-1]["peak"]
    first = getattr(arm, "push_peak", None)
    if first is None:
        arm.push_peak = peak
        return
    over = [(j + 1, a, b) for j, (a, b) in enumerate(zip(peak, first)) if a - b > S.PUSH_EXTRA_A[j]]
    if over:
        raise Stopped("push", "the push into the clips needed " + ", ".join(
            f"J{j} {a:.1f} A (first push {b:.1f})" for j, a, b in over)
            + ": the auger is probably on a clip")


def leg_out(arm, plan, first, leg):
    """Clips -> box. first: from READY; else from just above the clips, where the last leg rose
    to with the gripper open."""
    if first:
        go(arm, plan.to_pick, "above the auger")
        arm.gripper_to(OPEN_GRASP)
        go(arm, plan.down_fast, "down")
    else:
        arm.gripper_to(OPEN_GRASP)
    go(arm, plan.down_slow, "down to the auger", S.APPROACH_MM_S)
    w = close_on_tube(arm, leg)
    leg["grip_eased_mm"] = arm.gripper_to(w + S.EASE_FOR_PULL_MM)
    go(arm, plan.pull, "pull out of the clips", S.PULL_MM_S, contact=True)
    leg["grip_after_pull_mm"] = arm.gripper_to(S.GRIP_CLOSE_TO_MM)
    go(arm, plan.lift, "lift")
    go(arm, plan.swing, "carry to the box")
    go(arm, plan.lower_fast, "lower")
    go(arm, plan.lower_slow, "lower into the box", S.APPROACH_MM_S)
    leg["grip_before_release_mm"] = arm.gripper_mm()
    arm.gripper_to(OPEN_RELEASE)
    leg["released_utc"] = utc()
    go(arm, plan.rise, "rise from the box")


def leg_in(arm, plan, first_path, leg):
    """Box -> clips. first_path: from READY to over the auger in the box; else from above the
    box, where the last leg rose to."""
    go(arm, first_path or plan.to_box_auger, "over the auger in the box")
    go(arm, plan.down_box_fast, "down")
    arm.gripper_to(OPEN_GRASP)
    go(arm, plan.down_box_slow, "down to the auger in the box", S.APPROACH_MM_S)
    close_on_tube(arm, leg)
    go(arm, plan.lift_box, "lift out of the box", S.APPROACH_MM_S)
    go(arm, plan.lift_box_fast, "lift")
    go(arm, plan.swing_back, "carry to the clips")
    go(arm, plan.lower_clips, "lower over the clips")
    leg["grip_before_release_mm"] = arm.gripper_mm()
    go(arm, plan.push_in, "push into the clips", S.PULL_MM_S, contact=True)
    check_push(arm)
    arm.gripper_to(OPEN_GRASP)
    leg["released_utc"] = utc()
    go(arm, plan.rise_clips, "rise from the clips")


# ---------------------------------------------------------------- keeping the gear centred
# The first cycle test (2026-12-10, session-20261210/cycles/drift/) fits, push by push:
#   G = A - E + P
# G: where the gear sat along the clips after a push (holder x, toward the far clip); E: where the
# black/white edge lay in the box before it (box x, toward tag 49); P: where the fingers closed on
# it in the box (box x of the TCP). Its pushes 1-3 gave A = 8.4, 5.7 and 6.0. settings.py's own
# numbers give 17: the arm puts the auger ~10 mm nearer the camera than it aims, as runs 6 and 7
# also found.
# A is NOT learned from this session's pushes (LEARN): with the gear midway, the gripper hovering
# above the clips hides the auger's black/white edge from the camera, so the reading after a push
# lands on the clip or the gripper instead (2026-12-11 00:55-01:01: legs 2-8 read 37.2, 21.5,
# 37.5 ... mm, while the frames show the edge under the gripper). Learning from those took A from
# 6.7 to -6.0 in 4 pushes. The readings are still logged (edge_mm, gear_mm, gear_off_mm).
# In the first cycle test the gear sat 10-35 mm nearer the camera, and the edge was in view.
A_PRIOR_MM = 6.7
LEARN = False


class Centre:
    """Where the fingers close on the auger in the box, so the push puts its gear at
    settings.GEAR_TARGET_MM along the clips."""

    def __init__(self, on=True):
        self.on, self.seen = on, []
        self.box_edge = None          # E, from the last drop
        self.pick = self.nominal()    # P, for the next (or the last) push

    def a(self):
        return statistics.median(self.seen) if self.seen else A_PRIOR_MM

    @staticmethod
    def nominal():
        """Where the fingers let go of it (where they went down for it before)."""
        return S.AUGER_IN_BOX_MM - S.GRASP_OFFSET_MM

    def pick_for(self, edge):
        """P for the next push, from E (None: not seen)."""
        self.box_edge, n = edge, self.nominal()
        if not self.on or edge is None:
            self.pick = n
        else:
            p = round(2.0 * (S.GEAR_TARGET_MM - self.a() + edge)) / 2.0  # to 0.5 mm: plans repeat
            self.pick = min(max(p, n - S.CENTRE_MAX_SHIFT_MM), n + S.CENTRE_MAX_SHIFT_MM)
        return self.pick

    def learn(self, gear):
        """The push that just ended put the gear at gear (None: not seen). Only with LEARN."""
        if not LEARN or gear is None or self.box_edge is None or self.pick is None:
            return
        a = gear + self.box_edge - self.pick
        if abs(a - A_PRIOR_MM) < 20.0:  # else a bad reading, most likely
            self.seen.append(a)


def tail_frame(path, nbytes=1_600_000):
    """The newest whole frame of a recording still being written (an MPEG-TS file): its last
    nbytes (~4 s at 1080p, so at least one keyframe), decoded. ~1 s on mpzy. None if it can't."""
    import cv2
    tmp = "/tmp/cycle_test_tail.ts"
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            f.seek(max(0, size - nbytes))
            data = f.read()
        i = 0  # the first whole 188-byte TS packet
        while i + 376 < len(data) and not data[i] == data[i + 188] == data[i + 376] == 0x47:
            i += 1
        with open(tmp, "wb") as f:
            f.write(data[i:])
        cap, frames = cv2.VideoCapture(tmp), [None, None]
        while True:
            ok, image = cap.read()
            if not ok:
                break
            frames = [frames[1], image]
        cap.release()
        return frames[0] if frames[0] is not None else frames[1]  # (the last may be cut short)
    except Exception as e:  # noqa: BLE001 (a missed look only means a nominal pick)
        print(f"  camera: no frame ({e})", flush=True)
        return None
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


class Look:
    """The camera between legs, and the plan the next box -> clips leg follows."""

    def __init__(self, holder, box, ready, plan, camera, sim, on):
        self.holder, self.box, self.ready, self.plan, self.sim = holder, box, ready, plan, sim
        self.camera = camera
        self.video_camera = camera.scaled(Video.SIZE[0] / S.CAMERA_SIZE[0])
        self.video = None
        self.centre = Centre(on)
        self.plan_in = plan   # for the next box -> clips leg
        self.on = on
        self.plans = {}       # pick -> plan: a plan takes 1-3 s to work out

    def edge(self, where, image=None, camera=None):
        """The auger's black/white edge: box x in the box, holder x in the clips. None if not
        seen. image: a still already taken; else the newest video frame."""
        if self.sim:
            return sim_edge(self.sim, where)
        if image is None:
            if not (self.video and self.video.proc is not None and self.video.proc.poll() is None):
                return None
            image, camera = tail_frame(self.video.path), self.video_camera
            if image is None:
                return None
        top = S.AUGER_TUBE_DIAMETER_MM - 1.0
        if where == "box":
            x, sharp = V.edge_along(image, camera, self.box, S.BOX_LEDGE_MM + top, -20.0, 80.0)
        else:
            x, sharp = V.edge_along(image, camera, self.holder, top - S.AUGER_TUBE_DIAMETER_MM / 2,
                                    -70.0, 20.0, falling=True)
        return x if sharp > 3.0 else None

    def after(self, where, leg, t_end, image=None, camera=None):
        """A leg just left the auger in where ("box" or "clips"): look, note it in leg, and for
        the box, choose where the fingers go down for it next."""
        if not self.on:
            return
        if image is None and not self.sim:
            time.sleep(max(0.0, t_end + FRAME_DELAY_S - time.time()))
        t = time.time()
        try:
            edge = self.edge(where, image, camera)
        except Exception as e:  # noqa: BLE001
            print(f"  camera: couldn't measure ({e})", flush=True)
            edge = None
        leg["edge_mm"] = edge
        if where == "clips":
            gear = None if edge is None else edge + S.EDGE_TO_GEAR_MM
            self.centre.learn(gear)
            leg["gear_mm"] = gear
            leg["gear_off_mm"] = None if gear is None else gear - S.GEAR_TARGET_MM
            print("  camera: " + ("no clear edge in the clips" if gear is None else
                  f"in the clips it read the gear at {gear:.1f} mm ({gear - S.GEAR_TARGET_MM:+.1f}"
                  f" from midway), but the gripper above hides the edge: not used"), flush=True)
        else:
            pick = self.centre.pick_for(edge)
            self.plan_in = self.plan_for(pick)
            print("  camera: " + ("no clear edge in the box" if edge is None else
                  f"the edge is at {edge:+.1f} mm in the box") + f": the fingers go down at "
                  f"{pick:.1f} mm ({pick - Centre.nominal():+.1f} from where they let go)",
                  flush=True)
        leg["pick_in_box_mm"], leg["a_mm"] = self.centre.pick, self.centre.a()
        leg["look_s"] = time.time() - t

    def plan_for(self, pick, from_box=False):
        """auger_test's plan with the fingers closing on the auger in the box at pick (box x of
        the TCP); the base plan (where they let go) if that isn't safe."""
        if abs(pick - Centre.nominal()) < 0.05 and not from_box:
            return self.plan
        if (pick, from_box) in self.plans:
            return self.plans[pick, from_box]
        keep = S.AUGER_IN_BOX_MM
        S.AUGER_IN_BOX_MM = pick + S.GRASP_OFFSET_MM
        try:
            p = T.Plan(self.holder, self.box, self.ready, back=not from_box, from_box=from_box)
            if not from_box:
                same_pose(p.to_box_auger[0], self.plan.rise[-1], "the shifted pick")
            self.plans[pick, from_box] = p
            return p
        except T.PlanError as e:
            print(f"  NOT shifting the pick in the box ({e}): where they let go", flush=True)
            self.centre.pick = Centre.nominal()
            return self.plan
        finally:
            S.AUGER_IN_BOX_MM = keep


def sim_edge(sim, where):
    """--dry-run: the simulated auger's black/white edge, from where the simulation has it."""
    import sim as simulation
    u_edge = simulation.GEAR_U_MM - S.EDGE_TO_GEAR_MM  # from its middle toward its gear end
    if where == "clips" and sim.auger == "holder":
        return sim.seat + u_edge
    if where == "box" and sim.auger == "box":
        mid, _ = sim.auger_pose
        c, s = math.cos(math.radians(sim.box.yaw)), math.sin(math.radians(sim.box.yaw))
        return c * (mid[0] - sim.box.x) + s * (mid[1] - sim.box.y) - u_edge  # gear end at -x
    return None


# ---------------------------------------------------------------- the loop
def finish_reason(args, legs_done, t_end):
    """Why to finish now, at the end of a leg, or None to carry on."""
    if os.path.exists(STOP):
        return f"{STOP} appeared"
    if args.legs and legs_done >= args.legs:
        return f"{legs_done} legs done (--legs)"
    if time.time() > t_end:
        return f"{args.max_hours:g} h passed (--max-hours)"
    if args.heartbeat_s:
        age = heartbeat_age()
        if age > args.heartbeat_s:
            return f"no heartbeat for {age:.0f} s (--heartbeat-s {args.heartbeat_s:g})"
    return None


def heartbeat_age():
    try:
        return time.time() - os.path.getmtime(HEARTBEAT)
    except OSError:
        return float("inf")


def loop(arm, plan, first_in_path, where, args, out, look):
    """Legs until finish_reason() says stop. where: "clips" or "box", where the auger is now.
    Returns (where the arm is: "clips" or "box", legs done, why it finished)."""
    t_end = time.time() + args.max_hours * 3600
    n = 0
    while True:
        direction = "out" if where == "clips" else "in"
        leg = {"leg": n + 1, "cycle": n // 2 + 1, "direction": direction, "start_utc": utc()}
        arm.moves.clear()
        arm.trace.clear()
        t0 = time.time()
        print(f"LEG {n + 1} {direction} ({'clips -> box' if direction == 'out' else 'box -> clips'})"
              f" {leg['start_utc']}", flush=True)
        try:
            try:
                if direction == "out":
                    leg_out(arm, plan, n == 0, leg)
                else:
                    leg["pick_in_box_mm"] = look.centre.pick
                    leg_in(arm, look.plan_in, first_in_path if n == 0 else None, leg)
            except Stopped as e:
                leg["stopped"] = f"{e.kind}: {e.why}"
                raise
            leg["end_utc"], leg["seconds"] = utc(), round(time.time() - t0, 2)
            n += 1
            where = "box" if direction == "out" else "clips"
            look.after(where, leg, t0 + leg["seconds"])  # (counts toward the pause)
        finally:
            if "end_utc" not in leg:
                leg["end_utc"], leg["seconds"] = utc(), round(time.time() - t0, 2)
            write_leg(leg, arm, out)
        pause = S.BOX_PAUSE_S if where == "box" else S.CLIPS_PAUSE_S
        time.sleep(max(0.0, t0 + leg["seconds"] + pause - time.time()))  # (writing counts)
        why = finish_reason(args, n, t_end)
        if why:
            return where, n, why


def write_leg(leg, arm, out):
    """cycles.csv: a row per leg. moves.csv: a row per move (highest current and biggest jump
    of each joint). traces/leg<n>.csv: every reading, about 50 a second."""
    path = os.path.join(out, "cycles.csv")
    new = not os.path.exists(path)
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, LEG_FIELDS, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerow({k: (f"{v:.2f}" if isinstance(v, float) else v) for k, v in leg.items()})
    path = os.path.join(out, "moves.csv")
    new = not os.path.exists(path)
    with open(path, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["leg", "step"] + [f"j{i}_a" for i in range(1, 7)]
                       + [f"jump_j{i}_a" for i in range(1, 7)])
        for m in arm.moves:
            w.writerow([leg["leg"], m["step"]] + [f"{a:.2f}" for a in m["peak"]]
                       + ([f"{a:.2f}" for a in m["jump"]] if m["jump"] else [""] * 6))
    os.makedirs(os.path.join(out, "traces"), exist_ok=True)
    with open(os.path.join(out, "traces", f"leg{leg['leg']:04d}.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["step", "t_s"] + [f"q{i}_deg" for i in range(1, 7)]
                   + [f"target{i}_deg" for i in range(1, 7)] + [f"j{i}_a" for i in range(1, 7)])
        for row in arm.trace:
            w.writerow(row[:2] + [f"{v:.2f}" for v in row[2:]])


# ---------------------------------------------------------------- the video
class Video:
    """mpzy's camera recorded to <folder>/<UTC start>.ts (H.264, 1920 x 1080, 15 fps) until
    stop(). The camera is borrowed from the livestream the way vision.capture() borrows it: the
    stream lets go of it while the process whose PID is in /tmp/picam-pause-<camera> runs
    (this one), and takes it back once this process ends. If this process dies, the recorder
    gets SIGINT (setpriv --pdeathsig) and stops too."""

    SIZE, FPS = (1920, 1080), 15

    def __init__(self, folder):
        self.folder, self.proc, self.path = folder, None, None

    def start(self, tries=3):
        os.makedirs(self.folder, exist_ok=True)
        with open(f"/tmp/picam-pause-{S.CAMERA_INDEX}", "w") as f:
            f.write(f"{os.getpid()}\n")
        for _ in range(tries):
            if not self._wait_for_stream_to_let_go(20.0):
                continue
            self.path = os.path.join(self.folder, time.strftime("%Y%m%dT%H%M%SZ.ts", time.gmtime()))
            w, h = self.SIZE
            cmd = ["setpriv", "--pdeathsig", "INT", "--", "nice", "-n", "10", "rpicam-vid",
                   "--nopreview", "-t", "0", "--camera", str(S.CAMERA_INDEX),
                   "--mode", "2304:1296", "--width", str(w), "--height", str(h),
                   "--framerate", str(self.FPS), "--lens-position", str(S.CAMERA_LENS_POSITION),
                   "--codec", "libav", "--libav-format", "mpegts", "--libav-video-codec", "libx264",
                   "--libav-video-codec-opts", "preset=ultrafast;crf=24", "-g", str(2 * self.FPS),
                   "-o", self.path]
            self.log = open(os.path.join(self.folder, "recorder.log"), "a")
            self.proc = subprocess.Popen(cmd, stdout=self.log, stderr=subprocess.STDOUT)
            t0 = time.time()
            while time.time() - t0 < 8 and self.proc.poll() is None:
                if os.path.exists(self.path) and os.path.getsize(self.path) > 100_000:
                    print(f"VIDEO recording {self.path} since about {utc(t0)}", flush=True)
                    return True
                time.sleep(0.25)
            self.stop()
        return False

    @staticmethod
    def _wait_for_stream_to_let_go(timeout_s):
        """True once the livestream's rpicam-vid has exited (it notices the pause file)."""
        time.sleep(1.0)
        t_end = time.time() + timeout_s
        while time.time() < t_end:
            busy = subprocess.run(["pgrep", "-f", "[r]picam-vid .*--codec yuv420 .*--camera "
                                   f"{S.CAMERA_INDEX} "], capture_output=True).returncode == 0
            if not busy:
                return True
            time.sleep(0.2)
        return False

    def stop(self):
        if self.proc is None:
            return
        if self.proc.poll() is None:
            self.proc.send_signal(signal.SIGINT)
            try:
                self.proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        size = os.path.getsize(self.path) / 1e6 if os.path.exists(self.path) else 0
        print(f"VIDEO stopped {utc()}: {self.path} ({size:.0f} MB)", flush=True)
        self.proc = None
        self.log.close()


# ---------------------------------------------------------------- start and finish
def where_is_the_auger(det, args, sim):
    """"clips" or "box", from --start, or from the clamp's own tags (seen = the clips are
    empty, so the auger is in the box)."""
    if args.start != "auto":
        return args.start
    if sim:
        return "box" if sim.auger == "box" else "clips"
    empty = [t for t in S.HOLDER_CLIP_TAGS if t in det]
    return "box" if empty else "clips"


def same_pose(a, b, what):
    if max(abs(x - y) for x, y in zip(a, b)) > 0.5:
        raise T.PlanError(f"{what}: the two paths don't meet ({A.UD.fmt(a)} vs {A.UD.fmt(b)})")


def wait_for_go(timeout_s):
    print(f"waiting up to {timeout_s / 60:.0f} min for {GO} ({STOP} = quit)", flush=True)
    t_end = time.time() + timeout_s
    while time.time() < t_end:
        if os.path.exists(STOP):
            return False
        if os.path.exists(GO):
            os.remove(GO)
            return True
        time.sleep(0.5)
    return False


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__.split("\n", 1)[1])
    ap.add_argument("--go", action="store_true", help="move the arm (without it: look and plan)")
    ap.add_argument("--yes", action="store_true", help="don't ask before the arm rises")
    ap.add_argument("--start", choices=("auto", "clips", "box"), default="auto",
                    help="where the auger is at the start (auto: the clamp's own tags)")
    ap.add_argument("--video", action="store_true", help="record mpzy's camera for the whole test")
    ap.add_argument("--wait-go", type=float, default=0.0, metavar="S",
                    help=f"after planning, wait up to S seconds for {GO} before moving")
    ap.add_argument("--heartbeat-s", type=float, default=0.0,
                    help=f"finish if {HEARTBEAT} is older than this (0 = don't watch it)")
    ap.add_argument("--max-hours", type=float, default=5.0, help="finish after this long")
    ap.add_argument("--legs", type=int, default=0, help="finish after this many legs (0 = no limit)")
    ap.add_argument("--no-centre", action="store_true",
                    help="don't use the camera between legs: always go down where the fingers "
                         "let go (the first cycle test)")
    ap.add_argument("--dry-run", action="store_true", help="simulated arm and camera (sim.py)")
    ap.add_argument("--results", default=os.path.join(HERE, S.RESULTS_DIR, "cycles"))
    ap.add_argument("--can", default="can0")
    args = ap.parse_args()
    args.spot, args.look_once, args.from_box = "1", True, False  # for auger_test's helpers

    session = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%SZ")
    out = args.results = os.path.join(args.results, session)
    os.makedirs(out, exist_ok=True)
    for f in (STOP, GO, T.HOLD, T.STOP, T.RECOVER):  # nothing left over from an earlier session
        if os.path.exists(f):
            os.remove(f)
    sim = None
    if args.dry_run:
        S.REACH_SHIFT_MM = 0.0  # the simulated arm goes exactly where it's sent
        import sim as simulation
        sim = simulation.SimCell("1", auger="box" if args.start == "box" else "holder")
        print("DRY RUN: simulated arm and camera")
    eyes = T.Eyes(args, sim)
    arm = A.connect(args.dry_run, sim, args.can)
    q0 = arm.joints()
    ready = A.UD.level([q0[0], S.READY_LIFT_DEG, -S.READY_LIFT_DEG, S.J4_DEG, q0[4], S.PARK_J6_DEG])

    # LOOK once, and PLAN
    holder, box, det, image = eyes.look("look")
    print(f"session {session}: tags seen {sorted(det)}\n  holder: {holder}\n  box:    {box}",
          flush=True)
    if holder is None or box is None:
        print("NOT STARTING: the " + ("holder" if holder is None else "box") + "'s tags weren't seen")
        return 0
    where = where_is_the_auger(det, args, sim)
    try:
        plan = T.Plan(holder, box, ready, back=True)
        same_pose(plan.rise_clips[-1], plan.down_slow[0], "up from the clips, then down again")
    except T.PlanError as e:
        print(f"NOT STARTING: no safe plan: {e}", flush=True)
        return 0
    look = Look(holder, box, ready, plan, eyes.camera, sim, not args.no_centre)
    first = {}  # the auger where it lies now, from this still
    look.after(where, first, time.time(), image=image, camera=eyes.camera)
    if where == "clips" and first.get("gear_mm") is not None:
        print(f"  (the auger as it was put in: gear {first['gear_off_mm']:+.1f} mm from midway)",
              flush=True)
    try:
        first_in = look.plan_for(look.centre.pick, from_box=True).to_box_auger
        same_pose(first_in[-1], look.plan_in.down_box_fast[0], "READY to over the box")
    except T.PlanError as e:
        print(f"NOT STARTING: no safe plan: {e}", flush=True)
        return 0
    marks = [("grasp", plan.grasp, (0, 0, 255)), ("release", plan.release, (255, 0, 0)),
             ("pick in box", look.plan_in.box_grasp, (0, 200, 255))]
    V.annotate(image, det, eyes.camera, marks, os.path.join(out, "plan.jpg"))
    del image
    gc.collect()
    print("plan OK:\n" + plan.summary(), flush=True)
    print(f"the auger is in the {where}: the first leg is "
          f"{'OUT (clips -> box)' if where == 'clips' else 'IN (box -> clips)'}", flush=True)
    if not args.go:
        print(f"read-only (no --go): nothing was sent to the arm. {os.path.join(out, 'plan.jpg')}")
        return 0
    if args.wait_go and not wait_for_go(args.wait_go):
        print("no go: nothing moved", flush=True)
        return 0
    if not args.yes and T.ask("The arm will rise from its rest and cycle until stopped. Workspace "
                              "clear, someone at the E-stop? Enter = go, q = quit: ",
                              args).lower().startswith("q"):
        return 0

    video = Video(os.path.join(out, "video")) if args.video and not sim else None
    if video and not video.start():
        print("NOT STARTING: couldn't start the video (recorder.log)", flush=True)
        return 0
    look.video = video
    if look.on and not sim and not video:
        print("(no --video: each look between legs takes a still, ~15 s)", flush=True)
    rc = 1
    try:
        print(f"START {utc()}: spike check (A, J1-J6) {A.slashed(S.SPIKE_A, '{:g}')} except "
              f"the pull and the push; stall {S.LAG_DEG:g} deg", flush=True)
        arm.start()
        arm.shut_mm = arm.gripper_to(S.GRIP_CLOSE_TO_MM)
        print(f"gripper shut on nothing at {arm.shut_mm:.2f} mm", flush=True)
        legs, why = 0, None
        try:
            where, legs, why = loop(arm, plan, first_in, where, args, out, look)
            print(f"FINISHING {utc()}: {why}", flush=True)
            go(arm, plan.to_ready if where == "box" else plan.back_to_ready, "to READY")
            arm.park()
            rc = 0
        except Stopped as e:
            print(f"STOPPED {utc()}: {e.why}", flush=True)
            if e.kind == "fault":
                raise A.ArmError(e.why)
            rec = {}
            if T.back_up(arm, rec):
                arm.park()
                rc = 0
            else:
                raise A.ArmError(rec.get("why", "couldn't back up"))
    except A.ArmError as e:
        print(f"STOPPED {utc()}: {e}", flush=True)
        rc = T.recover(arm, args)
    except KeyboardInterrupt:
        print("Ctrl-C", flush=True)
        rc = T.recover(arm, args)
    finally:
        if video:
            video.stop()
        if sim:
            arm.piper.close()
    done = sum(1 for _ in open(os.path.join(out, "cycles.csv"))) - 1 \
        if os.path.exists(os.path.join(out, "cycles.csv")) else 0
    print(f"END {utc()}: {done} legs logged in {os.path.join(out, 'cycles.csv')}; exit {rc}",
          flush=True)
    return rc


if __name__ == "__main__":
    sys.exit(main())
