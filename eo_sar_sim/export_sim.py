#!/usr/bin/env python3
"""Export the v2 simulation to XLSX and KML. KPIs are computed on the simulated month (In_Month / In_Month_Catalog).
Usage: python3 -I export_sim.py <AOI_Master_UDM_384.csv> <output_dir>
"""
import json, os, sys
sys.dont_write_bytecode = True; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from simulator.output import write_geo, kml_threshold_mb
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape
import pandas as pd

AOI_CSV, OUT = sys.argv[1], sys.argv[2]
ar_all = pd.read_csv(f"{OUT}/AR_Catalog.csv"); sc_all = pd.read_csv(f"{OUT}/Scene_Production.csv")
ta = pd.read_csv(f"{OUT}/Target_Areas.csv"); ca = pd.read_csv(f"{OUT}/Coverage_Areas.csv"); aoi = pd.read_csv(AOI_CSV)
run = json.load(open(f"{OUT}/Run_Summary.json"))
ar = ar_all[ar_all.In_Month_Catalog].copy(); sc = sc_all[sc_all.In_Month].copy()
sc["Day"] = pd.to_datetime(sc.Planned_Acq_Time_UTC).dt.strftime("%Y-%m-%d"); sc["Acquired"] = (sc.Simulated_Outcome == "Acquired").astype(int)
ar_n = ar.groupby("AR_ID").size()  # placeholder for readability

# scene counts per AR within the month
sc_per_ar = sc.groupby("AR_ID").size().rename("Scenes_In_Month")
ar = ar.merge(sc_per_ar, on="AR_ID", how="left").fillna({"Scenes_In_Month": 0})
trig = ar[ar.AR_Mode == "Triggered"]

def agg(df, keys):
    return (df.groupby(keys).agg(AR=("AR_ID", "count"), Scenes=("Scenes_In_Month", "sum")).reset_index())
by_aoi = agg(ar, ["AOI_ID", "AOI_Name", "AOI_Category", "AOI_Subcategory"]).sort_values("Scenes", ascending=False)
by_aoi = by_aoi.merge(aoi[["AOI_ID", "AOI_Area_km2", "Priority_Tier"]], on="AOI_ID", how="left")
by_cat = ar.groupby("AOI_Category").agg(AOI=("AOI_ID", "nunique"), AR=("AR_ID", "count"), Scenes=("Scenes_In_Month", "sum")).reset_index().sort_values("Scenes", ascending=False)
by_class = agg(ar, ["AR_Class"])
trig_x_cat = pd.crosstab(trig.Trigger_Type, trig.AOI_Category, margins=True, margins_name="Total").reset_index()
by_trig = trig.groupby("Trigger_Type").agg(AR=("AR_ID", "count"), Scenes=("Scenes_In_Month", "sum"), AOI=("AOI_ID", "nunique"),
                                           Window_h_median=("Acq_Window_Hours", "median"), Latency_min_median=("Submission_Latency_Min", "median")).reset_index()
lat = trig[trig.Series_Seq.fillna(1) == 1].groupby("Trigger_Type").Submission_Latency_Min.median().rename("Latency_first_AR_min_median")
by_trig = by_trig.drop(columns="Latency_min_median").merge(lat, on="Trigger_Type", how="left")
by_mode = sc.groupby(["Sensor_Type", "Acquisition_Mode", "AR_Class"]).agg(Scenes=("Scene_ID", "count"), Acquired=("Acquired", "sum")).reset_index()
by_mode["Success_pct"] = (100 * by_mode.Acquired / by_mode.Scenes).round(1)
by_prio = ar.groupby("Priority").agg(AR=("AR_ID", "count"), Scenes=("Scenes_In_Month", "sum")).reset_index(); by_prio["AR_pct"] = (100 * by_prio.AR / len(ar)).round(1)
win = ar.groupby("AR_Class").Acq_Window_Hours.describe()[["count", "min", "50%", "max"]].round(1).reset_index().rename(columns={"50%": "median"})
by_day = sc.groupby(["Day", "AR_Class"]).size().unstack(fill_value=0).reset_index(); by_day["Total"] = by_day.drop(columns="Day").sum(axis=1)
cue = ar_all[ar_all.AR_Class == "CUE"]
summary = pd.DataFrame([
    ("Versione del simulatore", run.get("simulator_version") or "precedente al versioning"),
    ("Input AOI", f"AOI_Master_UDM_384 ({len(aoi)} AOI)"), ("Mese simulato", f"mese generico di {(pd.Timestamp(run['month']['end_exclusive']) - pd.Timestamp(run['month']['start'])).days} giorni (nessuna stagionalita': illuminazione, meteo, eventi naturali non modellati)"),
    ("Periodo simulato", f"mese + {run['simulated_period']['warmup_days']} giorni prima e {run['simulated_period']['cooldown_days']} giorni dopo"),
    ("Obiettivo scene / scostamento", f"{run['scene_target']} / {run['deviation_from_target_pct']:+.1f}% (tolleranza {100 * run['tolerance']:.0f}%)"),
    ("Scene nel mese", len(sc)), ("AR inviate nel mese", len(ar)),
    *[(f"  AR {c}", int(n)) for c, n in ar.AR_Class.value_counts().items()],
    *[(f"  Scene {c}", int(n)) for c, n in sc.AR_Class.value_counts().items()],
    ("Scene EO / SAR", f"{int((sc.Sensor_Type == 'EO').sum())} / {int((sc.Sensor_Type == 'SAR').sum())}"),
    ("Scene acquisite (esito simulato)", f"{100 * sc.Acquired.mean():.1f}%"), ("AOI con almeno una AR", ar.AOI_ID.nunique()),
    ("Tip&Cue / scene a bassa risoluzione acquisite", f"{len(cue)} / {int(((sc_all.AR_Class == 'PLANNED_COVERAGE') & (sc_all.Simulated_Outcome == 'Acquired')).sum())}"),
    ("Scene/giorno (min / media / max)", f"{by_day.Total.min()} / {by_day.Total.mean():.0f} / {by_day.Total.max()}")], columns=["Metrica", "Valore"])

xlsx = f"{OUT}/EO_SAR_Simulation.xlsx"
with pd.ExcelWriter(xlsx, engine="xlsxwriter") as xw:
    sheets = [("Summary", summary), ("AR_Catalog", ar_all), ("Scene_Production", sc_all), ("By_AOI", by_aoi), ("By_AOI_Category", by_cat),
              ("By_AR_Class", by_class), ("Trigger_x_AOI_Category", trig_x_cat), ("By_Trigger", by_trig), ("By_Mode", by_mode), ("By_Priority", by_prio),
              ("Window_Hours", win), ("By_Day", by_day), ("Target_Areas", ta.drop(columns=["Polygon_WKT"])), ("Coverage_Areas", ca.drop(columns=["Polygon_WKT"]))]
    hdr = xw.book.add_format({"bold": True, "bg_color": "#1F3A5F", "font_color": "#FFFFFF", "border": 1})
    for name, df in sheets:
        ws = xw.book.add_worksheet(name)        # cells written column by column with xlsxwriter: pandas' cell-by-cell formatter took most of the step
        for j, col in enumerate(df.columns):
            v = df[col]; ws.write_column(1, j, v.astype(object).where(v.notna(), None).tolist())
            ws.write(0, j, col, hdr); ws.set_column(j, j, min(max(len(str(col)), max([0] + df[col].astype(str).str.len().head(500).fillna(0).astype(int).tolist())) + 2, 42))
        ws.freeze_panes(1, 0)
        if name != "Summary": ws.autofilter(0, 0, len(df), len(df.columns) - 1)
    ch = xw.book.add_chart({"type": "column", "subtype": "stacked"}); n = len(by_day)
    for col in by_day.columns[1:-1]:
        j = by_day.columns.get_loc(col); ch.add_series({"name": col, "categories": ["By_Day", 1, 0, n, 0], "values": ["By_Day", 1, j, n, j]})
    ch.set_title({"name": "Scene per giorno e classe"}); ch.set_size({"width": 820, "height": 340}); xw.sheets["By_Day"].insert_chart("H2", ch)

def ring(wkt):
    return " ".join(f"{p.split()[0]},{p.split()[1]},0" for p in wkt[len("POLYGON(("):-2].split(","))
def style_for(n): return "none" if n == 0 else "low" if n < 20 else "mid" if n < 100 else "high"
STYLES = {"none": ("80808080", "40808080"), "low": ("ff2db84d", "602db84d"), "mid": ("ff1fa5f0", "601fa5f0"), "high": ("ff2828dc", "602828dc")}
def table(rows): return "<table>" + "".join(f"<tr><td><b>{escape(str(k))}</b></td><td>{escape(str(v))}</td></tr>" for k, v in rows) + "</table>"
def stats(sub):
    n = int(sub.Scenes_In_Month.sum())
    return n, [("AR nel mese", len(sub)), ("Scene nel mese", n), ("Scene per modo", ", ".join(f"{m}: {int(v)}" for m, v in sub.groupby("Acquisition_Mode").Scenes_In_Month.sum().items() if v) or "-"),
               ("Classi", ", ".join(f"{k}: {v}" for k, v in sub.AR_Class.value_counts().items()) or "-"), ("Trigger", ", ".join(f"{k}: {v}" for k, v in sub.Trigger_Type.value_counts().items()) or "-"),
               ("Priorita'", ", ".join(f"{p}: {c}" for p, c in sub.Priority.value_counts().sort_index().items()) or "-")]
def poly(pid, wkt, sub, rows):
    n, st = stats(sub)
    return (f"<Placemark><name>{escape(pid)}</name><styleUrl>#{style_for(n)}</styleUrl><description><![CDATA[{table([('ID', pid), *rows, *st])}]]></description>"
            f"<Polygon><outerBoundaryIs><LinearRing><coordinates>{ring(wkt)}</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark>\n")

aoi_i = aoi.set_index("AOI_ID"); empty = ar.iloc[0:0]
by_t = {k: g for k, g in ar[ar.Collection_Type == "Target"].groupby("TA_ID")}; by_c = {k: g for k, g in ar[ar.Collection_Type == "Coverage"].groupby("CA_ID")}
kml = ['<?xml version="1.0" encoding="UTF-8"?>\n<kml xmlns="http://www.opengis.net/kml/2.2"><Document>\n<name>EO/SAR simulation - UDM-384 (generic month)</name>\n',
       "<description>Colore per scene del mese: grigio=0, verde &lt;20, arancio &lt;100, rosso &#8805;100</description>\n"]
for k, (line, fill) in STYLES.items():
    kml.append(f'<Style id="{k}"><LineStyle><color>{line}</color><width>1.5</width></LineStyle><PolyStyle><color>{fill}</color></PolyStyle></Style>\n')
kml.append('<Style id="cue"><IconStyle><color>ff00a5ff</color><scale>0.5</scale></IconStyle></Style>\n')
for title, df in [("Target Areas (siti)", ta[ta.TA_Type == "AOI_SITE"]), ("Disaster AOI (triggered)", ta[ta.TA_Type == "DISASTER_AOI"]), ("Event TA (triggered su AOI estese)", ta[ta.TA_Type == "EVENT"])]:
    kml.append(f"<Folder><name>{escape(title)} ({len(df)})</name>\n")
    for r in df.itertuples():
        a = aoi_i.loc[r.AOI_ID]
        kml.append(poly(r.TA_ID, r.Polygon_WKT, by_t.get(r.TA_ID, empty), [("AOI", f"{r.AOI_ID} {a.AOI_Name}"), ("Categoria", f"{a.Category} / {a.Subcategory}"), ("Area km2", r.Target_Area_km2), ("Tipo", r.TA_Type)]))
    kml.append("</Folder>\n")
kml.append(f"<Folder><name>Coverage Areas ({len(ca)})</name>\n")
for r in ca.itertuples():
    a = aoi_i.loc[r.AOI_ID]
    kml.append(poly(r.CA_ID, r.Polygon_WKT, by_c.get(r.CA_ID, empty), [("AOI", f"{r.AOI_ID} {a.AOI_Name}"), ("Categoria", f"{a.Category} / {a.Subcategory}"), ("Area km2", r.Coverage_Area_km2)]))
kml.append("</Folder>\n")
cues = ar[ar.AR_Class == "CUE"].merge(ta[["TA_ID", "Center_Lat", "Center_Lon"]], on="TA_ID", how="left")
kml.append(f"<Folder><name>Tip&amp;Cue: target ad alta risoluzione ({len(cues)})</name><visibility>0</visibility>\n")
for r in cues.itertuples():
    kml.append(f"<Placemark><visibility>0</visibility><name>{escape(r.AR_ID)}</name><styleUrl>#cue</styleUrl><description><![CDATA[{table([('TA', r.TA_ID), ('AOI', r.AOI_ID), ('Modo', r.Acquisition_Mode), ('Priorita', r.Priority), ('Scena origine', r.Parent_Scene_ID), ('Finestra h', r.Acq_Window_Hours), ('Invio', r.Submission_Time_UTC)])}]]></description>"
               f"<Point><coordinates>{r.Center_Lon},{r.Center_Lat},0</coordinates></Point></Placemark>\n")
kml.append("</Folder></Document></kml>\n")
path = write_geo(f"{OUT}/EO_SAR_Simulation", "".join(kml), kml_threshold_mb(OUT)); ET.parse(path) if path.endswith(".kml") else None
print(f"XLSX: {xlsx}\nKML:  {path}")
