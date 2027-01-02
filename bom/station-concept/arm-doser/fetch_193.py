#!/usr/bin/env python3
"""Fetch powder-doser's #193 doser from Onshape: the assembly, and every part at the version it uses.

The parts this redesign changes come as STEP (B-rep, so CadQuery can cut and add to them); the bought
parts (servo, stepper, solenoid) and the wood leg come as STL, for the fit checks only. Everything goes
to a cache outside the repo ($PD193_DIR, default /tmp/pd193); nothing here is committed.

The lab's Onshape company plan allows 2,500 API calls a year for everyone, so every call is counted
against a budget and logged (method, path, status, UTC time) in $PD193_DIR/api_calls.jsonl. A full
fetch is about 60 calls; a re-run skips files already in the cache.

    ONSHAPE_ACCESS_KEY=... ONSHAPE_SECRET_KEY=... python fetch_193.py
"""
from __future__ import annotations

import json
import os
import pathlib
import time

import requests
from requests.auth import HTTPBasicAuth

API = "https://cad.onshape.com/api/v10"
CACHE = pathlib.Path(os.environ.get("PD193_DIR", "/tmp/pd193"))
# #193's assembly (powder-doser issue #193), in Ethan's workspace. On 18 Dec 2026 every instance used
# the same part versions as powder-doser's 7 Nov snapshot (docs/new-dosers/assembly/assembly_193_parts.json).
DID, WID, EID = "f866631c78fbefd61e6856e4", "043fe020d0194e41cea13bc2", "3156bac055c13d8160e229b4"
BUDGET = 90

# (documentId prefix, partId) -> (file stem, format). STEP for the printed parts the redesign changes.
PARTS = {
    ("68b18e", "JHD"): ("base", "step"),
    ("53e9cc", "JHD"): ("mounting-plate", "step"),
    ("5e6db8", "JHD"): ("c-clip", "step"),
    ("51aa3e", "JHD"): ("auger", "step"),
    ("ed1414", "KFfT"): ("auger-cap", "step"),
    ("ed1414", "KFXT"): ("tap-collar-base", "step"),
    ("b0b9ae", "JFD"): ("tap-collar", "step"),
    ("35ecac", "JHD"): ("servo-pinion", "step"),
    ("3493a0", "JHD"): ("side-bracket-a", "step"),
    ("3493a0", "JVD"): ("side-bracket-b", "step"),
    ("6cb518", "JHD"): ("back-bracket", "step"),
    ("0401d5", "JHD"): ("stepper-pinion-193", "stl"),
    ("659ee3", "JHD"): ("wood-leg", "stl"),
    ("ed1414", "KFnT"): ("stepper-motor", "stl"),
    ("ed1414", "KFXU"): ("solenoid-coil", "stl"),
    ("ed1414", "KF7T"): ("solenoid-plunger", "stl"),
    ("ed1414", "KFbU"): ("solenoid-yoke", "stl"),
    ("862c1d", "JFH"): ("servo-body", "stl"),
    ("862c1d", "JFD"): ("servo-spline", "stl"),
}


class Onshape:
    def __init__(self, budget: int):
        self.auth = HTTPBasicAuth(os.environ["ONSHAPE_ACCESS_KEY"], os.environ["ONSHAPE_SECRET_KEY"])
        self.s, self.budget, self.calls = requests.Session(), budget, 0

    def req(self, method: str, path: str, **kw) -> requests.Response:
        if self.calls >= self.budget:
            raise RuntimeError(f"Onshape call budget of {self.budget} used up before {method} {path}")
        self.calls += 1
        headers = kw.pop("headers", {"Accept": "application/json;charset=UTF-8; qs=0.09"})
        url = path if path.startswith("http") else f"{API}/{path.lstrip('/')}"
        for attempt in range(4):
            r = self.s.request(method, url, auth=self.auth, headers=headers, timeout=300, **kw)
            with (CACHE / "api_calls.jsonl").open("a") as f:
                f.write(json.dumps({"n": self.calls, "method": method, "path": url.replace(API, "").split("?")[0],
                                    "status": r.status_code, "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n")
            if r.status_code != 429:
                break
            time.sleep(float(r.headers.get("Retry-After", 20 * (attempt + 1))))   # rate limit: wait and retry
            self.calls += 1
        time.sleep(1.0)
        if not r.ok and r.status_code not in (301, 302, 303, 307, 308):
            raise RuntimeError(f"{method} {path} -> {r.status_code}: {r.text[:300]}")
        return r


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    o = Onshape(BUDGET)
    asm_path = CACHE / "assembly.json"
    if not asm_path.exists():
        r = o.req("GET", f"assemblies/d/{DID}/w/{WID}/e/{EID}",
                  params={"includeMateFeatures": "true", "includeMateConnectors": "true", "includeNonSolids": "false"})
        asm_path.write_text(r.text)
    asm = json.loads(asm_path.read_text())
    done = set()
    for inst in asm["rootAssembly"]["instances"]:
        key = (inst["documentId"][:6], inst["partId"])
        if key in done:
            continue
        done.add(key)
        stem, fmt = PARTS[key]
        out = CACHE / f"{stem}.{fmt}"
        if out.exists() and out.stat().st_size > 0:
            continue
        did, vid, eid, pid = inst["documentId"], inst["documentVersion"], inst["elementId"], inst["partId"]
        base = f"partstudios/d/{did}/v/{vid}/e/{eid}"
        if fmt == "stl":
            r = o.req("GET", f"{base}/stl", allow_redirects=False, headers={"Accept": "*/*"},
                      params={"partIds": pid, "mode": "binary", "units": "millimeter", "grouping": "true",
                              "angleTolerance": 0.1, "chordTolerance": 0.02, "minFacetWidth": 0.05})
            if r.status_code in (301, 302, 303, 307, 308):
                r = o.req("GET", r.headers["Location"], headers={"Accept": "*/*"})
            out.write_bytes(r.content)
        else:
            r = o.req("POST", f"{base}/translations", json={
                "formatName": "STEP", "partIds": pid, "storeInDocument": False, "flattenAssemblies": True,
                "stepUnit": "MILLIMETER", "stepVersionString": "AP242"})
            tid = r.json()["id"]
            for _ in range(12):
                time.sleep(4)
                t = o.req("GET", f"translations/{tid}").json()
                if t["requestState"] != "ACTIVE":
                    break
            if t["requestState"] != "DONE":
                raise RuntimeError(f"STEP translation of {stem}: {t['requestState']} {t.get('failureReason')}")
            r = o.req("GET", f"documents/d/{did}/externaldata/{t['resultExternalDataIds'][0]}", headers={"Accept": "*/*"})
            out.write_bytes(r.content)
        print(f"{stem:20s} {fmt}  {out.stat().st_size / 1e3:8.1f} kB")
    print("Onshape calls this run:", o.calls)


if __name__ == "__main__":
    main()
