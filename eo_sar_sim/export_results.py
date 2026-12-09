#!/usr/bin/env python3
"""Export simulation results to XLSX and KML.

Usage: python3 -I export_results.py <input_dir> <output_dir>
Reads  <output_dir>/AR_Catalog_202701.csv and Scene_Production_202701.csv
Writes <output_dir>/EO_SAR_Simulation_202701.xlsx and EO_SAR_Simulation_202701.kml
"""
import sys
from xml.sax.saxutils import escape
import pandas as pd

IN, OUT = sys.argv[1], sys.argv[2]
ar = pd.read_csv(f"{OUT}/AR_Catalog_202701.csv")
sc = pd.read_csv(f"{OUT}/Scene_Production_202701.csv")
aoi = pd.read_csv(f"{IN}/AOI_Master_Catalog_v3_Extended_FINAL_v7.csv")
tap = pd.read_csv(f"{IN}/Target_Areas_402_Polygons.csv")
ca = pd.read_csv(f"{IN}/Coverage_Areas_94_Subdivided.csv")

sc["Day"] = pd.to_datetime(sc.Planned_Acq_Time_UTC).dt.strftime("%Y-%m-%d")
sc["Acquired"] = (sc.Simulated_Outcome == "Acquired").astype(int)

# ------------------------------------------------------------------ aggregates
def agg_target(key):
    g = ar.groupby(key)
    out = g.agg(AR=("AR_ID", "count"), Scenes=("Expected_Total_Scenes", "sum"),
                Triggered_AR=("AR_Mode", lambda s: (s == "Triggered").sum())).reset_index()
    return out

by_target = agg_target("Target_ID")
by_aoi = (ar.groupby(["AOI_ID", "AOI_Name"])
          .agg(AR=("AR_ID", "count"), Scenes=("Expected_Total_Scenes", "sum"),
               Triggered_AR=("AR_Mode", lambda s: (s == "Triggered").sum()),
               P1=("Priority", lambda s: (s == "P1").sum()))
          .reset_index().sort_values("Scenes", ascending=False))
by_aoi = by_aoi.merge(aoi[["AOI_ID", "Category", "Country"]], on="AOI_ID", how="left")
by_mode = (sc.groupby(["Sensor_Type", "Acquisition_Mode", "Collection_Type", "AR_Mode"])
           .agg(Scenes=("Scene_ID", "count"), Acquired=("Acquired", "sum")).reset_index())
by_mode["Success_pct"] = (100 * by_mode.Acquired / by_mode.Scenes).round(1)
by_trig = (ar[ar.AR_Mode == "Triggered"].groupby("Trigger_Type")
           .agg(AR=("AR_ID", "count"), Scenes=("Expected_Total_Scenes", "sum"),
                Latency_min_avg=("Submission_Latency_Min", "mean")).reset_index())
by_trig["Latency_min_avg"] = by_trig.Latency_min_avg.round(0)
by_prio = (ar.groupby("Priority").agg(AR=("AR_ID", "count"), Scenes=("Expected_Total_Scenes", "sum")).reset_index())
by_prio["AR_pct"] = (100 * by_prio.AR / len(ar)).round(1)
by_day = (sc.groupby(["Day", "Sensor_Type"]).size().unstack(fill_value=0).reset_index())
by_day["Total"] = by_day[["EO", "SAR"]].sum(axis=1) if "EO" in by_day else by_day.SAR

summary = pd.DataFrame([
    ("Mese simulato", "Gennaio 2027"),
    ("AR totali", len(ar)),
    ("  Planned Target", int(((ar.AR_Mode == "Planned") & (ar.Collection_Type == "Target")).sum())),
    ("  Planned Coverage", int(((ar.AR_Mode == "Planned") & (ar.Collection_Type == "Coverage")).sum())),
    ("  Triggered", int((ar.AR_Mode == "Triggered").sum())),
    ("Scene totali", len(sc)),
    ("  EO", int((sc.Sensor_Type == "EO").sum())),
    ("  SAR", int((sc.Sensor_Type == "SAR").sum())),
    ("Esito simulato: scene acquisite", f"{100 * sc.Acquired.mean():.1f}%"),
    ("AOI coinvolti", ar.AOI_ID.nunique()),
    ("TA usati", ar[ar.Collection_Type == "Target"].TA_ID.nunique()),
    ("CA usati", ar[ar.Collection_Type == "Coverage"].CA_ID.nunique()),
], columns=["Metrica", "Valore"])

# ------------------------------------------------------------------ XLSX
xlsx = f"{OUT}/EO_SAR_Simulation_202701.xlsx"
with pd.ExcelWriter(xlsx, engine="xlsxwriter") as xw:
    sheets = [("Summary", summary), ("AR_Catalog", ar), ("Scene_Production", sc.drop(columns=["Day", "Acquired"])),
              ("By_AOI", by_aoi), ("By_Mode", by_mode), ("By_Trigger", by_trig),
              ("By_Priority", by_prio), ("By_Day", by_day)]
    hdr = xw.book.add_format({"bold": True, "bg_color": "#1F3A5F", "font_color": "#FFFFFF", "border": 1})
    for name, df in sheets:
        df.to_excel(xw, sheet_name=name, index=False)
        ws = xw.sheets[name]
        for j, col in enumerate(df.columns):
            ws.write(0, j, col, hdr)
            width = min(max(len(str(col)), max([0] + df[col].astype(str).str.len().head(500).fillna(0).astype(int).tolist())) + 2, 42)
            ws.set_column(j, j, width)
        ws.freeze_panes(1, 0)
        if name != "Summary": ws.autofilter(0, 0, len(df), len(df.columns) - 1)
    # chart: scenes per day
    ch = xw.book.add_chart({"type": "column", "subtype": "stacked"})
    n = len(by_day)
    for k, col in enumerate(["EO", "SAR"]):
        if col in by_day.columns:
            ch.add_series({"name": col, "categories": ["By_Day", 1, 0, n, 0],
                           "values": ["By_Day", 1, by_day.columns.get_loc(col), n, by_day.columns.get_loc(col)]})
    ch.set_title({"name": "Scene pianificate per giorno"}); ch.set_size({"width": 760, "height": 320})
    xw.sheets["By_Day"].insert_chart("F2", ch)

# ------------------------------------------------------------------ KML
def style_for(scenes):
    return "none" if scenes == 0 else "low" if scenes < 20 else "mid" if scenes < 100 else "high"

STYLES = {  # aabbggrr
    "none": ("80808080", "40808080"), "low": ("ff2db84d", "602db84d"),
    "mid": ("ff1fa5f0", "601fa5f0"), "high": ("ff2828dc", "602828dc")}

def table(rows):
    return "<table>" + "".join(f"<tr><td><b>{escape(str(k))}</b></td><td>{escape(str(v))}</td></tr>" for k, v in rows) + "</table>"

def poly(minlat, maxlat, minlon, maxlon):
    pts = [(minlon, minlat), (maxlon, minlat), (maxlon, maxlat), (minlon, maxlat), (minlon, minlat)]
    return ("<Polygon><outerBoundaryIs><LinearRing><coordinates>" +
            " ".join(f"{x:.5f},{y:.5f},0" for x, y in pts) + "</coordinates></LinearRing></outerBoundaryIs></Polygon>")

def placemark(pid, name, geom, ars, kind, extra):
    sub = ars[ars.Target_ID == pid]
    modes = sub.groupby("Acquisition_Mode").Expected_Total_Scenes.sum().to_dict()
    scenes = int(sub.Expected_Total_Scenes.sum())
    rows = [("ID", pid), ("AOI", name), ("Tipo", kind), *extra, ("AR", len(sub)), ("Scene", scenes),
            ("Triggered AR", int((sub.AR_Mode == "Triggered").sum())),
            ("Scene per modo", ", ".join(f"{m}: {v}" for m, v in modes.items()) or "-"),
            ("Priorita'", ", ".join(f"{p}: {n}" for p, n in sub.Priority.value_counts().sort_index().items()) or "-")]
    return (f"<Placemark><name>{escape(pid)}</name><styleUrl>#{style_for(scenes)}</styleUrl>"
            f"<description><![CDATA[{table(rows)}]]></description>{geom}</Placemark>\n")

aoi_name = dict(zip(aoi.AOI_ID, aoi.AOI_Name))
kml = ['<?xml version="1.0" encoding="UTF-8"?>\n<kml xmlns="http://www.opengis.net/kml/2.2"><Document>\n',
       "<name>EO/SAR simulation - January 2027</name>\n",
       "<description>Colore per scene totali: grigio=0, verde &lt;20, arancio &lt;100, rosso &#8805;100</description>\n"]
for k, (line, fill) in STYLES.items():
    kml.append(f'<Style id="{k}"><LineStyle><color>{line}</color><width>1.5</width></LineStyle>'
               f'<PolyStyle><color>{fill}</color></PolyStyle></Style>\n')
kml.append("<Folder><name>Target Areas</name>\n")
for r in tap.itertuples():
    kml.append(placemark(r.TA_ID, aoi_name.get(r.AOI_ID, r.AOI_ID),
                         poly(r.Min_Lat, r.Max_Lat, r.Min_Lon, r.Max_Lon), ar[ar.Collection_Type == "Target"],
                         "Target Area", [("Area km2", r.Target_Area_km2), ("Modo", r.Monitoring_Mode)]))
kml.append("</Folder>\n<Folder><name>Coverage Areas</name>\n")
for r in ca.itertuples():
    kml.append(placemark(r.CA_ID, aoi_name.get(r.AOI_ID, r.AOI_ID),
                         poly(r.Min_Lat, r.Max_Lat, r.Min_Lon, r.Max_Lon), ar[ar.Collection_Type == "Coverage"],
                         "Coverage Area", []))
kml.append("</Folder></Document></kml>\n")
with open(f"{OUT}/EO_SAR_Simulation_202701.kml", "w", encoding="utf-8") as f:
    f.write("".join(kml))

import xml.etree.ElementTree as ET
ET.parse(f"{OUT}/EO_SAR_Simulation_202701.kml")  # well-formedness check
print(f"XLSX: {xlsx}\nKML:  {OUT}/EO_SAR_Simulation_202701.kml  "
      f"({len(tap)} TA + {len(ca)} CA placemarks)")
