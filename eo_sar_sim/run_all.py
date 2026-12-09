#!/usr/bin/env python3
"""Full workflow in a new run folder (cross-platform replacement of run_all.sh): check inputs -> simulate -> validate -> XLSX + KML/KMZ -> explorer -> time-bar KML/KMZ.
Usage: python run_all.py [output_dir] [--scenario file.yaml]"""
import argparse, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); os.chdir(HERE)
ap = argparse.ArgumentParser(); ap.add_argument("out", nargs="?"); ap.add_argument("--scenario", default=os.environ.get("SCENARIO"))
a = ap.parse_args()
PY = [sys.executable, "-I"]; AOI = "../input/AOI_Master_UDM_384.csv"; KML = "../input/AOI_Master_UDM_384.kml"


def run(*args, capture=False):
    r = subprocess.run(PY + list(args), capture_output=capture, text=True)
    if r.returncode: sys.exit(r.returncode)
    return r.stdout.strip() if capture else None


out = a.out or run("new_run_dir.py", capture=True)
print(f"Run folder: {out}", flush=True)
sc = ["--scenario", a.scenario] if a.scenario else []
run("validate_inputs.py", AOI, KML, *sc)
run("run_simulation.py", AOI, KML, out, *sc)
run("validate_sim.py", AOI, out)
run("export_sim.py", AOI, out)
run("build_explorer.py", AOI, out)
run("export_kml_time.py", out)
run("log_run.py", out)
