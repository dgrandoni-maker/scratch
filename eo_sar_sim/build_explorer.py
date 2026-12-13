#!/usr/bin/env python3
"""Build the interactive explorer (map + time bar) from the simulation outputs, and check it against CSV/XLSX/KML.
Usage: python3 -I build_explorer.py <AOI_Master_UDM_384.csv> <output_dir>
Writes <output_dir>/EO_SAR_Explorer.html (standalone, data embedded) and <output_dir>/explorer/{index.html,data.json}.
Every number shown by the explorer comes from the same CSV files as the XLSX and KML exports.
"""
import json, os, re, sys
import yaml
import pandas as pd

AOI_CSV, OUT = sys.argv[1], sys.argv[2]
HERE = os.path.dirname(os.path.abspath(__file__))
a = pd.read_csv(f"{OUT}/AR_Catalog.csv"); s = pd.read_csv(f"{OUT}/Scene_Production.csv")
ta = pd.read_csv(f"{OUT}/Target_Areas.csv"); ca = pd.read_csv(f"{OUT}/Coverage_Areas.csv")
aoi = pd.read_csv(AOI_CSV); run = json.load(open(f"{OUT}/Run_Summary.json"))
nz = lambda x: pd.Timestamp(x).tz_localize(None) if pd.Timestamp(x).tzinfo else pd.Timestamp(x)
T0, T1, M0, M1 = (nz(run["simulated_period"]["start"]), nz(run["simulated_period"]["end"]), nz(run["month"]["start"]), nz(run["month"]["end_exclusive"]))
mins = lambda x: ((pd.to_datetime(x).dt.tz_localize(None) - T0) / pd.Timedelta(minutes=1)).round().astype(int)
classes = ["PLANNED_COVERAGE", "PLANNED_TARGET", "EVENT", "CUE"]; pri = ["P1", "P2", "P3", "P4"]
aoi_ids = list(aoi.AOI_ID); aoi_i = {k: i for i, k in enumerate(aoi_ids)}
trigs = sorted(a.Trigger_Type.dropna().unique()); sens_cfg = (yaml.safe_load(open(f"{OUT}/config_used/sensors.yaml", encoding="utf-8")) if os.path.exists(f"{OUT}/config_used/sensors.yaml") else {}).get("modes") or {}
modes = list(sens_cfg) + sorted(set(a.Acquisition_Mode) - set(sens_cfg))          # modes of the run's sensors.yaml (a new mode shows up by itself)
plans = sorted(a.Monitoring_Plan.unique()); cats = sorted(aoi.Category.unique())
g_ids, geoms = {}, []
for r in ta.itertuples():
    g_ids[r.TA_ID] = len(geoms); geoms.append([0, round(r.Min_Lat, 4), round(r.Max_Lat, 4), round(r.Min_Lon, 4), round(r.Max_Lon, 4)])
for r in ca.itertuples():
    g_ids[r.CA_ID] = len(geoms); geoms.append([1, round(r.Min_Lat, 4), round(r.Max_Lat, 4), round(r.Min_Lon, 4), round(r.Max_Lon, 4)])
a["g"] = a.TA_ID.fillna(a.CA_ID).map(g_ids); assert a.g.notna().all()
ar_idx = {k: i for i, k in enumerate(a.AR_ID)}; sc_idx = {k: i for i, k in enumerate(s.Scene_ID)}
ser = {k: i for i, k in enumerate(a.Series_ID.unique())}; sn = s.groupby("AR_ID").size()
ev = a.Event_Time_UTC.where(a.Event_Time_UTC.notna(), a.Submission_Time_UTC)
AR = dict(id=a.AR_ID.tolist(), cls=a.AR_Class.map(classes.index).tolist(), aoi=a.AOI_ID.map(aoi_i).tolist(),
  trig=a.Trigger_Type.map(lambda x: trigs.index(x) if isinstance(x, str) else -1).tolist(), pri=a.Priority.map(pri.index).tolist(),
  mode=a.Acquisition_Mode.map(modes.index).tolist(), sub=mins(a.Submission_Time_UTC).tolist(), ws=mins(a.Acq_Window_Start_UTC).tolist(),
  we=mins(a.Acq_Window_End_UTC).tolist(), g=a.g.astype(int).tolist(),
  par=a.Parent_AR_ID.map(lambda x: ar_idx.get(x, -1) if isinstance(x, str) else -1).tolist(),
  psc=a.Parent_Scene_ID.map(lambda x: sc_idx.get(x, -1) if isinstance(x, str) else -1).tolist(),
  ser=a.Series_ID.map(ser).tolist(), seq=a.Series_Seq.fillna(1).astype(int).tolist(), slen=a.Series_Len.fillna(1).astype(int).tolist(),
  n=a.AR_ID.map(sn).fillna(0).astype(int).tolist(), inm=a.In_Month_Catalog.astype(int).tolist(),
  plan=a.Monitoring_Plan.map(plans.index).tolist(), rev=a.Planned_Revisits.fillna(1).astype(int).tolist(),
  ev=mins(ev).tolist(), sens=a.Sensor_Type.eq("SAR").astype(int).tolist())
SC = dict(ar=s.AR_ID.map(ar_idx).tolist(), t=mins(s.Planned_Acq_Time_UTC).tolist(), lat=s.Center_Lat.round(4).tolist(),
          lon=s.Center_Lon.round(4).tolist(), ok=s.Simulated_Outcome.eq("Acquired").astype(int).tolist(), inm=s.In_Month.astype(int).tolist())
AOI = dict(id=aoi_ids, name=aoi.AOI_Name.tolist(), cat=aoi.Category.map(cats.index).tolist(), sub=aoi.Subcategory.fillna("").tolist(),
           bb=[[round(r.Min_Lat_dd, 3), round(r.Max_Lat_dd, 3), round(r.Min_Lon_dd, 3), round(r.Max_Lon_dd, 3)] for r in aoi.itertuples()])
meta = dict(classes=classes, pri=pri, trigs=trigs, modes=modes, plans=plans, cats=cats, t0=T0.strftime("%Y-%m-%dT%H:%M:%SZ"),
  tEnd=int((T1 - T0) / pd.Timedelta(minutes=1)), m0=int((M0 - T0) / pd.Timedelta(minutes=1)), m1=int((M1 - T0) / pd.Timedelta(minutes=1)),
  target=run["scene_target"], scenesMonth=int(s.In_Month.sum()), arMonth=int(a.In_Month_Catalog.sum()))
# budget view: target vs actual mix per mode (from Run_Summary) and scenes of the month by mode x class (from the CSV)
sm_ = s[s.In_Month]; xt = sm_.groupby(["Acquisition_Mode", "AR_Class"]).size()
meta["modeInfo"] = [dict(name=m, sensor=(sens_cfg.get(m) or {}).get("sensor") or str(s[s.Acquisition_Mode == m].Sensor_Type.iloc[0] if (s.Acquisition_Mode == m).any() else ""),
                         km2=(sens_cfg.get(m) or {}).get("scene_km2"), gsd=(sens_cfg.get(m) or {}).get("gsd_m"),
                         byClass=[int(xt.get((m, c), 0)) for c in classes]) for m in modes]
meta["budget"] = dict(target=run.get("scene_target"), actual=run.get("scenes_in_month"), dev=run.get("deviation_from_target_pct"), tol=run.get("tolerance"),
                      k=run.get("intensity_factor_k"), mix=run.get("mode_mix"), trace=run.get("calibration_trace"))
mix_ok = not run.get("mode_mix") or all(run["mode_mix"]["modes"][m]["actual_scenes"] == int((sm_.Acquisition_Mode == m).sum()) for m in run["mode_mix"]["modes"])
meta["version"] = run.get("simulator_version")
sea = (run.get("season") or {}); meta["seasonMonth"] = sea.get("month") if sea.get("enabled") else None
data = json.dumps(dict(meta=meta, AR=AR, SC=SC, AOI=AOI, G=geoms), separators=(",", ":"))

tpl = open(f"{HERE}/explorer/template.html", encoding="utf-8").read()
def brand(t):
    """Leonardo / e-GEOS theme: brand/explorer.css is appended to the stylesheet and the logos found in brand/ are embedded (the explorer is one stand-alone file)."""
    import base64
    bd = f"{HERE}/brand"; logos = ""
    for stem, alt in (("logo_leonardo", "Leonardo"), ("logo_egeos", "e-GEOS")):
        for ext, mime in (("svg", "image/svg+xml"), ("png", "image/png")):
            f = f"{bd}/{stem}.{ext}"
            if os.path.isfile(f): logos += f'<img alt="{alt}" src="data:{mime};base64,{base64.b64encode(open(f, "rb").read()).decode()}">'; break
    if os.path.isfile(f"{bd}/explorer.css"): t = t.replace("</style>", open(f"{bd}/explorer.css", encoding="utf-8").read() + "\n</style>", 1)
    return t.replace("<header>\n    <h1>", "<header>\n    " + (f'<span class="brandlogos">{logos}</span>' if logos else "") + "<h1>", 1)


tpl = brand(tpl)
os.makedirs(f"{OUT}/explorer", exist_ok=True)
open(f"{OUT}/explorer/data.json", "w").write(data); open(f"{OUT}/explorer/index.html", "w", encoding="utf-8").write(tpl)
head = '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
html = head + tpl.replace("<script>\n\"use strict\";", "<script>window.__DATA=" + data + ";</script>\n<script>\n\"use strict\";", 1)
open(f"{OUT}/EO_SAR_Explorer.html", "w", encoding="utf-8").write(html)

def xlsx_quick(path, summary_sheet, ids_sheet=None):
    """Summary sheet (Metrica -> Valore) and number of rows of every sheet, without loading the whole workbook: reading all ~1 million cells
    with pandas took most of this step. Rows come from the <dimension> of each sheet; the strings of the Summary are the first ones of the
    shared-string table (it is the first sheet written), so the table is read only up to the last index needed."""
    import re, zipfile, xml.etree.ElementTree as ET
    N = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"; R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
    z = zipfile.ZipFile(path)
    rels = {e.get("Id"): e.get("Target") for e in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
    sheets = {e.get("name"): "xl/" + rels[e.get(R)].lstrip("/").removeprefix("xl/") for e in ET.fromstring(z.read("xl/workbook.xml")).iter(N + "sheet")}
    nrows = {}
    for name, f in sheets.items():
        with z.open(f) as fh: m = re.search(rb'<dimension ref="[A-Z]+\d+(?::[A-Z]+(\d+))?"', fh.read(4096))
        nrows[name] = int(m.group(1) or 1) if m else 0
    cells = []
    for c in ET.fromstring(z.read(sheets[summary_sheet])).iter(N + "c"):
        v = c.find(N + "v"); cells.append((re.match(r"[A-Z]+", c.get("r")).group(), int(re.search(r"\d+", c.get("r")).group()), c.get("t"), None if v is None else v.text))
    ids = []
    if ids_sheet:                                    # column A of one sheet (the IDs), streamed
        with z.open(sheets[ids_sheet]) as fh:
            for ev, e in ET.iterparse(fh):
                if e.tag == N + "c":
                    r = e.get("r")
                    if r[0] == "A" and r[1].isdigit() and r != "A1": v = e.find(N + "v"); ids.append((e.get("t"), v.text))
                    e.clear()
                elif e.tag == N + "row": e.clear()
    need = {int(v) for _, _, t, v in cells if t == "s"} | {int(v) for t, v in ids if t == "s"}; strs = {}
    if need:
        with z.open("xl/sharedStrings.xml") as fh:
            i = 0
            for ev, e in ET.iterparse(fh):
                if e.tag == N + "si":
                    if i in need: strs[i] = "".join(e.itertext())
                    i += 1; e.clear()
                    if i > max(need): break
    rows = {}
    for col, r, t, v in cells: rows.setdefault(r, {})[col] = strs[int(v)] if t == "s" else v
    return {d["A"]: d.get("B") for r, d in rows.items() if r > 1 and "A" in d}, nrows, [strs[int(v)] if t == "s" else v for t, v in ids]


# ---- consistency checks: explorer data vs CSV vs XLSX vs KML
errs = []
chk = lambda ok, msg: ok or errs.append(msg)
chk(mix_ok, "Run_Summary mode_mix != Scene_Production.csv")
d = json.loads(data)
chk(len(d["AR"]["id"]) == len(a) and len(d["SC"]["t"]) == len(s), "explorer rows != CSV rows")
chk(d["AR"]["id"] == a.AR_ID.tolist(), "AR ids differ from CSV")
chk(sum(d["SC"]["inm"]) == int(s.In_Month.sum()) == run["scenes_in_month"], "scenes in month differ (explorer / CSV / Run_Summary)")
chk(sum(d["AR"]["inm"]) == int(a.In_Month_Catalog.sum()) == run["ar_in_month_catalog"], "AR in month differ (explorer / CSV / Run_Summary)")
xl = f"{OUT}/EO_SAR_Simulation.xlsx"
if os.path.exists(xl):
    sm, nrows, x_ids = xlsx_quick(xl, "Summary", "AR_Catalog")
    chk(int(float(sm["Scene nel mese"])) == meta["scenesMonth"], "XLSX Summary scenes != explorer")
    chk(int(float(sm["AR inviate nel mese"])) == meta["arMonth"], "XLSX Summary AR != explorer")
    chk(nrows["AR_Catalog"] - 1 == len(a) and nrows["Scene_Production"] - 1 == len(s), "XLSX sheet rows != CSV")
    chk(x_ids == a.AR_ID.tolist(), "XLSX AR ids != CSV")
sys.path.insert(0, HERE); from simulator.output import read_geo
if os.path.exists(f"{OUT}/EO_SAR_Simulation.kml") or os.path.exists(f"{OUT}/EO_SAR_Simulation.kmz"):
    k = read_geo(f"{OUT}/EO_SAR_Simulation")
    chk(k.count("<Polygon>") == len(ta[ta.TA_Type != "CUE"]) + len(ca), "KML polygons != TA (no cue) + CA")
    kids = set(re.findall(r"<name>(AR-\d+)</name>", k)); cue_in_month = set(a[(a.AR_Class == "CUE") & a.In_Month_Catalog].AR_ID)
    chk(kids == cue_in_month, "KML cue points != cue ARs in month")
print(f"explorer: {len(a)} AR, {len(s)} scene, {os.path.getsize(f'{OUT}/EO_SAR_Explorer.html') / 1e6:.1f} MB")
print("CONSISTENCY: OK" if not errs else "CONSISTENCY FAILED:\n  " + "\n  ".join(errs)); sys.exit(1 if errs else 0)
