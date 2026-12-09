"""AOI editing support: geometry maths, KML import, AOI sets (CSV + KML written together, same schema as the master files)."""
import math, os, re
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape
import pandas as pd

R_KM = 6371.0088
# attributes the editor exposes (other columns of the master CSV are preserved untouched for existing AOI)
EDIT_COLS = ["AOI_ID", "AOI_Name", "Category", "Subcategory", "Country", "Region", "Priority_Tier", "Parent_AOI_ID", "UDM_Eligible", "Hazard_Context", "Notes"]


def _unwrap(poly):
    out = [poly[0]]
    for la, lo in poly[1:]:
        pl = out[-1][1]
        while lo - pl > 180: lo -= 360
        while lo - pl < -180: lo += 360
        out.append((la, lo))
    return out


def area_km2(poly):
    """Area of a lat/lon polygon (open ring) with a spherical Lambert azimuthal equal-area projection centred on the polygon."""
    p = _unwrap([tuple(v) for v in poly]); la0 = sum(v[0] for v in p) / len(p); lo0 = sum(v[1] for v in p) / len(p)
    f0, l0 = math.radians(la0), math.radians(lo0); xs = []
    for la, lo in p:
        f, l = math.radians(la), math.radians(lo) - l0
        k = math.sqrt(2 / max(1e-12, 1 + math.sin(f0) * math.sin(f) + math.cos(f0) * math.cos(f) * math.cos(l)))
        xs.append((R_KM * k * math.cos(f) * math.sin(l), R_KM * k * (math.cos(f0) * math.sin(f) - math.sin(f0) * math.cos(f) * math.cos(l))))
    return abs(sum(xs[i][0] * xs[(i + 1) % len(xs)][1] - xs[(i + 1) % len(xs)][0] * xs[i][1] for i in range(len(xs)))) / 2


def geom_fields(poly):
    p = _unwrap([tuple(v) for v in poly]); las = [v[0] for v in p]; los = [v[1] for v in p]
    a2 = cx = cy = 0.0                                   # planar centroid (lon, lat)
    for i in range(len(p)):
        x0, y0, x1, y1 = p[i][1], p[i][0], p[(i + 1) % len(p)][1], p[(i + 1) % len(p)][0]; c = x0 * y1 - x1 * y0
        a2 += c; cx += (x0 + x1) * c; cy += (y0 + y1) * c
    clon, clat = (cx / (3 * a2), cy / (3 * a2)) if abs(a2) > 1e-12 else (sum(los) / len(los), sum(las) / len(las))
    return dict(Latitude_dd=round(clat, 8), Longitude_dd=round(clon, 8), Min_Lat_dd=round(min(las), 8), Max_Lat_dd=round(max(las), 8),
                Min_Lon_dd=round(min(los), 8), Max_Lon_dd=round(max(los), 8), AOI_Area_km2=round(area_km2(poly), 6))


def _loc(tag): return tag.rsplit("}", 1)[-1]


def parse_kml_text(text):
    """Placemarks with polygons -> [{attrs, poly [[lat, lon], ...] (open ring)}]; returns (features, notes)."""
    root = ET.fromstring(text.encode("utf-8") if isinstance(text, str) else text); feats, notes, skipped = [], [], 0
    for pm in (e for e in root.iter() if _loc(e.tag) == "Placemark"):
        name = desc = None; attrs = {}
        for ch in pm:
            t = _loc(ch.tag)
            if t == "name": name = (ch.text or "").strip()
            elif t == "description": desc = re.sub(r"<[^>]+>", " ", ch.text or "").strip()
        for d in (e for e in pm.iter() if _loc(e.tag) == "Data"):
            v = next((x.text for x in d if _loc(x.tag) == "value"), None)
            if d.get("name") in EDIT_COLS and v not in (None, ""): attrs[d.get("name")] = v.strip()
        polys = [e for e in pm.iter() if _loc(e.tag) == "Polygon"]
        if not polys: skipped += 1; continue
        for k, pg in enumerate(polys):
            co = next((e for e in pg.iter() if _loc(e.tag) == "coordinates"), None)
            pts = [[float(v) for v in c.split(",")[:2]] for c in (co.text or "").split() if "," in c]
            ring = [[la, lo] for lo, la in pts]
            if len(ring) > 1 and ring[0] == ring[-1]: ring = ring[:-1]
            if len(ring) < 3: skipped += 1; continue
            a = dict(attrs)
            if "AOI_ID" not in a:
                if name and re.fullmatch(r"[\w.\-]+", name): a["AOI_ID"] = name; a.setdefault("AOI_Name", desc or name)
                else: a["AOI_Name"] = a.get("AOI_Name") or name or desc or ""
            if k and "AOI_ID" in a: a["AOI_ID"] = f"{a['AOI_ID']}-{k + 1}"
            feats.append(dict(attrs=a, poly=ring))
    if skipped: notes.append(f"{skipped} elementi senza poligono valido ignorati (punti, linee o poligoni con meno di 3 vertici)")
    return feats, notes


def _bool(v):
    if isinstance(v, str): return v.strip().lower() in ("1", "true", "yes", "si")
    return bool(v)


def read_set(csv_path, kml_path):
    from .geo import read_kml_polygons
    aoi = pd.read_csv(csv_path); polys = read_kml_polygons(kml_path)
    return aoi, {k: [[la, lo] for lo, la in v[:-1]] if v[0] == v[-1] else [[la, lo] for lo, la in v] for k, v in polys.items()}


def features_json(aoi, polys, geometry_cfg):
    out = []
    for r in aoi.to_dict("records"):
        if r["AOI_ID"] not in polys: continue
        f = lambda k: ("" if pd.isna(r.get(k)) else r.get(k))
        a = {c: f(c) for c in EDIT_COLS}; a["UDM_Eligible"] = _bool(f("UDM_Eligible")) if f("UDM_Eligible") != "" else False
        out.append(dict(id=r["AOI_ID"], attrs=a, poly=polys[r["AOI_ID"]], area=round(float(r["AOI_Area_km2"]), 1)))
    return out


def write_set(base_csv, base_kml, features, out_dir):
    """features: [{orig_id (or None), attrs, poly}] -> out_dir/AOI.csv + AOI.kml. Geometry-derived columns are recomputed for new and moved AOI."""
    base, bpolys = read_set(base_csv, base_kml); cols = list(base.columns); by_id = {r["AOI_ID"]: r for r in base.to_dict("records")}
    rows, kml_ids = [], set()
    for ft in features:
        a = ft["attrs"]; old = by_id.get(ft.get("orig_id"))
        row = dict(old) if old else {c: None for c in cols}
        for c in EDIT_COLS:
            if c in a: row[c] = None if a[c] in ("", None) else a[c]
        row["UDM_Eligible"] = _bool(a.get("UDM_Eligible", row.get("UDM_Eligible")))
        poly = ft["poly"]; moved = old is None or [[round(x, 6) for x in v] for v in poly] != [[round(x, 6) for x in v] for v in bpolys.get(ft["orig_id"], [])]
        if moved:
            row.update(geom_fields(poly)); row["Geometry_CRS"] = "EPSG:4326"; row["Area_Calculation_Method"] = "LAEA_SPHERE"
            for c in ("Area_Projection", "Area_Check_Delta_pct", "Legacy_AOI_Area_km2", "Length_km", "Width_km", "Azimuth_deg"): row[c] = None
            row["Geometry_Verification"] = "EDITED_UI"
        if old is None:
            row.update(Record_Role="UDM_AOI", Origin_Type="USER_UI", Approval_Status="USER_EDITED", Verification_Status="USER_DEFINED")
        row["_poly"] = poly; rows.append(row)
    os.makedirs(out_dir, exist_ok=True)
    df = pd.DataFrame([{c: r.get(c) for c in cols} for r in rows], columns=cols)
    df.to_csv(os.path.join(out_dir, "AOI.csv"), index=False, encoding="utf-8-sig")
    k = ['<?xml version="1.0" encoding="utf-8"?>', '<kml xmlns="http://www.opengis.net/kml/2.2"><Document><name>AOI set</name>',
         '<Style id="s"><LineStyle><color>ff0000ff</color><width>2</width></LineStyle><PolyStyle><fill>0</fill></PolyStyle></Style>']
    for r in rows:
        ring = r["_poly"] + [r["_poly"][0]]
        data = "".join(f'<Data name="{c}"><value>{"" if pd.isna(r.get(c)) else escape(str(r.get(c)))}</value></Data>' for c in cols if r.get(c) is not None or c in EDIT_COLS)
        k.append(f'<Placemark><name>{escape(str(r["AOI_ID"]))} {escape(str(r["AOI_Name"] or ""))}</name><styleUrl>#s</styleUrl><ExtendedData>{data}</ExtendedData>'
                 f'<Polygon><outerBoundaryIs><LinearRing><coordinates>{" ".join(f"{lo:.10g},{la:.10g},0" for la, lo in ring)}</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark>')
    k.append("</Document></kml>")
    open(os.path.join(out_dir, "AOI.kml"), "w", encoding="utf-8").write("\n".join(k))
    return df
