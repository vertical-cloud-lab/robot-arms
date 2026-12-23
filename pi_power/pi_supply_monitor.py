#!/usr/bin/env python3
"""Read-only supply monitor for a Raspberry Pi 5 (issue #61).

Asks the firmware for the same things vcgencmd does, through the same device
(/dev/vcio_gencmd, one ioctl per query, so no process is spawned per sample):

* ``get_throttled`` every ``--period`` s (default 5 ms). Bit 0 is "under-voltage
  detected now"; bit 16 is the sticky "under-voltage has occurred".
* ``pmic_read_adc EXT5V_V`` (the 5 V input at the USB-C socket) every
  ``--vperiod`` s (default 0.1 s).
* every PMIC rail (``pmic_read_adc``), the SoC temperature and the load
  average every ``--rperiod`` s (default 5 s).

It writes nothing on the Pi and changes nothing: all output goes to stdout as
tab-separated lines (times are CLOCK_MONOTONIC ns since the start):

  M key value          metadata
  T t flags            throttle flags, on the first poll and whenever they change
  V t volts call_ns    EXT5V_V sample and how long the read took
  R t k=v ...          all rails, temperature, load average
  G gap_ms count       histogram of the time between throttle polls (at the end)
  S key value          summary (at the end)
"""
import argparse, fcntl, os, resource, struct, sys, time

DEV, IOCTL, TAG, MAXS = "/dev/vcio_gencmd", 0xC0086400, 0x00030080, 1024
SIZE = (6 + MAXS // 4 + 1) * 4

ap = argparse.ArgumentParser()
ap.add_argument("--duration", type=float, default=600.0)
ap.add_argument("--period", type=float, default=0.005)
ap.add_argument("--vperiod", type=float, default=0.1)
ap.add_argument("--rperiod", type=float, default=5.0)
a = ap.parse_args()

fd = os.open(DEV, os.O_RDONLY)
buf = bytearray(SIZE)
ZERO = bytes(MAXS)


def gencmd(cmd):
    struct.pack_into("<6I", buf, 0, SIZE, 0, TAG, MAXS, 0, 0)
    buf[24:24 + MAXS] = ZERO
    c = cmd.encode() + b"\0"
    buf[24:24 + len(c)] = c
    fcntl.ioctl(fd, IOCTL, buf, True)
    code, err = struct.unpack_from("<I", buf, 4)[0], struct.unpack_from("<I", buf, 20)[0]
    if code != 0x80000000 or err:
        raise OSError("gencmd %r: code 0x%08x err %d" % (cmd, code, err))
    end = buf.find(b"\0", 24)
    return buf[24:end].decode(errors="replace")


def rails():
    out = {}
    for line in gencmd("pmic_read_adc").splitlines():
        line = line.strip()
        if "=" in line:
            name = line.split()[0]
            out[name] = line.split("=")[1].rstrip("AV")
    return out


w = sys.stdout.write
mono = time.monotonic_ns
w("M\tstart_utc\t%.3f\n" % time.time())
w("M\tmodel\t%s\n" % open("/proc/device-tree/model").read().strip("\0"))
w("M\tuptime_s\t%s\n" % open("/proc/uptime").read().split()[0])
w("M\tsupply_max_current_mA\t%d\n" % int.from_bytes(open("/proc/device-tree/chosen/power/max_current", "rb").read(), "big"))
w("M\tperiod_s\t%g\nM\tvperiod_s\t%g\nM\trperiod_s\t%g\nM\tduration_s\t%g\n" % (a.period, a.vperiod, a.rperiod, a.duration))
w("M\thwmon_in0_lcrit_alarm_start\t%s\n" % open("/sys/class/hwmon/hwmon3/in0_lcrit_alarm").read().strip())

t0 = mono()
end_t = t0 + int(a.duration * 1e9)
P, VP, RP = int(a.period * 1e9), int(a.vperiod * 1e9), int(a.rperiod * 1e9)
next_p = next_v = next_r = t0
next_flush = t0 + 1_000_000_000
last_flags, last_poll = None, None
polls = errors = 0
gaps = {}            # gap histogram, 1 ms bins
poll_call_ns = 0
uv_ns = 0            # sample-and-hold integral of bit 0, as a cross-check
uv_events = 0
ru0 = resource.getrusage(resource.RUSAGE_SELF)

while True:
    now = mono()
    if now >= end_t:
        break
    if now >= next_p:
        try:
            a0 = mono()
            flags = int(gencmd("get_throttled").split("=")[1], 16)
            a1 = mono()
        except Exception as e:  # keep going; record it
            errors += 1
            w("E\t%d\t%s\n" % (now - t0, e))
            next_p += P
            continue
        t = (a0 + a1) // 2
        poll_call_ns += a1 - a0
        polls += 1
        if last_poll is not None:
            g = t - last_poll
            b = g // 1_000_000
            gaps[b] = gaps.get(b, 0) + 1
            if last_flags & 1:
                uv_ns += g
        if flags != last_flags:
            if flags & 1 and not (last_flags or 0) & 1:
                uv_events += 1
            w("T\t%d\t0x%x\n" % (t - t0, flags))
            last_flags = flags
        last_poll = t
        next_p += P
        if next_p < now:              # fell behind (CPU busy): don't burst
            next_p = now + P
    if now >= next_v:
        try:
            a0 = mono()
            v = gencmd("pmic_read_adc EXT5V_V").split("=")[1].rstrip("V")
            a1 = mono()
            w("V\t%d\t%s\t%d\n" % ((a0 + a1) // 2 - t0, v, a1 - a0))
        except Exception as e:
            errors += 1
            w("E\t%d\t%s\n" % (now - t0, e))
        next_v += VP
        if next_v < now:
            next_v = now + VP
    if now >= next_r:
        try:
            r = rails()
            r["temp_C"] = "%.1f" % (int(open("/sys/class/thermal/thermal_zone0/temp").read()) / 1000)
            r["load1"] = open("/proc/loadavg").read().split()[0]
            w("R\t%d\t%s\n" % (mono() - t0, " ".join("%s=%s" % kv for kv in r.items())))
        except Exception as e:
            errors += 1
            w("E\t%d\t%s\n" % (now - t0, e))
        next_r += RP
    if now >= next_flush:
        sys.stdout.flush()
        next_flush = now + 1_000_000_000
    nxt = min(next_p, next_v, next_r, end_t)
    d = nxt - mono()
    if d > 0:
        time.sleep(d / 1e9)

t_end = mono()
ru1 = resource.getrusage(resource.RUSAGE_SELF)
cpu = (ru1.ru_utime - ru0.ru_utime) + (ru1.ru_stime - ru0.ru_stime)
for b in sorted(gaps):
    w("G\t%d\t%d\n" % (b, gaps[b]))
w("S\twall_s\t%.3f\n" % ((t_end - t0) / 1e9))
w("S\tpolls\t%d\n" % polls)
w("S\terrors\t%d\n" % errors)
w("S\tmean_poll_call_us\t%.1f\n" % (poll_call_ns / max(polls, 1) / 1e3))
w("S\tmonitor_cpu_s\t%.2f\n" % cpu)
w("S\tuv_ms_sample_and_hold\t%.1f\n" % (uv_ns / 1e6))
w("S\tuv_events\t%d\n" % uv_events)
w("S\tfinal_flags\t0x%x\n" % (last_flags or 0))
w("S\thwmon_in0_lcrit_alarm_end\t%s\n" % open("/sys/class/hwmon/hwmon3/in0_lcrit_alarm").read().strip())
w("M\tend_utc\t%.3f\n" % time.time())
sys.stdout.flush()
