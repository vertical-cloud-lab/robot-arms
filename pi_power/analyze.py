"""Summarise pi_supply_monitor.py output for several Pis and plot it."""
import gzip, json, os, sys, datetime as dt
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

PIS = [("mpzy", "front cam, drives the arm"), ("eufi", "back cam"), ("76zj", "gripper cams")]
src = sys.argv[1]          # directory with run_<pi>.tsv
out_png = sys.argv[2]
out_json = sys.argv[3]
out_png2 = sys.argv[4] if len(sys.argv) > 4 else None   # 76zj event lengths at both poll rates


def opened(path):
    """`path`, or `path`.gz if only the compressed copy exists."""
    return open(path) if os.path.exists(path) else gzip.open(path + ".gz", "rt")


def load(path):
    M, S, T, V, R, G, E = {}, {}, [], [], [], {}, []
    for line in opened(path):
        p = line.rstrip("\n").split("\t")
        k = p[0]
        if k == "M": M[p[1]] = p[2]
        elif k == "S": S[p[1]] = p[2]
        elif k == "T": T.append((int(p[1]), int(p[2], 16)))
        elif k == "V": V.append((int(p[1]), float(p[2]), int(p[3])))
        elif k == "R":
            d = dict(kv.split("=") for kv in p[2].split())
            R.append((int(p[1]), {a: float(b) for a, b in d.items()}))
        elif k == "G": G[int(p[1])] = int(p[2])
        elif k == "E": E.append(p)
    return M, S, T, V, R, G, E


def intervals(T, bit, t_end):
    """[(start_ns, end_ns)] while `bit` is set, from the change log."""
    iv, on = [], None
    for t, f in T:
        s = bool(f & (1 << bit))
        if s and on is None: on = t
        elif not s and on is not None: iv.append((on, t)); on = None
    if on is not None: iv.append((on, t_end))
    return iv


def pct(a, q): return float(np.percentile(a, q))


res = {}
data = {}
for pi, role in PIS:
    M, S, T, V, R, G, E = load(f"{src}/run_{pi}.tsv")
    wall_ns = int(float(S["wall_s"]) * 1e9)
    polls = int(S["polls"])
    v = np.array([x[1] for x in V]); vt = np.array([x[0] for x in V]) / 1e9
    gaps = np.repeat(np.array(sorted(G)) + 0.5, [G[k] for k in sorted(G)])  # ms, bin centres
    r = {"role": role,
         "start_utc": dt.datetime.fromtimestamp(float(M["start_utc"]), dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
         "end_utc": dt.datetime.fromtimestamp(float(M["end_utc"]), dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
         "wall_s": wall_ns / 1e9, "polls": polls, "errors": int(S["errors"]),
         "poll_gap_ms_median": float(np.median(gaps)), "poll_gap_ms_p99": pct(gaps, 99), "poll_gap_ms_max": float(max(G) + 1),
         "poll_call_us_mean": float(S["mean_poll_call_us"]), "monitor_cpu_pct_of_one_core": 100 * float(S["monitor_cpu_s"]) / (wall_ns / 1e9),
         "supply_max_current_mA": int(M["supply_max_current_mA"]),
         "flags_start": "0x%x" % T[0][1], "flags_end": S["final_flags"],
         "hwmon_alarm_start": M["hwmon_in0_lcrit_alarm_start"], "hwmon_alarm_end": S["hwmon_in0_lcrit_alarm_end"]}
    for name, bit in [("under_voltage", 0), ("freq_capped", 1), ("throttled", 2), ("soft_temp_limit", 3)]:
        iv = intervals(T, bit, wall_ns)
        d = np.array([(b - a) / 1e6 for a, b in iv]) if iv else np.array([])
        r[name] = {"total_ms": float(d.sum()), "pct_of_time": 100 * d.sum() / (wall_ns / 1e6),
                   "events": len(iv), "events_per_min": len(iv) / (wall_ns / 60e9)}
        if len(d):
            r[name].update({"event_ms_median": float(np.median(d)), "event_ms_mean": float(d.mean()),
                            "event_ms_p95": pct(d, 95), "event_ms_max": float(d.max()),
                            "events_le_1_poll": int((d <= 7.5).sum())})
        if bit == 0:
            uv_iv = iv
    r["under_voltage"]["total_ms_sample_and_hold_on_pi"] = float(S["uv_ms_sample_and_hold"])
    # per-minute under-voltage ms
    per_min = np.zeros(int(np.ceil(wall_ns / 60e9)))
    for a, b in uv_iv:
        while a < b:
            m = int(a // 60_000_000_000); e = min(b, (m + 1) * 60_000_000_000)
            per_min[m] += (e - a) / 1e6; a = e
    r["under_voltage"]["ms_per_minute"] = [round(x, 1) for x in per_min]
    r["ext5v"] = {"n": int(v.size), "mean": float(v.mean()), "std": float(v.std()), "min": float(v.min()),
                  "p1": pct(v, 1), "p5": pct(v, 5), "median": pct(v, 50), "p95": pct(v, 95), "max": float(v.max()),
                  "read_ms_mean": float(np.mean([x[2] for x in V]) / 1e6)}
    for th in (5.0, 4.9, 4.8, 4.75, 4.7):
        r["ext5v"]["pct_below_%.2f" % th] = 100 * float((v < th).mean())
    # voltage readings matched to the flag state at that moment
    tt = np.array([t for t, _ in T]); ff = np.array([f & 1 for _, f in T])
    idx = np.searchsorted(tt, vt * 1e9, side="right") - 1
    st = np.where(idx >= 0, ff[np.clip(idx, 0, None)], 0)
    if st.any():
        r["ext5v"]["while_flag_set"] = {"n": int(st.sum()), "max": float(v[st == 1].max()), "median": float(np.median(v[st == 1]))}
        r["ext5v"]["while_flag_clear"] = {"n": int((st == 0).sum()), "min": float(v[st == 0].min()), "median": float(np.median(v[st == 0]))}
    # rails
    if R:
        pw = []
        for _, d in R:
            p = 0.0
            for k, val in d.items():
                if k.endswith("_A") and k[:-2] + "_V" in d:
                    p += val * d[k[:-2] + "_V"]
            pw.append(p)
        r["rails"] = {"n": len(R), "pmic_rail_power_W_mean": float(np.mean(pw)), "pmic_rail_power_W_max": float(np.max(pw)),
                      "vdd_core_A_mean": float(np.mean([d["VDD_CORE_A"] for _, d in R])),
                      "vdd_core_V_mean": float(np.mean([d["VDD_CORE_V"] for _, d in R])),
                      "hdmi_5v_V_mean": float(np.mean([d["HDMI_V"] for _, d in R])),
                      "hdmi_5v_V_min": float(np.min([d["HDMI_V"] for _, d in R])),
                      "3v3_sys_V_min": float(np.min([d["3V3_SYS_V"] for _, d in R])),
                      "temp_C_mean": float(np.mean([d["temp_C"] for _, d in R])),
                      "temp_C_max": float(np.max([d["temp_C"] for _, d in R])),
                      "load1_mean": float(np.mean([d["load1"] for _, d in R]))}
        r["rail_volts"] = {k: {"min": float(np.min([d[k] for _, d in R])), "mean": float(np.mean([d[k] for _, d in R])),
                               "max": float(np.max([d[k] for _, d in R]))}
                           for k in ("EXT5V_V", "HDMI_V", "3V7_WL_SW_V", "3V3_SYS_V", "1V8_SYS_V", "1V1_SYS_V",
                                     "DDR_VDD2_V", "DDR_VDDQ_V", "0V8_SW_V", "0V8_AON_V", "VDD_CORE_V")}
    res[pi] = r
    data[pi] = (vt, v, uv_iv)

json.dump(res, open(out_json, "w"), indent=1)

# ---- plot: one row per Pi (1 s min-max band + 1 s mean), a distribution beside it,
# and a last row with each Pi's under-voltage ms per 10 s.
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
LINE, BAND, UV = "#257de0", "#b6d5f8", "#dc3c3d"
plt.rcParams.update({"font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.titlecolor": INK})
allv = np.concatenate([data[p][1] for p, _ in PIS])
lo, hi = np.floor(allv.min() * 20) / 20 - 0.03, np.ceil(allv.max() * 20) / 20 + 0.02
n = len(PIS)
fig = plt.figure(figsize=(12, 10.5))
gs = fig.add_gridspec(n + 1, 2, width_ratios=[4.2, 1], height_ratios=[1] * n + [0.8], wspace=0.04, hspace=0.5)
bins = np.arange(lo, hi + 0.005, 0.005)
wall_min = max(res[p]["wall_s"] for p, _ in PIS) / 60
ax0 = None
for i, (pi, role) in enumerate(PIS):
    vt, v, uv = data[pi]
    r = res[pi]
    ax = fig.add_subplot(gs[i, 0], sharex=ax0) if ax0 else fig.add_subplot(gs[i, 0])
    ax0 = ax0 or ax
    axh = fig.add_subplot(gs[i, 1], sharey=ax)
    sec = np.floor(vt).astype(int)
    u = np.unique(sec)
    vmin = np.array([v[sec == k].min() for k in u]); vmax = np.array([v[sec == k].max() for k in u])
    vmean = np.array([v[sec == k].mean() for k in u])
    ax.fill_between((u + 0.5) / 60, vmin, vmax, color=BAND, lw=0, step="mid")
    ax.plot((u + 0.5) / 60, vmean, color=LINE, lw=1.0)
    for a, b in uv:
        ax.plot([a / 60e9] * 2, [lo + 0.004, lo + 0.03], color=UV, lw=0.6, solid_capstyle="butt")
    uvr = r["under_voltage"]
    ax.set_title(f"{pi} ({role}): 5 V input {r['ext5v']['min']:.2f}–{r['ext5v']['max']:.2f} V, mean {r['ext5v']['mean']:.3f} V.  "
                 f"Under voltage: {uvr['total_ms']:,.0f} ms in {uvr['events']:,} events",
                 loc="left", fontsize=10.5)
    ax.tick_params(labelbottom=False)
    ax.set_xlim(0, wall_min); ax.set_ylim(lo, hi)
    ax.grid(True, color=GRID, lw=0.6); ax.set_axisbelow(True)
    for sp in ("top", "right"): ax.spines[sp].set_visible(False)
    ax.set_ylabel("5 V input (V)")
    axh.hist(v, bins=bins, orientation="horizontal", color=LINE, edgecolor="white", linewidth=0.3)
    axh.grid(True, axis="y", color=GRID, lw=0.6); axh.set_axisbelow(True)
    for sp in ("top", "right"): axh.spines[sp].set_visible(False)
    axh.set_xticks([]); axh.tick_params(labelleft=False)
    if i == 0:
        axh.set_title("all readings", fontsize=9, color=INK2)
axb = fig.add_subplot(gs[n, 0], sharex=ax0)
W = 10
for k, (pi, _) in enumerate(PIS):
    uv = data[pi][2]
    nb = int(np.ceil(res[pi]["wall_s"] / W))
    ms = np.zeros(nb)
    for a, b in uv:
        while a < b:
            m = int(a // (W * 1e9)); e = min(b, (m + 1) * W * 1e9)
            if m < nb: ms[m] += (e - a) / 1e6
            a = e
    if ms.any():
        axb.bar((np.arange(nb) * W + W / 2) / 60, ms, width=W / 60 * 0.8, color=UV)
        axb.text(0.995, 0.95, f"{pi}; mpzy and eufi: none" if pi == "76zj" else pi, transform=axb.transAxes,
                 ha="right", va="top", fontsize=8.5, color=INK2)
axb.set_ylabel("ms under voltage\nper 10 s")
axb.set_xlabel(f"minutes since {res[PIS[0][0]]['start_utc']} UTC")
axb.grid(True, axis="y", color=GRID, lw=0.6); axb.set_axisbelow(True)
for sp in ("top", "right"): axb.spines[sp].set_visible(False)
axb.set_xlim(0, wall_min)
fig.suptitle("PiPER-table Pis: PMIC 5 V input (EXT5V_V, 10 readings/s) and the firmware's under-voltage flag (polled every 5 ms)",
             x=0.06, y=0.945, ha="left", fontsize=11.5, color=INK)
fig.text(0.06, 0.915, "Line: mean of each second's 10 readings; band: that second's min to max; red ticks: under-voltage flag set; "
         "right: histogram of all readings", ha="left", fontsize=9, color=INK2)
fig.savefig(out_png, dpi=130, bbox_inches="tight", facecolor="white")
print(json.dumps({p: {k: res[p][k] for k in ("under_voltage", "ext5v")} for p in res}, indent=1))


# ---- 76zj's second run, with the flag polled back to back (about every 1.2 ms)
fast = f"{src}/fast_76zj.tsv"
if os.path.exists(fast) or os.path.exists(fast + ".gz"):
    M, S, T, V, R, G, E = load(fast)
    wall_ns = int(float(S["wall_s"]) * 1e9)
    gaps = np.repeat(np.array(sorted(G)) + 0.5, [G[k] for k in sorted(G)])
    iv = intervals(T, 0, wall_ns)
    d = np.array([(b - a) / 1e6 for a, b in iv])
    per_min = np.zeros(int(np.ceil(wall_ns / 60e9)))
    for a, b in iv:
        while a < b:
            m = int(a // 60_000_000_000); e = min(b, (m + 1) * 60_000_000_000)
            per_min[m] += (e - a) / 1e6; a = e
    polls = int(S["polls"])
    res["76zj_fast_poll"] = {
        "start_utc": dt.datetime.fromtimestamp(float(M["start_utc"]), dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
        "end_utc": dt.datetime.fromtimestamp(float(M["end_utc"]), dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
        "wall_s": wall_ns / 1e9, "polls": polls, "errors": int(S["errors"]),
        "poll_gap_ms_mean": wall_ns / 1e6 / max(polls - 1, 1), "poll_gap_ms_max": float(max(G) + 1),
        "monitor_cpu_pct_of_one_core": 100 * float(S["monitor_cpu_s"]) / (wall_ns / 1e9),
        "under_voltage": {"total_ms": float(d.sum()), "pct_of_time": 100 * d.sum() / (wall_ns / 1e6),
                          "events": len(d), "events_per_min": len(d) / (wall_ns / 60e9),
                          "event_ms_median": float(np.median(d)), "event_ms_mean": float(d.mean()),
                          "event_ms_p95": pct(d, 95), "event_ms_max": float(d.max()),
                          "total_ms_sample_and_hold_on_pi": float(S["uv_ms_sample_and_hold"]),
                          "ms_per_minute": [round(x, 1) for x in per_min]},
        "throttled_total_ms": float(sum((b - a) / 1e6 for a, b in intervals(T, 2, wall_ns))),
        "flags_end": S["final_flags"]}
    json.dump(res, open(out_json, "w"), indent=1)
    if out_png2:
        slow = np.array([(b - a) / 1e6 for a, b in data["76zj"][2]])
        fig, axs = plt.subplots(2, 1, figsize=(9, 5.4), sharex=True, gridspec_kw={"hspace": 0.45})
        bins = np.arange(0, 15.01, 0.25)
        for ax, x, title in [
            (axs[0], slow, f"Flag polled every ~5 ms (00:55–01:05 UTC): {len(slow):,} events, {slow.sum():,.0f} ms in total"),
            (axs[1], d, f"Flag polled every ~{res['76zj_fast_poll']['poll_gap_ms_mean']:.1f} ms "
                        f"({res['76zj_fast_poll']['start_utc'][11:16]}–{res['76zj_fast_poll']['end_utc'][11:16]} UTC): "
                        f"{len(d):,} events, {d.sum():,.0f} ms in total")]:
            ax.hist(np.clip(x, 0, 14.99), bins=bins, color=UV, edgecolor="white", linewidth=0.3)
            ax.set_title(title, loc="left", fontsize=10.5)
            ax.grid(True, axis="y", color=GRID, lw=0.6); ax.set_axisbelow(True)
            for sp in ("top", "right"): ax.spines[sp].set_visible(False)
            ax.set_ylabel("events")
        axs[1].set_xlabel("length of each under-voltage event (ms; the last bin includes longer ones)")
        fig.suptitle("76zj: how long each under-voltage event lasts depends on how often the flag is read",
                     x=0.08, ha="left", fontsize=11.5, color=INK)
        fig.savefig(out_png2, dpi=130, bbox_inches="tight", facecolor="white")
