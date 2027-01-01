"""Writes StockSense.kicad_sym and StockSense.pretty (parts KiCad does not ship)."""
import os
from sexp import q

HERE = os.path.dirname(os.path.abspath(__file__))

ESP = {1: ("3V3", "power_out"), 2: ("EN", "input"), 3: ("IO36/VP", "input"), 4: ("IO39/VN", "input"), 5: ("IO34", "input"), 6: ("IO35", "input"),
       7: ("IO32", "bidirectional"), 8: ("IO33", "bidirectional"), 9: ("IO25", "bidirectional"), 10: ("IO26", "bidirectional"), 11: ("IO27", "bidirectional"),
       12: ("IO14", "bidirectional"), 13: ("IO12", "bidirectional"), 14: ("GND", "power_in"), 15: ("IO13", "bidirectional"), 16: ("IO9/D2", "bidirectional"),
       17: ("IO10/D3", "bidirectional"), 18: ("IO11/CMD", "bidirectional"), 19: ("5V", "power_in"), 20: ("IO6/CLK", "bidirectional"), 21: ("IO7/D0", "bidirectional"),
       22: ("IO8/D1", "bidirectional"), 23: ("IO15", "bidirectional"), 24: ("IO2", "bidirectional"), 25: ("IO0", "bidirectional"), 26: ("IO4", "bidirectional"),
       27: ("IO16", "bidirectional"), 28: ("IO17", "bidirectional"), 29: ("IO5", "bidirectional"), 30: ("IO18", "bidirectional"), 31: ("IO19", "bidirectional"),
       32: ("GND", "power_in"), 33: ("IO21", "bidirectional"), 34: ("IO3/RX", "bidirectional"), 35: ("IO1/TX", "bidirectional"), 36: ("IO22", "bidirectional"),
       37: ("IO23", "bidirectional"), 38: ("GND", "power_in")}
TP = {1: ("TEMP", "input"), 2: ("PROG", "passive"), 3: ("GND", "power_in"), 4: ("VCC", "power_in"), 8: ("CE", "input"), 7: ("~{CHRG}", "open_collector"),
      6: ("~{STDBY}", "open_collector"), 5: ("BAT", "power_out"), 9: ("EP", "passive")}


def symbol(name, ref, left, right, table, w):
    h = max(len(left), len(right)) * 2.54 + 2.54
    top = h / 2
    fx = '(effects (font (size 1.27 1.27)))'
    hid = '(effects (font (size 1.27 1.27)) hide)'
    s = [f'(symbol {q(name)} (in_bom yes) (on_board yes)',
         f'(property "Reference" {q(ref)} (at 0 {top + 1.5:.2f} 0) {fx})', f'(property "Value" {q(name)} (at 0 {-top - 1.5:.2f} 0) {fx})',
         f'(property "Footprint" "" (at 0 0 0) {hid})', f'(property "Datasheet" "" (at 0 0 0) {hid})',
         f'(symbol {q(name + "_0_1")} (rectangle (start {-w} {top:.2f}) (end {w} {-top:.2f}) (stroke (width 0.254) (type default)) (fill (type background))))',
         f'(symbol {q(name + "_1_1")}']
    for side, pins, x, ang in (("l", left, -w - 2.54, 0), ("r", right, w + 2.54, 180)):
        for i, n in enumerate(pins):
            if n is None:
                continue
            nm, ty = table[n]
            s.append(f'(pin {ty} line (at {x} {top - 2.54 - i * 2.54:.2f} {ang}) (length 2.54) (name {q(nm)} {fx}) (number {q(n)} {fx}))')
    return " ".join(s) + "))"


def symbols():
    return {
        "ESP32-DevKitC": symbol("ESP32-DevKitC", "U", list(range(1, 20)), list(range(38, 19, -1)), ESP, 12.7),
        "TP4056": symbol("TP4056", "U", [4, 8, 1, 2], [5, 7, 6, 3, 9], TP, 7.62),
    }


def footprint():
    """38-pin ESP32-DevKitC V4: two rows of 19 pins, 2.54 mm pitch, 25.4 mm apart. Origin at pin 1."""
    o = ['(footprint "ESP32-DevKitC" (version 20221018) (generator stocksense) (layer "F.Cu")',
         '(descr "Espressif ESP32-DevKitC V4, 38 pin, antenna up") (attr through_hole)',
         '(fp_text reference "REF**" (at 12.7 20) (layer "F.SilkS") (effects (font (size 1.2 1.2) (thickness 0.18))))',
         '(fp_text value "ESP32-DevKitC" (at 12.7 23) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))']
    x0, x1, y0, y1 = -1.25, 26.65, -7.1, 47.3
    for a, b, c, d in ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)):
        o.append(f'(fp_line (start {a} {b}) (end {c} {d}) (stroke (width 0.15) (type solid)) (layer "F.SilkS"))')
        o.append(f'(fp_line (start {a} {b}) (end {c} {d}) (stroke (width 0.1) (type solid)) (layer "F.Fab"))')
    m = 0.25
    o.append(f'(fp_rect (start {x0-m} {y0-m}) (end {x1+m} {y1+m}) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))')
    o.append('(fp_text user "ANTENNA" (at 12.7 -4) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))')
    o.append('(fp_text user "USB" (at 12.7 45.5) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))')
    for i in range(1, 39):
        x, y = (0, (i - 1) * 2.54) if i <= 19 else (25.4, (38 - i) * 2.54)
        o.append(f'(pad "{i}" thru_hole {"rect" if i == 1 else "oval"} (at {x} {y:.2f}) (size 1.7 1.7) (drill 1) (layers "*.Cu" "*.Mask"))')
    # No copper under or beside the antenna
    o.append(f'(zone (net 0) (net_name "") (layers "F&B.Cu") (name "antenna") (hatch edge 0.5) (connect_pads (clearance 0)) (min_thickness 0.25) '
             '(keepout (tracks not_allowed) (vias not_allowed) (pads allowed) (copperpour not_allowed) (footprints allowed)) '
             f'(fill (thermal_gap 0.5) (thermal_bridge_width 0.5)) (polygon (pts (xy 2 -8.6) (xy 23.4 -8.6) (xy 23.4 -0.8) (xy 2 -0.8))))')
    return "\n".join(o) + ")"


if __name__ == "__main__":
    with open(f"{HERE}/StockSense.kicad_sym", "w") as f:
        f.write('(kicad_symbol_lib (version 20220914) (generator stocksense)\n' + "\n".join(symbols().values()) + ")\n")
    os.makedirs(f"{HERE}/StockSense.pretty", exist_ok=True)
    with open(f"{HERE}/StockSense.pretty/ESP32-DevKitC.kicad_mod", "w") as f:
        f.write(footprint() + "\n")
    with open(f"{HERE}/sym-lib-table", "w") as f:
        f.write('(sym_lib_table (lib (name "StockSense")(type "KiCad")(uri "${KIPRJMOD}/StockSense.kicad_sym")(options "")(descr "")))\n')
    with open(f"{HERE}/fp-lib-table", "w") as f:
        f.write('(fp_lib_table (lib (name "StockSense")(type "KiCad")(uri "${KIPRJMOD}/StockSense.pretty")(options "")(descr "")))\n')
