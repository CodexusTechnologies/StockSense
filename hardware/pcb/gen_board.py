"""Places every part of netlist.py on the 100 x 100 mm board, routes it with
Freerouting, pours the ground planes and writes the fabrication files.

  python3 gen_board.py place            -> StockSense.kicad_pcb and route.dsn
  java -jar freerouting.jar -de route.dsn -do route.ses -mp 60
  python3 gen_board.py finish           -> routed board, DRC report
"""
import os
import sys

import pcbnew

from netlist import POWER, parts
from sexp import find, parse

HERE = os.path.dirname(os.path.abspath(__file__))
FP = os.environ.get("KICAD_FOOTPRINTS", "/usr/share/kicad/footprints")
mm = pcbnew.FromMM
OX, OY, W, H = 50, 50, 100, 100
BOARD = f"{HERE}/StockSense.kicad_pcb"

# ref: (x, y, rotation) in board millimetres, footprint origin
POS = {
    "H1": (4, 4, 0), "H2": (96, 4, 0), "H3": (4, 96, 0), "H4": (96, 96, 0),
    "U1": (49, 9.6, 0), "C7": (44.5, 7.5, 90), "C8": (41.6, 7.5, 90),
    # power, left to right along the bottom edge
    "J1": (17, 97.18, 0), "R1": (13.2, 88.2, 90), "R2": (20.8, 88.2, 90), "J2": (28, 93.5, 0),
    "F1": (26, 84.5, 0), "D1": (33, 85.9, 0), "Q1": (33, 81.6, 0), "R3": (37.6, 79.2, 90), "C1": (39.5, 85, 90),
    "U2": (47, 88, 0), "R4": (41.5, 95.5, 0), "R5": (47, 82.5, 0), "R6": (47, 95.5, 0), "C2": (53.2, 90, 90),
    "J3": (55.5, 96.3, 0), "D2": (48, 77, 0), "Q2": (57, 82.5, 0), "R7": (53.5, 78.2, 90),
    "C3": (61.5, 79, 90), "L1": (67.5, 78, 0), "U3": (67, 84.5, 90), "D3": (74.5, 80.5, 90), "R8": (71.8, 88, 90), "R9": (68.3, 89.8, 90),
    "C4": (78.6, 80, 90), "C5": (81.6, 80, 90), "C6": (76, 89.5, 0),
    # modules on the right edge
    "J4": (95, 14, 0), "C15": (87.5, 31.5, 90), "J5": (95, 39.5, 0), "J6": (94.5, 53, 270), "C16": (88, 56.5, 90),
    "J7": (95, 66.5, 0), "R14": (88, 42, 90), "R15": (84.5, 42, 90),
    # buttons, lights, buzzer
    "BZ1": (57, 68, 0), "Q3": (73, 67.5, 0), "D6": (71.6, 72.6, 0), "R26": (77, 69, 90), "R27": (80, 69, 90),
    "SW1": (12, 74, 0), "R23": (24.5, 74, 90), "C19": (27.2, 74, 90), "D4": (30.5, 73.3, 90), "R24": (30.5, 68.5, 90), "D5": (34, 73.3, 90), "R25": (34, 68.5, 90),
    # supply monitoring, close to the controller pins
    "R16": (40.6, 70.5, 90), "R17": (43.2, 70.5, 90), "C17": (45.8, 70.5, 90), "R18": (48.4, 70.5, 90), "R19": (51, 70.5, 90), "C18": (53.6, 70.5, 90), "R22": (38, 70.5, 90),
    "R12": (44.5, 13.5, 90), "R13": (41.6, 13.5, 90),
}
for n, y in ((1, 13), (2, 33), (3, 53)):  # identical weighing channels, top to bottom
    POS.update({f"J1{n}": (6, y - 1, 270), f"R{n}0": (13.5, y + 5, 0), f"R{n}1": (13.5, y + 7.6, 0), f"C{n}3": (18.2, y + 6.3, 90),
                f"U1{n}": (28, y + 3, 0), f"FB{n}": (15, y - 4.4, 0), f"C{n}0": (19, y - 1.5, 90), f"C{n}1": (21.8, y - 3.4, 90),
                f"C{n}2": (24.5, y + 10.4, 0), f"C{n}4": (33.5, y - 4.4, 0)})


def place():
    b = pcbnew.BOARD()
    tb = b.GetTitleBlock()
    tb.SetTitle("StockSense smart bin node"); tb.SetRevision("B"); tb.SetDate("2027-01-01")
    tb.SetCompany("CT Electronics, a division of Codexus Technologies")
    ds = b.GetDesignSettings()
    ds.m_TrackMinWidth = mm(0.2); ds.m_MinClearance = mm(0.2); ds.m_ViasMinSize = mm(0.6); ds.m_MinThroughDrill = mm(0.3)
    ds.m_CopperEdgeClearance = mm(0.3); ds.m_MinResolvedSpokes = 1
    nc = ds.m_NetSettings
    nc.m_DefaultNetClass.SetTrackWidth(mm(0.25)); nc.m_DefaultNetClass.SetClearance(mm(0.2))
    nc.m_DefaultNetClass.SetViaDiameter(mm(0.7)); nc.m_DefaultNetClass.SetViaDrill(mm(0.35))
    nets = {}
    for p in parts.values():
        for n in p["pins"].values():
            if n and n not in nets:
                nets[n] = pcbnew.NETINFO_ITEM(b, n)
                b.Add(nets[n])
    for ref, p in parts.items():
        lib, name = p["fp"].split(":")
        path = f"{HERE}/StockSense.pretty" if lib == "StockSense" else f"{FP}/{lib}.pretty"
        f = pcbnew.FootprintLoad(path, name)
        assert f, p["fp"]
        f.SetFPID(pcbnew.LIB_ID(lib, name))
        f.SetReference(ref); f.SetValue(p["value"])
        x, y, r = POS[ref]
        f.SetPosition(pcbnew.VECTOR2I(mm(OX + x), mm(OY + y)))
        f.SetOrientationDegrees(r)
        f.Value().SetVisible(False)
        t = f.Reference()
        small = p["fp"].startswith(("Resistor", "Capacitor_SMD", "LED", "Inductor_SMD:L_0805"))
        t.SetTextSize(pcbnew.VECTOR2I(mm(0.8), mm(0.8))); t.SetTextThickness(mm(0.13))
        if ref[0] == "H" or small or ref in ("J1", "J2", "J3", "J4", "J5", "J6", "J7", "D1", "D2", "D3", "D6", "Q1", "Q2", "Q3", "J11", "J12", "J13"):
            t.SetLayer(pcbnew.F_Fab)   # no room on the silkscreen: see the assembly drawing
        b.Add(f)
        for pad in f.Pads():
            n = p["pins"].get(pad.GetNumber())
            if n:
                pad.SetNet(nets[n])
            if ref == "U2" and pad.GetDrillSizeX() and pad.GetDrillSizeX() < mm(0.3):  # standard fab limit
                pad.SetDrillSize(pcbnew.VECTOR2I(mm(0.3), mm(0.3))); pad.SetSize(pcbnew.VECTOR2I(mm(0.6), mm(0.6)))
    outline(b); silk(b)
    fixed(b)
    b.BuildConnectivity()
    # Freerouting reads track widths per net class from the DSN file
    pcbnew.ExportSpecctraDSN(b, "/tmp/route.dsn")
    d = open("/tmp/route.dsn").read()
    i = d.index("(class kicad_default")
    j, depth = i, 0
    while True:
        depth += {"(": 1, ")": -1}.get(d[j], 0); j += 1
        if depth == 0:
            break
    cls = d[i:j]
    extra = ""
    widths = {}
    for n, w in POWER.items():
        widths.setdefault(w, []).append(n)
    for w, ns in widths.items():
        for n in ns:
            for tok in (f'"{n}"', n):
                import re
                cls = re.sub(r'(?<=[\s])' + re.escape(tok) + r'(?=[\s)])', "", cls, count=1)
        names = " ".join(f'"{n}"' if n.startswith("+") else n for n in ns)
        via = re.search(r"\(use_via ([^)]*)\)", cls).group(1)
        extra += f'\n    (class p{int(w*100)} {names} (circuit (use_via {via})) (rule (width {int(w*1000)}) (clearance 200.1)))'
    d = d[:i] + cls + extra + d[j:]
    open("/tmp/route.dsn", "w").write(d)
    # The planes go in after the export, so the router also joins every ground
    # pin with a track and no pad depends on the pour alone.
    for lay in (pcbnew.F_Cu, pcbnew.B_Cu):
        z = pcbnew.ZONE(b)
        z.SetLayer(lay); z.SetNet(nets["GND"]); z.SetLocalClearance(mm(0.25)); z.SetMinThickness(mm(0.25))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL); z.SetThermalReliefGap(mm(0.3)); z.SetThermalReliefSpokeWidth(mm(0.5))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        ol = z.Outline(); ol.NewOutline()
        for x, y in ((0.5, 0.5), (W - 0.5, 0.5), (W - 0.5, H - 0.5), (0.5, H - 0.5)):
            ol.Append(mm(OX + x), mm(OY + y))
        b.Add(z)
    pcbnew.SaveBoard(BOARD, b)
    print("placed", len(parts), "parts,", len(nets), "nets")


def outline(b):
    r = 3
    pts = [((r, 0), (W - r, 0)), ((W, r), (W, H - r)), ((W - r, H), (r, H)), ((0, H - r), (0, r))]
    for (x1, y1), (x2, y2) in pts:
        s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pcbnew.VECTOR2I(mm(OX + x1), mm(OY + y1))); s.SetEnd(pcbnew.VECTOR2I(mm(OX + x2), mm(OY + y2)))
        s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(mm(0.1)); b.Add(s)
    k = r * (1 - 2 ** -0.5)
    for a, m, c in (((0, r), (k, k), (r, 0)), ((W - r, 0), (W - k, k), (W, r)), ((W, H - r), (W - k, H - k), (W - r, H)), ((r, H), (k, H - k), (0, H - r))):
        s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_ARC)
        s.SetArcGeometry(*[pcbnew.VECTOR2I(mm(OX + p[0]), mm(OY + p[1])) for p in (a, m, c)])
        s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(mm(0.1)); b.Add(s)


def silk(b):
    def t(x, y, s, size=1.0, rot=0, layer=pcbnew.F_SilkS):
        o = pcbnew.PCB_TEXT(b)
        o.SetText(s); o.SetPosition(pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))); o.SetLayer(layer)
        o.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size))); o.SetTextThickness(mm(max(0.13, size * 0.15))); o.SetTextAngleDegrees(rot)
        if layer == pcbnew.B_SilkS:
            o.SetMirrored(True)
        b.Add(o)
    for n, y in ((1, 13), (2, 33), (3, 53)):
        t(28, y - 6.3, f"BIN {n}", 1.4)
        for i, s in enumerate(("E+", "E-", "S-", "S+")):
            t(11, y - 1 + 2.5 * i, s, 0.8)
    t(12, 82.6, "TARE / SETUP", 0.9)
    t(33, 99, "5V   GND", 0.9); t(57.5, 92.6, "B+ NTC B-", 0.8)
    for i, s in enumerate(("SDA", "SCK", "MOSI", "MISO", "IRQ", "GND", "RST", "3V3")):
        t(91.3, 14 + (2.54 if i < 7 else 2.46) * i, s, 0.8)
    t(95, 10.8, "RC522", 0.9); t(94.8, 36.3, "OLED", 0.9); t(94, 49.35, "SHT30", 0.8); t(94, 64.4, "EXPANSION", 0.8)
    for i, s in enumerate(("GND", "3V3", "SCL", "SDA")):
        t(91.6, 39.5 + 2.54 * i, s, 0.8)
    for i, s in enumerate(("5V", "3V3", "GND", "TX", "RX", "IO2", "IO15", "GND")):
        t(91.3, 66.5 + 2.54 * i, s, 0.8)
    for y, txt, size in ((24, "StockSense node", 2.6), (28.5, "Rev B  2027-01", 1.4), (32, "CT Electronics, Codexus Technologies", 1.1), (35, "Designed and made in Sri Lanka", 1.1)):
        t(28, y, txt, size, 0, pcbnew.B_SilkS)


def fixed(b):
    """Ground via right behind the boost converter's ground pin: short return path, and
    the switch and feedback tracks on either side would otherwise fence the pin in."""
    gnd = b.FindNet("GND")
    c = next(p for p in b.FindFootprintByReference("U3").Pads() if p.GetNumber() == "2").GetPosition()
    pos = pcbnew.VECTOR2I(c.x, c.y + mm(1.5))
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(c); t.SetEnd(pos); t.SetWidth(mm(0.5)); t.SetLayer(pcbnew.F_Cu); t.SetNet(gnd); t.SetLocked(True)
    b.Add(t)
    add_via(b, pos, gnd)


def finish():
    b = pcbnew.LoadBoard(BOARD)
    for t in list(b.GetTracks()):
        b.Delete(t)
    fixed(b)
    import_ses(b, "/tmp/route.ses")
    gnd = b.FindNet("GND")
    stitch(b, gnd)
    for _ in range(4):
        pcbnew.ZONE_FILLER(b).Fill(b.Zones())
        b.BuildConnectivity()
        if not b.GetConnectivity().GetUnconnectedCount(True):
            break
        join_islands(b, gnd)
    pcbnew.SaveBoard(BOARD, b)
    rep = f"{HERE}/fab/drc-report.txt"
    os.makedirs(f"{HERE}/fab", exist_ok=True)
    pcbnew.WriteDRCReport(b, rep, pcbnew.EDA_UNITS_MILLIMETRES, True)
    print("unrouted:", b.GetConnectivity().GetUnconnectedCount(True))


def import_ses(b, path):
    """Read a Specctra session file (KiCad only offers this inside the editor)."""
    ses = parse(open(path).read())
    routes = find(ses, "routes")[0]
    res = find(routes, "resolution")[0]
    unit = {"um": 1000, "mm": 1000000}[res[1]] / float(res[2])  # nanometres per count
    layers = {"F.Cu": pcbnew.F_Cu, "B.Cu": pcbnew.B_Cu}
    pt = lambda x, y: pcbnew.VECTOR2I(round(float(x) * unit), round(-float(y) * unit))
    for net in find(find(routes, "network_out")[0], "net"):
        code = b.FindNet(net[1].strip('"'))
        for w in find(net, "wire"):
            p = find(w, "path")[0]
            xy = [pt(p[i], p[i + 1]) for i in range(3, len(p) - 1, 2)]
            for a, c in zip(xy, xy[1:]):
                t = pcbnew.PCB_TRACK(b)
                t.SetStart(a); t.SetEnd(c); t.SetWidth(round(float(p[2]) * unit)); t.SetLayer(layers[p[1].strip('"')]); t.SetNet(code)
                b.Add(t)
        for v in find(net, "via"):
            if any(t.Type() == pcbnew.PCB_VIA_T and (t.GetPosition() - pt(v[2], v[3])).EuclideanNorm() < mm(0.5) for t in b.GetTracks()):
                continue
            o = pcbnew.PCB_VIA(b)
            o.SetPosition(pt(v[2], v[3])); o.SetWidth(mm(0.7)); o.SetDrill(mm(0.35)); o.SetNet(code)
            b.Add(o)


def via_fits(b, pos, gnd, ignore=None):
    r = mm(0.35)
    x, y = (pos.x / 1e6 - OX), (pos.y / 1e6 - OY)
    if not (1 < x < W - 1 and 1 < y < H - 1) or (50 < x < 74 and y < 10):
        return False  # board edge, antenna keep-out
    for t in b.GetTracks():
        if t.GetNetCode() != gnd.GetNetCode():
            if t.HitTest(pos, r + mm(0.22)):
                return False
        elif t.Type() == pcbnew.PCB_VIA_T and (t.GetPosition() - pos).EuclideanNorm() < mm(1):
            return False
    for h in b.GetFootprints():
        if h.GetReference()[0] == "H" and (h.GetPosition() - pos).EuclideanNorm() < mm(4):
            return False
        for p in h.Pads():
            if p is not ignore and p.HitTest(pos, r + mm(0.25)):
                return False
    return True


def add_via(b, pos, gnd):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(pos); v.SetWidth(mm(0.7)); v.SetDrill(mm(0.35)); v.SetNet(gnd)
    b.Add(v)


def stitch(b, gnd):
    """Ground vias on a 9 mm grid wherever there is room, to tie the planes together."""
    n = 0
    for gx in range(5, 100, 9):
        for gy in range(5, 100, 9):
            pos = pcbnew.VECTOR2I(mm(OX + gx), mm(OY + gy))
            if via_fits(b, pos, gnd):
                add_via(b, pos, gnd); n += 1
    print("stitching vias:", n)


def join_islands(b, gnd):
    """Give every copper island without a via one of its own, and fan out stranded pads."""
    zones = {z.GetLayer(): z for z in b.Zones() if z.GetNetname() == "GND"}
    for lay, other in ((pcbnew.F_Cu, pcbnew.B_Cu), (pcbnew.B_Cu, pcbnew.F_Cu)):
        poly, opp = zones[lay].GetFilledPolysList(lay), zones[other].GetFilledPolysList(other)
        for k in range(poly.OutlineCount()):
            ol = poly.Outline(k)
            if any(t.Type() == pcbnew.PCB_VIA_T and t.GetNetCode() == gnd.GetNetCode() and ol.PointInside(t.GetPosition()) for t in b.GetTracks()):
                continue
            bb = ol.BBox()
            spots = [pcbnew.VECTOR2I(x, y) for x in range(bb.GetLeft(), bb.GetRight(), mm(0.25)) for y in range(bb.GetTop(), bb.GetBottom(), mm(0.25))]
            for pos in spots:
                if ol.PointInside(pos, 0) and opp.Contains(pos) and via_fits(b, pos, gnd):
                    add_via(b, pos, gnd); break
    for h in b.GetFootprints():
        for p in h.Pads():
            if p.GetNetCode() != gnd.GetNetCode() or p.GetDrillSizeX():
                continue
            poly = zones[pcbnew.F_Cu].GetFilledPolysList(pcbnew.F_Cu)
            c = p.GetPosition()
            touching = any(poly.Contains(pcbnew.VECTOR2I(c.x + dx, c.y + dy)) for dx in range(-mm(2), mm(2), mm(0.1)) for dy in range(-mm(2), mm(2), mm(0.1))
                           if p.HitTest(pcbnew.VECTOR2I(c.x + dx, c.y + dy)))
            if touching or any(t.HitTest(c) and t.GetNetCode() == gnd.GetNetCode() for t in b.GetTracks()):
                continue
            best = None
            for dx in range(-35, 36):
                for dy in range(-35, 36):
                    pos = pcbnew.VECTOR2I(c.x + mm(dx / 10), c.y + mm(dy / 10))
                    d = dx * dx + dy * dy
                    if (best and d >= best[0]) or not via_fits(b, pos, gnd, p):
                        continue
                    seg = pcbnew.PCB_TRACK(b); seg.SetStart(c); seg.SetEnd(pos); seg.SetWidth(mm(0.4)); seg.SetLayer(pcbnew.F_Cu)
                    shape = seg.GetEffectiveShape()
                    clear = mm(0.21)
                    if any(t.GetNetCode() != gnd.GetNetCode() and t.IsOnLayer(pcbnew.F_Cu) and t.GetEffectiveShape().Collide(shape, clear) for t in b.GetTracks()):
                        continue
                    if any(q.GetNetCode() != gnd.GetNetCode() and q.IsOnLayer(pcbnew.F_Cu) and q.GetEffectiveShape().Collide(shape, clear) for q in h.Pads()):
                        continue
                    best = (d, pos)
            print("fan-out", h.GetReference(), p.GetNumber(), bool(best))
            if best:
                t = pcbnew.PCB_TRACK(b); t.SetStart(c); t.SetEnd(best[1]); t.SetWidth(mm(0.4)); t.SetLayer(pcbnew.F_Cu); t.SetNet(gnd)
                b.Add(t); add_via(b, best[1], gnd)


if __name__ == "__main__":
    {"place": place, "finish": finish}[sys.argv[1]]()
