#!/usr/bin/env python3

import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import escape

import pandas as pd

def validate_outputs(csv_path, kml_path):
    csv_path = Path(csv_path)
    kml_path = Path(kml_path)

    for path in (csv_path, kml_path):
        if not path.is_file():
            raise FileNotFoundError(path)

        if path.stat().st_size == 0:
            raise ValueError(f"Empty file: {path}")

    df = pd.read_csv(csv_path)

    tree = ET.parse(kml_path)

    ns = {
        "kml": "http://www.opengis.net/kml/2.2"
    }

    placemarks = tree.findall(
        ".//kml:Placemark", ns
    )

    if len(df) != len(placemarks):
        raise ValueError(
            "CSV/KML record count mismatch"
        )

    if df["AOI_ID"].isna().any():
        raise ValueError("Missing AOI IDs")

    if df["AOI_ID"].duplicated().any():
        raise ValueError("Duplicate AOI IDs")

    print("Output validation: PASS")
    print(f"CSV records: {len(df)}")
    print(f"KML placemarks: {len(placemarks)}")
# ============================================================
# PATHS
# ============================================================

ROOT = Path(__file__).resolve().parent

INPUT_DIR = ROOT / "input"
OUTPUT_DIR = ROOT / "output"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

AOI_MASTER_FILE = INPUT_DIR / "AOI_Master_UDM_384.csv"
RU_AOI_KML = INPUT_DIR / "RU_AOI.kml"

OUTPUT_CSV = OUTPUT_DIR / "AOI_Master_UDM_Extended.csv"
OUTPUT_KML = OUTPUT_DIR / "AOI_Master_UDM_Extended.kml"

# ============================================================
# HELPERS
# ============================================================

AOI_ID_REGEX = re.compile(r"AOI(\d+)")


def get_last_aoi_id(df):
    max_id = 0

    for val in df["AOI_ID"].astype(str):
        m = AOI_ID_REGEX.match(val)

        if m:
            max_id = max(
                max_id,
                int(m.group(1))
            )

    return max_id


def polygon_centroid(coords):

    lons = [x[0] for x in coords]
    lats = [x[1] for x in coords]

    return (
        sum(lats) / len(lats),
        sum(lons) / len(lons)
    )


def polygon_bbox(coords):

    lons = [x[0] for x in coords]
    lats = [x[1] for x in coords]

    return (
        min(lats),
        max(lats),
        min(lons),
        max(lons)
    )


def area_from_bbox(min_lat, max_lat, min_lon, max_lon):

    mean_lat = (min_lat + max_lat) / 2

    height_km = abs(max_lat - min_lat) * 111.32

    width_km = (
        abs(max_lon - min_lon)
        * 111.32
        * math.cos(math.radians(mean_lat))
    )

    area = width_km * height_km

    return area, width_km, height_km


# ============================================================
# LOAD MASTER AOI
# ============================================================

print("Loading AOI master...")

master = pd.read_csv(AOI_MASTER_FILE)

last_id = get_last_aoi_id(master)

next_id = last_id + 1

# ============================================================
# PARSE KML
# ============================================================

print("Parsing RU_AOI.kml...")

ns = {
    "kml": "http://www.opengis.net/kml/2.2"
}

tree = ET.parse(RU_AOI_KML)

root = tree.getroot()

new_rows = []

for placemark in root.findall(".//kml:Placemark", ns):

    name_el = placemark.find("kml:name", ns)

    desc_el = placemark.find("kml:description", ns)

    coord_el = placemark.find(
        ".//kml:coordinates",
        ns
    )

    if coord_el is None:
        continue

    polygon_text = coord_el.text.strip()

    points = []

    for item in polygon_text.split():

        lon, lat, *_ = item.split(",")

        points.append(
            (
                float(lon),
                float(lat)
            )
        )

    min_lat, max_lat, min_lon, max_lon = (
        polygon_bbox(points)
    )

    lat_c, lon_c = polygon_centroid(points)

    area_km2, width_km, height_km = (
        area_from_bbox(
            min_lat,
            max_lat,
            min_lon,
            max_lon
        )
    )

    aoi_id = f"AOI{next_id:03d}"

    next_id += 1

    new_rows.append({

        "AOI_ID": aoi_id,

        "AOI_Name":
            desc_el.text.strip()
            if desc_el is not None
            else name_el.text.strip(),

        "Category":
            "Military",

        "Subcategory":
            "Air Base",

        "Country":
            "Russia",

        "Region":
            "Russia",

        "Latitude_dd":
            lat_c,

        "Longitude_dd":
            lon_c,

        "Min_Lat_dd":
            min_lat,

        "Max_Lat_dd":
            max_lat,

        "Min_Lon_dd":
            min_lon,

        "Max_Lon_dd":
            max_lon,

        "AOI_Area_km2":
            round(area_km2, 3),

        "Priority_Tier":
            "Tier 1",

        "Verification_Status":
            "USER_PROVIDED",

        "Notes":
            name_el.text
            if name_el is not None
            else "",

        "Parent_AOI_ID":
            "",

        "UDM_Eligible":
            True,

        "Record_Role":
            "UDM_AOI",

        "Origin_Type":
            "KML_IMPORT",

        "Length_km":
            round(height_km, 3),

        "Width_km":
            round(width_km, 3)

    })

# ============================================================
# APPEND
# ============================================================

ru_df = pd.DataFrame(new_rows)

extended = pd.concat(
    [
        master,
        ru_df
    ],
    ignore_index=True
)

# ============================================================
# SAVE CSV
# ============================================================

extended.to_csv(
    OUTPUT_CSV,
    index=False
)

print(
    f"CSV written -> {OUTPUT_CSV}"
)

# ============================================================
# SAVE KML
# ============================================================

with open(
    OUTPUT_KML,
    "w",
    encoding="utf-8"
) as f:

    f.write(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
    )

    f.write(
        '<kml xmlns="http://www.opengis.net/kml/2.2">\n'
    )

    f.write("<Document>\n")

    for _, row in extended.iterrows():

        min_lat = row["Min_Lat_dd"]
        max_lat = row["Max_Lat_dd"]
        min_lon = row["Min_Lon_dd"]
        max_lon = row["Max_Lon_dd"]

        coords = (
            f"{min_lon},{min_lat},0 "
            f"{max_lon},{min_lat},0 "
            f"{max_lon},{max_lat},0 "
            f"{min_lon},{max_lat},0 "
            f"{min_lon},{min_lat},0"
        )

        f.write("<Placemark>\n")

        f.write(
            f"<name>{escape(str(row['AOI_ID']))}</name>\n"
        )
        
        f.write(
            f"<description>"
            f"{escape(str(row['AOI_Name']))}"
            f"</description>\n"
        )

        f.write(
            "<Polygon><outerBoundaryIs>"
            "<LinearRing><coordinates>"
        )

        f.write(coords)

        f.write(
            "</coordinates></LinearRing>"
            "</outerBoundaryIs></Polygon>"
        )

        f.write("</Placemark>\n")

    f.write("</Document></kml>")

print(
    f"KML written -> {OUTPUT_KML}"
)

print(
    f"Master AOI count : {len(master)}"
)

print(
    f"Imported RU AOI : {len(ru_df)}"
)

print(
    f"Extended AOI count : {len(extended)}"
)
validate_outputs(OUTPUT_CSV, OUTPUT_KML)
