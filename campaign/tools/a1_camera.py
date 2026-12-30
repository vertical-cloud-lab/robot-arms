#!/usr/bin/env python3
"""One JPEG from the A1 mini's own camera over LAN (port 6000, TLS), read-only.
a1_camera.py PORT OUT.jpg  (PORT: an SSH -L forward to the printer's 6000). Reads A1_MINI_ACCESS_CODE."""
import os, socket, ssl, struct, sys, time
port, out = int(sys.argv[1]), sys.argv[2]
code = os.environ["A1_MINI_ACCESS_CODE"].encode()
ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
s = ctx.wrap_socket(socket.create_connection(("127.0.0.1", port), timeout=15))
s.settimeout(15)
s.sendall(struct.pack("<IIII", 0x40, 0x3000, 0, 0) + b"bblp".ljust(32, b"\0") + code.ljust(32, b"\0"))
def rx(n):
    b = b""
    while len(b) < n:
        c = s.recv(n - len(b))
        if not c:
            raise ConnectionError(f"closed after {len(b)} of {n} bytes")
        b += c
    return b
t0 = time.time()
for _ in range(3):
    hdr = rx(16)
    size = int.from_bytes(hdr[0:3], "little")
    img = rx(size)
    if img[:2] == b"\xff\xd8" and img[-2:] == b"\xff\xd9":
        open(out, "wb").write(img)
        print(f"saved {out}: {size} bytes after {time.time() - t0:.1f} s")
        break
    print(f"skipped a {size}-byte payload that isn't a whole JPEG")
s.close()
