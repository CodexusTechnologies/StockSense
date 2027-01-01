"""Single source of truth for the StockSense node PCB, revision B.

Each part: reference -> (symbol, value, footprint, {pin: net}, description, MPN, unit price LKR).
The schematic, the board, the BOM and the consistency checks are all made from
this table. A pin mapped to None is deliberately not connected.
"""

R, C = "Device:R_Small", "Device:C_Small"
R0805, C0805 = "Resistor_SMD:R_0805_2012Metric", "Capacitor_SMD:C_0805_2012Metric"
C1206 = "Capacitor_SMD:C_1206_3216Metric"
SMA, SOT23 = "Diode_SMD:D_SMA", "Package_TO_SOT_SMD:SOT-23"
HDR = "Connector_PinHeader_2.54mm:PinHeader_1x%02d_P2.54mm_Vertical"
SOCK = "Connector_PinSocket_2.54mm:PinSocket_1x%02d_P2.54mm_Vertical"
XH4 = "Connector_JST:JST_XH_B4B-XH-A_1x04_P2.50mm_Vertical"

parts = {}


def add(ref, sym, value, fp, pins, desc, mpn="", price=0):
    parts[ref] = dict(sym=sym, value=value, fp=fp, pins={str(k): v for k, v in pins.items()}, desc=desc, mpn=mpn, price=price)


def res(ref, value, a, b, desc="Resistor 1 % 0805"):
    add(ref, R, value, R0805, {1: a, 2: b}, desc, "", 5)


def cap(ref, value, a, b="GND", fp=C0805, desc="Ceramic capacitor X7R 0805", price=10):
    add(ref, C, value, fp, {1: a, 2: b}, desc, "", price)


# --- 5 V input: USB-C or screw terminal, fuse, clamp, reverse-polarity switch
add("J1", "Connector:USB_C_Receptacle_PowerOnly_6P", "USB-C 5V", "Connector_USB:USB_C_Receptacle_GCT_USB4125-xx-x_6P_TopMnt_Horizontal",
    {"A9": "VUSB", "B9": "VUSB", "A12": "GND", "B12": "GND", "A5": "CC1", "B5": "CC2", "S1": "GND"}, "USB-C power receptacle", "USB4125-GF-A", 180)
res("R1", "5.1k", "CC1", "GND")
res("R2", "5.1k", "CC2", "GND")
add("J2", "Connector_Generic:Conn_01x02", "5V DC IN", "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal",
    {1: "VUSB", 2: "GND"}, "Alternative 5 V input, screw terminal", "MKDS 1,5/2-5,08", 60)
add("F1", "Device:Polyfuse_Small", "1.5A", "Fuse:Fuse_1206_3216Metric", {1: "VUSB", 2: "VFUSED"}, "Resettable fuse 1.5 A hold", "nSMD150", 35)
add("D1", "Device:D_Zener_Small", "SMAJ5.0A", SMA, {1: "VFUSED", 2: "GND"}, "TVS diode, 5 V, unidirectional", "SMAJ5.0A", 45)
add("Q1", "Transistor_FET:AO3401A", "AO3401A", SOT23, {1: "RPP_G", 2: "VIN", 3: "VFUSED"}, "P-MOSFET, reverse-polarity protection", "AO3401A", 35)
res("R3", "10k", "RPP_G", "GND")
cap("C1", "10u", "VIN", fp=C1206, desc="Ceramic capacitor X5R 1206", price=25)

# --- Single-cell Li-ion charger with cell temperature supervision
add("U2", "StockSense:TP4056", "TP4056", "Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.41x3.3mm_ThermalVias",
    {1: "NTC", 2: "PROG", 3: "GND", 4: "VIN", 5: "VBAT", 6: None, 7: "CHRG", 8: "VIN", 9: "GND"}, "Li-ion linear charger", "TP4056", 60)
res("R4", "2k", "PROG", "GND", "Charge current 600 mA")
res("R5", "5.76k", "VIN", "NTC", "Cell temperature window, upper")
res("R6", "150k", "NTC", "GND", "Cell temperature window, lower")
cap("C2", "10u", "VBAT", fp=C1206, desc="Ceramic capacitor X5R 1206", price=25)
add("J3", "Connector_Generic:Conn_01x03", "BATTERY", "Connector_JST:JST_PH_B3B-PH-K_1x03_P2.00mm_Vertical",
    {1: "VBAT", 2: "NTC", 3: "GND"}, "Protected 1S2P Li-ion pack with 10k NTC", "B3B-PH-K-S", 30)

# --- Load sharing: VIN feeds the system through D2, the cell takes over via Q2
add("D2", "Device:D_Schottky_Small", "SS34", SMA, {1: "VSYS", 2: "VIN"}, "Schottky diode 40 V 3 A", "SS34", 30)
add("Q2", "Transistor_FET:AO3401A", "AO3401A", SOT23, {1: "VIN", 2: "VSYS", 3: "VBAT"}, "P-MOSFET, battery load switch", "AO3401A", 35)
res("R7", "10k", "VIN", "GND", "Turns Q2 on when the input disappears")

# --- 5.1 V boost for the controller module and buzzer
add("U3", "Regulator_Switching:MT3608", "MT3608", "Package_TO_SOT_SMD:SOT-23-6",
    {1: "SW", 2: "GND", 3: "FB", 4: "VSYS", 5: "VSYS", 6: None}, "Boost converter 1.2 MHz", "MT3608", 55)
add("L1", "Device:L_Small", "10u", "Inductor_SMD:L_Taiyo-Yuden_NR-50xx_HandSoldering", {1: "VSYS", 2: "SW"}, "Shielded inductor 10 uH 2 A", "NR5040T100M", 65)
add("D3", "Device:D_Schottky_Small", "SS34", SMA, {1: "+5V", 2: "SW"}, "Schottky diode 40 V 3 A", "SS34", 30)
res("R8", "75k", "+5V", "FB")
res("R9", "10k", "FB", "GND")
cap("C3", "22u", "VSYS", fp=C1206, desc="Ceramic capacitor X5R 1206", price=30)
cap("C4", "22u", "+5V", fp=C1206, desc="Ceramic capacitor X5R 1206", price=30)
cap("C5", "22u", "+5V", fp=C1206, desc="Ceramic capacitor X5R 1206", price=30)
add("C6", "Device:C_Polarized_Small", "470u", "Capacitor_THT:CP_Radial_D8.0mm_P3.50mm", {1: "+5V", 2: "GND"}, "Electrolytic 10 V low ESR, Wi-Fi bursts", "", 40)

# --- Controller
add("U1", "StockSense:ESP32-DevKitC", "ESP32-DevKitC V4", "StockSense:ESP32-DevKitC",
    {1: "+3V3", 2: None, 3: None, 4: "CHRG", 5: "MAINS_SENSE", 6: "BATT_SENSE", 7: "BUTTON", 8: "LED_RED", 9: "HX_RATE", 10: "BUZZER",
     11: "HX_DT3", 12: "HX_DT2", 13: None, 14: "GND", 15: "LED_GREEN", 16: None, 17: None, 18: None, 19: "+5V",
     20: None, 21: None, 22: None, 23: "IO15", 24: "IO2", 25: None, 26: "RFID_RST", 27: "HX_DT1", 28: "HX_SCK", 29: "RFID_SS",
     30: "SPI_SCK", 31: "SPI_MISO", 32: "GND", 33: "I2C_SDA", 34: "RXD0", 35: "TXD0", 36: "I2C_SCL", 37: "SPI_MOSI", 38: "GND"},
    "ESP32 module, 38 pin, 4 MB flash", "ESP32-DevKitC-32E", 1950)
cap("C7", "10u", "+3V3", fp=C1206, desc="Ceramic capacitor X5R 1206", price=25)
cap("C8", "100n", "+3V3")

# --- Three weighing channels
for n in (1, 2, 3):
    a, e, s = f"AVDD{n}", f"CELL{n}", 10 * n
    add(f"U1{n}", "Analog_ADC:HX711", "HX711", "Package_SO:SOP-16_3.9x9.9mm_P1.27mm",
        {1: a, 2: None, 3: a, 4: "GND", 5: "GND", 6: f"VBG{n}", 7: f"INA{n}-", 8: f"INA{n}+", 9: "GND", 10: "GND", 11: "HX_SCK",
         12: f"HX_DT{n}", 13: None, 14: "GND", 15: "HX_RATE", 16: "+3V3"}, "24-bit load-cell converter", "HX711", 140)
    add(f"J1{n}", "Connector_Generic:Conn_01x04", f"LOAD CELL {n}", XH4, {1: a, 2: "GND", 3: f"{e}-", 4: f"{e}+"},
        "Load cell: E+, E-, S-, S+", "B4B-XH-A", 25)
    add(f"FB{n}", "Device:FerriteBead_Small", "600R", "Inductor_SMD:L_0805_2012Metric", {1: "+3V3", 2: a}, "Ferrite bead 600 ohm at 100 MHz", "BLM21PG601", 12)
    cap(f"C{s}", "10u", a, fp=C1206, desc="Ceramic capacitor X5R 1206", price=25)
    cap(f"C{s+1}", "100n", a)
    cap(f"C{s+2}", "100n", f"VBG{n}")
    cap(f"C{s+3}", "100n", f"INA{n}+", f"INA{n}-")
    cap(f"C{s+4}", "100n", "+3V3")
    res(f"R{s}", "100", f"{e}-", f"INA{n}-")
    res(f"R{s+1}", "100", f"{e}+", f"INA{n}+")
res("R12", "10k", "HX_SCK", "GND", "Keeps the converters awake during reset")
res("R13", "10k", "HX_RATE", "GND", "10 SPS by default")

# --- Plug-in modules
add("J4", "Connector_Generic:Conn_01x08", "RFID RC522", SOCK % 8,
    {1: "RFID_SS", 2: "SPI_SCK", 3: "SPI_MOSI", 4: "SPI_MISO", 5: None, 6: "GND", 7: "RFID_RST", 8: "+3V3"}, "Socket for RC522 reader", "", 45)
add("J5", "Connector_Generic:Conn_01x04", "OLED", SOCK % 4, {1: "GND", 2: "+3V3", 3: "I2C_SCL", 4: "I2C_SDA"}, "Socket for 0.96 in OLED", "", 25)
add("J6", "Connector_Generic:Conn_01x04", "SHT30", XH4, {1: "+3V3", 2: "GND", 3: "I2C_SCL", 4: "I2C_SDA"}, "SHT30 climate probe", "B4B-XH-A", 25)
add("J7", "Connector_Generic:Conn_01x08", "EXPANSION", HDR % 8,
    {1: "+5V", 2: "+3V3", 3: "GND", 4: "TXD0", 5: "RXD0", 6: "IO2", 7: "IO15", 8: "GND"}, "Serial port and two spare pins (GSM, barcode)", "", 20)
res("R20x".replace("20x", "14"), "4.7k", "+3V3", "I2C_SDA")
res("R15", "4.7k", "+3V3", "I2C_SCL")
cap("C15", "100n", "+3V3")
cap("C16", "100n", "+3V3")

# --- Supply monitoring
res("R16", "10k", "VIN", "MAINS_SENSE")
res("R17", "10k", "MAINS_SENSE", "GND")
cap("C17", "100n", "MAINS_SENSE")
res("R18", "100k", "VBAT", "BATT_SENSE")
res("R19", "100k", "BATT_SENSE", "GND")
cap("C18", "100n", "BATT_SENSE")
res("R22", "10k", "+3V3", "CHRG")

# --- User interface
add("SW1", "Switch:SW_Push", "TARE / SETUP", "Button_Switch_THT:SW_PUSH_6mm_H5mm", {1: "BUTTON", 2: "GND"}, "Push button 6 mm", "", 20)
res("R23", "10k", "+3V3", "BUTTON")
cap("C19", "100n", "BUTTON")
res("R24", "1k", "LED_GREEN", "LG_A")
add("D4", "Device:LED_Small", "GREEN", "LED_SMD:LED_0805_2012Metric", {1: "GND", 2: "LG_A"}, "Status LED green", "", 12)
res("R25", "1k", "LED_RED", "LR_A")
add("D5", "Device:LED_Small", "RED", "LED_SMD:LED_0805_2012Metric", {1: "GND", 2: "LR_A"}, "Status LED red", "", 12)
res("R26", "1k", "BUZZER", "BZ_B")
res("R27", "10k", "BZ_B", "GND")
add("Q3", "Transistor_BJT:BC847", "BC847", SOT23, {1: "BZ_B", 2: "GND", 3: "BZ_C"}, "NPN transistor", "BC847C", 15)
add("BZ1", "Device:Buzzer", "5V active", "Buzzer_Beeper:Buzzer_12x9.5RM7.6", {1: "+5V", 2: "BZ_C"}, "Active buzzer 5 V", "", 50)
add("D6", "Diode:1N4148W", "1N4148W", "Diode_SMD:D_SOD-123", {1: "+5V", 2: "BZ_C"}, "Flyback diode", "1N4148W", 10)
for i in range(1, 5):
    add(f"H{i}", "Mechanical:MountingHole", "M3", "MountingHole:MountingHole_3.2mm_M3", {}, "Mounting hole", "", 0)

# Nets that carry supply current, and their track width in mm
POWER = {"VUSB": 1.0, "VFUSED": 1.0, "VIN": 1.0, "VBAT": 1.0, "VSYS": 1.0, "SW": 1.0, "+5V": 0.8, "+3V3": 0.5, "GND": 0.5,
         "AVDD1": 0.4, "AVDD2": 0.4, "AVDD3": 0.4}

# Items that are bought but do not sit on the board (per node, one weighing channel)
OFF_BOARD = [
    ("Load cell, single point, 5 kg, 2 mV/V", 1, 950, "20 kg: LKR 1,150. 50 kg: LKR 2,400"),
    ("RC522 RFID reader with tag and card", 1, 320, ""),
    ("SHT30 climate probe module", 1, 450, ""),
    ("0.96 in OLED display, I2C", 1, 480, ""),
    ("18650 Li-ion cell 2600 mAh", 2, 650, "1S2P pack"),
    ("1S protection board with 10k NTC", 1, 120, ""),
    ("5 V 2 A USB-C supply", 1, 650, ""),
    ("PCB, 100 x 100 mm, 2 layers, batch of 5", 1, 800, "Includes shipping share"),
    ("3D-printed enclosure and platform, PETG, about 350 g", 1, 1750, ""),
    ("Screws, standoffs, gasket, cable", 1, 250, ""),
]
