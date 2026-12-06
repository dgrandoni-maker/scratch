"""AOI inventory -> target areas (TA), coverage areas (CA) with their scene grid, and AOI -> trigger profiles."""
import math, re
import xml.etree.ElementTree as ET
import pandas as pd

KM_PER_DEG = 111.195


class Geo:
    pass


def wkt(ring):
    return "POLYGON((" + ",".join(f"{x:.6f} {y:.6f}" for x, y in ring) + "))"


def rect_ring(la1, la2, lo1, lo2):
    return [(lo1, la1), (lo2, la1), (lo2, la2), (lo1, la2), (lo1, la1)]


def cell_area_km2(la1, la2, lo1, lo2):
    return 6371.0088 ** 2 * math.radians(lo2 - lo1) * (math.sin(math.radians(la2)) - math.sin(math.radians(la1)))


def read_kml_polygons(path):
    k = "{http://www.opengis.net/kml/2.2}"
    polys = {}
    for pm in ET.parse(path).getroot().iter(k + "Placemark"):
        d = {x.get("name"): x.find(k + "value").text for x in pm.iter(k + "Data")}
        txt = pm.find(f".//{k}Polygon//{k}coordinates").text.split()
        polys[d["AOI_ID"]] = [tuple(float(v) for v in p.split(",")[:2]) for p in txt]
    return polys


def tile(la1, la2, lo1, lo2, n):
    """Grid of >= n cells covering the rectangle, as close as possible to n cells and to square cells."""
    h = (la2 - la1) * KM_PER_DEG
    w = (lo2 - lo1) * KM_PER_DEG * math.cos(math.radians((la1 + la2) / 2))
    best = None
    for cols in range(1, n + 1):
        rows = math.ceil(n / cols)
        key = (cols * rows - n) / n + 0.5 * abs(math.log((w / cols) / (h / rows)))
        if best is None or key < best[0]: best = (key, cols, rows)
    _, cols, rows = best
    las = [la1 + (la2 - la1) * i / rows for i in range(rows + 1)]
    los = [lo1 + (lo2 - lo1) * j / cols for j in range(cols + 1)]
    return [(las[i], las[i + 1], los[j], los[j + 1]) for i in range(rows) for j in range(cols)]


def aoi_trigger_profiles(aoi, rules):
    """First matching rule wins. Returns {AOI_ID: {trigger: weight}}; raises if some AOI matches no rule."""
    comp = []
    for r in rules:
        comp.append((r.get("category"),
                     re.compile(r["subcategory_regex"], re.I) if "subcategory_regex" in r else None,
                     re.compile(r["hazard_regex"], re.I) if "hazard_regex" in r else None, r["triggers"]))
    out, missing = {}, []
    for r in aoi.itertuples():
        sub = str(r.Subcategory) if pd.notna(r.Subcategory) else ""
        hz = str(r.Hazard_Context) if pd.notna(r.Hazard_Context) else ""
        for cat, sre, hre, trig in comp:
            if cat is not None and r.Category != cat: continue
            if sre is not None and not sre.search(sub): continue
            if hre is not None and not hre.search(hz): continue
            out[r.AOI_ID] = dict(trig); break
        else:
            missing.append(r.AOI_ID)
    if missing:
        raise ValueError(f"{len(missing)} AOI match no events.aoi_rules rule, e.g. {missing[:5]}")
    return out


def build_geo(aoi_csv, aoi_kml, cfg, eligible_only=False):
    g = Geo()
    aoi = pd.read_csv(aoi_csv)
    if eligible_only: aoi = aoi[aoi.UDM_Eligible].copy()
    aoi = aoi.reset_index(drop=True)
    aoi["Tier"] = aoi.Priority_Tier.fillna("UNSET")
    geo, cov, sen = cfg["geometry"], cfg["coverage"], cfg["sensors"]["modes"]
    aoi["Kind"] = aoi.apply(lambda r: "disaster" if r.Category == geo["disaster_category"]
                            else ("coverage" if r.AOI_Area_km2 > geo["site_max_area_km2"] else "site"), axis=1)
    polys = read_kml_polygons(aoi_kml)
    missing = set(aoi.AOI_ID) - set(polys)
    if missing: raise ValueError(f"KML is missing polygons for {sorted(missing)[:5]}")
    g.aoi = aoi.set_index("AOI_ID")
    g.profiles = aoi_trigger_profiles(aoi, cfg["events"]["aoi_rules"])

    # TA: one per site / disaster AOI
    g.ta_rows = []
    for r in aoi[aoi.Kind != "coverage"].itertuples():
        g.ta_rows.append(dict(TA_ID=f"TA-{r.AOI_ID}", AOI_ID=r.AOI_ID, TA_Type="AOI_SITE" if r.Kind == "site" else "DISASTER_AOI",
                              Monitoring_Mode="Planned" if r.Kind == "site" else "Triggered",
                              Target_Area_km2=round(r.AOI_Area_km2, 3), Center_Lat=r.Latitude_dd, Center_Lon=r.Longitude_dd,
                              Min_Lat=r.Min_Lat_dd, Max_Lat=r.Max_Lat_dd, Min_Lon=r.Min_Lon_dd, Max_Lon=r.Max_Lon_dd,
                              Parent_Scene_ID=None, Polygon_WKT=wkt(polys[r.AOI_ID])))
    g.ta_by_id = {t["TA_ID"]: t for t in g.ta_rows}
    g.site_ta_ids = [t["TA_ID"] for t in g.ta_rows if t["TA_Type"] == "AOI_SITE"]

    # CA: grid over each extended AOI; each CA has its scene grid and mode
    ov = cov["overlap_fraction"]
    g.ca_rows, g.ca_cells = [], {}
    for r in aoi[aoi.Kind == "coverage"].itertuples():
        assert r.Max_Lon_dd > r.Min_Lon_dd and r.Max_Lat_dd > r.Min_Lat_dd, r.AOI_ID
        n = int(min(max(math.ceil(r.AOI_Area_km2 / geo["coverage_cell_target_km2"]), 1), geo["max_ca_per_aoi"]))
        h = (r.Max_Lat_dd - r.Min_Lat_dd) * KM_PER_DEG
        w = (r.Max_Lon_dd - r.Min_Lon_dd) * KM_PER_DEG * math.cos(math.radians(r.Latitude_dd))
        cols = max(1, round(math.sqrt(n * w / h))); rows = math.ceil(n / cols)
        la = [r.Min_Lat_dd + (r.Max_Lat_dd - r.Min_Lat_dd) * i / rows for i in range(rows + 1)]
        lo = [r.Min_Lon_dd + (r.Max_Lon_dd - r.Min_Lon_dd) * j / cols for j in range(cols + 1)]
        cells = [(la[i], la[i + 1], lo[j], lo[j + 1]) for i in range(rows) for j in range(cols)]
        tot = sum(cell_area_km2(*c) for c in cells)
        for k, (a1, a2, o1, o2) in enumerate(cells, 1):
            area = r.AOI_Area_km2 * cell_area_km2(a1, a2, o1, o2) / tot
            n_strip = math.ceil(area / (sen["STRIPMAP"]["scene_km2"] * (1 - ov)))
            mode = "STRIPMAP" if n_strip <= cov["stripmap_max_scenes"] else "SCANSAR"
            n_scenes = n_strip if mode == "STRIPMAP" else math.ceil(area / (sen["SCANSAR"]["scene_km2"] * (1 - ov)))
            scene_cells = tile(a1, a2, o1, o2, max(n_scenes, 1))
            ca_id = f"CA-{r.AOI_ID}-{k:02d}"
            g.ca_cells[ca_id] = scene_cells
            g.ca_rows.append(dict(CA_ID=ca_id, AOI_ID=r.AOI_ID, Coverage_Area_km2=round(area, 1), Coverage_Mode=mode,
                                  Scenes_Per_Pass=len(scene_cells), Min_Lat=a1, Max_Lat=a2, Min_Lon=o1, Max_Lon=o2,
                                  Polygon_WKT=wkt(rect_ring(a1, a2, o1, o2))))
    g.ca_by_id = {c["CA_ID"]: c for c in g.ca_rows}
    return g
