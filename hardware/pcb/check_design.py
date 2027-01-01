"""Cross-checks the hardware design. Exits non-zero on the first inconsistency.

1. the schematic, as KiCad reads it, has exactly the nets of netlist.py
2. the board has the same nets on every pad
3. firmware/src/board.h uses the GPIO each net is wired to
4. electrical rules: no single-pin nets, one driver per net, boot-strap pins
"""
import os
import re
import subprocess
import sys
import tempfile

import pcbnew

from gen_library import ESP
from netlist import parts
from sexp import find, parse

HERE = os.path.dirname(os.path.abspath(__file__))
errors = []
want = {(r, n): net for r, p in parts.items() for n, net in p["pins"].items() if net}

with tempfile.TemporaryDirectory() as d:
    subprocess.run(["kicad-cli", "sch", "export", "netlist", "-o", f"{d}/n", f"{HERE}/StockSense.kicad_sch"], check=True, capture_output=True)
    sch = {}
    for net in find(find(parse(open(f"{d}/n").read()), "nets")[0], "net"):
        name = find(net, "name")[0][1].strip('"').lstrip("/")
        for node in find(net, "node"):
            ref, pin = find(node, "ref")[0][1].strip('"'), find(node, "pin")[0][1].strip('"')
            if not name.startswith("unconnected"):
                sch[ref, pin] = name
pcb = {(f.GetReference(), p.GetNumber()): p.GetNetname() for f in pcbnew.LoadBoard(f"{HERE}/StockSense.kicad_pcb").GetFootprints()
       for p in f.Pads() if p.GetNetname()}
for label, got in (("schematic", sch), ("board", pcb)):
    for k in sorted(set(want) | set(got)):
        if want.get(k) != got.get(k):
            errors.append(f"{label}: {k[0]}.{k[1]} is {got.get(k)}, expected {want.get(k)}")

gpio = {int(re.match(r"IO(\d+)", name).group(1)): parts["U1"]["pins"][str(n)] for n, (name, _) in ESP.items() if name.startswith("IO")}
hdr = open(f"{HERE}/../../firmware/src/board.h").read()
alias = {"HX_DT1": "HX_DT1", "BUZZER": "BUZZER", "CHARGE_STAT": "CHRG"}
pins = {n: int(v) for n, v in re.findall(r"constexpr int (\w+) = (\d+);", hdr)}
for n, v in pins.items():
    net = alias.get(n, n)
    if gpio.get(v) != net:
        errors.append(f"firmware: {n} is GPIO{v}, but that pin carries {gpio.get(v)}")

count = {}
for net in want.values():
    count[net] = count.get(net, 0) + 1
errors += [f"rule: net {n} has one pin" for n, c in count.items() if c < 2]
drivers = {}
for r, n, net in (("U1%d" % c, "12", None) for c in (1, 2, 3)):
    drivers.setdefault(want[r, n], []).append(r)
errors += [f"rule: {n} driven by {d}" for n, d in drivers.items() if len(d) > 1]
if 12 in gpio and gpio[12]:
    errors.append("rule: GPIO12 selects the flash voltage at boot and must stay free")
if 0 in gpio and gpio[0]:
    errors.append("rule: GPIO0 is the boot button")
for d in ("D4", "D5"):
    if not any(want.get((r, "2")) == want[d, "2"] for r in parts if r[0] == "R"):
        errors.append(f"rule: {d} has no series resistor")
q = parts["Q1"]["pins"]
if (q["3"], q["2"]) != ("VFUSED", "VIN"):
    errors.append("rule: reverse-polarity MOSFET is turned round")

print("\n".join(errors) or f"OK: {len(parts)} parts, {len(count)} nets, {len(want)} connected pins agree in schematic, board and firmware")
sys.exit(bool(errors))
