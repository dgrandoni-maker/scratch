#!/usr/bin/env python3
"""Validate a v2 simulation run. Usage: python3 -I validate_sim.py <AOI_Master_UDM_384.csv> <output_dir>
Thresholds are read from <output_dir>/config_used (the configuration the run used). The trigger/AOI coherence table
is written here independently of events.aoi_rules."""
import json, os, sys
import pandas as pd
import yaml
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from simulator.paths import resolve

AOI_CSV, O = sys.argv[1], sys.argv[2]
cfg = {n: yaml.safe_load(open(f"{O}/config_used/{n}.yaml", encoding="utf-8")) for n in
       ("calendar", "sensors", "coverage", "tipcue", "events", "planning", "budget")}
import os as _os
sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
_op = f"{O}/config_used/orbit.yaml"; cfg["orbit"] = yaml.safe_load(open(_op, encoding="utf-8")) if _os.path.exists(_op) else None
summ = json.load(open(f"{O}/Run_Summary.json"))
aoi = pd.read_csv(AOI_CSV).set_index("AOI_ID")
ar = pd.read_csv(f"{O}/AR_Catalog.csv"); sc = pd.read_csv(f"{O}/Scene_Production.csv")
ta = pd.read_csv(f"{O}/Target_Areas.csv"); ca = pd.read_csv(f"{O}/Coverage_Areas.csv")
res = []
def chk(name, ok, detail=""): res.append((name, bool(ok), detail))
T = lambda s: pd.to_datetime(s, format="%Y-%m-%dT%H:%M:%SZ")
for c in [c for c in ar.columns if c.endswith("_UTC")]: ar[c + "_t"] = T(ar[c])
sc["t"] = T(sc.Planned_Acq_Time_UTC)
M0, M1 = pd.Timestamp(summ["month"]["start"]), pd.Timestamp(summ["month"]["end_exclusive"])
P0, P1 = pd.Timestamp(summ["simulated_period"]["start"]), pd.Timestamp(summ["simulated_period"]["end"])
cue_name = cfg["tipcue"]["trigger_name"]
tr = ar[ar.AR_Mode == "Triggered"]; pl = ar[ar.AR_Mode == "Planned"]
ev = ar[ar.AR_Class == "EVENT"]; cue = ar[ar.AR_Class == "CUE"]; cov = ar[ar.AR_Class == "PLANNED_COVERAGE"]; pt = ar[ar.AR_Class == "PLANNED_TARGET"]
ok_win = lambda a, b, tol=0.02: (a - b).abs() <= tol

# ---- structure, framework rules
chk("AR_ID e Scene_ID unici", ar.AR_ID.is_unique and sc.Scene_ID.is_unique)
chk("Classi AR: planned = target/coverage, triggered = evento/cue", set(pl.AR_Class) <= {"PLANNED_TARGET", "PLANNED_COVERAGE"} and set(tr.AR_Class) <= {"EVENT", "CUE"})
chk("R1/R5 Coverage solo Stripmap/ScanSAR", ar[ar.Collection_Type == "Coverage"].Acquisition_Mode.isin(cfg["sensors"]["coverage_allowed_modes"]).all())
chk("R6 Target solo EO/Spotlight/Stripmap", ar[ar.Collection_Type == "Target"].Acquisition_Mode.isin(cfg["sensors"]["target_allowed_modes"]).all())
chk("R2 Triggered con Event_Time", tr.Event_Time_UTC.notna().all())
chk("R3 Planned senza Trigger_Type/Event_Time", pl[["Trigger_Type", "Event_Time_UTC"]].isna().all().all())
chk("R4 Total = Revisits x Scenes/Revisit", (ar.Planned_Revisits * ar.Expected_Scenes_Per_Revisit == ar.Expected_Total_Scenes).all())
chk("Scene per AR = Expected_Total", (sc.groupby("AR_ID").size().reindex(ar.AR_ID).values == ar.Expected_Total_Scenes.values).all())
chk("R7 AOI_Name valorizzato e coerente", ar.AOI_Name.notna().all() and (ar.AOI_Name == ar.AOI_ID.map(aoi.AOI_Name)).all())
chk("R8 timestamp ISO-8601 UTC", all(ar[c + "_t"].notna().all() if ar[c].notna().all() else True for c in [c for c in ar.columns if c.endswith("_UTC")]) and sc.t.notna().all())
t_ = ar[ar.Collection_Type == "Target"]; v_ = ar[ar.Collection_Type == "Coverage"]
chk("Target -> TA esistente, Coverage -> CA esistente", t_.TA_ID.isin(ta.TA_ID).all() and t_.CA_ID.isna().all() and v_.CA_ID.isin(ca.CA_ID).all() and v_.TA_ID.isna().all())
chk("AOI coerente con TA/CA", (t_.AOI_ID == t_.TA_ID.map(ta.set_index("TA_ID").AOI_ID)).all() and (v_.AOI_ID == v_.CA_ID.map(ca.set_index("CA_ID").AOI_ID)).all())
chk("Planned solo su AOI non disaster", not (pl.AOI_Category == "Disaster Monitoring").any())
# ---- calendar, buffers, tolerance
chk("Margini pre/post mese entro gli intervalli del calendario", cfg["calendar"]["warmup_days"][0] <= summ["simulated_period"]["warmup_days"] <= cfg["calendar"]["warmup_days"][1]
    and cfg["calendar"]["cooldown_days"][0] <= summ["simulated_period"]["cooldown_days"] <= cfg["calendar"]["cooldown_days"][1],
    f"warmup {summ['simulated_period']['warmup_days']} d, cooldown {summ['simulated_period']['cooldown_days']} d")
chk("Nessuna richiesta prima dell'inizio del periodo; le serie planned (recuperi esclusi) partono entro la fine", (ar.Submission_Time_UTC_t >= P0).all()
    and (ar[ar.AR_Class.isin(["PLANNED_TARGET", "PLANNED_COVERAGE"]) & (ar.Series_Seq == 1) & (ar.Monitoring_Plan != "COVERAGE_RECOVERY")].Submission_Time_UTC_t <= P1).all())
chk("Flag In_Month_Catalog / In_Month coerenti con gli orari", (ar.In_Month_Catalog == ar.Submission_Time_UTC_t.between(M0, M1, inclusive="left")).all()
    and (sc.In_Month == sc.t.between(M0, M1, inclusive="left")).all())
n_m = int(sc.In_Month.sum()); tgt, tol = cfg["budget"]["scene_target"], cfg["budget"]["tolerance"]
chk(f"Scene del mese entro {int(tol * 100)}% dell'obiettivo", abs(n_m - tgt) <= tol * tgt, f"{n_m} scene, obiettivo {tgt} ({100 * (n_m - tgt) / tgt:+.1f}%)")
chk("Ci sono AR e scene sia prima che dopo il mese (margini usati)", (ar.Submission_Time_UTC_t < M0).any() and (sc.t >= M1).any())
daily = sc[sc.In_Month].t.dt.day.value_counts().sort_index()
chk("Nessuna rampa iniziale (giorno 1 >= 60% della media, min >= 55%)", daily.iloc[0] >= 0.60 * daily.mean() and daily.min() >= 0.55 * daily.mean(),
    f"scene/giorno: giorno1={daily.iloc[0]} min={daily.min()} media={daily.mean():.0f} max={daily.max()}")
# ---- windows
chk("Scene dentro la finestra dell'AR", (lambda m: ((m.t >= m.Acq_Window_Start_UTC_t) & (m.t <= m.Acq_Window_End_UTC_t)).all())(sc.merge(ar[["AR_ID", "Acq_Window_Start_UTC_t", "Acq_Window_End_UTC_t"]], on="AR_ID")))
wh = (ar.Acq_Window_End_UTC_t - ar.Acq_Window_Start_UTC_t).dt.total_seconds() / 3600
chk("Acq_Window_Hours coerente con le date", ok_win(wh, ar.Acq_Window_Hours, 0.02).all())
chk("Triggered: finestra inizia alla sottomissione", (tr.Acq_Window_Start_UTC == tr.Submission_Time_UTC).all())
whT = wh[ar.AR_Mode == "Triggered"]
chk("Triggered: finestra tra 6 e 24 h", whT.between(6 - 0.02, 24 + 0.02).all(), f"min {whT.min():.1f} h, max {whT.max():.1f} h")
short = (whT <= 8.02).mean()
chk("Triggered: una parte minoritaria ma presente con finestra 6-8 h", 0.02 <= short <= 0.40, f"{100 * short:.1f}% delle triggered")
chk("Planned: finestra inizia dopo la sottomissione", (pl.Acq_Window_Start_UTC_t >= pl.Submission_Time_UTC_t).all())
plans, ss = cfg["planning"]["monitoring_plans"], cfg["planning"]["single_shot_window_h"]
wpc = cfg["planning"]["window_profiles"]; PROF = None
if wpc["enabled"]:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from simulator.inputs import load_profiles
    _cp = f"{O}/config_used/Acquisition_Window_Profiles.csv"
    PROF = load_profiles(_cp if os.path.exists(_cp) else resolve(wpc["file"]))      # the copy the run used
bad = []
for r in pt.itertuples():
    pdef = plans[r.Monitoring_Plan]; w = (r.Acq_Window_End_UTC_t - r.Acq_Window_Start_UTC_t).total_seconds() / 3600
    iv, n1 = pdef["interval_h"], r.Planned_Revisits == 1 and r.Series_Len == 1
    if PROF is None:
        lo = hi = ss["EO" if r.Sensor_Type == "EO" else "SAR"][r.Priority] if n1 else (iv if r.Series_Len > 1 else r.Planned_Revisits * iv)
    else:
        sub = aoi.Subcategory.get(r.AOI_ID); sub = sub if isinstance(sub, str) else ""
        t = PROF.get((r.AOI_Category, sub)) or (PROF.get((r.AOI_Category, None)) if wpc["fallback"] == "category_median" else None)
        if t is None: t = (ss["EO" if r.Sensor_Type == "EO" else "SAR"][r.Priority],) * 3
        if n1: lo, hi = t[0], t[2]
        elif r.Series_Len > 1: lo, hi = min(t[0], iv), min(t[2], iv)
        else: lo, hi = t[0] + (r.Planned_Revisits - 1) * iv, t[2] + (r.Planned_Revisits - 1) * iv
    if not (lo - 0.02 <= w <= hi + 0.02): bad.append((r.AR_ID, r.Monitoring_Plan, round(w, 2), (lo, hi)))
chk("Planned target: finestra entro i limiti del profilo (o della tabella) per piano/ripetizioni", not bad, bad[:3])
sp = pt[pt.Series_Len > 1]
chk("Serie 'split': AR di 1 revisit, Series_Seq 1..N completi", (sp.Planned_Revisits == 1).all() and (sp.groupby("Series_ID").Series_Seq.apply(lambda s: sorted(s) == list(range(1, len(s) + 1))).all()) and (sp.groupby("Series_ID").size() == sp.groupby("Series_ID").Series_Len.first()).all())
# ---- coverage
cc = ca.set_index("CA_ID")
REC = "COVERAGE_RECOVERY"; cov_pass = cov[cov.Monitoring_Plan != REC]; cov_rec = cov[cov.Monitoring_Plan == REC]
chk("Coverage: scene per passaggio e modo come da CA", (cov_pass.Expected_Scenes_Per_Revisit == cov_pass.CA_ID.map(cc.Scenes_Per_Pass)).all() and (cov.Acquisition_Mode == cov.CA_ID.map(cc.Coverage_Mode)).all() and (cov.Planned_Revisits == 1).all())
cvc = cfg["coverage"]
chk("Coverage: stripmap solo se CA piccolo (<= soglia scene)", (cc[cc.Coverage_Mode == "STRIPMAP"].Coverage_Area_km2 / (cfg["sensors"]["modes"]["STRIPMAP"]["scene_km2"] * (1 - cvc["overlap_fraction"]))).le(cvc["stripmap_max_scenes"] + 1e-9).all())
chk("Coverage: finestra tra min e max (min dei recuperi: coverage.recovery.tight_min_window_h)", wh[cov_pass.index].between(cvc["min_window_h"] - 0.02, cvc["max_window_h"] + 0.02).all() and (wh[cov_rec.index].between(cvc["recovery"]["tight_min_window_h"] - 0.02, cvc["max_window_h"] + 0.02).all() if len(cov_rec) else True))
cs = sc[sc.AR_Class == "PLANNED_COVERAGE"].merge(cc[["Min_Lat", "Max_Lat", "Min_Lon", "Max_Lon"]], left_on=sc[sc.AR_Class == "PLANNED_COVERAGE"].Target_ID, right_index=True, suffixes=("", "_ca"))
chk("Scene coverage dentro il CA", ((cs.Scene_Min_Lat >= cs.Min_Lat - 1e-6) & (cs.Scene_Max_Lat <= cs.Max_Lat + 1e-6) & (cs.Scene_Min_Lon >= cs.Min_Lon - 1e-6) & (cs.Scene_Max_Lon <= cs.Max_Lon + 1e-6)).all())
per_ca = cov_pass.groupby("CA_ID").size().reindex(cc.index, fill_value=0)
chk("Coverage ripetuta piu' volte: passaggi medi per CA nel periodo simulato > 1", per_ca.mean() > 1, f"{per_ca.mean():.2f} passaggi/CA (periodo di {(P1 - P0).days} giorni)")
# ---- completezza della copertura: ogni CA ha almeno una copertura completa entro la fine del periodo (anche nei margini del mese)
if cfg["coverage"]["recovery"]["enabled"]:
    PH = P1 + pd.Timedelta(hours=cfg["coverage"]["recovery"]["grace_h"])
    arx = ar.set_index("AR_ID"); cvs = sc[sc.AR_Class == "PLANNED_COVERAGE"].copy()
    cvs["cell"] = cvs[["Scene_Min_Lat", "Scene_Max_Lat", "Scene_Min_Lon", "Scene_Max_Lon"]].round(5).astype(str).agg("|".join, axis=1)
    def root(a):
        while arx.at[a, "Monitoring_Plan"] == REC: a = arx.at[a, "Parent_AR_ID"]
        return a
    cvs["root"] = cvs.AR_ID.map({a: root(a) for a in cvs.AR_ID.unique()})
    cells = cvs[cvs.AR_ID.isin(cov_pass.AR_ID)].groupby("root").cell.apply(set)
    got = cvs[(cvs.Simulated_Outcome == "Acquired") & (cvs.t <= PH)].groupby("root").cell.apply(set)
    full = [r for r in cells.index if r in got.index and got[r] >= cells[r]]
    full_ca = pd.Series(full).map(arx.CA_ID).nunique() if full else 0
    chk("Ogni CA ha almeno una copertura completa (tutte le celle acquisite) entro la fine del periodo + margine di recupero (coverage.recovery.grace_h)", full_ca == len(cc), f"{full_ca}/{len(cc)} CA")
    rp = cov_rec.merge(ar[["AR_ID", "CA_ID", "Acq_Window_End_UTC_t", "Priority"]], left_on="Parent_AR_ID", right_on="AR_ID", suffixes=("", "_p"))
    chk("Recupero: parent nello stesso CA, inviato dopo la chiusura del parent, stessa priorita', finestra entro periodo + margine",
        len(rp) == len(cov_rec) and (rp.CA_ID == rp.CA_ID_p).all() and (rp.Submission_Time_UTC_t > rp.Acq_Window_End_UTC_t_p).all() and (rp.Priority == rp.Priority_p).all() and (cov_rec.Acq_Window_End_UTC_t <= PH).all(), f"{len(cov_rec)} AR di recupero")
    rs = sc[sc.AR_ID.isin(cov_rec.AR_ID)].merge(ar[["AR_ID", "Parent_AR_ID"]], on="AR_ID")
    mm = rs.merge(sc[["AR_ID", "Scene_Min_Lat", "Scene_Max_Lat", "Scene_Min_Lon", "Scene_Max_Lon", "Simulated_Outcome", "t"]].rename(columns={"AR_ID": "Parent_AR_ID", "Simulated_Outcome": "po", "t": "pt"}),
                  on=["Parent_AR_ID", "Scene_Min_Lat", "Scene_Max_Lat", "Scene_Min_Lon", "Scene_Max_Lon"])
    chk("Recupero: ogni scena di recupero ricopre una cella mancata (non acquisita o oltre il periodo) del parent", len(mm) == len(rs) and ((mm.po != "Acquired") | (mm.pt > PH)).all())
# ---- tip & cue
low = sc[(sc.AR_Class == "PLANNED_COVERAGE") & sc.Acquisition_Mode.isin(cfg["tipcue"]["source_modes"])]
acq_low = low[low.Simulated_Outcome == "Acquired"]
chk("Cue: trigger_name e Collection_Type Target", (cue.Trigger_Type == cue_name).all() and (cue.Collection_Type == "Target").all() and cue.Acquisition_Mode.isin(cfg["tipcue"]["modes"]["default"]).all())
pa = cue.merge(ar[["AR_ID", "AR_Class", "Priority"]], left_on="Parent_AR_ID", right_on="AR_ID", suffixes=("", "_p"))
ps = cue.merge(sc[["Scene_ID", "AR_ID", "t", "Acquisition_Mode", "Simulated_Outcome", "Scene_Min_Lat", "Scene_Max_Lat", "Scene_Min_Lon", "Scene_Max_Lon"]], left_on="Parent_Scene_ID", right_on="Scene_ID", suffixes=("", "_s"))
chk("Cue: AR e scena madre esistono, la scena e' del parent coverage", len(pa) == len(cue) == len(ps) and (pa.AR_Class_p == "PLANNED_COVERAGE").all() and (ps.AR_ID_s == ps.Parent_AR_ID).all())
chk("Cue: scena madre acquisita e a bassa risoluzione", (ps.Simulated_Outcome == "Acquired").all() and ps.Acquisition_Mode_s.isin(cfg["tipcue"]["source_modes"]).all())
chk("Cue: Event_Time = orario scena madre", (ps.Event_Time_UTC_t == ps.t).all())
lat = (ps.Submission_Time_UTC_t - ps.t).dt.total_seconds() / 60; lo_, hi_ = cfg["tipcue"]["detection_latency_min"]
chk("Cue: latenza di rilevamento nel range", lat.between(lo_ - 0.02, hi_ + 0.02).all(), f"{lat.min():.1f}-{lat.max():.1f} min")
cta = ta.set_index("TA_ID"); cc_ = cta.loc[ps.TA_ID]
chk("Cue: il TA cade dentro la scena madre", ((cc_.Center_Lat.values >= ps.Scene_Min_Lat) & (cc_.Center_Lat.values <= ps.Scene_Max_Lat) & (cc_.Center_Lon.values >= ps.Scene_Min_Lon) & (cc_.Center_Lon.values <= ps.Scene_Max_Lon)).all())
chk("Cue: priorita' ereditata dalla coverage", (pa.Priority == pa.Priority_p).all())
ratio = len(cue) / len(acq_low)
chk("Cue: ~50% delle scene a bassa risoluzione acquisite", 0.40 <= ratio <= 0.60, f"{100 * ratio:.1f}% ({len(cue)} cue su {len(acq_low)} scene acquisite)")
chk("Nessun cue da cue o da altri tipi di AR", set(cue.Parent_AR_ID.map(ar.set_index("AR_ID").AR_Class)) == {"PLANNED_COVERAGE"})
# ---- event chains and trigger coherence
lat_rng = {k: v["latency_min"] for k, v in cfg["events"]["triggers"].items()}
first = ev[ev.Series_Seq == 1]
chk("Eventi: latenza della prima AR nei range", all(first[first.Trigger_Type == k].Submission_Latency_Min.between(*r).all() for k, r in lat_rng.items()))
chk("Eventi: serie complete (Series_Seq 1..N) con stesso trigger/AOI/TA", ev.groupby("Series_ID").apply(lambda g: sorted(g.Series_Seq) == list(range(1, len(g) + 1)) and g.Trigger_Type.nunique() == 1 and g.TA_ID.nunique() == 1 and (g.Series_Len == len(g)).all()).all())
exp = {k: (v["revisits_total"], v["scenes_per_revisit"]) for k, v in cfg["events"]["triggers"].items()}
chk("Eventi: revisit e scene per serie = template", all((lambda g: g.Planned_Revisits.sum() == exp[g.Trigger_Type.iloc[0]][0] and (g.Expected_Scenes_Per_Revisit == exp[g.Trigger_Type.iloc[0]][1]).all())(g) for _, g in ev.groupby("Series_ID")))
def overlaps(g):
    g = g.sort_values("Acq_Window_Start_UTC_t"); return (g.Acq_Window_Start_UTC_t.iloc[1:].values < g.Acq_Window_End_UTC_t.iloc[:-1].values).any()
chk("Eventi: finestre consecutive di una serie senza sovrapposizioni", not ev.groupby("Series_ID").apply(overlaps).any())
chk("Eventi: Event_Time <= sottomissione", (ev.Event_Time_UTC_t <= ev.Submission_Time_UTC_t).all())
NAT = {"Earthquake": ("seismic",), "Tsunami": ("seismic",), "Flood": ("flood",), "Wildfire": ("wildfire",), "Cyclone": ("cyclone", "hurricane"), "Volcano": ("volcanic",)}
bad = []
for r in ev.drop_duplicates("Series_ID").itertuples():
    c, s, tt = r.AOI_Category, str(r.AOI_Subcategory).lower(), r.Trigger_Type
    if tt in NAT: ok = c == "Disaster Monitoring" and any(k in s for k in NAT[tt])
    else:
        ok = c != "Disaster Monitoring"
        if tt == "Cable Cut": ok &= c == "Telecom" or "cable corridor" in s
        elif tt == "Oil Spill": ok &= c in ("Energy", "Ports & Logistics", "Maritime", "Arctic & High North") and "lng" not in s
        elif tt == "Port Disruption": ok &= c in ("Ports & Logistics", "Energy", "Arctic & High North") and "operational area" not in s
        elif tt == "Naval Deployment": ok &= c in ("Military", "Intelligence", "Maritime", "Arctic & High North") and (c != "Military" or any(k in s for k in ("naval", "navy", "submarine")))
        elif tt in ("Military Escalation", "Missile Launch"): ok &= c in ("Military", "Intelligence", "Arctic & High North")
    if not ok: bad.append((r.AR_ID, tt, r.AOI_Name, c, s))
chk("Trigger di evento coerente con il tipo di AOI", not bad, bad[:3])
chk("Cue solo da AOI con coverage (mai su siti/disaster)", not cue.AOI_Category.eq("Disaster Monitoring").any())
chk("Scene: esito simulato per tutte", sc.Simulated_Outcome.isin(["Acquired", "Failed"]).all())

# ---- correlated demand and submission rhythm
cl = cfg["events"]["clustering"]
if cl["enabled"]:
    e1 = ev[ev.Series_Seq == 1].copy(); e1["et"] = pd.to_datetime(e1.Event_Time_UTC)
    for tname, cdef in cl["triggers"].items():
        g = e1[e1.Trigger_Type == tname].sort_values("et")
        if len(g) < 10: continue
        near = 0
        for r in g.itertuples():
            prev = g[(g.et < r.et) & (g.AOI_ID == r.AOI_ID) & (g.et >= r.et - pd.Timedelta(hours=4 * cdef["decay_h"]))]
            near += len(prev) > 0
        share = near / len(g)
        chk(f"Domanda correlata {tname}: quota di eventi con un evento precedente nella stessa AOI (entro 4x decay) >= meta' della quota attesa", share >= 0.5 * cdef["follow_on_fraction"] * 0.8, f"{100 * share:.0f}% (frazione configurata {100 * cdef['follow_on_fraction']:.0f}%)")
sr = cfg["planning"]["submission_rhythm"]
if sr["enabled"]:
    p1 = pd.to_datetime(pt[pt.Series_Seq == 1].Submission_Time_UTC)
    wk = (p1.dt.weekday >= 5).mean(); expw = sum(sr["weekday_weights"][5:]) / sum(sr["weekday_weights"])
    chk("Ritmo di invio planned: quota nel fine settimana coerente con i pesi", abs(wk - expw) < 0.08, f"{100 * wk:.1f}% vs atteso {100 * expw:.1f}%")
    hw = sr["hourly_weights"]; day = sum(hw[8:18]) / sum(hw); obs = ((p1.dt.hour >= 8) & (p1.dt.hour < 18)).mean()
    chk("Ritmo di invio planned: quota 08-18 UTC coerente con i pesi", abs(obs - day) < 0.08, f"{100 * obs:.1f}% vs atteso {100 * day:.1f}%")

# ---- orbits and time of day
if "Local_Solar_Time" in sc.columns:
    lst_min = (sc.t.dt.hour * 60 + sc.t.dt.minute + sc.Center_Lon * 4).mod(1440)
    got = sc.Local_Solar_Time.str[:2].astype(int) * 60 + sc.Local_Solar_Time.str[3:].astype(int)
    d = (lst_min - got).abs(); d = pd.concat([d, 1440 - d], axis=1).min(axis=1)
    chk("Ora solare locale delle scene coerente con orario UTC e longitudine", (d <= 2.0).all(), f"scarto max {d.max():.1f} min")
orb_cfg = cfg["orbit"]
if orb_cfg is not None and orb_cfg["enabled"]:
    from simulator.orbit import Orbit
    ob = Orbit(orb_cfg); al = sc[sc.Pass_Aligned.astype(str) == "True"]; cache = {}
    def dev(sens, lat, hh):
        k = (sens, round(lat, 1))
        if k not in cache: cache[k] = [l for _, l in ob.passes(*k)]
        return min(min(abs(hh - l), 24 - abs(hh - l)) for l in cache[k])
    al = al.assign(hh=al.Local_Solar_Time.str[:2].astype(int) + al.Local_Solar_Time.str[3:].astype(int) / 60)
    dv = pd.Series([dev(*x) for x in zip(al.Sensor_Type, al.Center_Lat, al.hh)], index=al.index, dtype=float)      # plain loop: row-wise apply was most of the step
    tol_h = orb_cfg["access_jitter_h"] + max(t_["scenes_per_revisit"] for t_ in cfg["events"]["triggers"].values()) / 60 + 0.05   # + the scenes of one revisit follow each other at 1 min
    chk("Orbite: le scene allineate cadono all'ora solare di un passaggio di un piano del loro sensore (entro la tolleranza)", (dv <= tol_h).all(), f"scarto max {dv.max():.2f} h (tolleranza {tol_h:.2f} h) su {len(al)} scene")
    share = (sc.Pass_Aligned.astype(str) == "True").mean()
    chk("Orbite: almeno meta' delle scene ha un passaggio nella finestra della richiesta", share >= 0.5, f"{100 * share:.1f}% allineate (le altre hanno una finestra senza passaggi)")
    chk("Orbite: le AR con finestra >= 48 h hanno sempre un passaggio", (sc.merge(ar[["AR_ID", "Acq_Window_Hours"]], on="AR_ID").query("Acq_Window_Hours >= 48").Pass_Aligned.astype(str) == "True").all())
else:
    if "Pass_Aligned" in sc.columns: chk("Orbite disattivate: Pass_Aligned vuoto", sc.Pass_Aligned.isna().all())

# ---- mode mix (budget.mode_mix)
_rs = json.load(open(f"{O}/Run_Summary.json", encoding="utf-8")).get("mode_mix") if _os.path.exists(f"{O}/Run_Summary.json") else None
if _rs:
    _m = sc[sc.In_Month]; _vc = _m.Acquisition_Mode.value_counts()
    chk("Mix dei modi: scene effettive in Run_Summary = Scene_Production", all(v["actual_scenes"] == int(_vc.get(m, 0)) for m, v in _rs["modes"].items()))
    chk("Mix dei modi: ogni modo delle scene e' definito in sensors.yaml", set(_vc.index) <= set(cfg["sensors"]["modes"]), str(sorted(set(_vc.index) - set(cfg["sensors"]["modes"]))))
    chk("Mix dei modi: quote obiettivo con somma 100", abs(sum(v["target_pct"] for v in _rs["modes"].values()) - 100) <= 0.5)
    _out = [f"{m} {v['actual_pct']:.1f}% (obiettivo {v['target_pct']:g}%)" for m, v in _rs["modes"].items() if not v["within_tolerance"]]
    if _out: print("WARNING: mix dei modi fuori tolleranza: " + "; ".join(_out))

# ---- seasonality and climate
_sp = f"{O}/config_used/season.yaml"; sea = yaml.safe_load(open(_sp, encoding="utf-8")) if _os.path.exists(_sp) else None
if "Sun_Elevation_Deg" in sc.columns:
    eo_ = sc.Sensor_Type == "EO"
    if sea is not None and sea["enabled"]:
        if sea["solar"]["enabled"]:
            chk("Stagione: ogni scena EO ha l'elevazione solare, nessuna scena SAR", sc[eo_].Sun_Elevation_Deg.notna().all() and sc[~eo_].Sun_Elevation_Deg.isna().all())
            low = sc[eo_ & (sc.Pass_Aligned.astype(str) == "True") & (sc.Sun_Elevation_Deg < sea["solar"]["min_sun_elevation_deg"])]
            chk("Stagione: scene EO allineate con Sole troppo basso sempre fallite", (low.Simulated_Outcome == "Failed").all(), f"{len(low)} scene con Sole basso")
        if sea["cloud"]["enabled"]:
            chk("Stagione: nuvolosita' climatologica nei limiti per tutte le scene EO", sc[eo_].Cloud_Climatology_pct.between(2, 98).all())
            ok_ = sc[eo_].groupby(sc[eo_].Cloud_Climatology_pct > sea["cloud"]["reference_cloud_pct"]).Simulated_Outcome.apply(lambda x: (x == "Acquired").mean())
            if len(ok_) == 2: chk("Stagione: le scene EO in zone piu' nuvolose riescono meno spesso", ok_[True] <= ok_[False], f"{100 * ok_[True]:.1f}% contro {100 * ok_[False]:.1f}%")
    else:
        chk("Stagione disattivata: colonne vuote", sc.Sun_Elevation_Deg.isna().all() and sc.Cloud_Climatology_pct.isna().all())

for n, ok, d in res: print(("PASS " if ok else "FAIL ") + n + (f"  [{d}]" if d != "" else ""))

print("\nFAILS:", sum(not r[1] for r in res))
m_ar = ar[ar.In_Month_Catalog]
print("\nMix priorita' AR del mese (%):", (100 * m_ar.Priority.value_counts(normalize=True).sort_index()).round(1).to_dict())
print("Finestra mediana (h) per classe:", wh.groupby(ar.AR_Class).median().round(1).to_dict())

