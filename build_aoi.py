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
