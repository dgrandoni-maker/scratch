#!/usr/bin/env python3
"""KML with the Google Earth time slider: one file for the ARs (visible from submission to the end of the acquisition window)
and one for the scenes (visible at the acquisition time, for SCENE_VISIBLE_H hours). Also written as KMZ.
Usage: python3 -I export_kml_time.py <output_dir> [scene_visible_hours=6]
All times are UTC, taken from the same CSV files as the XLSX and the HTML explorer.
"""
import math, sys, zipfile
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape
import pandas as pd

OUT = sys.argv[1]; VIS_H = float(sys.argv[2]) if len(sys.argv) > 2 else 6.0
ar = pd.read_csv(f"{OUT}/AR_Catalog.csv"); sc = pd.read_csv(f"{OUT}/Scene_Production.csv")
ta = pd.read_csv(f"{OUT}/Target_Areas.csv"); ca = pd.read_csv(f"{OUT}/Coverage_Areas.csv")
CLASSES = ["PLANNED_COVERAGE", "PLANNED_TARGET", "EVENT", "CUE"]
LABEL = {"PLANNED_COVERAGE": "Planned coverage", "PLANNED_TARGET": "Planned target", "EVENT": "Eventi", "CUE": "Tip&Cue"}
COLOR = {"PLANNED_COVERAGE": "ffb27200", "PLANNED_TARGET": "ff6b8900", "EVENT": "ff005ed5", "CUE": "ff8f4ab6"}  # aabbggrr
iso = lambda x: pd.to_datetime(x, utc=True).strftime("%Y-%m-%dT%H:%M:%SZ")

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
scn = sc.groupby("AR_ID").agg(n=("Scene_ID", "count"), ok=("Simulated_Outcome", lambda x: int((x == "Acquired").sum())))
parts = ['<?xml version="1.0" encoding="UTF-8"?>\n<kml xmlns="http://www.opengis.net/kml/2.2"><Document>\n<name>AR - time bar (UTC)</name>\n'
         '<description>Ogni AR e\' visibile dall\'invio alla chiusura della finestra di acquisizione. Orari in UTC.</description>\n', styles()]
n_ar = 0
for c in CLASSES:
    sub = ar[ar.AR_Class == c]; parts.append(f"<Folder><name>{escape(LABEL[c])} ({len(sub)})</name>\n")
    for r in sub.itertuples():
        b = geo[r.TA_ID if isinstance(r.TA_ID, str) else r.CA_ID]; lat, lon = (b[0] + b[1]) / 2, (b[2] + b[3]) / 2
        k = scn.loc[r.AR_ID] if r.AR_ID in scn.index else None; ns, nok = (int(k.n), int(k.ok)) if k is not None else (0, 0)
        trig = f" | {r.Trigger_Type}" if isinstance(r.Trigger_Type, str) else f" | {r.Monitoring_Plan}"
        desc = (f"{r.AOI_ID} {r.AOI_Name} ({r.AOI_Category}) | {r.Priority} | {r.Acquisition_Mode} ({r.Sensor_Type}){trig} | "
                f"Invio {iso(r.Submission_Time_UTC)} | Finestra {iso(r.Acq_Window_Start_UTC)} - {iso(r.Acq_Window_End_UTC)} ({r.Acq_Window_Hours} h) | "
                f"Scene {ns} ({nok} acquisite)" + (f" | Parent {r.Parent_AR_ID}" if isinstance(r.Parent_AR_ID, str) else "")
                + (f" | Serie {int(r.Series_Seq)}/{int(r.Series_Len)}" if r.Series_Len > 1 else ""))
        parts.append(f'<Placemark><name>{r.AR_ID} {escape(r.AOI_Name)}</name><description>{escape(desc)}</description><styleUrl>#{c}</styleUrl>'
                     f'<TimeSpan><begin>{iso(r.Submission_Time_UTC)}</begin><end>{iso(r.Acq_Window_End_UTC)}</end></TimeSpan>'
                     f'<MultiGeometry><Polygon><outerBoundaryIs><LinearRing><coordinates>{poly((b[0], b[1], b[2], b[3]))}</coordinates></LinearRing></outerBoundaryIs></Polygon>'
                     f'<Point><coordinates>{lon:.5f},{lat:.5f},0</coordinates></Point></MultiGeometry></Placemark>\n')
        n_ar += 1
    parts.append("</Folder>\n")
parts.append("</Document></kml>\n")
p_ar = f"{OUT}/EO_SAR_AR_TimeBar.kml"; open(p_ar, "w", encoding="utf-8").write("".join(parts))

# ---------- scene ----------
SIDE = {"EO_VHR": 64, "SPOTLIGHT": 100, "STRIPMAP": 900, "SCANSAR": 10000}
parts = ['<?xml version="1.0" encoding="UTF-8"?>\n<kml xmlns="http://www.opengis.net/kml/2.2"><Document>\n<name>Scene - time bar (UTC)</name>\n'
         f"<description>Ogni scena e' visibile all'istante di acquisizione e per {VIS_H:g} h. Grigio = non acquisita. Orari in UTC.</description>\n", styles()]
n_sc = 0
for c in CLASSES:
    sub = sc[sc.AR_Class == c]; parts.append(f"<Folder><name>{escape(LABEL[c])} ({len(sub)})</name>\n")
    for r in sub.itertuples():
        t0 = pd.to_datetime(r.Planned_Acq_Time_UTC, utc=True); t1 = t0 + pd.Timedelta(hours=VIS_H)
        if not math.isnan(r.Scene_Min_Lat): b = (r.Scene_Min_Lat, r.Scene_Max_Lat, r.Scene_Min_Lon, r.Scene_Max_Lon)
        else:
            half = math.sqrt(SIDE[r.Acquisition_Mode]) / 2; dlat = half / 111.32; dlon = half / (111.32 * max(0.05, math.cos(math.radians(r.Center_Lat))))
            b = (r.Center_Lat - dlat, r.Center_Lat + dlat, r.Center_Lon - dlon, r.Center_Lon + dlon)
        ok = r.Simulated_Outcome == "Acquired"; style = c if ok else "FAILED"
        desc = (f"{r.AR_ID} | {r.AOI_ID} ({r.AOI_Category}) | {r.Priority} | {r.Acquisition_Mode} ({r.Sensor_Type}) | "
                f"{iso(r.Planned_Acq_Time_UTC)} | {'acquisita' if ok else 'non acquisita'}")
        parts.append(f'<Placemark><name>{r.Scene_ID}</name><description>{escape(desc)}</description><styleUrl>#{style}</styleUrl>'
                     f'<TimeSpan><begin>{t0.strftime("%Y-%m-%dT%H:%M:%SZ")}</begin><end>{t1.strftime("%Y-%m-%dT%H:%M:%SZ")}</end></TimeSpan>'
                     f'<MultiGeometry><Polygon><outerBoundaryIs><LinearRing><coordinates>{poly(b)}</coordinates></LinearRing></outerBoundaryIs></Polygon>'
                     f'<Point><coordinates>{r.Center_Lon:.5f},{r.Center_Lat:.5f},0</coordinates></Point></MultiGeometry></Placemark>\n')
        n_sc += 1
    parts.append("</Folder>\n")
parts.append("</Document></kml>\n")
p_sc = f"{OUT}/EO_SAR_Scenes_TimeBar.kml"; open(p_sc, "w", encoding="utf-8").write("".join(parts))

# ---------- KMZ and checks ----------
for p in (p_ar, p_sc):
    with zipfile.ZipFile(p[:-4] + ".kmz", "w", zipfile.ZIP_DEFLATED) as z: z.write(p, "doc.kml")
errs = []; ns = {"k": "http://www.opengis.net/kml/2.2"}
for p, n, label in ((p_ar, len(ar), "AR"), (p_sc, len(sc), "scene")):
    root = ET.parse(p).getroot(); pm = root.findall(".//k:Placemark", ns)
    if len(pm) != n: errs.append(f"{label}: {len(pm)} placemark != {n} righe CSV")
    for e in pm:
        b = pd.Timestamp(e.find("k:TimeSpan/k:begin", ns).text); f = pd.Timestamp(e.find("k:TimeSpan/k:end", ns).text)
        if not b <= f: errs.append(f"{label}: TimeSpan invertito in {e.find('k:name', ns).text}"); break
ids = {e.find("k:name", ns).text.split()[0] for e in ET.parse(p_ar).getroot().findall(".//k:Placemark", ns)}
if ids != set(ar.AR_ID): errs.append("AR KML: ID diversi dal catalogo")
import os
print(f"AR: {n_ar} placemark ({os.path.getsize(p_ar) / 1e6:.1f} MB) | scene: {n_sc} placemark ({os.path.getsize(p_sc) / 1e6:.1f} MB); KMZ: {os.path.getsize(p_ar[:-4] + '.kmz') / 1e6:.1f} + {os.path.getsize(p_sc[:-4] + '.kmz') / 1e6:.1f} MB")
print("CONSISTENCY: OK" if not errs else "CONSISTENCY FAILED:\n  " + "\n  ".join(errs)); sys.exit(1 if errs else 0)
