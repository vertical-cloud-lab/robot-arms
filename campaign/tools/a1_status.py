#!/usr/bin/env python3
"""Read the A1 mini's own status report over LAN MQTT (read-only: a 'pushall' request only).

Connects to 127.0.0.1:PORT (an SSH -L forward through a lab Pi to the printer's 8883), TLS
without certificate checks (the printer's certificate is self-signed), user bblp with the
access code. Reads A1_MINI_ACCESS_CODE and A1_MINI_SERIAL from the environment and never
prints them. Prints only the fields needed to judge the printer idle and cool.
"""
import json, os, socket, ssl, struct, sys, time

port = int(sys.argv[1]) if len(sys.argv) > 1 else 18883
code = os.environ["A1_MINI_ACCESS_CODE"]
serial = os.environ["A1_MINI_SERIAL"]

def enc_str(s):
    b = s.encode()
    return struct.pack(">H", len(b)) + b

def enc_len(n):
    out = b""
    while True:
        d = n % 128
        n //= 128
        out += bytes([d | (0x80 if n else 0)])
        if not n:
            return out

def packet(ptype, body):
    return bytes([ptype]) + enc_len(len(body)) + body

def read_exact(s, n):
    buf = b""
    while len(buf) < n:
        chunk = s.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("closed")
        buf += chunk
    return buf

def read_packet(s):
    h = read_exact(s, 1)[0]
    mult, n = 1, 0
    while True:
        d = read_exact(s, 1)[0]
        n += (d & 0x7F) * mult
        mult *= 128
        if not d & 0x80:
            break
    return h, read_exact(s, n) if n else b""

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE
raw = socket.create_connection(("127.0.0.1", port), timeout=10)
s = ctx.wrap_socket(raw)
s.settimeout(10)
cid = f"pr-status-{os.getpid()}"
body = enc_str("MQTT") + bytes([4, 0xC2]) + struct.pack(">H", 30) + enc_str(cid) + enc_str("bblp") + enc_str(code)
s.sendall(packet(0x10, body))
h, b = read_packet(s)
if h >> 4 != 2 or len(b) < 2 or b[1] != 0:
    sys.exit(f"CONNACK refused: type {h >> 4}, code {b[1] if len(b) > 1 else '?'}")
s.sendall(packet(0x82, struct.pack(">H", 1) + enc_str(f"device/{serial}/report") + b"\x00"))
s.sendall(packet(0x30, enc_str(f"device/{serial}/request") +
                 json.dumps({"pushing": {"sequence_id": "1", "command": "pushall"}}).encode()))
t0, merged, got_full = time.time(), {}, False
while time.time() - t0 < 20 and not got_full:
    try:
        h, b = read_packet(s)
    except socket.timeout:
        break
    if h >> 4 != 3:
        continue
    tl = struct.unpack(">H", b[:2])[0]
    payload = b[2 + tl + (2 if (h >> 1) & 3 else 0):]
    try:
        msg = json.loads(payload)
    except ValueError:
        continue
    p = msg.get("print") or {}
    merged.update(p)
    if p.get("command") == "push_status" and "gcode_state" in p:
        got_full = True
try:
    s.sendall(b"\xe0\x00")
    s.close()
except OSError:
    pass
keys = ["gcode_state", "print_type", "mc_percent", "mc_remaining_time", "layer_num", "total_layer_num",
        "bed_temper", "bed_target_temper", "nozzle_temper", "nozzle_target_temper", "chamber_temper",
        "print_error", "stg_cur", "mc_print_stage", "home_flag", "sdcard", "spd_lvl", "wifi_signal",
        "subtask_name", "gcode_file", "fan_gear", "lights_report", "nozzle_diameter", "nozzle_type"]
out = {k: merged.get(k) for k in keys if k in merged}
out["hms"] = merged.get("hms")
out["full_report"] = got_full
out["read_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
print(json.dumps(out, indent=1))
