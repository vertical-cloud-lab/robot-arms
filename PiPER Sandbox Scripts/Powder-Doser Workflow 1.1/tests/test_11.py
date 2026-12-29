"""Workflow 1.1's unit tests: the motion limits, the impedance gains, the torque split.
Run from this folder's parent: python -m pytest tests -q (needs ../Powder-Doser Workflow 1/)."""
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WF1 = os.path.join(os.path.dirname(HERE), "Powder-Doser Workflow 1")
for p in (WF1, HERE):
    if p not in sys.path:
        sys.path.insert(0, p)

import settings as S  # noqa: E402  (workflow 1's)
import settings11 as S11  # noqa: E402

S11.apply(S)

import arm as A  # noqa: E402
import auger_test as T  # noqa: E402
import impedance as I  # noqa: E402
import kinematics as K  # noqa: E402
import motion as M  # noqa: E402
import sim as simulation  # noqa: E402


def _plan():
    cell = simulation.SimCell("1", auger="holder")
    rest = [-1.2, -1.9, 2.1, 1.0, 24.3, -52.3]
    ready = A.UD.level([rest[0], S.READY_LIFT_DEG, -S.READY_LIFT_DEG, S.J4_DEG, rest[4],
                        S.PARK_J6_DEG])
    return T.Plan(cell.holder, cell.box, ready, back=True)


def test_carry_is_one_move_within_the_limits_and_quicker():
    plan = _plan()
    moves = [(plan.lift, S.MOVE_MM_S, "lift"), (plan.swing, S.MOVE_MM_S, "carry"),
             (plan.lower_fast, S.MOVE_MM_S, "lower"),
             (plan.lower_slow, S.APPROACH_MM_S, "lower into the box")]
    pieces = [M.Piece(p, v, l) for p, v, l in moves]
    prof = M.plan_move(pieces, K.tcp, S.JOINT_DEG_S, S11.JOINT_DEG_S2, S11.TCP_CAP_MM_S,
                       check=lambda pts: None if not any(K.problems(q, plan.carried) for q in pts)
                       else "fails")
    st = M.stream_stats(prof.samples(), K.tcp)
    assert st["deg_s"] <= S.JOINT_DEG_S * 1.05
    assert st["deg_s2"] <= S11.JOINT_DEG_S2 * 1.10
    assert st["tcp_mm_s"] <= S11.TCP_CAP_MM_S * 1.05
    # it ends where workflow 1's last path ends, and every sample passes workflow 1's checks
    assert max(abs(a - b) for a, b in zip(prof.target(prof.ticks - 1), plan.lower_slow[-1])) < 0.05
    assert not any(K.problems(q, plan.carried) for _, q in prof.samples()[::10])
    # quicker than workflow 1's four raised-cosine moves at the same speeds (4.5 s at 3x)
    assert prof.duration < 3.5


def test_joint_gains_give_roughly_the_stiffness_asked_for():
    q = [62.3, 84.6, -65.6, 0.0, 65.0, 16.4]
    J, tcp, _ = I.jacobian(q, A.UD.DH, S.TCP_MM)
    assert max(abs(a - b) for a, b in zip(tcp, K.tcp(q))) < 1.0  # the Jacobian's TCP is K's
    spec = S11.SPECS["pull"]
    R = I.task_frame((1.0, 0.0))
    kp, kd = I.joint_gains(J, spec, R)
    assert all(I.KP_MIN[j] - 1e-9 <= kp[j] <= I.KP_MAX[j] + 1e-9 for j in range(6))
    assert all(I.KD_RANGE[0] <= d <= I.KD_RANGE[1] for d in kd)
    Kt = R.T @ I.effective_stiffness(J, kp) @ R
    up = Kt[2, 2]
    assert 0.3 * spec.k[2] < up < 3.0 * spec.k[2]           # roughly the vertical stiffness
    assert np.all(np.linalg.eigvalsh(I.effective_stiffness(J, kp)) > 0)


def test_split_torque_keeps_t_ref_in_range_and_delivers_the_rest_through_the_spring():
    kp = [100.0] * 6
    tau = [1.0, -20.0, 7.0, 0.5, 10.0, -3.5]
    pos, t_ref = I.split_torque(tau, kp, [0.0] * 6)
    for j in range(6):
        assert abs(t_ref[j]) <= I.T_MAX[j] + 1e-12
        assert math.isclose(t_ref[j] + kp[j] * pos[j], tau[j], abs_tol=1e-9)


def test_firmware_gate():
    assert I.firmware_problem("S-V1.8-1") is None          # the lab's arm (PR #16)
    assert I.firmware_problem("S-V1.7-3") is None
    assert "reverses" in I.firmware_problem("S-V1.7-2")    # J1, J2, J4, J6 reversed in MIT mode
    assert "V3" in I.firmware_problem("S-V1.8-8")          # new MIT frame, MOVE M = 0x06
    assert "unreadable" in I.firmware_problem(-0x4AF)
    assert I.Units.agilex("S-V1.8-1").t == [4.0] * 3 + [1.0] * 3
    assert I.Units.agilex("S-V1.8-3").t == [1.0] * 6


def test_impedance_refuses_without_measured_units(tmp_path):
    import pytest
    with pytest.raises(RuntimeError):
        I.Units.load(str(tmp_path / "mit_units.json"))
    p = tmp_path / "mit_units.json"
    p.write_text('{"stages": {"firmware": {"passed": true}, "rest": {"passed": true}}, '
                 '"units": {"t": [4,4,4,1,1,1], "kp": [4,4,4,1,1,1], "kd": [4,4,4,1,1,1], '
                 '"effort": [4,4,4,1,1,1]}, "firmware": "S-V1.8-1"}')
    with pytest.raises(RuntimeError):            # the float stage hasn't passed
        I.Units.load(str(p))
    assert I.Units.load(str(p), need=("firmware", "rest")).kp[0] == 4.0
    with pytest.raises(RuntimeError):
        I.Impedance(None, A.UD.DH, S.TCP_MM, None)   # no units: no MIT mode


def test_send_converts_to_the_arms_units_and_never_wraps():
    sent = []

    class P:
        def MotionCtrl_2(self, *a):
            pass

        def JointMitCtrl(self, *a):
            sent.append(a)
    u = I.Units([4.0] * 3 + [1.0] * 3, [4.0] * 3 + [1.0] * 3, [4.0] * 3 + [1.0] * 3,
                [4.0] * 3 + [1.0] * 3)
    imp = I.Impedance(P(), A.UD.DH, S.TCP_MM, None, units=u)
    imp.active = True                                   # (KP_MAX applies inside a step)
    imp._send([0.0] * 6, [0.0] * 6, [120.0] * 6, [2.0] * 6, [8.0, -100.0, 0.4, 2.0, 9.0, -1.0])
    kp = [a[3] for a in sent]
    t = [a[5] for a in sent]
    assert kp[:3] == [30.0] * 3 and kp[3:] == [60.0, 60.0, 40.0]   # joint 120 / 4; KP_MAX on J4-J6
    assert t[0] == 2.0 and t[2] == 0.1                             # joint N m / 4 on J1-J3
    assert all(abs(v) <= m for v, m in zip(t, I.T_MAX))            # clamped, never wrapped
    assert t[1] < 0 and t[4] > 0                                   # signs kept


def test_mit_units_dry_run_finds_the_simulated_arms_units():
    import mit_units as MU
    import sim11
    path = MU.results_path(True)
    if os.path.exists(path):
        os.remove(path)
    try:
        assert MU.main(["all", "--dry-run"]) == 0
        u = I.Units.load(path)
        for got, true in zip(u.kp, sim11.TRUE_UNITS.kp):
            assert abs(got - true) < 0.15 * true
        assert u.t == sim11.TRUE_UNITS.t and u.effort == sim11.TRUE_UNITS.effort
    finally:
        if os.path.exists(path):
            os.remove(path)
