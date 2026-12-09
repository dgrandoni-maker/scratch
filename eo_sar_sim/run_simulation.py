#!/usr/bin/env python3
"""Run the EO/SAR acquisition simulation (v2).

Usage:
  python3 -I run_simulation.py <AOI_Master_UDM_384.csv> <AOI_Master_UDM_384.kml> <output_dir> [--config config]

All logic parameters are in the YAML files of the config directory (documented in docs/CONFIG.md).
"""
import argparse, json, os, shutil, sys
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from simulator.config import load_config, config_hash, FILES
from simulator.geo import build_geo
from simulator.inputs import sha
from simulator.engine import generate
from simulator.orbit import sso_inclination_deg

ap = argparse.ArgumentParser()
ap.add_argument("aoi_csv"); ap.add_argument("aoi_kml"); ap.add_argument("out_dir")
ap.add_argument("--config", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "config"))
ap.add_argument("--scenario", help="YAML file with parameter overrides (same structure as config/, only the keys to change)")
args = ap.parse_args()

cfg = load_config(args.config, args.scenario)
geo = build_geo(args.aoi_csv, args.aoi_kml, cfg)
os.makedirs(args.out_dir, exist_ok=True)
seed = cfg["calendar"]["seed"]; b = cfg["budget"]; target = b["scene_target"]


def month_scenes(res): return int(res["scenes"].In_Month.sum())


k, trace, best = 1.0, [], None
for it in range(b["calibration"]["max_iterations"] if b["calibration"]["enabled"] else 1):
    res = generate(cfg, geo, k, seed); s = month_scenes(res); dev = (s - target) / target
    trace.append(dict(iteration=it + 1, k=round(k, 4), scenes_in_month=s, deviation_pct=round(100 * dev, 2)))
    print(f"  iteration {it + 1}: k={k:.3f} scenes in month={s} ({100 * dev:+.1f}%)")
    if best is None or abs(dev) < abs(best[1]): best = (res, dev, k)
    if abs(dev) <= b["calibration"]["stop_tolerance"]: break
    k *= target / s
res, dev, k = best
if abs(dev) > b["tolerance"]:
    print(f"WARNING: scenes in month deviate {100 * dev:+.1f}% from the target (tolerance {100 * b['tolerance']:.0f}%)")

ar, sc, ta = res["ar"], res["scenes"], res["ta"]
ar.to_csv(f"{args.out_dir}/AR_Catalog.csv", index=False)
sc.to_csv(f"{args.out_dir}/Scene_Production.csv", index=False)
ta.drop(columns=["Parent_Scene_ID"]).assign(Parent_Scene_ID=ta.Parent_Scene_ID).to_csv(f"{args.out_dir}/Target_Areas.csv", index=False)
import pandas as pd
pd.DataFrame(geo.ca_rows).to_csv(f"{args.out_dir}/Coverage_Areas.csv", index=False)

m_ar = ar[ar.In_Month_Catalog]; m_sc = sc[sc.In_Month]; per = res["period"]
summary = {
    "config_hash": config_hash(args.config, args.scenario), "scenario": os.path.basename(args.scenario) if args.scenario else None,
    "input_checksums": {os.path.basename(f): sha(f) for f in [args.aoi_csv, args.aoi_kml] + ([os.path.join(os.path.dirname(os.path.abspath(__file__)), cfg["planning"]["window_profiles"]["file"])] if cfg["planning"]["window_profiles"]["enabled"] else [])}, "seed": seed, "intensity_factor_k": round(k, 4),
    "month": {"start": per["M0"].isoformat(), "end_exclusive": per["M1"].isoformat()},
    "simulated_period": {"start": per["T0"].isoformat(), "end": per["T1"].isoformat(),
                         "warmup_days": per["warmup_days"], "cooldown_days": per["cooldown_days"]},
    "scene_target": target, "tolerance": b["tolerance"], "scenes_in_month": int(len(m_sc)),
    "deviation_from_target_pct": round(100 * dev, 2), "ar_in_month_catalog": int(len(m_ar)),
    "ar_total_simulated": int(len(ar)), "scenes_total_simulated": int(len(sc)),
    "scenes_in_month_by_class": m_sc.groupby("AR_Class").size().to_dict(),
    "ar_in_month_by_class": m_ar.groupby("AR_Class").size().to_dict(),
    "orbit": {"enabled": cfg["orbit"]["enabled"], "altitude_km": cfg["orbit"]["altitude_km"], "inclination_deg": round(sso_inclination_deg(cfg["orbit"]["altitude_km"]), 2),
              "scenes_in_month_pass_aligned_pct": (round(100 * float((m_sc.Pass_Aligned.astype(str) == "True").mean()), 1) if cfg["orbit"]["enabled"] else None)},
    "season": {"enabled": cfg["season"]["enabled"], "month": (cfg["season"]["month"] or int(str(cfg["calendar"]["reference_month_start"])[5:7])) if cfg["season"]["enabled"] else None,
               "eo_acquired_pct": round(100 * float((m_sc[m_sc.Sensor_Type == "EO"].Simulated_Outcome == "Acquired").mean()), 1),
               "events_in_month_by_trigger": m_ar[m_ar.AR_Class == "EVENT"].groupby("Trigger_Type").Series_ID.nunique().to_dict()},
    "calibration_trace": trace,
}
json.dump(summary, open(f"{args.out_dir}/Run_Summary.json", "w"), indent=2, default=int)
cfg_out = os.path.join(args.out_dir, "config_used"); os.makedirs(cfg_out, exist_ok=True)
import yaml
for name in FILES:   # the merged configuration actually used (base + scenario)
    with open(os.path.join(cfg_out, f"{name}.yaml"), "w", encoding="utf-8") as f: yaml.safe_dump(cfg[name], f, sort_keys=False, allow_unicode=True)
if args.scenario: shutil.copy(args.scenario, os.path.join(cfg_out, "scenario.yaml"))
if cfg["planning"]["window_profiles"]["enabled"]:
    shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), cfg["planning"]["window_profiles"]["file"]), os.path.join(cfg_out, "Acquisition_Window_Profiles.csv"))
print(json.dumps({k_: v for k_, v in summary.items() if k_ not in ("calibration_trace",)}, indent=1, default=int))
