#!/bin/sh
# Full board build: place, route, pour, check. Needs KiCad 7+ and Java.
# Usage: FREEROUTING=/path/to/freerouting-1.9.0.jar ./route.sh
set -e
export KICAD7_FOOTPRINT_DIR="${KICAD7_FOOTPRINT_DIR:-/usr/share/kicad/footprints}"
cd "$(dirname "$0")"
python3 gen_library.py
python3 gen_schematic.py
python3 gen_board.py place
rm -f /tmp/route.ses
java -jar "$FREEROUTING" -de /tmp/route.dsn -do /tmp/route.ses -mp 40 -mt 1 | grep -i optimization
python3 gen_board.py finish
