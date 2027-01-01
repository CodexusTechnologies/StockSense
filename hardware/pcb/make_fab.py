"""Exports Gerbers, drill files, placement list, drawings, STEP model and the costed BOM."""
import csv
import glob
import os
import shutil
import subprocess
import zipfile

from netlist import OFF_BOARD, parts

HERE = os.path.dirname(os.path.abspath(__file__))
FAB = f"{HERE}/fab"
BRD, SCH = f"{HERE}/StockSense.kicad_pcb", f"{HERE}/StockSense.kicad_sch"
run = lambda *a: subprocess.run(["kicad-cli", *a], check=True, capture_output=True)

g = f"{FAB}/gerber"
shutil.rmtree(g, ignore_errors=True)
os.makedirs(g)
run("pcb", "export", "gerbers", "-l", "F.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts", "-o", g + "/", BRD)
run("pcb", "export", "drill", "--format", "excellon", "--excellon-separate-th", "--generate-map", "--map-format", "gerberx2", "-o", g + "/", BRD)
with zipfile.ZipFile(f"{FAB}/StockSense-revB-gerbers.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for f in sorted(glob.glob(g + "/*")):
        z.write(f, os.path.basename(f))
run("pcb", "export", "pos", "--format", "csv", "--units", "mm", "-o", f"{FAB}/StockSense-revB-placement.csv", BRD)
run("sch", "export", "pdf", "-o", f"{HERE}/StockSense-schematic.pdf", SCH)
run("pcb", "export", "pdf", "-l", "F.Fab,F.SilkS,Edge.Cuts", "--ibt", "-o", f"{FAB}/StockSense-revB-assembly.pdf", BRD)

rows, groups = [], {}
for r, p in parts.items():
    if r[0] != "H":
        groups.setdefault((p["value"], p["fp"].split(":")[1], p["desc"], p["mpn"], p["price"]), []).append(r)
total = 0
for (v, fp, d, mpn, price), refs in groups.items():
    total += price * len(refs)
    rows.append([", ".join(refs), len(refs), v, d, mpn, fp, price, price * len(refs)])
board = total
for d, n, price, note in OFF_BOARD:
    total += n * price
    rows.append(["", n, "", d + (f" ({note})" if note else ""), "", "off board", price, n * price])
with open(f"{HERE}/../BOM.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["Reference", "Qty", "Value", "Description", "Part number", "Footprint", "Unit LKR", "Total LKR"])
    w.writerows(rows)
    w.writerow(["", "", "", "Parts on the board", "", "", "", board])
    w.writerow(["", "", "", "Complete node, one weighing channel", "", "", "", total])
print(f"board parts LKR {board:,}, complete node LKR {total:,}")
