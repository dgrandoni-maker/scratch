#!/usr/bin/env python3
"""KML/KMZ (KMZ above the size threshold in config/output.yaml) with the Google Earth time slider: one file for the ARs (visible from submission to the end of the acquisition window)
and one for the scenes (visible at the acquisition time, for SCENE_VISIBLE_H hours). 
Usage: python3 -I export_kml_time.py <output_dir> [scene_visible_hours=6]
All times are UTC, taken from the same CSV files as the XLSX and the HTML explorer.
"""
import math, os, sys
sys.dont_write_bytecode = True; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from simulator.output import write_geo, read_geo, kml_threshold_mb
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape
import pandas as pd

OUT = sys.argv[1]; VIS_H = float(sys.argv[2]) if len(sys.argv) > 2 else 6.0
ar = pd.read_csv(f"{OUT}/AR_Catalog.csv"); sc = pd.read_csv(f"{OUT}/Scene_Production.csv")
ta = pd.read_csv(f"{OUT}/Target_Areas.csv"); ca = pd.read_csv(f"{OUT}/Coverage_Areas.csv")
CLASSES = ["PLANNED_COVERAGE", "PLANNED_TARGET", "EVENT", "CUE"]
LABEL = {"PLANNED_COVERAGE": "Planned coverage", "PLANNED_TARGET": "Planned target", "EVENT": "Eventi", "CUE": "Tip&Cue"}
COLOR = {"PLANNED_COVERAGE": "ffb27200", "PLANNED_TARGET": "ff6b8900", "EVENT": "ff005ed5", "CUE": "ff8f4ab6"}  # aabbggrr
FMT = "%Y-%m-%dT%H:%M:%SZ"
iso_col = lambda s: pd.to_datetime(s, utc=True, format="ISO8601").dt.strftime(FMT)       # whole column at once: parsing row by row was ~90% of the run time
for c_ in ("Submission_Time_UTC", "Acq_Window_Start_UTC", "Acq_Window_End_UTC"): ar[c_ + "_iso"] = iso_col(ar[c_])
_t = pd.to_datetime(sc.Planned_Acq_Time_UTC, utc=True, format="ISO8601")
sc["t0_iso"] = _t.dt.strftime(FMT); sc["t1_iso"] = (_t + pd.Timedelta(hours=VIS_H)).dt.strftime(FMT)

def styles():
    out = []
    for c in CLASSES:
        out.append(f'<Style id="{c}"><IconStyle><color>{COLOR[c]}</color><scale>0.6</scale></IconStyle><LabelStyle><scale>0</scale></LabelStyle>'
                   f'<LineStyle><color>{COLOR[c]}</color><width>2</width></LineStyle><PolyStyle><color>40{COLOR[c][2:]}</color></PolyStyle></Style>\n')
    out.append('<Style id="FAILED"><IconStyle><color>ff9a8a7a</color><scale>0.5</scale></IconStyle><LabelStyle><scale>0</scale></LabelStyle>'
               '<LineStyle><color>ff9a8a7a</color><width>1</width></LineStyle><PolyStyle><color>109a8a7a</color></PolyStyle></Style>\n')
    return "".join(out)

def poly(b):  # b = (minlat, maxlat, minlon, maxlon)
    la0, la1, lo0, lo1 = b
    return f"{lo0},{la0},0 {lo1},{la0},0 {lo1},{la1},0 {lo0},{la1},0 {lo0},{la0},0"

# ---------- AR ----------
geo = {}
for r in ta.itertuples(): geo[r.TA_ID] = (r.Min_Lat, r.Max_Lat, r.Min_Lon, r.Max_Lon)
for r in ca.itertuples(): geo[r.CA_ID] = (r.Min_Lat, r.Max_Lat, r.Min_Lon, r.Max_Lon)
_g = sc.assign(_ok=(sc.Simulated_Outcome == "Acquired").astype(int)).groupby("AR_ID")
ar["kml_ns"] = ar.AR_ID.map(_g.size()).fillna(0).astype(int); ar["kml_nok"] = ar.AR_ID.map(_g._ok.sum()).fillna(0).astype(int)
parts = ['<?xml version="1.0" encoding="UTF-8"?>\n<kml xmlns="http://www.opengis.net/kml/2.2"><Document>\n<name>AR - time bar (UTC)</name>\n'
         '<description>Ogni AR e\' visibile dall\'invio alla chiusura della finestra di acquisizione. Orari in UTC.</description>\n', styles()]
n_ar = 0
for c in CLASSES:
    sub = ar[ar.AR_Class == c]; parts.append(f"<Folder><name>{escape(LABEL[c])} ({len(sub)})</name>\n")
    for r in sub.itertuples():
        b = geo[r.TA_ID if isinstance(r.TA_ID, str) else r.CA_ID]; lat, lon = (b[0] + b[1]) / 2, (b[2] + b[3]) / 2
        ns, nok = r.kml_ns, r.kml_nok
        trig = f" | {r.Trigger_Type}" if isinstance(r.Trigger_Type, str) else f" | {r.Monitoring_Plan}"
        desc = (f"{r.AOI_ID} {r.AOI_Name} ({r.AOI_Category}) | {r.Priority} | {r.Acquisition_Mode} ({r.Sensor_Type}){trig} | "
                f"Invio {r.Submission_Time_UTC_iso} | Finestra {r.Acq_Window_Start_UTC_iso} - {r.Acq_Window_End_UTC_iso} ({r.Acq_Window_Hours} h) | "
                f"Scene {ns} ({nok} acquisite)" + (f" | Parent {r.Parent_AR_ID}" if isinstance(r.Parent_AR_ID, str) else "")
                + (f" | Serie {int(r.Series_Seq)}/{int(r.Series_Len)}" if r.Series_Len > 1 else ""))
        parts.append(f'<Placemark><name>{r.AR_ID} {escape(r.AOI_Name)}</name><description>{escape(desc)}</description><styleUrl>#{c}</styleUrl>'
                     f'<TimeSpan><begin>{r.Submission_Time_UTC_iso}</begin><end>{r.Acq_Window_End_UTC_iso}</end></TimeSpan>'
                     f'<MultiGeometry><Polygon><outerBoundaryIs><LinearRing><coordinates>{poly((b[0], b[1], b[2], b[3]))}</coordinates></LinearRing></outerBoundaryIs></Polygon>'
                     f'<Point><coordinates>{lon:.5f},{lat:.5f},0</coordinates></Point></MultiGeometry></Placemark>\n')
        n_ar += 1
    parts.append("</Folder>\n")
parts.append("</Document></kml>\n")
THR = kml_threshold_mb(OUT); p_ar = write_geo(f"{OUT}/EO_SAR_AR_TimeBar", "".join(parts), THR)

# ---------- scene ----------
_sp = os.path.join(OUT, "config_used", "sensors.yaml")          # scene area per mode from the run's sensors.yaml (new modes included)
import yaml
SIDE = {m: v.get("scene_km2") or 100 for m, v in ((yaml.safe_load(open(_sp, encoding="utf-8")) or {}).get("modes") or {}).items()} if os.path.exists(_sp) else {}
SIDE = {**{"EO_VHR": 64, "SPOTLIGHT": 100, "STRIPMAP": 900, "SCANSAR": 10000}, **SIDE}
parts = ['<?xml version="1.0" encoding="UTF-8"?>\n<kml xmlns="http://www.opengis.net/kml/2.2"><Document>\n<name>Scene - time bar (UTC)</name>\n'
         f"<description>Ogni scena e' visibile all'istante di acquisizione e per {VIS_H:g} h. Grigio = non acquisita. Orari in UTC.</description>\n", styles()]
n_sc = 0
for c in CLASSES:
    sub = sc[sc.AR_Class == c]; parts.append(f"<Folder><name>{escape(LABEL[c])} ({len(sub)})</name>\n")
    for r in sub.itertuples():
        if not math.isnan(r.Scene_Min_Lat): b = (r.Scene_Min_Lat, r.Scene_Max_Lat, r.Scene_Min_Lon, r.Scene_Max_Lon)
        else:
            half = math.sqrt(SIDE[r.Acquisition_Mode]) / 2; dlat = half / 111.32; dlon = half / (111.32 * max(0.05, math.cos(math.radians(r.Center_Lat))))
            b = (r.Center_Lat - dlat, r.Center_Lat + dlat, r.Center_Lon - dlon, r.Center_Lon + dlon)
        ok = r.Simulated_Outcome == "Acquired"; style = c if ok else "FAILED"
        desc = (f"{r.AR_ID} | {r.AOI_ID} ({r.AOI_Category}) | {r.Priority} | {r.Acquisition_Mode} ({r.Sensor_Type}) | "
                f"{r.t0_iso} | {'acquisita' if ok else 'non acquisita'}")
        parts.append(f'<Placemark><name>{r.Scene_ID}</name><description>{escape(desc)}</description><styleUrl>#{style}</styleUrl>'
                     f'<TimeSpan><begin>{r.t0_iso}</begin><end>{r.t1_iso}</end></TimeSpan>'
                     f'<MultiGeometry><Polygon><outerBoundaryIs><LinearRing><coordinates>{poly(b)}</coordinates></LinearRing></outerBoundaryIs></Polygon>'
                     f'<Point><coordinates>{r.Center_Lon:.5f},{r.Center_Lat:.5f},0</coordinates></Point></MultiGeometry></Placemark>\n')
        n_sc += 1
    parts.append("</Folder>\n")
parts.append("</Document></kml>\n")
p_sc = write_geo(f"{OUT}/EO_SAR_Scenes_TimeBar", "".join(parts), THR)

# ---------- checks ----------
errs = []; ns = {"k": "http://www.opengis.net/kml/2.2"}
for p, n, label in ((p_ar, len(ar), "AR"), (p_sc, len(sc), "scene")):
    root = ET.fromstring(read_geo(p[:-4]).encode("utf-8")); pm = root.findall(".//k:Placemark", ns)
    if len(pm) != n: errs.append(f"{label}: {len(pm)} placemark != {n} righe CSV")
    for e in pm:
        b = e.find("k:TimeSpan/k:begin", ns).text; f = e.find("k:TimeSpan/k:end", ns).text     # same fixed ISO format in UTC: string order = time order
        if not (len(b) == len(f) == 20 and b <= f): errs.append(f"{label}: TimeSpan invertito in {e.find('k:name', ns).text}"); break
ids = {e.find("k:name", ns).text.split()[0] for e in ET.fromstring(read_geo(p_ar[:-4]).encode("utf-8")).findall(".//k:Placemark", ns)}
if ids != set(ar.AR_ID): errs.append("AR KML: ID diversi dal catalogo")
print(f"AR: {n_ar} placemark -> {os.path.basename(p_ar)} ({os.path.getsize(p_ar) / 1e6:.1f} MB) | scene: {n_sc} placemark -> {os.path.basename(p_sc)} ({os.path.getsize(p_sc) / 1e6:.1f} MB); soglia KML {THR:g} MB")
print("CONSISTENCY: OK" if not errs else "CONSISTENCY FAILED:\n  " + "\n  ".join(errs)); sys.exit(1 if errs else 0)
