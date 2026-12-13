#!/usr/bin/env python3
"""Full workflow in a new run folder (cross-platform replacement of run_all.sh): check inputs -> simulate -> validate -> XLSX + KML/KMZ -> explorer -> time-bar KML/KMZ.
Usage: python run_all.py [output_dir] [--scenario file.yaml]"""
import argparse, os, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); os.chdir(HERE); sys.path.insert(0, HERE)
from simulator.paths import data as data_path, version as prog_version
ap = argparse.ArgumentParser(); ap.add_argument("out", nargs="?"); ap.add_argument("--scenario", default=os.environ.get("SCENARIO")); ap.add_argument("--aoi-set", help="name of a set in aoi_sets/ (default: the master files in ../input)")
a = ap.parse_args()
PY = [sys.executable, "-I"]; AOI = "../input/AOI_Master_UDM_384.csv"; KML = "../input/AOI_Master_UDM_384.kml"
if a.aoi_set and a.aoi_set != "base":
    AOI, KML = data_path("aoi_sets", a.aoi_set, "AOI.csv"), data_path("aoi_sets", a.aoi_set, "AOI.kml")
    if not os.path.exists(AOI): sys.exit(f"AOI set non trovato: {AOI}")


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
say(f"Run folder: {out}"); say(f"Simulatore versione {prog_version()}")
sc = ["--scenario", a.scenario] if a.scenario else []


def keep_aoi():
    import shutil; os.makedirs(os.path.join(out, "aoi_used"), exist_ok=True)
    shutil.copy(AOI, os.path.join(out, "aoi_used", "AOI.csv")); shutil.copy(KML, os.path.join(out, "aoi_used", "AOI.kml"))


# (id, label, function). The lines "##PLAN" and "##STEP" are read by the web interface to draw the steps and the progress bar.
STEPS = [("inputs", "Controllo degli input", lambda: run("validate_inputs.py", AOI, KML, *sc)),
         ("sim", "Simulazione e calibrazione", lambda: (run("run_simulation.py", AOI, KML, out, *sc), keep_aoi())),
         ("val", "Validazione dei risultati", lambda: run("validate_sim.py", AOI, out)),
         ("xlsx", "Export XLSX e KML", lambda: run("export_sim.py", AOI, out)),
         ("explorer", "Explorer (mappa interattiva)", lambda: run("build_explorer.py", AOI, out)),
         ("kmz", "KML/KMZ con barra del tempo", lambda: run("export_kml_time.py", out)),
         ("log", "Registrazione del run", lambda: run("log_run.py", out))]
say("##PLAN|" + "|".join(f"{i}={l}" for i, l, _ in STEPS))
for sid, label, fn in STEPS:
    t0 = time.time(); say(f"##STEP|start|{sid}")
    try: fn()
    except SystemExit:
        say(f"##STEP|end|{sid}|fail|{time.time() - t0:.1f}"); raise
    say(f"##STEP|end|{sid}|ok|{time.time() - t0:.1f}")
say("RUN COMPLETATO")
