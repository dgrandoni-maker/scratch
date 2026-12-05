#!/usr/bin/env python3

import math
import random
from pathlib import Path
from datetime import datetime, timedelta

import pandas as pd
from xml.sax.saxutils import escape
import xml.etree.ElementTree as ET

# ============================================================
# CONFIG
# ============================================================

MONTH = "2027-01"

TARGET_AR = 3000

TRIGGER_PERCENT = 0.15

TARGET_SCENES = 18000

RANDOM_SEED = 42

random.seed(RANDOM_SEED)

# ============================================================
# PATHS
# ============================================================

ROOT = Path(__file__).resolve().parent

INPUT_DIR = ROOT / "input"
OUTPUT_DIR = ROOT / "output"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

INPUT_AOI = OUTPUT_DIR / "AOI_Master_UDM_Extended.csv"

OUTPUT_CSV = OUTPUT_DIR / "AR_Catalog_202701.csv"
OUTPUT_XLSX = OUTPUT_DIR / "AR_Catalog_202701.xlsx"
OUTPUT_KML = OUTPUT_DIR / "AR_Catalog_202701.kml"
OUTPUT_REPORT = OUTPUT_DIR / "AR_Validation_Report.md"
INPUT_WINDOW_PROFILES = (
    INPUT_DIR / "Acquisition_Window_Profiles.csv"
)
if not INPUT_AOI.is_file():
    raise FileNotFoundError(
        f"Input catalogue not found: {INPUT_AOI}"
    )
# ============================================================
# SENSOR FOOTPRINT
# ============================================================

SCENE_AREA = {
    "EO_VHR": 64,
    "SPOTLIGHT": 100,
    "STRIPMAP": 900,
    "SCANSAR": 10000,
}

# ============================================================
# TRIGGERS
# ============================================================

TRIGGERS = {
    "Earthquake": 0.12,
    "Flood": 0.18,
    "Wildfire": 0.15,
    "Cyclone": 0.10,
    "Volcano": 0.05,
    "Military Escalation": 0.10,
    "Naval Deployment": 0.10,
    "Missile Launch": 0.05,
    "Cable Cut": 0.05,
    "Oil Spill": 0.05,
    "Port Disruption": 0.05,
}

TRIGGER_TEMPLATES = {

    "Earthquake": (6, 2),
    "Flood": (4, 12),
    "Wildfire": (8, 6),
    "Cyclone": (4, 12),
    "Volcano": (6, 2),

    "Military Escalation": (12, 1),
    "Naval Deployment": (10, 2),
    "Missile Launch": (8, 1),

    "Cable Cut": (4, 4),
    "Oil Spill": (5, 8),
    "Port Disruption": (4, 3)

}

# ============================================================
# SENSOR SELECTION
# ============================================================

def choose_triggered_sensor(
    area,
    trigger,
    category,
    subcategory
):

    # Eventi militari
    if trigger in [
        "Military Escalation",
        "Missile Launch",
        "Naval Deployment"
    ]:

        if area < 1000:
            return "SAR", "SPOTLIGHT"

        return "SAR", "STRIPMAP"

    # Eventi infrastrutturali
    if trigger in [
        "Cable Cut",
        "Oil Spill",
        "Port Disruption"
    ]:

        if area < 100:
            return "EO", "EO_VHR"

        return "SAR", "STRIPMAP"

    # Eventi naturali
    if trigger in [
        "Flood",
        "Cyclone"
    ]:

        return "SAR", "SCANSAR"

    if trigger in [
        "Earthquake",
        "Volcano",
        "Wildfire"
    ]:

        if area < 1000:
            return "EO", "EO_VHR"

        return "SAR", "STRIPMAP"

    return "SAR", "STRIPMAP"


def choose_sensor(area):

    if area < 1000:

        if random.random() < 0.5:
            return "EO", "EO_VHR"

        return "SAR", "SPOTLIGHT"

    elif area < 10000:

        return "SAR", "STRIPMAP"

    return "SAR", "SCANSAR"

def get_modes(area, category, priority):

    # AOI piccole militari strategiche
    if (
        area < 100
        and category == "Military"
        and str(priority).strip() == "Tier 1"
    ):
        return [
            ("EO", "EO_VHR"),
            ("SAR", "SPOTLIGHT")
        ]

    # AOI piccole normali
    if area < 100:

        mode = random.choices(
            ["EO_VHR", "SPOTLIGHT"],
            weights=[70, 30],
            k=1
        )[0]

        sensor = (
            "EO"
            if mode == "EO_VHR"
            else "SAR"
        )

        return [(sensor, mode)]

    # Medie
    if area < 1000:
        return [("SAR", "STRIPMAP")]

    # Grandi
    if area < 10000:
        return [("SAR", "STRIPMAP")]

    return [("SAR", "SCANSAR")]


#def choose_sensor(area):

#    if area < 100:

#        if random.random() < 0.70:
#            return "EO", "EO_VHR"

#        return "SAR", "SPOTLIGHT"
        
#    if area < 10000:
#        return "SAR", "STRIPMAP"

#    return "SAR", "SCANSAR"

# ============================================================
# SCENES
# ============================================================

def scenes_per_revisit(area, mode):

    return math.ceil(
        area /
        SCENE_AREA[mode]
    )

# ============================================================
# RANDOM DATE
# ============================================================

def random_date():

    start = datetime(2027, 1, 1)

    end = datetime(2027, 1, 31)

    delta = end - start

    return (
        start +
        timedelta(
            seconds=random.randint(
                0,
                int(delta.total_seconds())
            )
        )
    )

# ============================================================
# LOAD AOI
# ============================================================

print("Loading AOI...")

aoi = pd.read_csv(INPUT_AOI)

print(
    aoi["AOI_Area_km2"].describe()
)

print(
    pd.cut(
        aoi["AOI_Area_km2"],
        bins=[0, 100, 1000, 10000, float("inf")],
        right=False
    ).value_counts().sort_index()
)

# ============================================================
# LOAD WINDOWS PROFILES
# ============================================================

window_profiles = pd.read_csv(
    INPUT_WINDOW_PROFILES
)

required_columns = [
    "Profile_ID",
    "Category",
    "Subcategory",
    "AR_Mode",
    "Window_Min_Hours",
    "Window_Nominal_Hours",
    "Window_Max_Hours",
    "Distribution"
]

missing = [
    col for col in required_columns
    if col not in window_profiles.columns
]

if missing:
    raise ValueError(
        f"Missing profile columns: {missing}"
    )

duration_columns = [
    "Window_Min_Hours",
    "Window_Nominal_Hours",
    "Window_Max_Hours"
]

for col in duration_columns:
    window_profiles[col] = pd.to_numeric(
        window_profiles[col],
        errors="raise"
    )

if window_profiles[duration_columns].isna().any().any():
    raise ValueError("Missing window durations")

if window_profiles.duplicated(
    ["Category", "Subcategory", "AR_Mode"]
).any():
    raise ValueError("Duplicate window profiles")

if not (
    (
        window_profiles["Window_Min_Hours"] > 0
    )
    &
    (
        window_profiles["Window_Min_Hours"]
        <= window_profiles["Window_Nominal_Hours"]
    )
    &
    (
        window_profiles["Window_Nominal_Hours"]
        <= window_profiles["Window_Max_Hours"]
    )
).all():
    raise ValueError("Invalid window duration bounds")

if window_profiles["Profile_ID"].isna().any():
    raise ValueError("Missing Profile_ID")

if window_profiles["Profile_ID"].duplicated().any():
    raise ValueError("Duplicate Profile_ID")

if not window_profiles["Distribution"].isin(
    ["Triangular"]
).all():
    raise ValueError("Unsupported distribution")

if not window_profiles["AR_Mode"].eq("Planned").all():
    raise ValueError("Unexpected AR_Mode")

print("Window profiles validation: PASS")

print(
    f"Window profiles loaded: "
    f"{len(window_profiles)}"
)

def civil_acquisition_window(
    category,
    subcategory,
    submission,
    profiles
):
    result = {
        "Acquisition_Window_Profile": "",
        "Acquisition_Window_Start_UTC": "",
        "Acquisition_Window_End_UTC": "",
        "Acquisition_Window_Hours": None
    }

    matches = profiles[
        (profiles["Category"] == category)
        & (profiles["Subcategory"] == subcategory)
        & (profiles["AR_Mode"] == "Planned")
    ]

    if len(matches) != 1:
        raise ValueError(
            f"Missing or ambiguous civil profile: "
            f"{category} / {subcategory}"
        )

    profile = matches.iloc[0]

    minimum = float(profile["Window_Min_Hours"])
    nominal = float(profile["Window_Nominal_Hours"])
    maximum = float(profile["Window_Max_Hours"])

    if not 0 < minimum <= nominal <= maximum:
        raise ValueError("Invalid window duration")

    duration = random.triangular(
        minimum,
        maximum,
        nominal
    )

    duration = round(duration, 2)

    window_start = submission

    window_end = window_start + timedelta(
        hours=duration
    )

    return {
        "Acquisition_Window_Profile":
            profile["Profile_ID"],

        "Acquisition_Window_Start_UTC":
            window_start.isoformat() + "Z",

        "Acquisition_Window_End_UTC":
            window_end.isoformat() + "Z",

        "Acquisition_Window_Hours":
            duration
    }


# ============================================================
# COUNTS
# ============================================================

triggered_count = int(
    TARGET_AR *
    TRIGGER_PERCENT
)

planned_count = (
    TARGET_AR -
    triggered_count
)

# ============================================================
# BUILD PLANNED
# ============================================================

rows = []

ar_counter = 1

for _ in range(planned_count):
    submission = random_date()
    r = aoi.sample(1).iloc[0]

    area = max(
        float(r["AOI_Area_km2"]),
        1
    )

    modes = get_modes(
        area,
        r["Category"],
        r.get("Priority_Tier", "Tier 2")
    )

    for sensor, mode in modes:
    
        revisit = random.randint(2, 8)
    
        spr = scenes_per_revisit(
            area,
            mode
        )
    
        total = revisit * spr
    
        rows.append({
    
            "AR_ID":
                f"AR-{ar_counter:06d}",
    
            "AOI_ID":
                r["AOI_ID"],
    
            "AOI_Name":
                r["AOI_Name"],
    
            "Category":
                r["Category"],
    
            "Subcategory":
                r["Subcategory"],
    
            "Country":
                r["Country"],
    
            "Region":
                r["Region"],
    
            "AR_Mode":
                "Planned",
    
            "Trigger_Type":
                "",
    
            "Event_Time_UTC":
                "",
    
            "Submission_Time_UTC":
                submission.isoformat() + "Z",
    
            "Submission_Latency_Min":
                "",
    
            **civil_acquisition_window(
                r["Category"],
                r["Subcategory"],
                submission,
                window_profiles
            ),
    
            "Priority":
                r.get(
                    "Priority_Tier",
                    "Tier 2"
                ),
    
            "Sensor_Type":
                sensor,
    
            "Acquisition_Mode":
                mode,
    
            "Area_km2":
                area,
    
            "Scenes_Per_Revisit":
                spr,
    
            "Planned_Revisits":
                revisit,
    
            "Expected_Total_Scenes":
                total,
    
            "Monitoring_Plan":
                "EVERY_48H",
    
            "Status":
                "Scheduled"
    
        })
    
        ar_counter += 1
print("Expected Planned iterations:", planned_count)
print("Actual Planned records:", len(rows))
# ============================================================
# BUILD TRIGGERED
# ============================================================

trigger_names = list(TRIGGERS.keys())
trigger_weights = list(TRIGGERS.values())

for _ in range(triggered_count):

    r = aoi.sample(1).iloc[0]

    trigger = random.choices(
        trigger_names,
        weights=trigger_weights,
        k=1
    )[0]

    revisit, spr = \
        TRIGGER_TEMPLATES[trigger]

    event_time = random_date()

    latency = random.randint(15, 720)

    submission = (
        event_time +
        timedelta(
            minutes=latency
        )
    )

    area = float(
        r["AOI_Area_km2"]
    )

    sensor, mode = choose_triggered_sensor(
        area,
        trigger,
        r["Category"],
        r["Subcategory"]
    )
    rows.append({

        "AR_ID":
            f"AR-{ar_counter:06d}",

        "AOI_ID":
            r["AOI_ID"],

        "AOI_Name":
            r["AOI_Name"],
        "Category":
            r["Category"],

        "Subcategory":
            r["Subcategory"],

        "Country":
            r["Country"],

        "Region":
            r["Region"],
        "AR_Mode":
            "Triggered",

        "Trigger_Type":
            trigger,

        "Event_Time_UTC":
            event_time.isoformat(),

        "Submission_Time_UTC":
            submission.isoformat(),

        "Submission_Latency_Min":
            latency,

        "Priority":
            "Tier 1",

        "Sensor_Type":
            sensor,

        "Acquisition_Mode":
            mode,

        "Area_km2":
            area,

        "Scenes_Per_Revisit":
            spr,

        "Planned_Revisits":
            revisit,

        "Expected_Total_Scenes":
            revisit * spr,

        "Monitoring_Plan":
            "POST_EVENT_SERIES",

        "Status":
            "Scheduled"

    })

    ar_counter += 1

# ============================================================
# DATAFRAME
# ============================================================

df = pd.DataFrame(rows)
print("\nAR DISTRIBUTION:")
print(
    pd.crosstab(
        df["AR_Mode"],
        df["Acquisition_Mode"],
        margins=True
    ).to_string()
)
# ============================================================
# CALIBRATION
# ============================================================

total = df[
    "Expected_Total_Scenes"
].sum()

factor = TARGET_SCENES / total

df["Planned_Revisits"] = (
    df["Planned_Revisits"] *
    factor
).round().clip(lower=1)

df["Planned_Revisits"] = \
    df["Planned_Revisits"].astype(int)

df["Expected_Total_Scenes"] = (
    df["Planned_Revisits"] *
    df["Scenes_Per_Revisit"]
)

final_total = df[
    "Expected_Total_Scenes"
].sum()

# ============================================================
# SAVE CSV/XLSX
# ============================================================

df.to_csv(
    OUTPUT_CSV,
    sep=";",
    index=False
)

df.to_excel(
    OUTPUT_XLSX,
    index=False
)

# ============================================================
# KML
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

    for _, row in df.iterrows():

        a = aoi[
            aoi["AOI_ID"] ==
            row["AOI_ID"]
        ].iloc[0]

        f.write("<Placemark>\n")

        f.write(
            f"<name>{row['AR_ID']}</name>\n"
        )

        f.write(
            f"<description>"
            f"{escape(str(row['AOI_Name']))}"
            f"</description>\n"
        )

        f.write(
            "<Point><coordinates>"
        )

        f.write(
            f"{a['Longitude_dd']},"
            f"{a['Latitude_dd']},0"
        )

        f.write(
            "</coordinates></Point>"
        )

        f.write(
            "</Placemark>\n"
        )

    f.write("</Document></kml>")
ET.parse(OUTPUT_KML)
print("KML validation: PASS")
# ============================================================
# REPORT
# ============================================================

with open(
    OUTPUT_REPORT,
    "w"
) as r:

    r.write(
        "# AR Validation Report\n\n"
    )

    r.write(
        f"AR Count: {len(df)}\n\n"
    )

    r.write(
        f"Total Scenes: "
        f"{final_total}\n\n"
    )

    r.write(
        f"Target: {TARGET_SCENES}\n"
    )

print("Done")
print("AR:", len(df))
print("Scenes:", final_total)
