# Supply voltage on the PiPER-table Pis

[`pi_supply_monitor.py`](pi_supply_monitor.py) watches a Raspberry Pi 5's power input
without changing anything on it. [`analyze.py`](analyze.py) summarises a run on each of
the three Pis and plots it. Written for
[#61](https://github.com/vertical-cloud-lab/robot-arms/issues/61), after 76zj's
`get_throttled` read `0x50000` (under-voltage and throttling had happened since boot).

## Results, 2026-12-23

Two read-only runs while the livestreams ran as usual: one stream each on mpzy and eufi,
two on 76zj. The arm was off. Data, summary and plots are in [`runs/2026-12-23/`](runs/2026-12-23/).

![5 V input and under-voltage on the three Pis](runs/2026-12-23/supply_voltage.png)

**Run 1, 00:55:07–01:05:07 UTC, all three at once** (flag read every ~5 ms, 5 V input every
100 ms), plus **run 2, 01:07:11–01:17:11 UTC, 76zj only**, with the flag read back to back
(every ~1.2 ms) and no voltage reads:

| | mpzy (front cam) | eufi (back cam) | 76zj (gripper cams) |
|---|---|---|---|
| **Time under voltage in 10 min** | **0 ms** | **0 ms** | **11,878 ms (2.0%)** in run 2; run 1 counted 25,514 ms (see below) |
| Under-voltage events | 0 | 0 | 5,069 in run 2 (8.4 a second); 4,791 in run 1 |
| Length of each event (run 2) | | | median 2.2 ms, mean 2.3 ms, 95th percentile 3.1 ms, longest 7.7 ms |
| Under voltage per minute (run 2) | 0 | 0 | 1,058–1,265 ms |
| CPU throttled (flag bit 2) | 0 ms | 0 ms | exactly while under voltage, in both runs |
| 5 V input, mean ± SD | 5.114 ± 0.016 V | 5.141 ± 0.016 V | 4.833 ± 0.068 V |
| 5 V input, min / 1st pct / median / 95th pct / max | 5.06 / 5.09 / 5.11 / 5.14 / 5.17 V | 5.08 / 5.11 / 5.14 / 5.17 / 5.23 V | 4.57 / 4.67 / 4.83 / 4.94 / 5.04 V |
| 5 V readings below 4.9 / 4.8 / 4.75 / 4.7 V | none | none | 86% / 27% / 11% / 3.8% |
| Power drawn by the PMIC's rails, mean / max | 5.0 / 6.3 W | 5.1 / 6.3 W | 6.5 / 8.8 W |
| 3.3 V rail, min | 3.303 V | 3.308 V | 3.295 V |
| SoC temperature, mean / max | 57.3 / 59.5 °C | 57.5 / 59.5 °C | 60.5 / 62.2 °C |
| Load average | 2.4 | 2.3 | 5.4 |
| Supply (USB-PD) | 27 W Raspberry Pi, 5 A | same | same |
| Kernel under-voltage messages | none in 5 weeks up | none since boot | under voltage since 00:30:33 UTC, never cleared |

- **76zj is the only one short of power,** and it's short all the time: about 8 dips a second,
  spread evenly through both runs, each tripping the flag for about 2 ms. Its 5 V input
  averages 0.28–0.31 V lower than the others', on the same model of supply. It also draws
  more (6.5 W against 5 W, for two streams), but the likelier cause is resistance between
  the supply and the board: the cable, the extender and their connectors. Powering it with
  the supply's own cable straight into the Pi, then running this again, would tell the two
  apart.
- **Every dip throttles the CPU for its length** (bit 2 was set exactly when bit 0 was). In
  4 of 76zj's 60 rail readings the CPU core voltage was down to 0.74–0.75 V. Otherwise it
  read 0.86–0.88 V, and it never left 0.85–0.88 V on mpzy and eufi.
- **mpzy and eufi never went under voltage.** The kernel confirms it: every 2 s it reads
  the firmware's sticky "has occurred" bit, which catches events of any length, and it has
  logged none since either Pi booted.
- **Why the two runs disagree on 76zj's total:** each event trips the flag for only about
  2 ms, which is two reads 1.2 ms apart. Read every 5 ms, a caught event counts as the
  whole 5 ms between reads. So run 1's 25.5 s is about twice too high, and run 2's 11.9 s
  is the better figure. The flag never showed an event shorter than about 2 ms, so the dips
  themselves may be shorter still.
- **The 10 readings a second can't show the threshold.** The flag reacts to dips faster
  than those readings catch: readings were as low as 4.57 V with the flag clear, and as
  high as 5.03 V with it set.

![76zj event lengths at both poll rates](runs/2026-12-23/event_lengths_76zj.png)

## What it measures

- **The firmware's under-voltage flag, every 5 ms.** It asks for `get_throttled`, the same
  query as `vcgencmd get_throttled`. Bit 0 is set while the firmware sees the 5 V input
  under its threshold, and bit 2 while it is throttling the CPU because of it. The monitor
  logs every change, so the time from a set to a clear is how long that event lasted, to
  within one poll.
- **The 5 V input, every 100 ms.** It reads `pmic_read_adc EXT5V_V`, the PMIC's own ADC on
  the USB-C input. That's the voltage at the board, after the supply's cable and any
  extender.
- **Every PMIC rail, the SoC temperature and the load average, every 10 s** (`--rperiod`).

It reaches the firmware through `/dev/vcio_gencmd`, the device `vcgencmd` itself opens,
with one ioctl per query. Starting `vcgencmd` as a process takes about 5 ms a call, which
is too slow to poll every 5 ms. `/dev/vcio_gencmd` is open to the login user, so the
monitor needs no `sudo`, and `/dev/vcio` (root only) isn't used.

**Cost and blind spots.** It uses 3–7% of one core at the default 5 ms, and about 18%
when it reads the flag back to back (`--period 0.0002`, every ~1.2 ms). On the Pi, each `get_throttled` takes
about 1 ms in the firmware, each voltage read about 2.5 ms and the full rail read about
25 ms. The flag isn't polled during those reads, so the gaps between polls are mostly
4–6 ms, with one of about 8 ms every 100 ms and one of about 28 ms every 10 s.

**Reading the flag often enough.** The time from a set to the next clear can't be shorter
than the gap between reads. On 76zj each event trips the flag for only about 2 ms, so
reading it every 5 ms counts each caught event as about 5 ms and doubles the total. For a
total in ms, read the flag back to back (`--period 0.0002 --vperiod 100000 --rperiod
100000`). `analyze.py` and the Pi (`uv_ms_sample_and_hold`) add up the time separately and
agree to the millisecond.

## Running it

From a CI runner, which is already on the tailnet. The script goes over stdin, so
nothing is written on the Pi:

```bash
ssh "$CAM_PI_USERNAME@$CAM_PI_HOSTNAME" "python3 - --duration 600 --rperiod 10" \
  < pi_power/pi_supply_monitor.py > runs/run_76zj.tsv     # likewise run_mpzy.tsv, run_eufi.tsv
python pi_power/analyze.py runs runs/supply_voltage.png runs/summary.json
```

On a Pi itself: `python3 pi_supply_monitor.py --duration 600 > run.tsv`. `--period`,
`--vperiod` and `--rperiod` set how often it polls the flag, the 5 V input and the rails.
The output format is in the script's docstring.
