#!/usr/bin/env python3

import time
import requests
import pandas as pd
import xml.etree.ElementTree as ET
from datetime import datetime

# ============================================================
# CONFIG
# ============================================================

USER_AGENT = "RU-Airbase-Catalog/1.0"

WIKIDATA_ENDPOINT = "https://query.wikidata.org/sparql"

SLEEP_SEC = 1.2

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
# COMMON HTTP SESSION
# ============================================================

session = requests.Session()

session.headers.update({
    "User-Agent": USER_AGENT
})

# ============================================================
# WIKIPEDIA -> WIKIDATA
# ============================================================

def wikipedia_to_wikidata(title):

    url = "https://en.wikipedia.org/w/api.php"

    params = {
        "action": "query",
        "prop": "pageprops",
        "titles": title,
        "format": "json"
    }

    try:

        r = session.get(url, params=params, timeout=30)

        data = r.json()

        pages = data["query"]["pages"]

        for page in pages.values():

            if "pageprops" in page:

                return page["pageprops"].get("wikibase_item")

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

    try:

        r = session.get(
            WIKIDATA_ENDPOINT,
            params={
                "query": query,
                "format": "json"
            },
            timeout=60
        )

        data = r.json()

        bindings = data["results"]["bindings"]

        if not bindings:
            return None

        point = bindings[0]["coord"]["value"]

        point = point.replace(
            "Point(",
            ""
        ).replace(
            ")",
            ""
        )

        lon, lat = point.split()

        return float(lat), float(lon)

    except Exception:
        return None

# ============================================================
# OSM FALLBACK
# ============================================================

def osm_search(name):

    try:

        r = session.get(
            "https://nominatim.openstreetmap.org/search",
            params={
                "q": f"{name}, Russia",
                "format": "json",
                "limit": 1
            },
            timeout=30
        )

        data = r.json()

        if len(data) == 0:
            return None

        return (
            float(data[0]["lat"]),
            float(data[0]["lon"])
        )

    except Exception:
        return None

# ============================================================
# LOOKUP ENGINE
# ============================================================

def find_coordinates(base_name):

    qid = wikipedia_to_wikidata(base_name)

    if qid:

        coords = wikidata_coordinates(qid)

        if coords:

            return {
                "lat": coords[0],
                "lon": coords[1],
                "source": "Wikidata",
                "confidence": "High",
                "wikidata_id": qid
            }

    coords = osm_search(base_name)

    if coords:

        return {
            "lat": coords[0],
            "lon": coords[1],
            "source": "OpenStreetMap",
            "confidence": "Medium",
            "wikidata_id": None
        }

    return None

# ============================================================
# MAIN
# ============================================================

records = []
failed = []

for idx, base in enumerate(AIRBASES, start=1):

    print(f"[{idx}/{len(AIRBASES)}] {base}")

    result = find_coordinates(base)

    if result:

        records.append({

            "Base_ID":
                f"RU-AF-{idx:04d}",

            "Base_Name":
                base,

            "Category":
                "Airbase",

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

            "Verification_Date":
                datetime.utcnow().strftime(
                    "%Y-%m-%d"
                )

        })

    else:

        failed.append({
            "Base_Name": base
        })

    time.sleep(SLEEP_SEC)

# ============================================================
# CSV
# ============================================================

df = pd.DataFrame(records)

df.sort_values(
    by="Base_Name"
).to_csv(
    "RU_Airbases.csv",
    index=False
)

# ============================================================
# FAILED LOOKUP
# ============================================================

pd.DataFrame(
    failed
).to_csv(
    "failed_lookup.csv",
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

    pm = ET.SubElement(
        document,
        "Placemark"
    )

    ET.SubElement(
        pm,
        "name"
    ).text = row["Base_Name"]

    desc = ET.SubElement(
        pm,
        "description"
    )

    desc.text = (
        f"ID={row['Base_ID']}; "
        f"Source={row['Coordinate_Source']}; "
        f"Confidence={row['Confidence']}"
    )

    point = ET.SubElement(
        pm,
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
    "RU_Airbases.kml",
    encoding="utf-8",
    xml_declaration=True
)

print()
print("DONE")
print(f"Records: {len(records)}")
print(f"Failed : {len(failed)}")
