#!/usr/bin/env python3
"""Check the input files before a run. Usage: python3 -I validate_inputs.py <aoi.csv> <aoi.kml> [--config config] [--scenario file.yaml]
Exit code 1 if there are errors; warnings do not stop the run."""
import argparse, os, sys
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from simulator.config import load_config, ConfigError
from simulator.inputs import check_aoi, check_profiles
from simulator.paths import resolve

ap = argparse.ArgumentParser(); ap.add_argument("aoi_csv"); ap.add_argument("aoi_kml")
ap.add_argument("--config", default=os.path.join(HERE, "config")); ap.add_argument("--scenario")
a = ap.parse_args()
try: cfg = load_config(a.config, a.scenario)
except ConfigError as e: print(f"ERRORE configurazione: {e}"); sys.exit(1)
msgs = check_aoi(a.aoi_csv, a.aoi_kml, cfg)
if cfg["planning"]["window_profiles"]["enabled"]:
    msgs += check_profiles(resolve(cfg["planning"]["window_profiles"]["file"]), a.aoi_csv, cfg)
for lv, f, m in msgs: print(f"[{lv}] {f}: {m}")
err = sum(1 for x in msgs if x[0] == "ERRORE")
print(f"Input: {err} errori, {sum(1 for x in msgs if x[0] == 'ATTENZIONE')} avvisi" if msgs else "Input: OK")
sys.exit(1 if err else 0)
