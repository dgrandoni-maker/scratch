#!/usr/bin/env python3
"""Append a run to <output_root>/runs_index.csv. Usage: log_run.py <run_dir>"""
import csv, json, os, sys
run = os.path.normpath(sys.argv[1]); s = json.load(open(os.path.join(run, "Run_Summary.json")))
idx = os.path.join(os.path.dirname(run), "runs_index.csv"); new = not os.path.exists(idx)
with open(idx, "a", newline="") as f:
    w = csv.writer(f)
    if new: w.writerow(["run", "scene_target", "scenes_in_month", "deviation_pct", "ar_in_month", "seed", "config_hash"])
    w.writerow([os.path.basename(run), s["scene_target"], s["scenes_in_month"], s["deviation_from_target_pct"], s["ar_in_month_catalog"], s["seed"], s["config_hash"]])
