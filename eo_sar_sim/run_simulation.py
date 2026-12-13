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
from simulator.paths import resolve, version as prog_version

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


mm = b["mode_mix"]; MODES = list(cfg["sensors"]["modes"]); tgt_pct = {m: float(mm["pct"].get(m, 0)) for m in MODES}


def mode_shares(res):
    m = res["scenes"]; m = m[m.In_Month]; n = max(1, len(m)); vc = m.Acquisition_Mode.value_counts()
    return {x: 100.0 * int(vc.get(x, 0)) / n for x in MODES}


def mode_sources():
    """Modes that a weighted choice can produce, and modes that only coverage produces (ScanSAR)."""
    pl, ev, tc = cfg["planning"], cfg["events"], cfg["tipcue"]
    ch = {m for m, w in pl["target_mode_mix"].items() if w > 0}
    for t in ev["triggers"].values(): ch |= {m for m, w in t["modes"].items() if w > 0}
    for mix in [tc["modes"]["default"]] + list((tc["modes"].get("by_category") or {}).values()): ch |= {m for m, w in mix.items() if w > 0}
    cov = {c["Coverage_Mode"] for c in geo.ca_rows}
    return ch, cov - ch, ch | cov | {ev["large_aoi_event_mode"]}


choice_modes, cov_only, produced = mode_sources()
for m in MODES:
    if tgt_pct[m] > 0 and m not in produced:
        print(f"WARNING: il mix del budget chiede {tgt_pct[m]:g}% di scene {m}, ma nessuna configurazione genera richieste {m} "
              f"(aggiungilo a planning.target_mode_mix, ai modi di un trigger o di tipcue)")

k, trace, best = 1.0, [], None
mf, kc = {m: 1.0 for m in MODES}, 1.0
mix_cal = b["calibration"]["enabled"] and mm["calibrate"]
n_it = (max(b["calibration"]["max_iterations"], mm["max_iterations"]) if mix_cal else b["calibration"]["max_iterations"]) if b["calibration"]["enabled"] else 1
for it in range(n_it):
    res = generate(cfg, geo, k, seed, mf if mix_cal else None, kc); s = month_scenes(res); dev = (s - target) / target
    sh = mode_shares(res); dpp = {m: sh[m] - tgt_pct[m] for m in MODES}; worst = max(abs(x) for x in dpp.values())
    trace.append(dict(iteration=it + 1, k=round(k, 4), scenes_in_month=s, deviation_pct=round(100 * dev, 2),
                      **({"coverage_factor": round(kc, 4), "mode_factors": {m: round(v, 4) for m, v in mf.items()}, "mode_dev_pp": {m: round(v, 2) for m, v in dpp.items()}} if mix_cal else {})))
    print(f"  iteration {it + 1}: k={k:.3f} scenes in month={s} ({100 * dev:+.1f}%)" + (f"  mix max dev {worst:.1f} pp" if mix_cal else ""))
    score = max(100 * abs(dev) / max(1e-9, 100 * b["calibration"]["stop_tolerance"]), worst / mm["tolerance_pp"] if mix_cal else 0)
    if best is None or score < best[3]: best = (res, dev, k, score)
    if abs(dev) <= b["calibration"]["stop_tolerance"] and (not mix_cal or worst <= mm["tolerance_pp"]): break
    k *= target / s
    if mix_cal:                                                    # damped multiplicative update towards the target shares
        for m in MODES:
            if m in cov_only:
                continue
            if tgt_pct[m] <= 0: mf[m] = 0.0
            elif sh[m] <= 0: mf[m] = min(50.0, max(mf[m], 0.05) * 3)
            else: mf[m] = min(50.0, max(0.02, mf[m] * (tgt_pct[m] / sh[m]) ** 0.75))
        top = max(mf.values()) or 1.0; mf = {m: v / top for m, v in mf.items()}
        sc_t = sum(tgt_pct[m] for m in cov_only); sc_a = sum(sh[m] for m in cov_only)
        if cov_only and sc_t > 0 and sc_a > 0: kc = min(10.0, max(0.1, kc * (sc_t / sc_a) ** 0.75))
res, dev, k, _ = best
if abs(dev) > b["tolerance"]:
    print(f"WARNING: scenes in month deviate {100 * dev:+.1f}% from the target (tolerance {100 * b['tolerance']:.0f}%)")

ar, sc, ta = res["ar"], res["scenes"], res["ta"]
_m = sc[sc.In_Month]; _n = len(_m); _vc = _m.Acquisition_Mode.value_counts(); _ok = _m[_m.Simulated_Outcome == "Acquired"].Acquisition_Mode.value_counts()
mode_mix_block = {"calibrated": bool(mix_cal), "tolerance_pp": mm["tolerance_pp"], "coverage_factor": round(kc, 4) if mix_cal else 1.0,
                  "mode_factors": {m: round(v, 4) for m, v in mf.items() if m not in cov_only} if mix_cal else None, "modes": {}}
for m in MODES:
    md = cfg["sensors"]["modes"][m]; n_a = int(_vc.get(m, 0)); pa = 100.0 * n_a / max(1, _n); n_t = target * tgt_pct[m] / 100
    mode_mix_block["modes"][m] = dict(sensor=md["sensor"], scene_km2=md["scene_km2"], target_pct=tgt_pct[m], actual_pct=round(pa, 2), deviation_pp=round(pa - tgt_pct[m], 2),
                                      target_scenes=round(n_t), actual_scenes=n_a, deviation_scenes=round(n_a - n_t), acquired_scenes=int(_ok.get(m, 0)),
                                      target_km2=round(n_t * md["scene_km2"]), actual_km2=n_a * md["scene_km2"], within_tolerance=abs(pa - tgt_pct[m]) <= mm["tolerance_pp"])
for m, v in mode_mix_block["modes"].items():               # off target although the calibration already pushed this mode's weights to the limit
    lim = mix_cal and m not in cov_only and ((v["deviation_pp"] > 0 and mf[m] <= 0.03) or (v["deviation_pp"] < 0 and mf[m] >= 0.97 and min(mf.values()) <= 0.03))
    v["structural_limit"] = bool(lim and not v["within_tolerance"])
_bad = [m for m, v in mode_mix_block["modes"].items() if not v["within_tolerance"]]
mode_mix_block["within_tolerance"] = not _bad
if _bad: print("WARNING: mix dei modi fuori tolleranza (" + f"{mm['tolerance_pp']:g} pp): " + ", ".join(f"{m} {mode_mix_block['modes'][m]['actual_pct']:.1f}% invece di {tgt_pct[m]:g}%" for m in _bad)
          + (" -- limite strutturale per " + ", ".join(m for m in _bad if mode_mix_block["modes"][m]["structural_limit"]) + ": parte delle richieste ha un solo modo possibile (es. eventi solo STRIPMAP)"
             if any(mode_mix_block["modes"][m]["structural_limit"] for m in _bad) else ""))
ar.to_csv(f"{args.out_dir}/AR_Catalog.csv", index=False)
sc.to_csv(f"{args.out_dir}/Scene_Production.csv", index=False)
ta.drop(columns=["Parent_Scene_ID"]).assign(Parent_Scene_ID=ta.Parent_Scene_ID).to_csv(f"{args.out_dir}/Target_Areas.csv", index=False)
import pandas as pd
pd.DataFrame(geo.ca_rows).to_csv(f"{args.out_dir}/Coverage_Areas.csv", index=False)

m_ar = ar[ar.In_Month_Catalog]; m_sc = sc[sc.In_Month]; per = res["period"]
summary = {
    "simulator_version": prog_version(), "config_hash": config_hash(args.config, args.scenario), "scenario": os.path.basename(args.scenario) if args.scenario else None,
    "input_checksums": {os.path.basename(f): sha(f) for f in [args.aoi_csv, args.aoi_kml] + ([resolve(cfg["planning"]["window_profiles"]["file"])] if cfg["planning"]["window_profiles"]["enabled"] else [])}, "seed": seed, "intensity_factor_k": round(k, 4),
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
    "mode_mix": mode_mix_block,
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
    shutil.copy(resolve(cfg["planning"]["window_profiles"]["file"]), os.path.join(cfg_out, "Acquisition_Window_Profiles.csv"))
print(json.dumps({k_: v for k_, v in summary.items() if k_ not in ("calibration_trace",)}, indent=1, default=int))
