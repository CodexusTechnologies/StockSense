"""Draws power_path.png from power_path.csv."""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
os.chdir(os.path.dirname(os.path.abspath(__file__)))
d = np.loadtxt("power_path.csv")
t = d[:, 0] * 1000
fig, ax = plt.subplots(figsize=(9, 4), dpi=160)
for col, name, c, pos in ((1, "Input after protection (VIN)", "#6b7c8c", (62, 5.05)), (3, "System rail (VSYS)", "#0b6b72", (32, 3.62))):
    ax.plot(t, d[:, col], color=c, lw=2)
    ax.text(*pos, name, color=c, fontsize=10)
ax.axhline(2.0, color="#b8322a", lw=1, ls="--")
ax.text(1, 2.08, "Boost converter needs at least 2.0 V", color="#b8322a", fontsize=9)
ax.axvspan(10, 60, color="#e8a317", alpha=0.10, lw=0)
ax.text(11, 5.3, "Mains off, battery at 3.6 V, 2.5 W load", fontsize=9)
ax.set(xlabel="Time (ms)", ylabel="Volts", xlim=(0, 80), ylim=(0, 5.7), title="The system rail stays up when mains power fails")
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout(); fig.savefig("power_path.png")
