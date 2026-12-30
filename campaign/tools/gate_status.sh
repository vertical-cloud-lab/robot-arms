#!/usr/bin/env bash
# gate_status.sh LOG [N]: the run's log tail on mpzy, when it was last written, and the heartbeat.
LOG="$1"; N="${2:-14}"
timeout 25 ssh -o BatchMode=yes -o ConnectTimeout=10 "$CAM2_PI_USERNAME@$CAM2_PI_HOSTNAME" "f=$LOG; echo \"log_mtime=\$(stat -c %Y \$f) now=\$(date +%s) go_file=\$(cat /dev/shm/print_removal_go 2>/dev/null || echo none)\"; tail -n $N \$f; python3 -c \"
import json, time
try:
    r = json.load(open('/dev/shm/print_removal_heartbeat.json'))
    print('heartbeat:', r['state'], 'age', round(time.monotonic() - r['recv_mono'], 1), 's', r.get('reason') or '')
except Exception as e:
    print('heartbeat: unreadable', e)
\""
