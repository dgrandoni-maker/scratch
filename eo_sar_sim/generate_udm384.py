#!/usr/bin/env python3
"""EO/SAR acquisition simulation on the AOI_Master_UDM_384 inventory (January 2027).

Usage:
  python3 -I generate_udm384.py <AOI_Master_UDM_384.csv> <AOI_Master_UDM_384.kml> <output_dir> [--eligible-only]

Differences from generate.py (196 AOI / TA / CA input files):
  * TA and CA are DERIVED from the AOI master (no separate TA/CA files):
      - site AOI (<= 1000 km2, not disaster)      -> 1 TA = the AOI polygon (planned + triggered)
      - disaster child AOI (Category 'Disaster')  -> 1 TA = the AOI polygon (triggered only)
      - large AOI (> 1000 km2, not disaster)      -> grid of CA (planned coverage); triggered events get an
                                                     event TA placed inside the AOI
  * Trigger type is chosen from the AOI type (category / subcategory / hazard context).
  * No ramp-up: 15% of Planned AR are loaded in the first hours of the month, the rest is uniform, so the first
    day is already at full rate (scenes/day stays within about 0.7x-1.25x of the mean).
Deterministic (fixed seed).
"""
import sys, math, argparse
import xml.etree.ElementTree as ET
import numpy as np
import pandas as pd
from datetime import datetime, timedelta

ap = argparse.ArgumentParser()
ap.add_argument("aoi_csv"); ap.add_argument("aoi_kml"); ap.add_argument("out_dir")
ap.add_argument("--eligible-only", action="store_true", help="use only UDM_Eligible=True AOI (252 of 384)")
args = ap.parse_args()
OUT = args.out_dir
rng = np.random.default_rng(20270102)

MONTH_START = datetime(2027, 1, 1)
MONTH_END = datetime(2027, 2, 1) - timedelta(minutes=1)
TARGET_SCENES = 18000
N_TARGET, N_COVER, N_TRIG = 2200, 400, 400
SUB_SKEW = 1.0         # submission-time density ~ (1-u)^(SKEW-1); 1.0 = uniform over the month
PLAN_LOAD = 0.15       # share of Planned AR uploaded in the first 6 h of the month (monthly plan load)
MIN_INTERVAL_H = 6     # revisit interval can be compressed down to this near month end

# ------------------------------------------------------------------ AOI
aoi = pd.read_csv(args.aoi_csv)
if args.eligible_only:
    aoi = aoi[aoi.UDM_Eligible].copy()
aoi = aoi.reset_index(drop=True)

def read_polygons(path):
    k = "{http://www.opengis.net/kml/2.2}"
    polys = {}
    for pm in ET.parse(path).getroot().iter(k + "Placemark"):
        d = {x.get("name"): x.find(k + "value").text for x in pm.iter(k + "Data")}
        txt = pm.find(f".//{k}Polygon//{k}coordinates").text.split()
        polys[d["AOI_ID"]] = [tuple(float(v) for v in p.split(",")[:2]) for p in txt]
    return polys
polys = read_polygons(args.aoi_kml)
assert set(aoi.AOI_ID) <= set(polys), "KML is missing AOI polygons"

def kind(r):
    if r.Category == "Disaster Monitoring": return "disaster"
    return "coverage" if r.AOI_Area_km2 > 1000 else "site"
aoi["Kind"] = aoi.apply(kind, axis=1)
A = aoi.set_index("AOI_ID")

# ------------------------------------------------------------------ TA / CA derivation
def wkt(ring): return "POLYGON((" + ",".join(f"{x:.6f} {y:.6f}" for x, y in ring) + "))"
def rect(minlat, maxlat, minlon, maxlon):
    return [(minlon, minlat), (maxlon, minlat), (maxlon, maxlat), (minlon, maxlat), (minlon, minlat)]
def cell_area(la1, la2, lo1, lo2):  # spherical rectangle, km2
    return 6371.0088 ** 2 * math.radians(lo2 - lo1) * (math.sin(math.radians(la2)) - math.sin(math.radians(la1)))

ta_rows = []
for r in aoi[aoi.Kind != "coverage"].itertuples():
    ta_rows.append(dict(TA_ID=f"TA-{r.AOI_ID}", AOI_ID=r.AOI_ID, TA_Type="AOI_SITE" if r.Kind == "site" else "DISASTER_AOI",
                        Monitoring_Mode="Planned" if r.Kind == "site" else "Triggered",
                        Target_Area_km2=round(r.AOI_Area_km2, 3), Center_Lat=r.Latitude_dd, Center_Lon=r.Longitude_dd,
                        Min_Lat=r.Min_Lat_dd, Max_Lat=r.Max_Lat_dd, Min_Lon=r.Min_Lon_dd, Max_Lon=r.Max_Lon_dd,
                        Polygon_WKT=wkt(polys[r.AOI_ID])))

ca_rows = []
for r in aoi[aoi.Kind == "coverage"].itertuples():
    assert r.Max_Lon_dd > r.Min_Lon_dd and r.Max_Lat_dd > r.Min_Lat_dd, r.AOI_ID
    n = int(min(max(math.ceil(r.AOI_Area_km2 / 100000), 1), 10))
    h = (r.Max_Lat_dd - r.Min_Lat_dd) * 111.195
    w = (r.Max_Lon_dd - r.Min_Lon_dd) * 111.195 * math.cos(math.radians(r.Latitude_dd))
    cols = max(1, round(math.sqrt(n * w / h))); rows_ = math.ceil(n / cols)
    la = np.linspace(r.Min_Lat_dd, r.Max_Lat_dd, rows_ + 1); lo = np.linspace(r.Min_Lon_dd, r.Max_Lon_dd, cols + 1)
    cells = [(la[i], la[i + 1], lo[j], lo[j + 1]) for i in range(rows_) for j in range(cols)]
    tot = sum(cell_area(*c) for c in cells)
    for k, (a1, a2, o1, o2) in enumerate(cells, 1):
        ca_rows.append(dict(CA_ID=f"CA-{r.AOI_ID}-{k:02d}", AOI_ID=r.AOI_ID,
                            Coverage_Area_km2=round(r.AOI_Area_km2 * cell_area(a1, a2, o1, o2) / tot, 1),
                            Min_Lat=a1, Max_Lat=a2, Min_Lon=o1, Max_Lon=o2,
                            Polygon_WKT=wkt(rect(a1, a2, o1, o2))))
ca = pd.DataFrame(ca_rows)
assert len(ca) <= N_COVER, f"{len(ca)} CA > {N_COVER} planned coverage AR"

# ------------------------------------------------------------------ sensor / event model
SENSOR = {"EO_VHR": ("EO", 0.3, 64), "SPOTLIGHT": ("SAR", 0.4, 100), "STRIPMAP": ("SAR", 3, 900), "SCANSAR": ("SAR", 15, 10000)}
TARGET_SPR = {"EO_VHR": 1, "SPOTLIGHT": 1, "STRIPMAP": 2}
COVER_SPR = {"STRIPMAP": 8, "SCANSAR": 12}
# type: (revisits, scenes/revisit, interval_h, SLA_h, latency_min range, modes)   [* = not in framework, assumed]
TEMPLATES = {
    "Earthquake": (6, 2, 12, 6, (15, 60), ["STRIPMAP"]), "Flood": (4, 12, 24, 12, (60, 360), ["STRIPMAP"]),
    "Wildfire": (8, 6, 12, 6, (10, 120), ["STRIPMAP"]), "Cyclone": (4, 12, 24, 24, (360, 1440), ["STRIPMAP"]),
    "Volcano": (6, 2, 24, 12, (15, 120), ["STRIPMAP"]), "Tsunami": (6, 2, 12, 6, (10, 60), ["STRIPMAP"]),          # *
    "Military Escalation": (12, 1, 12, 12, (30, 720), ["EO_VHR", "SPOTLIGHT"]),                                    # * latency
    "Naval Deployment": (10, 2, 24, 12, (60, 720), ["STRIPMAP"]), "Missile Launch": (8, 1, 12, 6, (5, 30), ["SPOTLIGHT", "EO_VHR"]),
    "Cable Cut": (4, 4, 24, 24, (30, 1440), ["STRIPMAP"]), "Oil Spill": (5, 8, 12, 12, (30, 360), ["STRIPMAP"]),
    "Port Disruption": (6, 1, 24, 24, (60, 720), ["SPOTLIGHT", "EO_VHR"])}                                         # *
TRIGGER_COUNTS = {"Earthquake": 45, "Volcano": 25, "Tsunami": 10, "Flood": 18, "Wildfire": 18, "Cyclone": 14,
                  "Military Escalation": 70, "Naval Deployment": 55, "Missile Launch": 60, "Cable Cut": 40,
                  "Oil Spill": 15, "Port Disruption": 30}
assert sum(TRIGGER_COUNTS.values()) == N_TRIG
EVENT_AREA_KM2 = {"Military Escalation": 1000, "Naval Deployment": 2000, "Missile Launch": 100,
                  "Cable Cut": 300, "Oil Spill": 500, "Port Disruption": 100}   # event TA size inside large AOI (assumed)

# ------------------------------------------------------------------ trigger <-> AOI type coherence
def trigger_profile(r):
    """{trigger: weight} that are plausible for this AOI. Empty dict = AOI never triggers."""
    cat, s = r.Category, str(r.Subcategory).lower()
    hz = str(r.Hazard_Context).lower() if pd.notna(r.Hazard_Context) else ""
    if cat == "Disaster Monitoring":
        if "tsunami" in hz or "tsunami" in s: return {"Tsunami": 0.6, "Earthquake": 0.4}
        if "seismic" in s: return {"Earthquake": 1.0}
        if "flood" in s: return {"Flood": 1.0}
        if "wildfire" in s: return {"Wildfire": 1.0}
        if "cyclone" in s or "hurricane" in s: return {"Cyclone": 1.0}
        if "volcanic" in s: return {"Volcano": 1.0}
        raise ValueError(f"unmapped disaster subcategory {r.Subcategory}")
    if cat == "Military":
        if "submarine" in s: return {"Naval Deployment": 0.5, "Missile Launch": 0.3, "Military Escalation": 0.2}
        if "naval aviation" in s: return {"Naval Deployment": 0.3, "Military Escalation": 0.5, "Missile Launch": 0.2}
        if "naval base" in s or "navy" in s: return {"Naval Deployment": 0.7, "Military Escalation": 0.3}
        if any(k in s for k in ("spaceport", "ballistic", "early warning")): return {"Missile Launch": 1.0}
        if any(k in s for k in ("air", "aviation", "bomber", "aerospace")): return {"Military Escalation": 0.6, "Missile Launch": 0.4}
        return {"Military Escalation": 1.0}                      # army, combined arms, task force, HQ
    if cat == "Intelligence":
        if "naval" in s: return {"Naval Deployment": 0.6, "Military Escalation": 0.4}
        if "island" in s or "reef" in s: return {"Naval Deployment": 0.5, "Military Escalation": 0.5}
        return {"Military Escalation": 0.6, "Missile Launch": 0.2, "Naval Deployment": 0.2}
    if cat == "Maritime":
        if "cable corridor" in s: return {"Cable Cut": 1.0}
        return {"Naval Deployment": 0.6, "Oil Spill": 0.4}
    if cat == "Telecom":
        return {"Cable Cut": 1.0}
    if cat == "Energy":
        if any(k in s for k in ("lng", "fsru")): return {"Port Disruption": 0.5}
        return {"Oil Spill": 0.8, "Port Disruption": 0.2}
    if cat == "Ports & Logistics":
        if "energy port" in s: return {"Oil Spill": 0.6, "Port Disruption": 0.4}
        return {"Port Disruption": 0.8, "Oil Spill": 0.2}
    if cat == "Arctic & High North":
        if "air base" in s: return {"Military Escalation": 0.6, "Missile Launch": 0.4}
        if "lng" in s: return {"Port Disruption": 0.5}
        if "logistics" in s: return {"Port Disruption": 0.8, "Oil Spill": 0.2}
        if "oil" in s: return {"Oil Spill": 0.8, "Port Disruption": 0.2}
        return {"Naval Deployment": 0.7, "Oil Spill": 0.3}       # operational areas, maritime regions, chokepoints
    raise ValueError(f"unmapped category {cat}")

profiles = {r.AOI_ID: trigger_profile(r) for r in aoi.itertuples()}
pools = {t: [(a, p[t]) for a, p in profiles.items() if t in p] for t in TRIGGER_COUNTS}
for t, pl in pools.items():
    assert pl, f"no AOI can host trigger {t}"

# ------------------------------------------------------------------ helpers
def iso(d): return d.strftime("%Y-%m-%dT%H:%M:%SZ")
def pick(opts, w):
    w = np.array(w, float); return opts[rng.choice(len(opts), p=w / w.sum())]
def rand_time(lo, hi):
    """front-loaded random time in [lo, hi]"""
    span = (hi - lo).total_seconds()
    if span <= 0: return lo
    u = 1 - (1 - rng.random()) ** (1 / SUB_SKEW)         # density ~ (1-u)^(SKEW-1)
    return lo + timedelta(seconds=int(u * span))
def tier(a):
    t = A.Priority_Tier[a]; return {"Tier 1": 0, "Tier 2": 1, "Tier 3": 2}.get(t, 1.5)
TIER_W = {0: 3, 1: 2, 2: 1, 1.5: 1}
def polar(a): return abs(A.Latitude_dd[a]) > 66          # January polar night -> SAR for targets

# ------------------------------------------------------------------ 1. planned
site_tas = [t for t in ta_rows if t["Monitoring_Mode"] == "Planned"]
ta_info = {t["TA_ID"]: t for t in ta_rows}
w = np.array([TIER_W[tier(t["AOI_ID"])] for t in site_tas], float)
ids = [t["TA_ID"] for t in site_tas]
assert len(ids) <= N_TARGET
planned_targets = ids + list(rng.choice(ids, size=N_TARGET - len(ids), p=w / w.sum()))
ca_ids = list(ca.CA_ID); ca_aoi = dict(zip(ca.CA_ID, ca.AOI_ID)); ca_area = dict(zip(ca.CA_ID, ca.Coverage_Area_km2))
wc = np.array([TIER_W[tier(ca_aoi[c])] * math.sqrt(ca_area[c]) for c in ca_ids])      # bigger CA a bit more often
planned_cover = ca_ids + list(rng.choice(ca_ids, size=N_COVER - len(ca_ids), p=wc / wc.sum()))

rows = []
for t in planned_targets: rows.append(dict(AR_Mode="Planned", Collection_Type="Target", Target_ID=t, AOI_ID=ta_info[t]["AOI_ID"]))
for c in planned_cover:   rows.append(dict(AR_Mode="Planned", Collection_Type="Coverage", Target_ID=c, AOI_ID=ca_aoi[c]))

TRIG_P1 = 340
quota = {"P1": 750 - TRIG_P1, "P2": 1350 - (N_TRIG - TRIG_P1), "P3": 600, "P4": 300}
score = np.array([tier(r["AOI_ID"]) for r in rows]) + rng.normal(0, 0.8, len(rows))
for idx, p in zip(np.argsort(score), ["P1"] * quota["P1"] + ["P2"] * quota["P2"] + ["P3"] * quota["P3"] + ["P4"] * quota["P4"]):
    rows[idx]["Priority"] = p

SLA = {"P1": 24, "P2": 48, "P3": 72, "P4": 168}
PLAN_INTERVAL = {"DAILY": 24, "EVERY_48H": 48, "TWICE_WEEKLY": 84, "WEEKLY": 168}
PLAN_REV = {"SINGLE_SHOT": (1, 1), "WEEKLY": (2, 4), "TWICE_WEEKLY": (3, 6), "EVERY_48H": (3, 8), "DAILY": (3, 7)}
TGT_PLAN_W = {"P1": {"DAILY": 12, "EVERY_48H": 22, "TWICE_WEEKLY": 22, "WEEKLY": 22, "SINGLE_SHOT": 22},
              "P2": {"EVERY_48H": 8, "TWICE_WEEKLY": 14, "WEEKLY": 28, "SINGLE_SHOT": 50},
              "P3": {"WEEKLY": 25, "SINGLE_SHOT": 75}, "P4": {"WEEKLY": 10, "SINGLE_SHOT": 90}}
COV_PLAN_W = {"SINGLE_SHOT": 85, "WEEKLY": 13, "TWICE_WEEKLY": 2}

for r in rows:
    p = r["Priority"]
    if r["Collection_Type"] == "Target":
        plans = TGT_PLAN_W[p]; r["Monitoring_Plan"] = pick(list(plans), list(plans.values()))
        r["Acquisition_Mode"] = (pick(["SPOTLIGHT", "STRIPMAP"], [70, 30]) if polar(r["AOI_ID"])
                                 else pick(["EO_VHR", "SPOTLIGHT", "STRIPMAP"], [62, 26, 12]))
        r["Scenes_Per_Revisit"] = TARGET_SPR[r["Acquisition_Mode"]]; r["Area"] = ta_info[r["Target_ID"]]["Target_Area_km2"]
    else:
        r["Monitoring_Plan"] = pick(list(COV_PLAN_W), list(COV_PLAN_W.values()))
        area = ca_area[r["Target_ID"]]
        ps = 0.6 if area < 40000 else 0.3 if area < 100000 else 0.1          # swath vs. size of the CA
        r["Acquisition_Mode"] = pick(["STRIPMAP", "SCANSAR"], [ps, 1 - ps])
        r["Scenes_Per_Revisit"] = COVER_SPR[r["Acquisition_Mode"]]; r["Area"] = area
    lo, hi = PLAN_REV[r["Monitoring_Plan"]]
    r["Planned_Revisits"] = int(rng.integers(lo, hi + 1)); r["Revisit_Interval_h"] = PLAN_INTERVAL.get(r["Monitoring_Plan"])
    r["SLA"] = SLA[p]; r["Trigger_Type"] = None; r["Event_Time"] = None; r["Latency"] = None

# ------------------------------------------------------------------ 2. triggered (type coherent with AOI)
trig_prio = ["P1"] * TRIG_P1 + ["P2"] * (N_TRIG - TRIG_P1); rng.shuffle(trig_prio)
event_ta_n = {}; ti = 0
for ttype, n in TRIGGER_COUNTS.items():
    nrev, nsc, interval, sla, lat, modes = TEMPLATES[ttype]
    names, wts = zip(*pools[ttype]); wts = np.array(wts, float)
    for _ in range(n):
        a = names[rng.choice(len(names), p=wts / wts.sum())]
        if A.Kind[a] == "coverage":                                   # event TA inside the large AOI
            event_ta_n[a] = event_ta_n.get(a, 0) + 1
            area = EVENT_AREA_KM2[ttype]; side = math.sqrt(area)
            r_ = A.loc[a]
            clat = rng.uniform(r_.Min_Lat_dd, r_.Max_Lat_dd); clon = rng.uniform(r_.Min_Lon_dd, r_.Max_Lon_dd)
            dlat = side / 111.195 / 2; dlon = side / (111.195 * max(math.cos(math.radians(clat)), 0.05)) / 2
            tid = f"TA-{a}-E{event_ta_n[a]:02d}"
            ta_rows.append(dict(TA_ID=tid, AOI_ID=a, TA_Type="EVENT", Monitoring_Mode="Triggered", Target_Area_km2=area,
                                Center_Lat=clat, Center_Lon=clon, Min_Lat=clat - dlat, Max_Lat=clat + dlat,
                                Min_Lon=clon - dlon, Max_Lon=clon + dlon,
                                Polygon_WKT=wkt(rect(clat - dlat, clat + dlat, clon - dlon, clon + dlon))))
            ta_info[tid] = ta_rows[-1]; mode = "STRIPMAP"
        else:
            tid = f"TA-{a}"; mode = modes[rng.integers(len(modes))]
            if mode == "EO_VHR" and polar(a): mode = "SPOTLIGHT"
        rows.append(dict(AR_Mode="Triggered", Collection_Type="Target", Target_ID=tid, AOI_ID=a, Priority=trig_prio[ti],
                         Monitoring_Plan="POST_EVENT_SERIES", Acquisition_Mode=mode, Scenes_Per_Revisit=nsc,
                         Planned_Revisits=nrev, Revisit_Interval_h=interval, SLA=sla, Area=ta_info[tid]["Target_Area_km2"],
                         Trigger_Type=ttype, Latency=int(rng.integers(lat[0], lat[1] + 1))))
        ti += 1

# ------------------------------------------------------------------ 3. calibrate to 18,000 scenes
def total(rs): return sum(r["Planned_Revisits"] * r["Scenes_Per_Revisit"] for r in rs)
pre = total(rows)
adj = [r for r in rows if r["AR_Mode"] == "Planned" and r["Collection_Type"] == "Target"
       and r["Monitoring_Plan"] != "SINGLE_SHOT" and r["Scenes_Per_Revisit"] == 1]
guard = 0
while total(rows) != TARGET_SCENES and guard < 400000:
    guard += 1
    r = adj[rng.integers(len(adj))]; lo, hi = PLAN_REV[r["Monitoring_Plan"]]; d = total(rows) - TARGET_SCENES
    if d > 0 and r["Planned_Revisits"] > lo: r["Planned_Revisits"] -= 1
    elif d < 0 and r["Planned_Revisits"] < hi: r["Planned_Revisits"] += 1
assert total(rows) == TARGET_SCENES, f"calibration failed: {total(rows)} (pre {pre})"

# ------------------------------------------------------------------ 4. timestamps (everything inside January)
for r in rows:
    n, nom, sla = r["Planned_Revisits"], r["Revisit_Interval_h"] or 0, r["SLA"]
    min_span = sla + (n - 1) * (min(nom, MIN_INTERVAL_H) if n > 1 else 0)
    latest = MONTH_END - timedelta(hours=min_span)
    if r["AR_Mode"] == "Triggered":
        sub = rand_time(MONTH_START + timedelta(minutes=r["Latency"]), latest)
        r["Event_Time"] = sub - timedelta(minutes=r["Latency"])
    elif rng.random() < PLAN_LOAD:                          # monthly plan loaded at the start of the month
        sub = MONTH_START + timedelta(seconds=int(rng.uniform(0, 6 * 3600)))
    else:
        sub = rand_time(MONTH_START, latest)
    sub = sub.replace(microsecond=0)
    avail = (MONTH_END - sub).total_seconds() / 3600
    eff = nom if n == 1 or sla + (n - 1) * nom <= avail else (avail - sla) / (n - 1)
    r["Sub"], r["Eff"] = sub, round(eff, 2)
    r["Win_Start"], r["Win_End"] = sub, sub + timedelta(hours=sla + (n - 1) * eff)
rows.sort(key=lambda r: (r["Sub"], r["Target_ID"]))
for i, r in enumerate(rows, 1): r["AR_ID"] = f"AR-{i:06d}"

# ------------------------------------------------------------------ 5. AR catalog
cat = []
for r in rows:
    sensor, gsd, _ = SENSOR[r["Acquisition_Mode"]]; cov = r["Collection_Type"] == "Coverage"; trig = r["AR_Mode"] == "Triggered"
    cc = {"P1": 10, "P2": 20, "P3": 30, "P4": 30}[r["Priority"]] if sensor == "EO" else None
    cat.append({"AR_ID": r["AR_ID"], "AOI_ID": r["AOI_ID"], "AOI_Name": A.AOI_Name[r["AOI_ID"]],
                "AOI_Category": A.Category[r["AOI_ID"]], "AOI_Subcategory": A.Subcategory[r["AOI_ID"]],
                "Target_ID": r["Target_ID"], "Collection_Type": r["Collection_Type"],
                "TA_ID": None if cov else r["Target_ID"], "CA_ID": r["Target_ID"] if cov else None,
                "AR_Mode": r["AR_Mode"], "Trigger_Type": r["Trigger_Type"],
                "Event_Time_UTC": iso(r["Event_Time"]) if trig else None, "Submission_Time_UTC": iso(r["Sub"]),
                "Submission_Latency_Min": r["Latency"] if trig else None, "Priority": r["Priority"],
                "Sensor_Type": sensor, "Acquisition_Mode": r["Acquisition_Mode"], "Required_GSD_m": gsd,
                "Max_Cloud_Cover_pct": cc, "Acq_Window_Start_UTC": iso(r["Win_Start"]), "Acq_Window_End_UTC": iso(r["Win_End"]),
                "Requested_Response_Time_h": r["SLA"], "Recurrent_Monitoring": "N" if r["Monitoring_Plan"] == "SINGLE_SHOT" else "Y",
                "Monitoring_Plan": r["Monitoring_Plan"], "Revisit_Interval_h": r["Revisit_Interval_h"],
                "Effective_Revisit_Interval_h": r["Eff"] if r["Planned_Revisits"] > 1 else None,
                "Planned_Revisits": r["Planned_Revisits"], "Expected_Scenes_Per_Revisit": r["Scenes_Per_Revisit"],
                "Expected_Total_Scenes": r["Planned_Revisits"] * r["Scenes_Per_Revisit"], "Expected_Coverage_km2": r["Area"],
                "Status": "Open" if trig else "Scheduled", "Collection_Status": "Pending" if trig else "Planned"})
cat = pd.DataFrame(cat)
for c in ("Revisit_Interval_h", "Submission_Latency_Min", "Max_Cloud_Cover_pct"): cat[c] = cat[c].astype("Int64")
cat.to_csv(f"{OUT}/AR_Catalog_UDM384_202701.csv", index=False)
pd.DataFrame(ta_rows).to_csv(f"{OUT}/Target_Areas_UDM384.csv", index=False)
ca.to_csv(f"{OUT}/Coverage_Areas_UDM384.csv", index=False)

# ------------------------------------------------------------------ 6. scene production
P_OK_EO = {10: 0.70, 20: 0.80, 30: 0.88}; scenes = []; sid = 0
for r in rows:
    sensor, gsd, foot = SENSOR[r["Acquisition_Mode"]]
    cc = {"P1": 10, "P2": 20, "P3": 30, "P4": 30}[r["Priority"]]; p_ok = P_OK_EO[cc] if sensor == "EO" else 0.97
    first = r["Win_Start"] + timedelta(hours=float(rng.uniform(0.05, 0.9)) * min(r["SLA"], 48))
    for k in range(r["Planned_Revisits"]):
        t0 = first + timedelta(hours=k * (r["Eff"] if r["Planned_Revisits"] > 1 else 0))
        for s in range(r["Scenes_Per_Revisit"]):
            sid += 1
            scenes.append((f"SC-{sid:07d}", r["AR_ID"], r["AOI_ID"], A.Category[r["AOI_ID"]], r["Target_ID"], r["Collection_Type"],
                           r["AR_Mode"], r["Trigger_Type"], r["Priority"], sensor, r["Acquisition_Mode"], gsd, foot, k + 1, s + 1,
                           iso(t0 + timedelta(minutes=s)), "Acquired" if rng.random() < p_ok else "Failed"))
sc = pd.DataFrame(scenes, columns=["Scene_ID", "AR_ID", "AOI_ID", "AOI_Category", "Target_ID", "Collection_Type", "AR_Mode",
                                   "Trigger_Type", "Priority", "Sensor_Type", "Acquisition_Mode", "GSD_m", "Nominal_Scene_km2",
                                   "Revisit_No", "Scene_No", "Planned_Acq_Time_UTC", "Simulated_Outcome"])
sc.to_csv(f"{OUT}/Scene_Production_UDM384_202701.csv", index=False)
daily = pd.to_datetime(sc.Planned_Acq_Time_UTC).dt.day.value_counts().sort_index()
print(f"AOI used: {len(aoi)} ({'eligible only' if args.eligible_only else 'all'}) | TA {len(ta_rows)} | CA {len(ca)}")
print(f"pre-calibration scenes: {pre} -> {len(sc)} | AR {len(cat)}")
print(f"scenes/day: day1={daily.iloc[0]} min={daily.min()} max={daily.max()} mean={daily.mean():.0f}; "
      f"compressed ARs: {(cat.Effective_Revisit_Interval_h.notna() & (cat.Effective_Revisit_Interval_h < cat.Revisit_Interval_h)).sum()}")
