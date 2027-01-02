"""Pack a patched plate_1.gcode G-code-only, with round 2's 3mf as the template (as Studio exports)."""
import hashlib, json, sys, zipfile, io
from PIL import Image, ImageDraw
gcode, sliced_dir, out = sys.argv[1], sys.argv[2], sys.argv[3]
tmpl = "/home/runner/work/robot-arms/robot-arms/campaign/pinion/round2/servo_pinion_A1mini_PLA_noprime.gcode.3mf"
g = open(gcode, "rb").read()
md = sliced_dir + "/Metadata/"
si = open(md + "slice_info.config").read().replace('key="printer_model_id" value=""', 'key="printer_model_id" value="N1"')
pj = json.load(open(md + "plate_1.json"))
def thumb(n, bg):
    im = Image.new("RGB", (n, n), bg); d = ImageDraw.Draw(im); k = n / 180.0
    for o in pj["bbox_objects"]:
        x0, y0, x1, y1 = o["bbox"]
        d.ellipse((x0 * k, n - y1 * k, x1 * k, n - y0 * k), fill=(0, 120, 255))
    b = io.BytesIO(); im.save(b, "PNG"); return b.getvalue()
repl = {"Metadata/plate_1.gcode": g,
        "Metadata/plate_1.gcode.md5": hashlib.md5(g).hexdigest().upper().encode(),
        "Metadata/plate_1.json": open(md + "plate_1.json", "rb").read(),
        "Metadata/project_settings.config": open(md + "project_settings.config", "rb").read(),
        "Metadata/slice_info.config": si.encode(),
        "Metadata/plate_1.png": thumb(512, (60, 60, 60)), "Metadata/plate_no_light_1.png": thumb(512, (30, 30, 30)),
        "Metadata/top_1.png": thumb(512, (0, 0, 0)), "Metadata/pick_1.png": thumb(512, (0, 0, 0)),
        "Metadata/plate_1_small.png": thumb(128, (60, 60, 60))}
zin = zipfile.ZipFile(tmpl)
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for info in zin.infolist():
        z.writestr(info.filename, repl.get(info.filename, zin.read(info.filename)))
print(out, "md5", hashlib.md5(g).hexdigest())
