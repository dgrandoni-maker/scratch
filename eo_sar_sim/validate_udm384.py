#!/usr/bin/env python3
"""Validation of the UDM-384 simulation. Usage: python3 -I validate_udm384.py <AOI_Master_UDM_384.csv> <output_dir>
The trigger/AOI coherence table below is written independently from the generator's trigger_profile()."""
import sys
import pandas as pd

AOI_CSV, O = sys.argv[1], sys.argv[2]
aoi = pd.read_csv(AOI_CSV).set_index("AOI_ID")
ar = pd.read_csv(f"{O}/AR_Catalog_UDM384_202701.csv"); sc = pd.read_csv(f"{O}/Scene_Production_UDM384_202701.csv")
ta = pd.read_csv(f"{O}/Target_Areas_UDM384.csv"); ca = pd.read_csv(f"{O}/Coverage_Areas_UDM384.csv")
res = []
def chk(name, ok, detail=""): res.append((name, bool(ok), detail))

tr = ar[ar.AR_Mode == "Triggered"]; pl = ar[ar.AR_Mode == "Planned"]
cat_of = lambda s: s.map(aoi.Category); sub_of = lambda s: s.map(aoi.Subcategory).str.lower()

# --- structure and mix
chk("3000 AR", len(ar) == 3000); chk("AR_ID unici", ar.AR_ID.is_unique)
chk("Planned Target 2200 / Coverage 400 / Triggered 400",
    ((pl.Collection_Type == "Target").sum(), (pl.Collection_Type == "Coverage").sum(), len(tr)) == (2200, 400, 400))
chk("Priorita' 750/1350/600/300", ar.Priority.value_counts().sort_index().tolist() == [750, 1350, 600, 300])
chk("Scene totali = 18000 (AR e file scene)", ar.Expected_Total_Scenes.sum() == 18000 and len(sc) == 18000)
chk("Scene per AR = Expected_Total", (sc.groupby("AR_ID").size().reindex(ar.AR_ID).values == ar.Expected_Total_Scenes.values).all())
chk("Scene_ID unici", sc.Scene_ID.is_unique)
# --- framework rules
chk("R1/R5 Coverage solo Stripmap/ScanSAR", ar[ar.Collection_Type == "Coverage"].Acquisition_Mode.isin(["STRIPMAP", "SCANSAR"]).all())
chk("R6 Target solo EO/Spotlight/Stripmap", ar[ar.Collection_Type == "Target"].Acquisition_Mode.isin(["EO_VHR", "SPOTLIGHT", "STRIPMAP"]).all())
chk("R2 Triggered con Event_Time", tr.Event_Time_UTC.notna().all())
chk("R3 Planned senza Trigger_Type/Event_Time", pl[["Trigger_Type", "Event_Time_UTC"]].isna().all().all())
chk("R4 Total = Revisits x Scenes/Revisit", (ar.Planned_Revisits * ar.Expected_Scenes_Per_Revisit == ar.Expected_Total_Scenes).all())
chk("R7 AOI_Name valorizzato e coerente", ar.AOI_Name.notna().all() and (ar.AOI_Name == ar.AOI_ID.map(aoi.AOI_Name)).all())
ts = [c for c in ar.columns if c.endswith("_UTC")]
chk("R8 timestamp ISO-8601 UTC", all(pd.to_datetime(ar[c].dropna(), format="%Y-%m-%dT%H:%M:%SZ", errors="coerce").notna().all() for c in ts))
# --- geography: TA / CA
t = ar[ar.Collection_Type == "Target"]; v = ar[ar.Collection_Type == "Coverage"]
chk("Target: TA esistente, CA vuoto", t.TA_ID.isin(ta.TA_ID).all() and t.CA_ID.isna().all() and (t.Target_ID == t.TA_ID).all())
chk("Coverage: CA esistente, TA vuoto", v.CA_ID.isin(ca.CA_ID).all() and v.TA_ID.isna().all() and (v.Target_ID == v.CA_ID).all())
chk("AOI coerente con TA/CA", (t.AOI_ID == t.TA_ID.map(ta.set_index("TA_ID").AOI_ID)).all() and (v.AOI_ID == v.CA_ID.map(ca.set_index("CA_ID").AOI_ID)).all())
chk("Tutti i CA usati", v.CA_ID.nunique() == len(ca), f"{v.CA_ID.nunique()}/{len(ca)}")
chk("Tutti i TA 'Planned' usati", set(ta[ta.Monitoring_Mode == "Planned"].TA_ID) <= set(pl.TA_ID.dropna()))
chk("Planned solo su AOI sito/coverage (mai disaster)", not (cat_of(pl.AOI_ID) == "Disaster Monitoring").any())
chk("Somma area CA = area AOI", ca.groupby("AOI_ID").Coverage_Area_km2.sum().sub(aoi.AOI_Area_km2.reindex(ca.AOI_ID.unique())).abs().div(aoi.AOI_Area_km2.reindex(ca.AOI_ID.unique())).max() < 0.001)
chk("Coverage solo su AOI > 1000 km2", (v.AOI_ID.map(aoi.AOI_Area_km2) > 1000).all())
# --- trigger <-> AOI coherence (independent table)
NAT = {"Earthquake": ("seismic",), "Tsunami": ("seismic",), "Flood": ("flood",), "Wildfire": ("wildfire",), "Cyclone": ("cyclone", "hurricane"), "Volcano": ("volcanic",)}
bad = []
for r in tr.itertuples():
    c, s = aoi.Category[r.AOI_ID], str(aoi.Subcategory[r.AOI_ID]).lower(); tt = r.Trigger_Type
    if tt in NAT:
        ok = c == "Disaster Monitoring" and any(k in s for k in NAT[tt])
    else:
        ok = c != "Disaster Monitoring"
        if tt == "Cable Cut": ok &= c == "Telecom" or "cable corridor" in s
        elif tt == "Oil Spill": ok &= c in ("Energy", "Ports & Logistics", "Maritime", "Arctic & High North") and "lng" not in s
        elif tt == "Port Disruption": ok &= c in ("Ports & Logistics", "Energy", "Arctic & High North") and "operational area" not in s
        elif tt == "Naval Deployment": ok &= c in ("Military", "Intelligence", "Maritime", "Arctic & High North") and (c != "Military" or any(k in s for k in ("naval", "navy", "submarine")))
        elif tt in ("Military Escalation", "Missile Launch"): ok &= c in ("Military", "Intelligence", "Arctic & High North")
    if not ok: bad.append((r.AR_ID, tt, aoi.AOI_Name[r.AOI_ID], c, s))
chk("Trigger coerente con tipo di AOI", not bad, bad[:3])
chk("Incendi solo su Wildfire Risk Area", sub_of(tr[tr.Trigger_Type == "Wildfire"].AOI_ID).str.contains("wildfire").all())
chk("Military Escalation/Missile Launch mai su disaster/porti/energia/telecom", not cat_of(tr[tr.Trigger_Type.isin(["Military Escalation", "Missile Launch"])].AOI_ID).isin(["Disaster Monitoring", "Ports & Logistics", "Energy", "Telecom"]).any())
chk("Cable Cut solo Telecom", cat_of(tr[tr.Trigger_Type == "Cable Cut"].AOI_ID).eq("Telecom").mean() == 1 or sub_of(tr[tr.Trigger_Type == "Cable Cut"].AOI_ID).str.contains("cable").all())
# --- triggered timing and templates
lat = {"Earthquake": (15, 60), "Flood": (60, 360), "Wildfire": (10, 120), "Cyclone": (360, 1440), "Missile Launch": (5, 30), "Naval Deployment": (60, 720), "Cable Cut": (30, 1440), "Oil Spill": (30, 360)}
chk("Latenze nei range del framework", all(tr[tr.Trigger_Type == k].Submission_Latency_Min.between(*r).all() for k, r in lat.items()))
chk("Latency = Submission - Event", ((pd.to_datetime(tr.Submission_Time_UTC) - pd.to_datetime(tr.Event_Time_UTC)).dt.total_seconds() / 60 == tr.Submission_Latency_Min).all())
tpl = {"Earthquake": (6, 2), "Flood": (4, 12), "Wildfire": (8, 6), "Cyclone": (4, 12), "Volcano": (6, 2), "Military Escalation": (12, 1), "Naval Deployment": (10, 2), "Missile Launch": (8, 1), "Cable Cut": (4, 4), "Oil Spill": (5, 8)}
chk("Template eventi rispettati", all(((tr[tr.Trigger_Type == k].Planned_Revisits == a) & (tr[tr.Trigger_Type == k].Expected_Scenes_Per_Revisit == b)).all() for k, (a, b) in tpl.items()))
chk("Event_Time dentro gennaio", pd.to_datetime(tr.Event_Time_UTC).between("2027-01-01", "2027-01-31 23:59:59").all())
# --- time
mm = sc.merge(ar[["AR_ID", "Acq_Window_Start_UTC", "Acq_Window_End_UTC"]], on="AR_ID"); pt = pd.to_datetime(mm.Planned_Acq_Time_UTC)
chk("Scene in gennaio", pt.between("2027-01-01", "2027-01-31 23:59:59").all())
chk("Scene dentro la finestra dell'AR", ((pt >= pd.to_datetime(mm.Acq_Window_Start_UTC)) & (pt <= pd.to_datetime(mm.Acq_Window_End_UTC))).all())
chk("Finestre AR dentro gennaio", pd.to_datetime(ar.Acq_Window_End_UTC).le("2027-01-31 23:59:59").all())
chk("Nessun EO sopra 66 gradi di latitudine (notte polare)", not (ar[ar.Collection_Type == "Target"].pipe(lambda d: (d.AOI_ID.map(aoi.Latitude_dd).abs() > 66) & (d.Sensor_Type == "EO"))).any())
daily = pd.to_datetime(sc.Planned_Acq_Time_UTC).dt.day.value_counts().sort_index()
chk("Nessuna rampa iniziale (giorno 1 >= 75% media; min giorno >= 60% media)", daily.iloc[0] >= 0.75 * daily.mean() and daily.min() >= 0.6 * daily.mean(),
    f"day1={daily.iloc[0]} min={daily.min()} max={daily.max()} mean={daily.mean():.0f}")
for n, ok, d in res: print(("PASS " if ok else "FAIL ") + n + (f"  [{d}]" if d != "" else ""))
print("\nFAILS:", sum(not r[1] for r in res))
print("\nTrigger x categoria AOI:\n", pd.crosstab(tr.Trigger_Type, tr.AOI_Category).to_string())
