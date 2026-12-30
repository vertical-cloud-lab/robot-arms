"""Open-vocabulary detectors, a segmenter and pointing VLMs on our own frames (issue 119 / PR 77).

Ground truth:
  front_0413: mpzy's calibrated front camera, 04:13 UTC 2026-12-30, both clips where they were
              printed; boxes are the sliced meshes projected with the camera calibration and the
              plate pose fitted on 2026-12-29 (1.5 px misfit then).
  front_1816: the front camera at 18:16; clip 2 on the plate's back corner, clip 1 and the
              housing on the table, the arm parked. Boxes labelled by eye from a 3x zoom.
  printer_0413 / printer_1616: the A1 mini's own camera, both clips on the plate (labelled by eye).
  printer_1818: the A1 mini's camera with no clip in view (clip 2 is under the camera, out of
              frame): any clip found is a false positive.
Front frames are cropped to the printer and enlarged 3x before detection (the clips are ~25 px
across in the full frame); the crop is the kind of zoom a pipeline would make from the known plate
pose.
"""
import json, os, sys, time, math
import numpy as np
from PIL import Image
import torch

torch.set_num_threads(int(os.environ.get("NT", "4")))
HF = os.environ.get("HF_CACHE")         # None = the default Hugging Face cache
HERE = os.path.dirname(os.path.abspath(__file__))
FR = os.path.join(HERE, "frames")
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "docs", "vision_bench.json")
MODELS = sys.argv[1].split(",") if len(sys.argv) > 1 else ["owlv2", "gdino", "florence2"]

FRAMES = {
    "front_0413": {"file": "0413Z_front_before.jpg", "crop": (400, 370, 580, 490), "scale": 4,
                   "gt": {"clip": [[481.4, 435.4, 510.3, 453.7], [465.7, 425.3, 493.3, 442.5]]}},
    "front_1816": {"file": "1816Z_front_before.jpg", "crop": (520, 520, 1110, 860), "scale": 2,
                   "gt": {"clip": [[711.7, 593.0, 758.3, 613.0], [820.0, 700.0, 860.0, 732.0]],
                          "housing": [[855.0, 720.0, 990.0, 825.0]],
                          "gripper": [[935.0, 530.0, 1100.0, 690.0]]}},
    "printer_0413": {"file": "0413Z_printer_camera_before.jpg", "crop": None, "scale": 1,
                     "gt": {"clip": [[274, 930, 444, 1036], [452, 955, 652, 1080]]}},
    "printer_1616": {"file": "1616Z_printer_camera_before.jpg", "crop": None, "scale": 1,
                     "gt": {"clip": [[272, 925, 445, 1035], [445, 963, 645, 1080]]}},
    "printer_1818": {"file": "1818Z_printer_camera_before.jpg", "crop": None, "scale": 1,
                     "gt": {"clip": []}},
}
QUERIES = {"clip": "black plastic clip", "housing": "black camera housing", "gripper": "robot gripper"}


def load(fr):
    im = Image.open(os.path.join(FR, fr["file"])).convert("RGB")
    if fr["crop"]:
        x0, y0, x1, y1 = fr["crop"]
        im = im.crop(fr["crop"]).resize(((x1 - x0) * fr["scale"], (y1 - y0) * fr["scale"]), Image.LANCZOS)
    return im


def to_full(fr, box):
    """A box (or point) in the (cropped, scaled) image back to full-frame pixels."""
    if not fr["crop"]:
        return [float(v) for v in box]
    x0, y0 = fr["crop"][:2]
    s = fr["scale"]
    return [float(v) / s + (x0 if i % 2 == 0 else y0) for i, v in enumerate(box)]


def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / u if u > 0 else 0.0


def inside(pt, b, grow=0.15):
    w, h = b[2] - b[0], b[3] - b[1]
    return b[0] - grow * w <= pt[0] <= b[2] + grow * w and b[1] - grow * h <= pt[1] <= b[3] + grow * h


def score(preds, gts, kind="box"):
    """preds: list of boxes (or points), best first. Takes the top max(len(gts), 1); a GT counts as
    found if a kept prediction's centre (or point) is inside it (15 % margin) or IoU >= 0.3, with
    each prediction matched to at most one GT (optimal assignment)."""
    from scipy.optimize import linear_sum_assignment
    keep = preds[:max(len(gts), 1)]
    found = 0
    if gts and keep:
        M = np.zeros((len(gts), len(keep)))
        for i, g in enumerate(gts):
            for j, p in enumerate(keep):
                c = p if kind == "point" else ((p[0] + p[2]) / 2, (p[1] + p[3]) / 2)
                M[i, j] = 1.0 if (inside(c, g) or (kind == "box" and iou(p, g) >= 0.3)) else 0.0
        r, c = linear_sum_assignment(-M)
        found = int(M[r, c].sum())
    false_pos = len(keep) - found
    return {"gt": len(gts), "found": found, "false_pos": false_pos}


def rescore(path):
    """Re-score saved answers (the top 4 of each query) with score()."""
    res = json.load(open(path))
    for key, v in res.items():
        if "rows" not in v:
            continue
        for row in v["rows"]:
            gts = FRAMES[row["frame"]]["gt"][row["class"]]
            row.update(score(row["top"], gts, v["kind"]))
        v["total"] = {k: sum(r[k] for r in v["rows"]) for k in ("gt", "found", "false_pos")}
    json.dump(res, open(path, "w"), indent=1)
    return res


# ---------------------------------------------------------------- models
class OWLv2:
    name = "OWLv2 base (google/owlv2-base-patch16-ensemble)"

    def __init__(self):
        from transformers import Owlv2Processor, Owlv2ForObjectDetection
        rid = "google/owlv2-base-patch16-ensemble"
        self.p = Owlv2Processor.from_pretrained(rid, cache_dir=HF)
        self.m = Owlv2ForObjectDetection.from_pretrained(rid, cache_dir=HF).eval()

    def detect(self, im, q):
        inp = self.p(text=[[f"a photo of a {q}"]], images=im, return_tensors="pt")
        with torch.no_grad():
            out = self.m(**inp)
        # OWLv2 pads to a square: boxes come back in the padded square's frame
        side = max(im.size)
        r = self.p.post_process_grounded_object_detection(outputs=out, target_sizes=torch.tensor([[side, side]]),
                                                          threshold=0.05, text_labels=[[q]])[0]
        order = torch.argsort(r["scores"], descending=True)
        return [r["boxes"][i].tolist() for i in order], [float(r["scores"][i]) for i in order]


class GDINO:
    name = "Grounding DINO tiny (IDEA-Research/grounding-dino-tiny)"

    def __init__(self):
        from transformers import AutoProcessor, AutoModelForZeroShotObjectDetection
        rid = "IDEA-Research/grounding-dino-tiny"
        self.p = AutoProcessor.from_pretrained(rid, cache_dir=HF)
        self.m = AutoModelForZeroShotObjectDetection.from_pretrained(rid, cache_dir=HF).eval()

    def detect(self, im, q):
        inp = self.p(images=im, text=[[q]], return_tensors="pt")
        with torch.no_grad():
            out = self.m(**inp)
        r = self.p.post_process_grounded_object_detection(out, inp.input_ids, threshold=0.2, text_threshold=0.15,
                                                          target_sizes=[im.size[::-1]])[0]
        order = torch.argsort(r["scores"], descending=True)
        return [r["boxes"][i].tolist() for i in order], [float(r["scores"][i]) for i in order]


class Florence2:
    name = "Florence-2 base (florence-community/Florence-2-base)"

    def __init__(self):
        from transformers import AutoProcessor, Florence2ForConditionalGeneration
        rid = "florence-community/Florence-2-base"
        self.p = AutoProcessor.from_pretrained(rid, cache_dir=HF)
        self.m = Florence2ForConditionalGeneration.from_pretrained(rid, cache_dir=HF).eval()

    def detect(self, im, q):
        task = "<OPEN_VOCABULARY_DETECTION>"
        inp = self.p(text=task + q, images=im, return_tensors="pt")
        with torch.no_grad():
            ids = self.m.generate(**inp, max_new_tokens=256, num_beams=3, do_sample=False)
        text = self.p.batch_decode(ids, skip_special_tokens=False)[0]
        r = self.p.post_process_generation(text, task=task, image_size=im.size)[task]
        boxes = r.get("bboxes", [])
        return [list(map(float, b)) for b in boxes], [1.0] * len(boxes)


class QwenVL:
    name = "Qwen3-VL 2B Instruct (Qwen/Qwen3-VL-2B-Instruct)"

    def __init__(self):
        from transformers import AutoProcessor, Qwen3VLForConditionalGeneration
        rid = "Qwen/Qwen3-VL-2B-Instruct"
        self.p = AutoProcessor.from_pretrained(rid, cache_dir=HF)
        self.m = Qwen3VLForConditionalGeneration.from_pretrained(rid, cache_dir=HF, dtype=torch.bfloat16).eval()

    def detect(self, im, q):
        msgs = [{"role": "user", "content": [
            {"type": "image", "image": im},
            {"type": "text", "text": f"Locate every {q} in the image. Answer with a JSON list like "
                                     f'[{{"bbox_2d": [x1, y1, x2, y2], "label": "{q}"}}]. '
                                     f"Answer [] if there is none."}]}]
        inp = self.p.apply_chat_template(msgs, tokenize=True, add_generation_prompt=True, return_dict=True,
                                         return_tensors="pt")
        with torch.no_grad():
            ids = self.m.generate(**inp, max_new_tokens=200, do_sample=False)
        text = self.p.batch_decode(ids[:, inp["input_ids"].shape[1]:], skip_special_tokens=True)[0]
        boxes = []
        try:
            s = text[text.index("["):text.rindex("]") + 1]
            for d in json.loads(s):
                b = d.get("bbox_2d")
                if b and len(b) == 4:
                    W, H = im.size     # Qwen3-VL: 0-1000 relative coordinates
                    boxes.append([b[0] / 1000 * W, b[1] / 1000 * H, b[2] / 1000 * W, b[3] / 1000 * H])
        except Exception:
            pass
        self.last_text = text
        return boxes, [1.0] * len(boxes)


class Molmo3:
    name = "Molmo3 4B (allenai/Molmo3-4B), pointing"
    kind = "point"

    def __init__(self):
        from transformers import AutoProcessor, AutoModelForImageTextToText
        rid = "allenai/Molmo3-4B"
        self.p = AutoProcessor.from_pretrained(rid, cache_dir=HF)
        self.m = AutoModelForImageTextToText.from_pretrained(rid, cache_dir=HF, dtype=torch.bfloat16).eval()

    def detect(self, im, q):
        msgs = [{"role": "user", "content": [{"type": "image", "image": im},
                                             {"type": "text", "text": f"Point to every {q}."}]}]
        inp = self.p.apply_chat_template(msgs, tokenize=True, add_generation_prompt=True, return_dict=True,
                                         return_tensors="pt")
        with torch.no_grad():
            out = self.m.generate(**inp, max_new_tokens=120, do_sample=False, return_dict_in_generate=True)
        pts = []
        self.last_err = None
        gen = out.sequences[:, inp["input_ids"].shape[1]:]
        try:
            # one list of (height, width) per prompt; ids without the prompt
            g = self.p.post_process_grounding(gen, out.grounding, inp, target_sizes=[[(im.size[1], im.size[0])]])
            for el in g[0]:
                if "points" in el:
                    pts += [[float(x), float(y)] for x, y in el["points"].tolist()]
        except Exception as e:
            self.last_err = repr(e)[:300]
        self.last_text = self.p.batch_decode(out.sequences[:, inp["input_ids"].shape[1]:], skip_special_tokens=True)[0]
        return pts, [1.0] * len(pts)


REG = {"owlv2": OWLv2, "gdino": GDINO, "florence2": Florence2, "qwen3vl": QwenVL, "molmo3": Molmo3}


def main():
    if MODELS == ["rescore"]:
        for k, v in rescore(OUT).items():
            print(k, v.get("total"))
        return
    res = json.load(open(OUT)) if os.path.exists(OUT) else {}
    for key in MODELS:
        t0 = time.time()
        try:
            M = REG[key]()
        except Exception as e:
            res[key] = {"error": f"load: {repr(e)[:400]}"}
            json.dump(res, open(OUT, "w"), indent=1)
            print(key, "LOAD FAIL", repr(e)[:400], flush=True)
            continue
        load_s = time.time() - t0
        kind = getattr(M, "kind", "box")
        rows, times = [], []
        for fname, fr in FRAMES.items():
            im = load(fr)
            for cls, gts in fr["gt"].items():
                t = time.time()
                try:
                    preds, scores = M.detect(im, QUERIES[cls])
                    err = None
                except Exception as e:
                    preds, scores, err = [], [], repr(e)[:300]
                dt = time.time() - t
                times.append(dt)
                full = [to_full(fr, p) for p in preds]
                sc = score(full, gts, kind)
                err = err or getattr(M, "last_err", None)
                rows.append({"frame": fname, "class": cls, "seconds": round(dt, 1), **sc,
                             "top": [[round(v, 1) for v in p] for p in full[:4]],
                             "scores": [round(s, 3) for s in scores[:4]], "error": err,
                             "text": getattr(M, "last_text", None)})
                print(key, fname, cls, sc, f"{dt:.1f}s", err or "", flush=True)
        tot = {"gt": sum(r["gt"] for r in rows), "found": sum(r["found"] for r in rows),
               "false_pos": sum(r["false_pos"] for r in rows)}
        res[key] = {"model": M.name, "kind": kind, "load_s": round(load_s, 1),
                    "median_s_per_query": round(float(np.median(times)), 1), "total": tot, "rows": rows}
        json.dump(res, open(OUT, "w"), indent=1)
        del M
    print("done")


if __name__ == "__main__":
    main()
