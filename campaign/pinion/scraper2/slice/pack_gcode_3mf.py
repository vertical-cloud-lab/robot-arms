import hashlib, sys, zipfile
gcode, out = sys.argv[1], sys.argv[2]
tmpl = "/home/runner/work/robot-arms/robot-arms/campaign/pinion/scraper/scraper_noprime.gcode.3mf"
sl = "/tmp/c136/slice/x/Metadata/"
g = open(gcode, "rb").read()
repl = {"Metadata/plate_1.gcode": g,
        "Metadata/plate_1.gcode.md5": hashlib.md5(g).hexdigest().upper().encode(),
        "Metadata/plate_1.json": open(sl + "plate_1.json", "rb").read(),
        "Metadata/project_settings.config": open(sl + "project_settings.config", "rb").read(),
        "Metadata/slice_info.config": open(sl + "slice_info.config", "rb").read(),
        "Metadata/plate_1.png": open("/tmp/c136/pack/thumb.png", "rb").read(),
        "Metadata/plate_1_small.png": open("/tmp/c136/pack/thumb_small.png", "rb").read()}
zin = zipfile.ZipFile(tmpl)
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for info in zin.infolist():
        z.writestr(info.filename, repl.get(info.filename, zin.read(info.filename)))
print(out, "md5", hashlib.md5(g).hexdigest())
