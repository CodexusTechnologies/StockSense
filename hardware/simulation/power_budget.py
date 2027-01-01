"""Battery runtime from data-sheet currents. Prints a table and writes power_budget.csv.

These are calculated figures. The discharge test in docs/test-plan.md is what
proves them on a real unit.
"""
import csv
import os

V33 = [  # mA on the 3.3 V rail: (item, normal on battery, worst case)
    ("ESP32, Wi-Fi connected, modem sleep, average", 45, 95),
    ("HX711 x3, 10 or 80 SPS", 4.5, 4.5),
    ("Load-cell bridges x3, 1 kohm at 3.3 V", 9.9, 9.9),
    ("RC522 reader, polling", 15, 26),
    ("OLED, about a third of pixels lit", 9, 20),
    ("SHT30, one reading every 10 s", 0.1, 1.5),
    ("Status LEDs", 1.5, 3),
]
V5 = [("DevKitC regulator, USB bridge and power LED", 12, 15), ("Buzzer, average", 0, 3)]
CELLS, MAH, VNOM = 2, 2600, 3.7
USABLE, BOOST = 0.80, 0.88  # aged cells stopped at 3.0 V; MT3608 at light load

rows = []
for name, col in (("normal", 1), ("worst case", 2)):
    i33 = sum(r[col] for r in V33)
    i5 = i33 + sum(r[col] for r in V5)  # the module's linear regulator passes the same current
    p_batt = i5 / 1000 * 5.1 / BOOST
    hours = CELLS * MAH / 1000 * VNOM * USABLE / p_batt
    rows.append([name, round(i33, 1), round(i5, 1), round(p_batt, 2), round(hours, 1)])
    print(f"{name:>11}: {i33:.0f} mA at 3.3 V, {i5:.0f} mA at 5.1 V, {p_batt:.2f} W from the cell, {hours:.1f} h")
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "power_budget.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["case", "mA at 3.3 V", "mA at 5.1 V", "W from cell", "hours"])
    w.writerows(rows)
