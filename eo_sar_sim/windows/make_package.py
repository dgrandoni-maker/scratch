#!/usr/bin/env python3
"""Build the complete Windows package EO_SAR_Simulator_v<VERSION>.zip (program only: no python\\, no user data).
Usage: python3 -I windows/make_package.py [dest_dir]
Layout inside the zip:  EO_SAR_Simulator_v<V>/ {START.bat ... LEGGIMI.txt CHANGELOG.md, eo_sar_sim/ (with MANIFEST.json), input/}"""
import json, os, sys, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); PROG = os.path.dirname(HERE); REPO = os.path.dirname(PROG)
sys.path.insert(0, os.path.join(PROG, "tools"))
from datamgr import manifest_files

V = open(os.path.join(PROG, "VERSION"), encoding="utf-8").read().strip()
dest = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(REPO, "dist")
os.makedirs(dest, exist_ok=True)
top = f"EO_SAR_Simulator_v{V}"; out = os.path.join(dest, top + ".zip")
SHIPPED_SCENARIOS = {"scenarios/stagione_aprile.yaml"}            # examples; the user's scenarios live in dati\scenarios
files = {k: v for k, v in manifest_files(PROG).items()
         if not k.startswith(("windows/", "dist/")) and (not k.startswith("scenarios/") or k in SHIPPED_SCENARIOS)}
manifest = {"version": V, "files": files}
INPUTS = ["AOI_Master_UDM_384.csv", "AOI_Master_UDM_384.kml", "AOI_Master_UDM_384.xlsx", "Acquisition_Window_Profiles.csv"]
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for f in sorted(os.listdir(HERE)):
        if f.endswith((".bat", ".ps1")) or f == "LEGGIMI.txt": z.write(os.path.join(HERE, f), f"{top}/{f}")
    z.write(os.path.join(PROG, "CHANGELOG.md"), f"{top}/CHANGELOG.md")
    for k in sorted(files): z.write(os.path.join(PROG, k), f"{top}/eo_sar_sim/{k}")
    z.writestr(f"{top}/eo_sar_sim/MANIFEST.json", json.dumps(manifest, indent=0))
    for f in INPUTS: z.write(os.path.join(REPO, "input", f), f"{top}/input/{f}")
print(out, f"{os.path.getsize(out) / 1e6:.1f} MB", f"{len(files)} file del programma")
