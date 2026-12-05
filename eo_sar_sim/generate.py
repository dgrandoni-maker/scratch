#!/usr/bin/env python3
"""EO/SAR acquisition simulation - regenerates AR catalog + scene production (Jan 2027).

Usage: python3 -I generate.py <input_dir> <output_dir>
Deterministic (fixed seed). Follows 'EO_SAR_Simulation_Framework_Detailed.md'.
"""
import sys, math
import numpy as np
import pandas as pd
from datetime import datetime, timedelta

IN, OUT = sys.argv[1], sys.argv[2]
SEED = 20270101
rng = np.random.default_rng(SEED)

MONTH_START = datetime(2027, 1, 1)
MONTH_END = datetime(2027, 2, 1)
TARGET_SCENES = 18000

# ---------------------------------------------------------------- inputs
aoi = pd.read_csv(f"{IN}/AOI_Master_Catalog_v3_Extended_FINAL_v7.csv")
ta = pd.read_csv(f"{IN}/Target_Areas_402.csv")
ca = pd.read_csv(f"{IN}/Coverage_Areas_94_Subdivided.csv")
aoi_name = dict(zip(aoi.AOI_ID, aoi.AOI_Name))
aoi_tier = dict(zip(aoi.AOI_ID, aoi.Priority_Tier.map({"Tier 1": 0, "Tier 2": 1, "Tier 3": 2})))
aoi_lat = dict(zip(aoi.AOI_ID, aoi.Latitude_dd))

def km2(r):
    dlat = (r.Max_Lat - r.Min_Lat) * 111.195
    dlon = (r.Max_Lon - r.Min_Lon) * 111.195 * math.cos(math.radians((r.Max_Lat + r.Min_Lat) / 2))
    return round(dlat * dlon)
ca["Area_km2"] = ca.apply(km2, axis=1)

# ---------------------------------------------------------------- sensor model
SENSOR = {  # mode: (sensor, gsd, nominal_scene_km2)
    "EO_VHR": ("EO", 0.3, 64), "SPOTLIGHT": ("SAR", 0.4, 100),
    "STRIPMAP": ("SAR", 3, 900), "SCANSAR": ("SAR", 15, 10000)}
TARGET_SCENES_PER_REVISIT = {"EO_VHR": 1, "SPOTLIGHT": 1, "STRIPMAP": 2}
COVERAGE_SCENES_PER_REVISIT = {"STRIPMAP": 8, "SCANSAR": 12}

# event template: type -> (revisits, scenes, interval_h, sla_h, latency_min range, mode choices)
TEMPLATES = {
    "Earthquake":          (6, 2, 12, 6,  (15, 60),     ["STRIPMAP"]),
    "Flood":               (4, 12, 24, 12, (60, 360),   ["STRIPMAP"]),
    "Wildfire":            (8, 6, 12, 6,  (10, 120),    ["STRIPMAP"]),
    "Cyclone":             (4, 12, 24, 24, (360, 1440), ["STRIPMAP"]),
    "Volcano":             (6, 2, 24, 12, (15, 120),    ["STRIPMAP"]),
    "Tsunami":             (6, 2, 12, 6,  (10, 60),     ["STRIPMAP"]),          # ASSUMED (no template in framework)
    "Military Escalation": (12, 1, 12, 12, (30, 720),   ["EO_VHR", "SPOTLIGHT"]),  # latency ASSUMED
    "Naval Deployment":    (10, 2, 24, 12, (60, 720),   ["STRIPMAP"]),
    "Missile Launch":      (8, 1, 12, 6,  (5, 30),      ["SPOTLIGHT", "EO_VHR"]),
    "Cable Cut":           (4, 4, 24, 24, (30, 1440),   ["STRIPMAP"]),
    "Oil Spill":           (5, 8, 12, 12, (30, 360),    ["STRIPMAP"]),
    "Port Disruption":     (6, 1, 24, 24, (60, 720),    ["SPOTLIGHT", "EO_VHR"]),  # ASSUMED (no template/latency)
}
TRIGGER_COUNTS = {
    "Earthquake": 45, "Volcano": 25, "Tsunami": 10, "Flood": 18, "Wildfire": 18,
    "Cyclone": 14, "Military Escalation": 70, "Naval Deployment": 55,
    "Missile Launch": 60, "Cable Cut": 40, "Oil Spill": 15, "Port Disruption": 30}
assert sum(TRIGGER_COUNTS.values()) == 400

def rng_ids(lo, hi):
    return [f"AOI{i:03d}" for i in range(lo, hi + 1)]
TRIGGER_AOIS = {
    "Earthquake": ["AOI177", "AOI184", "AOI185"],
    "Volcano": ["AOI182"], "Tsunami": ["AOI180"],
    "Flood": ["AOI178", "AOI186"], "Wildfire": ["AOI179"],
    "Cyclone": ["AOI181", "AOI183"],
    "Military Escalation": rng_ids(76, 110) + rng_ids(111, 126) + rng_ids(119, 122),
    "Naval Deployment": rng_ids(96, 110) + rng_ids(14, 16) + rng_ids(21, 27),
    "Missile Launch": rng_ids(76, 95) + rng_ids(111, 116) + rng_ids(123, 126),
    "Cable Cut": rng_ids(127, 146),
    "Oil Spill": rng_ids(41, 75) + rng_ids(153, 155) + ["AOI187", "AOI188", "AOI194"],
    "Port Disruption": rng_ids(147, 176) + rng_ids(189, 193),
}
tas_by_aoi = ta.groupby("AOI_ID").TA_ID.apply(list).to_dict()
ta_area = dict(zip(ta.TA_ID, ta.Target_Area_km2))
ta_mode = dict(zip(ta.TA_ID, ta.Monitoring_Mode))

# ---------------------------------------------------------------- helpers
def iso(d): return d.strftime("%Y-%m-%dT%H:%M:%SZ")
def rand_dt(lo, hi):
    span = (hi - lo).total_seconds()
    return lo + timedelta(seconds=int(rng.uniform(0, max(span, 1))))
def pick_weighted(options, weights):
    w = np.array(weights, float); return options[rng.choice(len(options), p=w / w.sum())]

# ---------------------------------------------------------------- 1. planned skeleton
planned_ta = ta[ta.Monitoring_Mode == "Planned"].copy()
w = planned_ta.AOI_ID.map(lambda a: {0: 3.0, 1: 2.0, 2: 1.0}[aoi_tier[a]]).values
# every planned TA at least once, rest drawn by tier weight
N_TARGET, N_COVER, N_TRIG = 2200, 400, 400
base = list(planned_ta.TA_ID)
extra = list(rng.choice(planned_ta.TA_ID, size=N_TARGET - len(base), p=w / w.sum()))
planned_targets = base + extra
ca_ids = list(ca.CA_ID)
planned_cover = ca_ids + list(rng.choice(ca_ids, size=N_COVER - len(ca_ids)))
ta_aoi = dict(zip(ta.TA_ID, ta.AOI_ID)); ca_aoi = dict(zip(ca.CA_ID, ca.AOI_ID))

rows = []
for t in planned_targets: rows.append(dict(AR_Mode="Planned", Collection_Type="Target", Target_ID=t, AOI_ID=ta_aoi[t]))
for c in planned_cover:   rows.append(dict(AR_Mode="Planned", Collection_Type="Coverage", Target_ID=c, AOI_ID=ca_aoi[c]))

# priorities for planned ARs (overall mix must be 25/45/20/10 of 3000 once triggered are added)
TRIG_P1 = 340                              # 340 P1 + 60 P2 among the 400 triggered
quota = {"P1": 750 - TRIG_P1, "P2": 1350 - (400 - TRIG_P1), "P3": 600, "P4": 300}
assert sum(quota.values()) == 2600
score = np.array([aoi_tier[r["AOI_ID"]] for r in rows]) + rng.normal(0, 0.8, len(rows))
order = np.argsort(score)
labels = ["P1"] * quota["P1"] + ["P2"] * quota["P2"] + ["P3"] * quota["P3"] + ["P4"] * quota["P4"]
for idx, p in zip(order, labels): rows[idx]["Priority"] = p

SLA = {"P1": 24, "P2": 48, "P3": 72, "P4": 168}
PLAN_INTERVAL = {"DAILY": 24, "EVERY_48H": 48, "TWICE_WEEKLY": 84, "WEEKLY": 168}
PLAN_REV = {"SINGLE_SHOT": (1, 1), "WEEKLY": (2, 4), "TWICE_WEEKLY": (3, 6), "EVERY_48H": (3, 8), "DAILY": (3, 7)}
TGT_PLAN_W = {  # priority -> {plan: weight}
    "P1": {"DAILY": 12, "EVERY_48H": 22, "TWICE_WEEKLY": 22, "WEEKLY": 22, "SINGLE_SHOT": 22},
    "P2": {"EVERY_48H": 8, "TWICE_WEEKLY": 14, "WEEKLY": 28, "SINGLE_SHOT": 50},
    "P3": {"WEEKLY": 25, "SINGLE_SHOT": 75},
    "P4": {"WEEKLY": 10, "SINGLE_SHOT": 90}}
COV_PLAN_W = {"SINGLE_SHOT": 85, "WEEKLY": 13, "TWICE_WEEKLY": 2}

for r in rows:
    p = r["Priority"]
    if r["Collection_Type"] == "Target":
        plans = TGT_PLAN_W[p]
        r["Monitoring_Plan"] = pick_weighted(list(plans), list(plans.values()))
        polar = abs(aoi_lat[r["AOI_ID"]]) > 66          # January polar night / persistent cloud -> SAR
        if polar: r["Acquisition_Mode"] = pick_weighted(["SPOTLIGHT", "STRIPMAP"], [70, 30])
        else:     r["Acquisition_Mode"] = pick_weighted(["EO_VHR", "SPOTLIGHT", "STRIPMAP"], [62, 26, 12])
        r["Scenes_Per_Revisit"] = TARGET_SCENES_PER_REVISIT[r["Acquisition_Mode"]]
        r["Area"] = ta_area[r["Target_ID"]]
    else:
        r["Monitoring_Plan"] = pick_weighted(list(COV_PLAN_W), list(COV_PLAN_W.values()))
        r["Acquisition_Mode"] = pick_weighted(["STRIPMAP", "SCANSAR"], [45, 55])
        r["Scenes_Per_Revisit"] = COVERAGE_SCENES_PER_REVISIT[r["Acquisition_Mode"]]
        r["Area"] = int(ca.set_index("CA_ID").Area_km2[r["Target_ID"]])
    lo, hi = PLAN_REV[r["Monitoring_Plan"]]
    r["Planned_Revisits"] = int(rng.integers(lo, hi + 1))
    r["Revisit_Interval_h"] = PLAN_INTERVAL.get(r["Monitoring_Plan"])
    r["SLA"] = SLA[p]; r["Trigger_Type"] = None; r["Event_Time"] = None; r["Latency"] = None

# ---------------------------------------------------------------- 2. triggered
trig_priorities = ["P1"] * TRIG_P1 + ["P2"] * (400 - TRIG_P1); rng.shuffle(trig_priorities)
ti = 0
for ttype, n in TRIGGER_COUNTS.items():
    nrev, nsc, interval, sla, lat, modes = TEMPLATES[ttype]
    for _ in range(n):
        a = TRIGGER_AOIS[ttype][rng.integers(len(TRIGGER_AOIS[ttype]))]
        t = tas_by_aoi[a][rng.integers(len(tas_by_aoi[a]))]
        mode = modes[rng.integers(len(modes))]
        rows.append(dict(AR_Mode="Triggered", Collection_Type="Target", Target_ID=t, AOI_ID=a,
                         Priority=trig_priorities[ti], Monitoring_Plan="POST_EVENT_SERIES",
                         Acquisition_Mode=mode, Scenes_Per_Revisit=nsc, Planned_Revisits=nrev,
                         Revisit_Interval_h=interval, SLA=sla, Area=ta_area[t], Trigger_Type=ttype,
                         Latency=int(rng.integers(lat[0], lat[1] + 1))))
        ti += 1

# ---------------------------------------------------------------- 3. calibrate to 18,000 scenes
def total(rs): return sum(r["Planned_Revisits"] * r["Scenes_Per_Revisit"] for r in rs)
pre = total(rows)
adj = [r for r in rows if r["AR_Mode"] == "Planned" and r["Collection_Type"] == "Target"
       and r["Monitoring_Plan"] != "SINGLE_SHOT" and r["Scenes_Per_Revisit"] == 1]
guard = 0
while total(rows) != TARGET_SCENES and guard < 200000:
    guard += 1
    r = adj[rng.integers(len(adj))]
    lo, hi = PLAN_REV[r["Monitoring_Plan"]]
    d = total(rows) - TARGET_SCENES
    if d > 0 and r["Planned_Revisits"] > lo: r["Planned_Revisits"] -= 1
    elif d < 0 and r["Planned_Revisits"] < hi: r["Planned_Revisits"] += 1
post = total(rows)

# ---------------------------------------------------------------- 4. timestamps
for r in rows:
    nrev, interval, sla = r["Planned_Revisits"], r["Revisit_Interval_h"] or 0, r["SLA"]
    span_h = sla + (nrev - 1) * interval
    latest_start = MONTH_END - timedelta(hours=span_h)
    if r["AR_Mode"] == "Triggered":
        earliest = MONTH_START + timedelta(minutes=r["Latency"])      # event must also fall inside the month
        sub = rand_dt(earliest, latest_start)
        r["Event_Time"] = sub - timedelta(minutes=r["Latency"])
    else:
        sub = rand_dt(MONTH_START, latest_start)
    r["Sub"] = sub.replace(microsecond=0)
    r["Win_Start"] = r["Sub"]; r["Win_End"] = r["Sub"] + timedelta(hours=span_h)

rows.sort(key=lambda r: (r["Sub"], r["Target_ID"]))
for i, r in enumerate(rows, 1): r["AR_ID"] = f"AR-{i:06d}"

# ---------------------------------------------------------------- 5. AR catalog
cat = []
for r in rows:
    sensor, gsd, _ = SENSOR[r["Acquisition_Mode"]]
    cov = r["Collection_Type"] == "Coverage"
    cc = None
    if sensor == "EO": cc = {"P1": 10, "P2": 20, "P3": 30, "P4": 30}[r["Priority"]]
    trig = r["AR_Mode"] == "Triggered"
    cat.append({
        "AR_ID": r["AR_ID"], "AOI_ID": r["AOI_ID"], "AOI_Name": aoi_name[r["AOI_ID"]],
        "Target_ID": r["Target_ID"], "Collection_Type": r["Collection_Type"],
        "TA_ID": None if cov else r["Target_ID"], "CA_ID": r["Target_ID"] if cov else None,
        "AR_Mode": r["AR_Mode"], "Trigger_Type": r["Trigger_Type"],
        "Event_Time_UTC": iso(r["Event_Time"]) if trig else None,
        "Submission_Time_UTC": iso(r["Sub"]), "Submission_Latency_Min": r["Latency"] if trig else None,
        "Priority": r["Priority"], "Sensor_Type": sensor, "Acquisition_Mode": r["Acquisition_Mode"],
        "Required_GSD_m": gsd, "Max_Cloud_Cover_pct": cc,
        "Acq_Window_Start_UTC": iso(r["Win_Start"]), "Acq_Window_End_UTC": iso(r["Win_End"]),
        "Requested_Response_Time_h": r["SLA"],
        "Recurrent_Monitoring": "N" if r["Monitoring_Plan"] == "SINGLE_SHOT" else "Y",
        "Monitoring_Plan": r["Monitoring_Plan"], "Revisit_Interval_h": r["Revisit_Interval_h"],
        "Planned_Revisits": r["Planned_Revisits"], "Expected_Scenes_Per_Revisit": r["Scenes_Per_Revisit"],
        "Expected_Total_Scenes": r["Planned_Revisits"] * r["Scenes_Per_Revisit"],
        "Expected_Coverage_km2": r["Area"],
        "Status": "Open" if trig else "Scheduled", "Collection_Status": "Pending" if trig else "Planned"})
cat = pd.DataFrame(cat)
cat["Revisit_Interval_h"] = cat.Revisit_Interval_h.astype("Int64")
cat["Submission_Latency_Min"] = cat.Submission_Latency_Min.astype("Int64")
cat["Max_Cloud_Cover_pct"] = cat.Max_Cloud_Cover_pct.astype("Int64")
cat.to_csv(f"{OUT}/AR_Catalog_202701.csv", index=False)

# ---------------------------------------------------------------- 6. scene production (+ simulated outcome)
P_OK_EO = {10: 0.70, 20: 0.80, 30: 0.88}
scenes = []; sid = 0
for r in rows:
    sensor, gsd, foot = SENSOR[r["Acquisition_Mode"]]
    cc = {"P1": 10, "P2": 20, "P3": 30, "P4": 30}[r["Priority"]]
    p_ok = P_OK_EO[cc] if sensor == "EO" else 0.97
    first = r["Win_Start"] + timedelta(hours=float(rng.uniform(0.3, 0.95)) * r["SLA"])
    for k in range(r["Planned_Revisits"]):
        t0 = first + timedelta(hours=k * (r["Revisit_Interval_h"] or 0))
        for s in range(r["Scenes_Per_Revisit"]):
            sid += 1
            scenes.append((f"SC-{sid:07d}", r["AR_ID"], r["AOI_ID"], r["Target_ID"], r["Collection_Type"],
                           r["AR_Mode"], r["Priority"], sensor, r["Acquisition_Mode"], gsd, foot,
                           k + 1, s + 1, iso(t0 + timedelta(minutes=s)),
                           "Acquired" if rng.random() < p_ok else "Failed"))
sc = pd.DataFrame(scenes, columns=["Scene_ID", "AR_ID", "AOI_ID", "Target_ID", "Collection_Type", "AR_Mode",
    "Priority", "Sensor_Type", "Acquisition_Mode", "GSD_m", "Nominal_Scene_km2", "Revisit_No", "Scene_No",
    "Planned_Acq_Time_UTC", "Simulated_Outcome"])
sc.to_csv(f"{OUT}/Scene_Production_202701.csv", index=False)
print(f"pre-calibration scenes: {pre}  post: {post}  rows: {len(cat)} AR, {len(sc)} scenes")
