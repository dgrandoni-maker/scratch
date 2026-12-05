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

OUTPUT_CSV = "RU_Airbases.csv"
OUTPUT_KML = "RU_Airbases.kml"
OUTPUT_FAILED = "failed_lookup.csv"
CACHE_FILE = "wikidata_cache.json"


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
    "Savasleyka air base
