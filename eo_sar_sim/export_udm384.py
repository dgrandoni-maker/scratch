#!/usr/bin/env python3
"""Export the UDM-384 simulation to XLSX and KML.
Usage: python3 -I export_udm384.py <AOI_Master_UDM_384.csv> <output_dir>
"""
import sys
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape
import pandas as pd

AOI_CSV, OUT = sys.argv[1], sys.argv[2]
ar = pd.read_csv(f"{OUT}/AR_Catalog_UDM384_202701.csv"); sc = pd.read_csv(f"{OUT}/Scene_Production_UDM384_202701.csv")
ta = pd.read_csv(f"{OUT}/Target_Areas_UDM384.csv"); ca = pd.read_csv(f"{OUT}/Coverage_Areas_UDM384.csv")
aoi = pd.read_csv(AOI_CSV)
sc["Day"] = pd.to_datetime(sc.Planned_Acq_Time_UTC).dt.strftime("%Y-%m-%d"); sc["Acquired"] = (sc.Simulated_Outcome == "Acquired").astype(int)

# ------------------------------------------------------------------ aggregates
by_aoi = (ar.groupby(["AOI_ID", "AOI_Name", "AOI_Category", "AOI_Subcategory"])
          .agg(AR=("AR_ID", "count"), Scenes=("Expected_Total_Scenes", "sum"), Triggered_AR=("AR_Mode", lambda s: (s == "Triggered").sum()))
          .reset_index().sort_values("Scenes", ascending=False))
by_aoi = by_aoi.merge(aoi[["AOI_ID", "AOI_Area_km2", "Priority_Tier", "UDM_Eligible"]], on="AOI_ID", how="left")
by_cat = (ar.groupby("AOI_Category").agg(AOI=("AOI_ID", "nunique"), AR=("AR_ID", "count"), Scenes=("Expected_Total_Scenes", "sum"),
          Triggered_AR=("AR_Mode", lambda s: (s == "Triggered").sum())).reset_index().sort_values("Scenes", ascending=False))
tr = ar[ar.AR_Mode == "Triggered"]
trig_x_cat = pd.crosstab(tr.Trigger_Type, tr.AOI_Category, margins=True, margins_name="Total").reset_index()
by_trig = (tr.groupby("Trigger_Type").agg(AR=("AR_ID", "count"), Scenes=("Expected_Total_Scenes", "sum"),
           Latency_min_avg=("Submission_Latency_Min", "mean"), AOI=("AOI_ID", "nunique")).reset_index())
by_trig["Latency_min_avg"] = by_trig.Latency_min_avg.round(0)
by_mode = (sc.groupby(["Sensor_Type", "Acquisition_Mode", "Collection_Type", "AR_Mode"]).agg(Scenes=("Scene_ID", "count"), Acquired=("Acquired", "sum")).reset_index())
by_mode["Success_pct"] = (100 * by_mode.Acquired / by_mode.Scenes).round(1)
by_prio = ar.groupby("Priority").agg(AR=("AR_ID", "count"), Scenes=("Expected_Total_Scenes", "sum")).reset_index()
by_prio["AR_pct"] = (100 * by_prio.AR / len(ar)).round(1)
by_day = sc.groupby(["Day", "Sensor_Type"]).size().unstack(fill_value=0).reset_index(); by_day["Total"] = by_day[["EO", "SAR"]].sum(axis=1)
summary = pd.DataFrame([
    ("Input AOI", "AOI_Master_UDM_384 (384 AOI)"), ("Mese simulato", "Gennaio 2027"), ("AR totali", len(ar)),
    ("  Planned Target", int(((ar.AR_Mode == "Planned") & (ar.Collection_Type == "Target")).sum())),
    ("  Planned Coverage", int(((ar.AR_Mode == "Planned") & (ar.Collection_Type == "Coverage")).sum())),
    ("  Triggered", len(tr)), ("Scene totali", len(sc)), ("  EO", int((sc.Sensor_Type == "EO").sum())), ("  SAR", int((sc.Sensor_Type == "SAR").sum())),
    ("Esito simulato: scene acquisite", f"{100 * sc.Acquired.mean():.1f}%"), ("AOI con almeno un AR", ar.AOI_ID.nunique()),
    ("TA definiti / usati", f"{len(ta)} / {ar[ar.Collection_Type == 'Target'].TA_ID.nunique()}"),
    ("CA definiti / usati", f"{len(ca)} / {ar[ar.Collection_Type == 'Coverage'].CA_ID.nunique()}"),
    ("Scene/giorno (min / media / max)", f"{by_day.Total.min()} / {by_day.Total.mean():.0f} / {by_day.Total.max()}")], columns=["Metrica", "Valore"])

# ------------------------------------------------------------------ XLSX
xlsx = f"{OUT}/EO_SAR_Simulation_UDM384_202701.xlsx"
with pd.ExcelWriter(xlsx, engine="xlsxwriter") as xw:
    sheets = [("Summary", summary), ("AR_Catalog", ar), ("Scene_Production", sc.drop(columns=["Day", "Acquired"])), ("By_AOI", by_aoi),
              ("By_AOI_Category", by_cat), ("Trigger_x_AOI_Category", trig_x_cat), ("By_Trigger", by_trig), ("By_Mode", by_mode),
              ("By_Priority", by_prio), ("By_Day", by_day), ("Target_Areas", ta.drop(columns=["Polygon_WKT"])), ("Coverage_Areas", ca.drop(columns=["Polygon_WKT"]))]
    hdr = xw.book.add_format({"bold": True, "bg_color": "#1F3A5F", "font_color": "#FFFFFF", "border": 1})
    for name, df in sheets:
        df.to_excel(xw, sheet_name=name, index=False); ws = xw.sheets[name]
        for j, col in enumerate(df.columns):
            ws.write(0, j, col, hdr)
            ws.set_column(j, j, min(max(len(str(col)), max([0] + df[col].astype(str).str.len().head(500).fillna(0).astype(int).tolist())) + 2, 42))
        ws.freeze_panes(1, 0)
        if name != "Summary": ws.autofilter(0, 0, len(df), len(df.columns) - 1)
    ch = xw.book.add_chart({"type": "column", "subtype": "stacked"}); n = len(by_day)
    for col in ("EO", "SAR"):
        j = by_day.columns.get_loc(col)
        ch.add_series({"name": col, "categories": ["By_Day", 1, 0, n, 0], "values": ["By_Day", 1, j, n, j]})
    ch.set_title({"name": "Scene pianificate per giorno"}); ch.set_size({"width": 760, "height": 320})
    xw.sheets["By_Day"].insert_chart("F2", ch)

# ------------------------------------------------------------------ KML
def ring(wkt):
    pts = wkt[len("POLYGON(("):-2].split(",")
    return " ".join(f"{p.split()[0]},{p.split()[1]},0" for p in pts)
def style_for(n): return "none" if n == 0 else "low" if n < 20 else "mid" if n < 100 else "high"
STYLES = {"none": ("80808080", "40808080"), "low": ("ff2db84d", "602db84d"), "mid": ("ff1fa5f0", "601fa5f0"), "high": ("ff2828dc", "602828dc")}
def table(rows): return "<table>" + "".join(f"<tr><td><b>{escape(str(k))}</b></td><td>{escape(str(v))}</td></tr>" for k, v in rows) + "</table>"

def placemark(pid, wkt, sub, rows):
    n = int(sub.Expected_Total_Scenes.sum()); modes = sub.groupby("Acquisition_Mode").Expected_Total_Scenes.sum().to_dict()
    trg = sub.Trigger_Type.value_counts().to_dict()
    rows = [("ID", pid), *rows, ("AR", len(sub)), ("Scene", n), ("Scene per modo", ", ".join(f"{m}: {v}" for m, v in modes.items()) or "-"),
            ("Trigger", ", ".join(f"{k}: {v}" for k, v in trg.items()) or "-"),
            ("Priorita'", ", ".join(f"{p}: {c}" for p, c in sub.Priority.value_counts().sort_index().items()) or "-")]
    return (f"<Placemark><name>{escape(pid)}</name><styleUrl>#{style_for(n)}</styleUrl><description><![CDATA[{table(rows)}]]></description>"
            f"<Polygon><outerBoundaryIs><LinearRing><coordinates>{ring(wkt)}</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark>\n")

aoi_i = aoi.set_index("AOI_ID"); by_t = {k: g for k, g in ar[ar.Collection_Type == "Target"].groupby("TA_ID")}; by_c = {k: g for k, g in ar[ar.Collection_Type == "Coverage"].groupby("CA_ID")}
empty = ar.iloc[0:0]
kml = ['<?xml version="1.0" encoding="UTF-8"?>\n<kml xmlns="http://www.opengis.net/kml/2.2"><Document>\n<name>EO/SAR simulation UDM-384 - January 2027</name>\n',
       "<description>Colore per scene totali: grigio=0, verde &lt;20, arancio &lt;100, rosso &#8805;100</description>\n"]
for k, (line, fill) in STYLES.items():
    kml.append(f'<Style id="{k}"><LineStyle><color>{line}</color><width>1.5</width></LineStyle><PolyStyle><color>{fill}</color></PolyStyle></Style>\n')
folders = [("Target Areas (siti)", ta[ta.TA_Type == "AOI_SITE"]), ("Disaster AOI (triggered)", ta[ta.TA_Type == "DISASTER_AOI"]), ("Event TA (triggered su AOI estese)", ta[ta.TA_Type == "EVENT"])]
for title, df in folders:
    kml.append(f"<Folder><name>{escape(title)} ({len(df)})</name>\n")
    for r in df.itertuples():
        a = aoi_i.loc[r.AOI_ID]
        kml.append(placemark(r.TA_ID, r.Polygon_WKT, by_t.get(r.TA_ID, empty),
                             [("AOI", f"{r.AOI_ID} {a.AOI_Name}"), ("Categoria", f"{a.Category} / {a.Subcategory}"), ("Area km2", r.Target_Area_km2), ("Tipo", r.TA_Type)]))
    kml.append("</Folder>\n")
kml.append(f"<Folder><name>Coverage Areas ({len(ca)})</name>\n")
for r in ca.itertuples():
    a = aoi_i.loc[r.AOI_ID]
    kml.append(placemark(r.CA_ID, r.Polygon_WKT, by_c.get(r.CA_ID, empty), [("AOI", f"{r.AOI_ID} {a.AOI_Name}"), ("Categoria", f"{a.Category} / {a.Subcategory}"), ("Area km2", r.Coverage_Area_km2)]))
kml.append("</Folder></Document></kml>\n")
path = f"{OUT}/EO_SAR_Simulation_UDM384_202701.kml"
open(path, "w", encoding="utf-8").write("".join(kml)); ET.parse(path)
print(f"XLSX: {xlsx}\nKML:  {path} ({len(ta)} TA + {len(ca)} CA placemarks)")
