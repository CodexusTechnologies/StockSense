"""Draws StockSense.kicad_sch from netlist.py (KiCad 7 file format, opens in 7 and later)."""
import math
import os
import uuid

from gen_library import symbols as local_symbols
from netlist import parts
from sexp import dump, find, parse, q

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.environ.get("KICAD_SYMBOLS", "/usr/share/kicad/symbols")
NS = uuid.UUID("d50359a2-b62c-4530-b521-e06d928b0608")
uid = lambda *k: str(uuid.uuid5(NS, "/".join(map(str, k))))
ROOT = uid("root")

_libs = {}


def lib_symbol(full):
    lib, name = full.split(":")
    if lib == "StockSense":
        s = parse(local_symbols()[name])
    else:
        t = _libs.setdefault(lib, parse(open(f"{LIB}/{lib}.kicad_sym").read()))
        by = {x[1]: x for x in find(t, "symbol")}
        s = by[q(name)]
        ext = find(s, "extends")
        if ext:  # flatten a derived symbol
            base = by[ext[0][1]]
            old = ext[0][1].strip('"')
            props = {p[1]: p for p in find(s, "property")}
            new = []
            for i in base:
                if isinstance(i, list) and i[0] == "property" and i[1] in props:
                    i = props[i[1]]
                elif isinstance(i, list) and i[0] == "symbol":
                    i = ["symbol", i[1].replace(old, name)] + i[2:]
                new.append(i)
            s = new
    return ["symbol", q(full)] + s[2:]


def pins(sym):
    out = {}
    for u in find(sym, "symbol"):
        for p in find(u, "pin"):
            at = find(p, "at")[0]
            out[find(p, "number")[0][1].strip('"')] = (float(at[1]), float(at[2]), int(float(at[3])))
    return out


items, used = [], {}
fx = lambda size=1.27, extra="": f"(effects (font (size {size} {size})){extra})"


def text(x, y, s, size=2.2, bold=True):
    items.append(f'(text {q(s)} (at {x} {y} 0) (effects (font (size {size} {size}){" bold" if bold else ""}) (justify left bottom)) (uuid {uid("t", s, x, y)}))')


def box(x, y, w, h, title):
    items.append(f'(rectangle (start {x} {y}) (end {x+w} {y+h}) (stroke (width 0.2) (type dash) (color 110 130 145 1)) (fill (type none)) (uuid {uid("b", title)}))')
    text(x + 2, y + 5, title)


def place(ref, x, y, rot=0):
    p = parts[ref]
    sym = used.setdefault(p["sym"], lib_symbol(p["sym"]))
    x, y = round(x / 1.27) * 1.27, round(y / 1.27) * 1.27
    ps = pins(sym)
    hid = " hide"
    small = len(ps) <= 2 and not p["sym"].startswith(("Connector", "Switch", "Device:Buzzer"))
    ys = [v[1] for v in ps.values()] or [0]
    top = 2.2 if small else max(ys) + 4.5
    bot = 2.4 if small else -min(ys) + 4.5
    if p["sym"].startswith("Mechanical"):
        top, bot = 3.6, 3.8
    if p["sym"].startswith("Transistor"):
        rx, ry, vx, vy, j = x + 5, y - 1.2, x + 5, y + 1.4, " (justify left)"
    else:
        rx, ry, vx, vy, j = x, y - top, x, y + bot, ""
    if p["sym"] in ("Analog_ADC:HX711", "Regulator_Switching:MT3608", "Connector:USB_C_Receptacle_PowerOnly_6P"):
        half = (max(ys) if "HX711" in p["sym"] else -min(ys)) - 2.54  # body half height
        wide = 10.0 if "HX711" in p["sym"] else (10.0 if ref == "J1" else 5.0)
        rx, ry, vx, vy, j = x - wide, y - half - 1.2, x + 1.2 + (0 if ref != "J1" else 2), y + half + 1.6, " (justify left)"
    # Field angles are relative to the symbol, so undo its rotation
    ang = rot % 180
    s = [f'(symbol (lib_id {q(p["sym"])}) (at {x:.2f} {y:.2f} {rot}) (unit 1) (in_bom {"no" if ref[0]=="H" else "yes"}) (on_board yes) (dnp no) (uuid {uid(ref)})',
         f'(property "Reference" {q(ref)} (at {rx:.2f} {ry:.2f} {ang}) {fx(1.27, j)})', f'(property "Value" {q(p["value"])} (at {vx:.2f} {vy:.2f} {ang}) {fx(1.27, j)})',
         f'(property "Footprint" {q(p["fp"])} (at {x:.2f} {y:.2f} 0) {fx(1.27, hid)})', f'(property "Datasheet" "" (at {x:.2f} {y:.2f} 0) {fx(1.27, hid)})',
         f'(property "MPN" {q(p["mpn"])} (at {x:.2f} {y:.2f} 0) {fx(1.27, hid)})', f'(property "Description" {q(p["desc"])} (at {x:.2f} {y:.2f} 0) {fx(1.27, hid)})']
    s += [f'(pin {q(n)} (uuid {uid(ref, n)}))' for n in ps]
    s.append(f'(instances (project "StockSense" (path "/{ROOT}" (reference {q(ref)}) (unit 1)))))')
    items.append(" ".join(s))
    assert set(ps) == set(p["pins"]), (ref, sorted(ps), sorted(p["pins"]))
    done = set()
    for n, (px, py, pa) in ps.items():
        a = math.radians(rot)
        ax = x + px * math.cos(a) - py * math.sin(a)
        ay = y - (px * math.sin(a) + py * math.cos(a))
        out = (pa + 180 + rot) % 360  # direction pointing away from the body
        net = p["pins"][n]
        key = (round(ax, 2), round(ay, 2))
        if key in done:
            continue
        done.add(key)
        if net is None:
            items.append(f'(no_connect (at {ax:.2f} {ay:.2f}) (uuid {uid("nc", ref, n)}))')
            continue
        L = 2.54
        dx, dy = {0: (L, 0), 90: (0, -L), 180: (-L, 0), 270: (0, L)}[out]
        bx, by = ax + dx, ay + dy
        items.append(f'(wire (pts (xy {ax:.2f} {ay:.2f}) (xy {bx:.2f} {by:.2f})) (stroke (width 0) (type default)) (uuid {uid("w", ref, n)}))')
        if net == "GND":
            power("GND", bx, by, {270: 0, 0: 90, 90: 180, 180: 270}[out], f"{ref}.{n}")
        else:
            just = {0: "left bottom", 90: "left bottom", 180: "right bottom", 270: "right bottom"}[out]
            la = {0: 0, 90: 90, 180: 180, 270: 270}[out]
            items.append(f'(label {q(net)} (at {bx:.2f} {by:.2f} {la}) (fields_autoplaced) {fx(1.27, f" (justify {just})")} (uuid {uid("l", ref, n)}))')


_pw = 0


def power(net, x, y, rot, tag, flag=False):
    global _pw
    _pw += 1
    lib = "power:PWR_FLAG" if flag else f"power:{net}"
    used.setdefault(lib, lib_symbol(lib))
    r = f"#FLG{_pw:03d}" if flag else f"#PWR{_pw:03d}"
    items.append(f'(symbol (lib_id {q(lib)}) (at {x:.2f} {y:.2f} {rot}) (unit 1) (in_bom yes) (on_board yes) (dnp no) (uuid {uid("p", tag, net, flag)}) '
                 f'(property "Reference" {q(r)} (at {x:.2f} {y:.2f} 0) {fx(1.27, " hide")}) (property "Value" {q("PWR_FLAG" if flag else net)} (at {x:.2f} {y+3.8:.2f} 0) {fx(1.0, " hide" if net == "GND" else "")}) '
                 f'(property "Footprint" "" (at {x:.2f} {y:.2f} 0) {fx(1.27, " hide")}) (property "Datasheet" "" (at {x:.2f} {y:.2f} 0) {fx(1.27, " hide")}) '
                 f'(pin "1" (uuid {uid("pp", tag, net, flag)})) (instances (project "StockSense" (path "/{ROOT}" (reference {q(r)}) (unit 1)))))')


def column(refs, x, y, step=10.16, rot=90):
    for i, r in enumerate(refs):
        place(r, x, y + i * step, rot)


def build():
    # Sheet is A2 landscape, 594 x 420 mm
    box(12, 12, 150, 122, "5 V input and protection")
    place("J1", 35, 50); place("J2", 40, 95)
    column(["R1", "R2"], 90, 45)
    column(["F1", "C1", "R3"], 90, 70)
    place("D1", 90, 100.33, 0); place("Q1", 130, 60)
    text(18, 120, "USB-C or screw terminal. Q1 blocks a reversed supply: drain faces the input,\nsource faces the load, so its body diode never conducts backwards.", 1.5, False)

    box(168, 12, 150, 122, "Li-ion charger and battery")
    place("U2", 205, 50); place("J3", 290, 50)
    column(["R4", "R5", "R6"], 200, 78); place("C2", 265, 78, 90)
    text(174, 120, "Charges at 600 mA. The NTC window stops charging below 0 C and above 45 C,\nwhich a warm Sri Lankan storeroom can reach.", 1.5, False)

    box(324, 12, 256, 122, "Load sharing and 5.1 V boost")
    place("D2", 360, 40); place("Q2", 360, 65); place("R7", 360, 92, 90)
    place("U3", 440, 50); column(["L1", "R8", "R9"], 440, 78)
    place("D3", 500, 40); column(["C3", "C4", "C5", "C6"], 500, 55)
    text(330, 120, "With input power, VSYS runs from D2 and Q2 is off. When VIN falls, R7 turns Q2 on. Q2's body diode carries the load\nin between, so the controller never sees a gap.", 1.5, False)

    box(12, 140, 180, 120, "Controller")
    place("U1", 75, 195); column(["C7", "C8", "R12", "R13", "R14", "R15", "R22"], 155, 160, 11.43)

    for n in (1, 2, 3):
        x = 198 + (n - 1) * 129
        box(x, 140, 124, 120, f"Weighing channel {n}")
        place(f"U1{n}", x + 32, 195); place(f"J1{n}", x + 97, 160)
        column([f"FB{n}", f"C{n}0", f"C{n}1", f"C{n}2", f"C{n}3", f"C{n}4", f"R{n}0", f"R{n}1"], x + 90, 177, 10.16)

    box(12, 266, 260, 142, "Plug-in modules")
    place("J4", 55, 305); place("J7", 55, 360); place("J5", 130, 300); place("J6", 130, 335); column(["C15", "C16"], 130, 365)
    text(18, 400, "J4 socket matches the RC522 pin order. J7 carries the serial port for a GSM or barcode module.", 1.5, False)
    for i in range(1, 5):
        place(f"H{i}", 180 + i * 16, 300)
    # Tell the rule checker which nets are fed from outside
    for i, n in enumerate(["VUSB", "VFUSED", "VIN", "VSYS", "GND", "AVDD1", "AVDD2", "AVDD3", "+5V"]):
        x, y = 200.66 + (i % 5) * 13, 340.36 + (i // 5) * 20
        x, y = round(x / 1.27) * 1.27, round(y / 1.27) * 1.27
        power(n, x, y, 0, f"flag{n}", True)
        items.append(f'(wire (pts (xy {x:.2f} {y:.2f}) (xy {x:.2f} {y+5.08:.2f})) (stroke (width 0) (type default)) (uuid {uid("fw", n)}))')
        items.append(f'(label {q(n)} (at {x:.2f} {y+5.08:.2f} 270) (fields_autoplaced) {fx(1.27, " (justify right bottom)")} (uuid {uid("fl", n)}))')

    box(278, 266, 302, 90, "Buttons, lights, buzzer and supply monitoring")
    place("SW1", 310, 290); column(["R23", "C19"], 310, 305)
    place("R24", 365, 288, 90); place("D4", 365, 298); place("R25", 365, 313, 90); place("D5", 365, 323)
    column(["R26", "R27"], 420, 290); place("Q3", 420, 325); place("BZ1", 470, 295); place("D6", 470, 320)
    column(["R16", "R17", "C17"], 530, 285); column(["R18", "R19", "C18"], 530, 320)

    syms = "\n".join(dump(s, 1) for s in used.values())
    return (f'(kicad_sch (version 20230121) (generator eeschema) (uuid {ROOT}) (paper "A2")\n'
            '(title_block (title "StockSense smart bin node") (date "2027-01-01") (rev "B") (company "CT Electronics, a division of Codexus Technologies") '
            '(comment 1 "Generated from hardware/pcb/netlist.py") (comment 2 "5 V input, single-cell Li-ion backup, three weighing channels"))\n'
            f'(lib_symbols\n{syms})\n' + "\n".join(items) + f'\n(sheet_instances (path "/" (page "1"))))\n')


if __name__ == "__main__":
    with open(f"{HERE}/StockSense.kicad_sch", "w") as f:
        f.write(build())
