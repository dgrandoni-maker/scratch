#!/usr/bin/env python3

import math
import pandas as pd
import xml.etree.ElementTree as ET


# ============================================================
# CONFIG
# ============================================================

INPUT_CSV = "output/RU_Airbases.csv"

OUTPUT_CSV = "output/RU_AOI.csv"
OUTPUT_KML = "output/RU_AOI.kml"

AOI_HALF_SIZE_KM = 2.5


# ============================================================
# GEOMETRY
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


def build_square(lat, lon, half_size_km):

    dlat = km_to_lat(half_size_km)

    dlon = km_to_lon(
        half_size_km,
        lat
    )

    nw = (
        lat + dlat,
        lon - dlon
    )

    ne = (
        lat + dlat,
        lon + dlon
    )

    se = (
        lat - dlat,
        lon + dlon
    )

    sw = (
        lat - dlat,
        lon - dlon
    )

    return [
        nw,
        ne,
        se,
        sw,
        nw
    ]


# ============================================================
# LOAD AIRBASES
# ============================================================

df = pd.read_csv(INPUT_CSV)

records = []


# ============================================================
# BUILD AOI
# ============================================================

for _, row in df.iterrows():

    lat = float(row["Latitude"])
    lon = float(row["Longitude"])

    polygon = build_square(
        lat,
        lon,
        AOI_HALF_SIZE_KM
    )

    aoi_id = row["AOI_ID"]

    records.append({

        "AOI_ID":
            aoi_id,

        "Base_ID":
            row["Base_ID"],

        "Base_Name":
            row["Base_Name"],

        "Center_Lat":
            lat,

        "Center_Lon":
            lon,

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

aoi_df = pd.DataFrame(records)

aoi_df.to_csv(
    OUTPUT_CSV,
    index=False
)
