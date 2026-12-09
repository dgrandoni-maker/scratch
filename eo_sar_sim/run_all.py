#!/usr/bin/env python3
"""Full workflow in a new run folder (cross-platform replacement of run_all.sh): check inputs -> simulate -> validate -> XLSX + KML/KMZ -> explorer -> time-bar KML/KMZ.
Usage: python run_all.py [output_dir] [--scenario file.yaml]"""
import argparse, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); os.chdir(HERE)
ap = argparse.ArgumentParser(); ap.add_argument("out", nargs="?"); ap.add_argument("--scenario", default=os.environ.get("SCENARIO"))
a = ap.parse_args()
PY = [sys.executable, "-I"]; AOI = "../input/AOI_Master_UDM_384.csv"; KML = "../input/AOI_Master_UDM_384.kml"


ENV = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")      # same behaviour on Windows (no cp1252 surprises)
LOG = None


def say(text):
    print(text, flush=True)
    if LOG: LOG.write(text + "\n"); LOG.flush()


def run(*args, capture=False):
    step = os.path.basename(args[0])
    p = subprocess.Popen(PY + list(args), env=ENV, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    lines = []
    for line in p.stdout:
        line = line.rstrip("\n"); lines.append(line)
        if not capture: say(line)
    rc = p.wait()
    if rc:
        if capture: print("\n".join(lines))
        say(f"ERRORE: il passo {step} e' terminato con codice {rc}"); sys.exit(rc)
    return "\n".join(lines).strip() if capture else None


out = a.out or run("new_run_dir.py", capture=True)
os.makedirs(out, exist_ok=True); LOG = open(os.path.join(out, "run.log"), "w", encoding="utf-8")
say(f"Run folder: {out}")
sc = ["--scenario", a.scenario] if a.scenario else []
run("validate_inputs.py", AOI, KML, *sc)
run("run_simulation.py", AOI, KML, out, *sc)
run("validate_sim.py", AOI, out)
run("export_sim.py", AOI, out)
run("build_explorer.py", AOI, out)
run("export_kml_time.py", out)
run("log_run.py", out)
say("RUN COMPLETATO")
