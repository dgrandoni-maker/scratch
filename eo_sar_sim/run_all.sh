#!/bin/sh
# Full workflow: simulate -> validate -> XLSX + KMZ -> HTML explorer -> time-bar KMZ (Google Earth). Usage: sh run_all.sh [output_dir]
set -e
cd "$(dirname "$0")"; OUT=${1:-output_v2}; AOI=../input/AOI_Master_UDM_384.csv
python3 -I run_simulation.py "$AOI" ../input/AOI_Master_UDM_384.kml "$OUT"
python3 -I validate_sim.py "$AOI" "$OUT"
python3 -I export_sim.py "$AOI" "$OUT"
python3 -I build_explorer.py "$AOI" "$OUT"
python3 -I export_kml_time.py "$OUT"
