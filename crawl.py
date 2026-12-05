#!/usr/bin/env python3

import json
import os
import time
from datetime import datetime

import pandas as pd
import requests
import xml.etree.ElementTree as ET


# ============================================================
# CONFIG
# ============================================================

USER_AGENT = "RU-Airbase-Catalog/1.0"

WIKIDATA_ENDPOINT = "https://query.wikidata.org/sparql"

SLEEP_SEC = 1.2

RETRY_COUNT = 3

OUTPUT_DIR = "output"

os.makedirs(
    OUTPUT_DIR,
    exist_ok=True
)

OUTPUT_CSV = f"{OUTPUT_DIR}/RU_Airbases.csv"

OUTPUT_KML = f"{OUTPUT_DIR}/RU_Airbases.kml"

OUTPUT_FAILED = f"{OUTPUT_DIR}/failed_lookup.csv"

CACHE_FILE = "cache/wikidata_cache.json"

os.makedirs(
    "cache",
    exist_ok=True
)


# ============================================================
# AIRBASE LIST
# ============================================================

AIRBASES = [

    "Engels-2",
    "Olenya air base",
    "Ukrainka air base",
    "Belaya air base",
    "Dyagilevo",
    "Shaykovka",
    "Soltsy-2",
    "Monchegorsk air base",
    "Severomorsk-1",
    "Severomorsk-3",
    "Yelizovo air base",
    "Chkalovsk air base",
    "Centralnaya Uglovaya air base",
    "Khurba air base",
    "Krymsk air base",
    "Millerovo air base",
    "Morozovsk air base",
    "Savasleyka air base",
    "Akhtubinsk air base",
    "Borisoglebsk air base",
    "Baltimor air base",
    "Lipetsk air base",
    "Domna air base",
    "Dzemgi air base",
    "Ivanovo Severny",
    "Taganrog Central",
    "Mozdok",
    "Marinovka",
    "Chelyabinsk Shagol",
    "Tolmachevo Military Sector"

]


# ============================================================
# SEARCH ALIASES
# ============================================================

SEARCH_ALIASES = {

    "Engels-2": [
        "Engels-2",
        "Engels Air Base"
    ],

    "Olenya air base": [
        "Olenya air base",
        "Olenya"
    ],

    "Ukrainka air base": [
        "Ukrainka air base",
        "Ukrainka"
    ],

    "Belaya air base": [
        "Belaya air base",
        "Belaya"
    ]
}


# ============================================================
# CACHE
# ============================================================

if os.path.exists(CACHE_FILE):

    with open(CACHE_FILE, "r", encoding="utf-8") as f:

        CACHE = json.load(f)

else:

    CACHE = {}


def save_cache():

    with open(
        CACHE_FILE,
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(
            CACHE,
            f,
            indent=2,
            ensure_ascii=False
        )


# ============================================================
# SESSION
# ============================================================

session = requests.Session()

session.headers.update({
    "User-Agent": USER_AGENT
})


# ============================================================
# HTTP RETRY
# ============================================================

def request_with_retry(url, **kwargs):

    for attempt in range(RETRY_COUNT):

        try:

            response = session.get(
                url,
                timeout=60,
                **kwargs
            )

            if response.status_code == 200:
                return response

        except Exception:
            pass

        time.sleep(5)

    return None


# ============================================================
# WIKIPEDIA -> WIKIDATA
# ============================================================

def wikipedia_to_wikidata(title):

    response = request_with_retry(

        "https://en.wikipedia.org/w/api.php",

        params={
            "action": "query",
            "prop": "pageprops",
            "titles": title,
            "format": "json"
        }

    )

    if response is None:
        return None

    try:

        data = response.json()

        pages = data["query"]["pages"]

        for page in pages.values():

            if "pageprops" in page:

                return page["pageprops"].get(
                    "wikibase_item"
                )

    except Exception:
        pass

    return None


# ============================================================
# WIKIDATA COORDINATES
# ============================================================

def wikidata_coordinates(qid):

    query = f"""
    SELECT ?coord
    WHERE {{
      wd:{qid} wdt:P625 ?coord .
    }}
    """

    response = request_with_retry(

        WIKIDATA_ENDPOINT,

        params={
            "query": query,
            "format": "json"
        }

    )

    if response is None:
        return None

    try:

        data = response.json()

        bindings = data["results"]["bindings"]

        if not bindings:
            return None

        point = bindings[0]["coord"]["value"]

        point = (
            point
            .replace("Point(", "")
            .replace(")", "")
        )

        lon, lat = point.split()

        return (

            float(lat),
            float(lon)

        )

    except Exception:

        return None


# ============================================================
# OSM FALLBACK
# ============================================================

def osm_search(name):

    response = request_with_retry(

        "https://nominatim.openstreetmap.org/search",

        params={
            "q": f"{name}, Russia",
            "format": "json",
            "limit": 1
        }

    )

    if response is None:
        return None

    try:

        data = response.json()

        if len(data) == 0:
            return None

        return (

            float(data[0]["lat"]),
            float(data[0]["lon"])

        )

    except Exception:

        return None


# ============================================================
# RESOLUTION ENGINE
# ============================================================

def find_coordinates(base_name):

    if base_name in CACHE:
        return CACHE[base_name]

    aliases = SEARCH_ALIASES.get(
        base_name,
        [base_name]
    )

    for alias in aliases:

        qid = wikipedia_to_wikidata(alias)

        if qid:

            coords = wikidata_coordinates(qid)

            if coords:

                result = {

                    "lat": coords[0],
                    "lon": coords[1],

                    "source": "Wikidata",

                    "confidence": "High",

                    "wikidata_id": qid,

                    "query_name": alias

                }

                CACHE[base_name] = result

                save_cache()

                return result

        coords = osm_search(alias)

        if coords:

            result = {

                "lat": coords[0],
                "lon": coords[1],

                "source": "OpenStreetMap",

                "confidence": "Medium",

                "wikidata_id": None,

                "query_name": alias

            }

            CACHE[base_name] = result

            save_cache()

            return result

    return None


# ============================================================
# MAIN
# ============================================================

records = []
failed = []

for idx, base in enumerate(AIRBASES, start=1):

    print(
        f"[{idx}/{len(AIRBASES)}] {base}"
    )

    result = find_coordinates(base)

    if result:

        records.append({

            "Base_ID":
                f"RU-AF-{idx:04d}",

            "AOI_ID":
                f"AOI-RU-AF-{idx:04d}",

            "TA_ID":
                f"TA-RU-AF-{idx:04d}",

            "Base_Name":
                base,

            "Category":
                "Airbase",

            "Target_Type":
                "Fixed Infrastructure",

            "Country":
                "Russia",

            "Latitude":
                result["lat"],

            "Longitude":
                result["lon"],

            "Coordinate_Source":
                result["source"],

            "Confidence":
                result["confidence"],

            "Wikidata_ID":
                result["wikidata_id"],

            "Query_Name":
                result["query_name"],

            "Verification_Date":
                datetime.utcnow()
                .strftime("%Y-%m-%d")

        })

    else:

        failed.append({

            "Base_Name":
                base

        })

    time.sleep(SLEEP_SEC)


# ============================================================
# CSV
# ============================================================

if len(records) == 0:

    raise RuntimeError(
        "No airbases were resolved."
    )

df = pd.DataFrame(records)

df = df.sort_values(
    by="Base_Name"
)

df.to_csv(
    OUTPUT_CSV,
    index=False
)


# ============================================================
# FAILED LOOKUP
# ============================================================

pd.DataFrame(
    failed
).to_csv(
    OUTPUT_FAILED,
    index=False
)


# ============================================================
# KML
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
).text = "RU_Airbases"

for _, row in df.iterrows():

    placemark = ET.SubElement(
        document,
        "Placemark"
    )

    ET.SubElement(
        placemark,
        "name"
    ).text = row["Base_Name"]

    ET.SubElement(
        placemark,
        "description"
    ).text = (

        f"ID={row['Base_ID']}; "
        f"AOI={row['AOI_ID']}; "
        f"TA={row['TA_ID']}; "
        f"Source={row['Coordinate_Source']}; "
        f"Confidence={row['Confidence']}"

    )

    point = ET.SubElement(
        placemark,
        "Point"
    )

    ET.SubElement(
        point,
        "coordinates"
    ).text = (

        f"{row['Longitude']},"
        f"{row['Latitude']},0"

    )


tree = ET.ElementTree(kml)

tree.write(

    OUTPUT_KML,

    encoding="utf-8",

    xml_declaration=True

)


# ============================================================
# REPORT
# ============================================================

print()
print("DONE")
print(f"Resolved : {len(records)}")
print(f"Failed   : {len(failed)}")
print(f"CSV      : {OUTPUT_CSV}")
print(f"KML      : {OUTPUT_KML}")
print(f"Cache    : {CACHE_FILE}")
