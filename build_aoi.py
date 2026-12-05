#!/usr/bin/env python3

import math
import os
import pandas as pd
import xml.etree.ElementTree as ET


# ============================================================
# CONFIG
# ============================================================

INPUT_CSV = "output/RU_Airbases.csv"

OUTPUT_DIR = "output"

OUTPUT_CSV = f"{OUTPUT_DIR}/RU_AOI.csv"
OUTPUT_KML = f"{OUTPUT_DIR}/RU_AOI.kml"

AOI_HALF_SIZE_KM = 2.5


# ============================================================
# PREPARE OUTPUT DIRECTORY
# ============================================================

os.makedirs(
    OUTPUT_DIR,
    exist_ok=True
)


# ============================================================
# GEOMETRY FUNCTIONS
# ============================================================

def km_to_lat(km):

    return km / 111.32


def km_to_lon(km, latitude):

    return km / (
        111.32 *
        math.cos(
            math.radians(latitude)
        )
    )


def build_square(
    latitude,
    longitude,
    half_size_km
):

    dlat = km_to_lat(
        half_size_km
    )

    dlon = km_to_lon(
        half_size_km,
        latitude
    )

    nw = (
        latitude + dlat,
        longitude - dlon
    )

    ne = (
        latitude + dlat,
        longitude + dlon
    )

    se = (
        latitude - dlat,
        longitude + dlon
    )

    sw = (
        latitude - dlat,
        longitude - dlon
    )

    return [
        nw,
        ne,
        se,
        sw,
        nw
    ]


# ============================================================
# LOAD INPUT CSV
# ============================================================

if not os.path.exists(INPUT_CSV):

    raise FileNotFoundError(
        f"Missing input file: {INPUT_CSV}"
    )

df = pd.read_csv(INPUT_CSV)

if len(df) == 0:

    raise RuntimeError(
        "RU_Airbases.csv is empty"
    )


# ============================================================
# BUILD AOI RECORDS
# ============================================================

records = []

for _, row in df.iterrows():

    if pd.isna(row["Latitude"]):
        continue

    if pd.isna(row["Longitude"]):
        continue

    latitude = float(
        row["Latitude"]
    )

    longitude = float(
        row["Longitude"]
    )

    polygon = build_square(
        latitude,
        longitude,
        AOI_HALF_SIZE_KM
    )

    records.append({

        "AOI_ID":
            row["AOI_ID"],

        "Base_ID":
            row["Base_ID"],

        "Base_Name":
            row["Base_Name"],

        "Center_Lat":
            latitude,

        "Center_Lon":
            longitude,

        "AOI_Size_km":
            AOI_HALF_SIZE_KM * 2,

        "NW_Lat":
            polygon[0][0],

        "NW_Lon":
            polygon[0][1],

        "NE_Lat":
            polygon[1][0],

        "NE_Lon":
            polygon[1][1],

        "SE_Lat":
            polygon[2][0],

        "SE_Lon":
            polygon[2][1],

        "SW_Lat":
            polygon[3][0],

        "SW_Lon":
            polygon[3][1]

    })


# ============================================================
# SAVE CSV
# ============================================================

aoi_df = pd.DataFrame(
    records
)

if len(aoi_df) == 0:

    raise RuntimeError(
        "No AOI generated"
    )

aoi_df = aoi_df.sort_values(
    by="AOI_ID"
)

aoi_df.to_csv(
    OUTPUT_CSV,
    index=False
)

print(
    f"CSV written: {OUTPUT_CSV}"
)


# ============================================================
# BUILD KML
# ============================================================

kml = ET.Element(
    "kml",
    xmlns="http://www.opengis.net/kml/2.2"
)

document = ET.SubElement(
    kml,
    "Document"
)

ET.SubElement(
    document,
    "name"
).text = "RU_AOI"


for _, row in aoi_df.iterrows():

    placemark = ET.SubElement(
        document,
        "Placemark"
    )

    ET.SubElement(
        placemark,
        "name"
    ).text = row["AOI_ID"]

    ET.SubElement(
        placemark,
        "description"
    ).text = row["Base_Name"]

    polygon_elem = ET.SubElement(
        placemark,
        "Polygon"
    )

    outer = ET.SubElement(
        polygon_elem,
        "outerBoundaryIs"
    )

    ring = ET.SubElement(
        outer,
        "LinearRing"
    )

    coordinates = ET.SubElement(
        ring,
        "coordinates"
    )

    vertices = [

        (row["NW_Lon"], row["NW_Lat"]),
        (row["NE_Lon"], row["NE_Lat"]),
        (row["SE_Lon"], row["SE_Lat"]),
        (row["SW_Lon"], row["SW_Lat"]),
        (row["NW_Lon"], row["NW_Lat"])

    ]

    coordinates.text = " ".join(

        f"{lon},{lat},0"

        for lon, lat in vertices

    )


tree = ET.ElementTree(
    kml
)

tree.write(
    OUTPUT_KML,
    encoding="utf-8",
    xml_declaration=True
)

if not os.path.exists(
    OUTPUT_KML
):

    raise RuntimeError(
        f"Failed to create {OUTPUT_KML}"
    )

print(
    f"KML written: {OUTPUT_KML}"
)


# ============================================================
# REPORT
# ============================================================

print()
print("AOI GENERATED")
print(f"Records : {len(aoi_df)}")
print(f"CSV     : {OUTPUT_CSV}")
print(f"KML     : {OUTPUT_KML}")
