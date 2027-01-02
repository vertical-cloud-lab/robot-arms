# Campaign helper tools (issue 119, leg 2)

Run on the runner, not the Pis. None of them moves the arm or changes a Pi.

| Tool | What it does |
| --- | --- |
| `a1_status.py` | The A1 mini's own status over LAN MQTT (a read-only `pushall`), through an SSH `-L` forward via mpzy: `ssh -N -L 127.0.0.1:18883:$A1_MINI_IP:8883 <mpzy> &` then `python3 a1_status.py 18883`. Prints only state, temperatures, layer, errors and HMS. |
| `frames.py` | Fresh frames from both cameras: waits until each Pi's `/tmp/picam-stream-latest.jpg` (the stream's last frame, faces already blurred, saved every 30 s) is newer than `--after`, fetches both and builds one composite with the bed enlarged. |
| `wait_thumbs_up.py` | Blocks until sgbaird adds 👍 to the motion comment, or a 👎, the `campaign-stop` label or a new comment from a person turns up. Conditional requests on the job's token. |
| `overlay_hull.py` | Draws the parts' outlines, as the plan places them, over a front-camera frame (the camera's calibration), to check nothing has moved. |
| `printer_cam_plate.py`, `find_gears.py` | The printer camera's pixels as slicer plate (X, Y) at gear-top height (a homography from 8 known gear tops), and a rough finder for blue gears in a printer-camera frame (issue 139). |
