#!/bin/sh
# Full workflow in a new run folder: simulate -> validate -> XLSX + KML/KMZ -> HTML explorer -> time-bar KML/KMZ.
# Usage: sh run_all.sh [output_dir]   (optional: SCENARIO=file.yaml sh run_all.sh)
# Usage (old): sh run_all.sh [output_dir]   (default: new folder output/runN_YYYYMMDD_HHMMSS, see config/output.yaml)
set -e
cd "$(dirname "$0")"; AOI=../input/AOI_Master_UDM_384.csv
OUT=${1:-$(python3 -I new_run_dir.py)}
echo "Run folder: $OUT"
SC=${SCENARIO:+--scenario $SCENARIO}
python3 -I validate_inputs.py "$AOI" ../input/AOI_Master_UDM_384.kml $SC
python3 -I run_simulation.py "$AOI" ../input/AOI_Master_UDM_384.kml "$OUT" $SC
python3 -I validate_sim.py "$AOI" "$OUT"
python3 -I export_sim.py "$AOI" "$OUT"
python3 -I build_explorer.py "$AOI" "$OUT"
python3 -I export_kml_time.py "$OUT"
python3 -I log_run.py "$OUT"
