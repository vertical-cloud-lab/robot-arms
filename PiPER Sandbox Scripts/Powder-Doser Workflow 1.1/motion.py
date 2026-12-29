"""Smoother, quicker moves for Powder-Doser Workflow 1.1: one continuous path per stretch of free
motion, timed as fast as the joints' limits allow, with bounded jerk, streamed at 200 Hz.

What workflow 1 does (arm.Arm.follow), and what it costs:
- Every path starts and ends at rest, so one leg is 8-10 stop-and-go moves (lift, carry, lower,
  lower slowly, ...), each one accelerating from and braking to zero.
- Each move follows one raised cosine. Its acceleration jumps from zero to its peak at the start
  and end of every move: unbounded jerk, the clunk at each start and stop.
- Each move's duration is set by its slowest part, then stretched as a whole if any bend anywhere
  in it asks for more than the acceleration cap. One bend stretched whole moves 3-7x
  (session-20261212/speed/ on PR #83).
- Targets go out at 50 Hz: steps of 0.9 deg between targets at 43 deg/s.

What this module does instead:
1. blend(): joins consecutive paths that need nothing done between them (no gripper, no camera,
   no change of control mode) into one path, rounding each corner inside BLEND_MM so the arm
   doesn't stop there. Corners whose rounded path fails workflow 1's checks (table, keep-out
   boxes, J1 range, J6 window) are left sharp, and the arm stops there as before.
2. Speed zones: every point of the joined path keeps the TCP speed of the piece it came from
   (fast in free space, slow in the last stretch before a grasp or release), so one path is fast
   where it's clear and slow where it's close.
3. time_path(): a time-optimal path parameterisation (forward and backward passes over the path)
   under every limit at every point: each joint's speed and acceleration, the zone's TCP speed and
   a hard TCP cap. Only the stretch that needs it slows down, not the whole move.
4. A moving average over JERK_WINDOW_S of the path position makes the acceleration ramp up and
   down instead of jumping, which bounds the jerk. It adds that window to the move's time.
5. Profile.target(k) is the joint target for stream tick k. Arm11 sends one every 5 ms (200 Hz,
   teleop's rate), so the steps between targets are a quarter of workflow 1's.

Units: degrees, mm, seconds. Plain Python and math (no numpy), like workflow 1's kinematics, so it
runs in the Pi's piper venv as is.
"""
import math

DT = 0.005                 # stream period, s (200 Hz)
JERK_WINDOW_S = 0.10       # moving-average window on the timing: acceleration ramps over 0.1 s
BLEND_MM = 25.0            # corners are rounded within this TCP distance of the corner
PATH_STEP = 1.0            # the joined path is resampled every 1 "mm" (TCP mm, or 1 deg of the
                           # joint that moves most where the TCP hardly moves)
CURVE_SHARE = 0.5          # the share of each joint's acceleration a bend may use at full speed
                           # (the rest is left for speeding up and slowing down along the path)


class MotionError(Exception):
    """A path that can't be joined or timed."""


# ---------------------------------------------------------------- small helpers
def _dist(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def _lerp(a, b, f):
    return [x + f * (y - x) for x, y in zip(a, b)]


def _metric(qa, qb, xa, xb):
    """The path-length step between two points: TCP distance (mm), or the largest joint change
    (deg) when the TCP hardly moves (a wrist turn), so every step counts."""
    return max(_dist(xa, xb), max(abs(x - y) for x, y in zip(qa, qb)))


# ---------------------------------------------------------------- 1. joining paths
class Piece:
    """One path of joint angles (deg) to join: mm_s is the TCP speed for its points, label what it
    is (for the log)."""

    def __init__(self, path, mm_s, label):
        if len(path) < 2:
            path = [list(path[0]), list(path[0])]
        self.path, self.mm_s, self.label = [list(q) for q in path], float(mm_s), label


def _corner(qa, qc, qb, n):
    """A quadratic Bezier in joint space from qa through the corner qc's pull to qb: tangent to
    the incoming path at qa and to the outgoing one at qb."""
    out = []
    for k in range(1, n):
        t = k / n
        out.append([(1 - t) ** 2 * a + 2 * (1 - t) * t * c + t ** 2 * b
                    for a, c, b in zip(qa, qc, qb)])
    return out


def blend(pieces, tcp, radius_mm=BLEND_MM, check=None):
    """Join pieces (Piece, in order, each starting where the last ended) into one path. Returns
    (points, speeds, labels): joint angles, the TCP speed cap at each point, and the label of the
    piece each point came from. Each corner between two pieces is rounded within radius_mm of it
    (a Bezier in joint space; the TCP cuts the corner by at most ~0.35 x radius_mm at a right
    angle). check(points) -> None or a reason: a rounded corner that fails it stays sharp (the
    arm then slows to a stop there, as in workflow 1). Pieces that meet in a straight line, or
    at a corner of under 5 degrees, simply join."""
    if not pieces:
        raise MotionError("nothing to join")
    pts = [list(q) for q in pieces[0].path]
    spd = [pieces[0].mm_s] * len(pts)
    lab = [pieces[0].label] * len(pts)
    for nxt in pieces[1:]:
        if _dist(pts[-1], nxt.path[0]) > 0.5:
            raise MotionError(f"'{nxt.label}' doesn't start where the path before it ends "
                              f"({_dist(pts[-1], nxt.path[0]):.1f} deg apart)")
        corner = pts[-1]
        xc = tcp(corner)
        # how sharp is the corner? (TCP directions in and out)
        xin = tcp(pts[max(0, len(pts) - 4)])
        xout = tcp(nxt.path[min(len(nxt.path) - 1, 3)])
        u = [c - a for a, c in zip(xin, xc)]
        v = [b - c for c, b in zip(xc, xout)]
        nu, nv = math.sqrt(sum(x * x for x in u)), math.sqrt(sum(x * x for x in v))
        sharp = True
        if nu > 1e-6 and nv > 1e-6:
            cosang = sum(a * b for a, b in zip(u, v)) / (nu * nv)
            sharp = cosang < math.cos(math.radians(5.0))
        rest = [list(q) for q in nxt.path[1:]]
        if sharp and radius_mm > 0:
            a = len(pts) - 1
            while a > 0 and _dist(tcp(pts[a]), xc) < radius_mm:
                a -= 1
            b = 0
            while b < len(rest) - 1 and _dist(tcp(rest[b]), xc) < radius_mm:
                b += 1
            if a < len(pts) - 1 and b < len(rest):
                n = max(8, int(2 * radius_mm / PATH_STEP))
                arc = _corner(pts[a], corner, rest[b], n)
                why = check(arc) if check else None
                if why is None:
                    slow = min(spd[-1], nxt.mm_s)
                    pts, spd, lab = pts[:a + 1], spd[:a + 1], lab[:a + 1]
                    pts += arc
                    spd += [slow] * len(arc)
                    lab += [f"{lab[-1]} / {nxt.label}"] * len(arc)
                    rest = rest[b:]
        pts += rest
        spd += [nxt.mm_s] * len(rest)
        lab += [nxt.label] * len(rest)
    return pts, spd, lab


# ---------------------------------------------------------------- 2-3. timing the path
def _resample(points, speeds, labels, tcp, step=PATH_STEP):
    """Points every `step` along the path (TCP mm, or deg where the TCP hardly moves), by straight
    lines between the given ones (they are a few mm apart, so the error is negligible)."""
    xs = [tcp(q) for q in points]
    cum = [0.0]
    for i in range(1, len(points)):
        cum.append(cum[-1] + _metric(points[i - 1], points[i], xs[i - 1], xs[i]))
    total = cum[-1]
    n = max(2, int(math.ceil(total / step)) + 1)
    out_q, out_v, out_l, out_x = [], [], [], []
    j = 0
    for k in range(n):
        s = total * k / (n - 1)
        while j < len(cum) - 2 and cum[j + 1] < s:
            j += 1
        seg = cum[j + 1] - cum[j]
        f = 0.0 if seg <= 0 else min(max((s - cum[j]) / seg, 0.0), 1.0)
        out_q.append(_lerp(points[j], points[j + 1], f))
        # a point takes the slower of the two speeds around it
        out_v.append(min(speeds[j], speeds[j + 1]))
        out_l.append(labels[j + 1] if f > 0.5 else labels[j])
        out_x.append(_lerp(xs[j], xs[j + 1], f))
    ds = total / (n - 1) if n > 1 else 0.0
    return out_q, out_v, out_l, out_x, ds, total


def _widen_slow_zones(speeds, ds, window_s):
    """Start each slow stretch a little earlier: the moving average lags the raw timing by half its
    window, so without this the arm would enter a slow zone up to ~a x window/4 too fast."""
    out = list(speeds)
    for i in range(1, len(speeds)):
        if speeds[i] < speeds[i - 1] - 1e-9:  # a slower zone starts at i
            back = int(math.ceil((speeds[i] * window_s / 2 + 1.0) / max(ds, 1e-9)))
            for k in range(max(0, i - back), i):
                out[k] = min(out[k], speeds[i])
    return out


class Profile:
    """A timed path: target(k) is the joint target at stream tick k (time k x DT)."""

    def __init__(self, points, s_ticks, ds, labels, xs, limits):
        self.points, self.s, self.ds = points, s_ticks, ds
        self.labels, self.xs, self.limits = labels, xs, limits

    @property
    def ticks(self):
        return len(self.s)

    @property
    def duration(self):
        return (len(self.s) - 1) * DT

    def _at(self, s):
        i = min(int(s / self.ds), len(self.points) - 2) if self.ds > 0 else 0
        f = 0.0 if self.ds <= 0 else min(max(s / self.ds - i, 0.0), 1.0)
        return i, f

    def target(self, k):
        k = min(max(k, 0), len(self.s) - 1)
        i, f = self._at(self.s[k])
        return _lerp(self.points[i], self.points[i + 1], f)

    def label(self, k):
        k = min(max(k, 0), len(self.s) - 1)
        i, f = self._at(self.s[k])
        return self.labels[i + 1] if f > 0.5 else self.labels[i]

    def tcp(self, k):
        k = min(max(k, 0), len(self.s) - 1)
        i, f = self._at(self.s[k])
        return _lerp(self.xs[i], self.xs[i + 1], f)

    def first_tick_at(self, label_part):
        """The first tick whose point belongs to a piece whose label contains label_part
        (None if none does): e.g. when the slow zone before a grasp starts."""
        for k in range(len(self.s)):
            if label_part in self.label(k):
                return k
        return None

    def samples(self):
        """[(t, q)] for every tick (for plots and the digital twin)."""
        return [(k * DT, self.target(k)) for k in range(len(self.s))]


def time_path(points, speeds, labels, tcp, joint_deg_s, joint_deg_s2, tcp_cap_mm_s=250.0,
              window_s=JERK_WINDOW_S):
    """Time a path (joint angles, deg) as fast as these limits allow at every point:
      - joint_deg_s: each joint's top speed (a number, or one per joint)
      - joint_deg_s2: each joint's top acceleration (a number, or one per joint)
      - speeds: the TCP speed cap at each point (mm/s), e.g. from blend()
      - tcp_cap_mm_s: a hard cap on the TCP's speed everywhere (ISO 10218-1's reduced speed)
    then smooth the timing with a moving average over window_s (bounded jerk). Returns a Profile.
    """
    vj = list(joint_deg_s) if hasattr(joint_deg_s, "__len__") else [float(joint_deg_s)] * 6
    aj = list(joint_deg_s2) if hasattr(joint_deg_s2, "__len__") else [float(joint_deg_s2)] * 6
    speeds = [min(v, tcp_cap_mm_s) for v in speeds]
    q, vt, lab, xs, ds, total = _resample(points, speeds, labels, tcp)
    vt = _widen_slow_zones(vt, ds, window_s)
    n = len(q)
    if total < 1e-6:  # nothing to move: hold for one window
        m = max(2, int(round(window_s / DT)))
        return Profile(q, [0.0] * m, ds, lab, xs, (vj, aj))
    # derivatives along the path, per unit of s (deg per mm, deg per mm^2)
    d1, d2, dx = [], [], []
    for i in range(n):
        a, b = max(0, i - 1), min(n - 1, i + 1)
        span = (b - a) * ds
        d1.append([(y - x) / span for x, y in zip(q[a], q[b])])
        dx.append(_dist(xs[a], xs[b]) / span)
        if 0 < i < n - 1:
            d2.append([(q[i + 1][j] - 2 * q[i][j] + q[i - 1][j]) / ds ** 2 for j in range(6)])
        else:
            d2.append([0.0] * 6)
    # the most speed (u = sdot^2) each point allows
    ucap = []
    for i in range(n):
        u = float("inf")
        for j in range(6):
            if abs(d1[i][j]) > 1e-9:
                u = min(u, (vj[j] / abs(d1[i][j])) ** 2)
            if abs(d2[i][j]) > 1e-9:
                u = min(u, CURVE_SHARE * aj[j] / abs(d2[i][j]))
        if dx[i] > 1e-9:
            u = min(u, (vt[i] / dx[i]) ** 2)
        ucap.append(u)

    def sdd_bounds(i, u):
        lo, hi = -float("inf"), float("inf")
        for j in range(6):
            a, b = d1[i][j], d2[i][j] * u
            if abs(a) < 1e-9:
                continue
            l1, h1 = (-aj[j] - b) / a, (aj[j] - b) / a
            if a < 0:
                l1, h1 = h1, l1
            lo, hi = max(lo, l1), min(hi, h1)
        return lo, hi

    u = [0.0] * n
    for i in range(n - 1):  # forward: speed up as hard as allowed
        _, hi = sdd_bounds(i, u[i])
        u[i + 1] = min(ucap[i + 1], max(0.0, u[i] + 2 * ds * max(hi, 0.0)))
    u[-1] = 0.0
    for i in range(n - 2, -1, -1):  # backward: brake as hard as allowed
        lo, _ = sdd_bounds(i + 1, u[i + 1])
        u[i] = min(u[i], u[i + 1] - 2 * ds * min(lo, 0.0))
    u[0] = 0.0
    # times at each point (constant sddot between points)
    t = [0.0]
    for i in range(n - 1):
        v0, v1 = math.sqrt(max(u[i], 0.0)), math.sqrt(max(u[i + 1], 0.0))
        if v0 + v1 < 1e-9:
            raise MotionError("the path can't be timed (zero speed in the middle)")
        t.append(t[-1] + 2 * ds / (v0 + v1))
    # s at every stream tick
    raw, i = [], 0
    m = int(math.ceil(t[-1] / DT))
    for k in range(m + 1):
        tk = min(k * DT, t[-1])
        while i < n - 2 and t[i + 1] < tk:
            i += 1
        h = t[i + 1] - t[i]
        v0 = math.sqrt(max(u[i], 0.0))
        sdd = (u[i + 1] - u[i]) / (2 * ds)
        tau = min(max(tk - t[i], 0.0), h)
        raw.append(min(i * ds + v0 * tau + 0.5 * sdd * tau * tau, (i + 1) * ds))
    raw[-1] = total
    # moving average: bounded jerk (the acceleration ramps over the window)
    w = max(1, int(round(window_s / DT)))
    s_f, acc = [], 0.0
    padded = raw + [total] * (w - 1)
    for k in range(len(padded)):
        acc += padded[k]
        if k >= w:
            acc -= padded[k - w]
        s_f.append(acc / w if k >= w - 1 else (acc + raw[0] * (w - 1 - k)) / w)
    s_f[-1] = total
    s_f = [min(max(v, 0.0), total) for v in s_f]
    return Profile(q, s_f, ds, lab, xs, (vj, aj))


def plan_move(pieces, tcp, joint_deg_s, joint_deg_s2, tcp_cap_mm_s=250.0, radius_mm=BLEND_MM,
              check=None, window_s=JERK_WINDOW_S):
    """blend() then time_path(): the whole of one stretch of free motion, as a Profile."""
    pts, spd, lab = blend(pieces, tcp, radius_mm, check)
    return time_path(pts, spd, lab, tcp, joint_deg_s, joint_deg_s2, tcp_cap_mm_s, window_s)


# ---------------------------------------------------------------- measuring a stream
def stream_stats(samples, tcp=None, read_ticks=12):
    """The most speed, acceleration and jerk any joint is asked for in a stream of (t, q) samples,
    read over read_ticks ticks (12 x 5 ms = 60 ms, as workflow 1's --arm-accel reads its 50 Hz
    stream over 3 x 20 ms), and the TCP's top speed. Returns a dict."""
    if len(samples) < 3:
        return {"deg_s": 0.0, "deg_s2": 0.0, "deg_s3": 0.0, "tcp_mm_s": 0.0}
    ts = [t for t, _ in samples]
    qs = [q for _, q in samples]
    h = ts[1] - ts[0]
    r = max(1, read_ticks)
    vmax = amax = jmax = 0.0
    for k in range(len(qs) - r):
        vmax = max(vmax, max(abs(b - a) for a, b in zip(qs[k], qs[k + r])) / (r * h))
    for k in range(len(qs) - 2 * r):
        amax = max(amax, max(abs(c - 2 * b + a) for a, b, c in zip(qs[k], qs[k + r],
                                                                     qs[k + 2 * r])) / (r * h) ** 2)
    for k in range(len(qs) - 3 * r):
        jmax = max(jmax, max(abs(d - 3 * c + 3 * b - a)
                             for a, b, c, d in zip(qs[k], qs[k + r], qs[k + 2 * r], qs[k + 3 * r]))
                   / (r * h) ** 3)
    tcp_v = 0.0
    if tcp is not None:
        xs = [tcp(q) for q in qs]
        for k in range(len(xs) - r):
            tcp_v = max(tcp_v, _dist(xs[k], xs[k + r]) / (r * h))
    return {"deg_s": vmax, "deg_s2": amax, "deg_s3": jmax, "tcp_mm_s": tcp_v}


def raised_cosine_samples(path, duration, period=0.02):
    """Workflow 1's stream (arm.follow): the path at s = 0.5 - 0.5 cos(pi t / duration), every
    `period`. For comparisons."""
    n = len(path) - 1

    def along(s):
        i = min(int(s * n), n - 1)
        return _lerp(path[i], path[i + 1], s * n - i)

    out, k = [], 0
    while True:
        t = k * period
        s = 0.5 - 0.5 * math.cos(math.pi * min(t / duration, 1.0))
        out.append((t, along(s)))
        if t >= duration:
            return out
        k += 1
