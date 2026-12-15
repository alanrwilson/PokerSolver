"""Chart for the position experiment: IP's share of the pot with normal, identical and swapped ranges."""
import json
import os

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SS = os.path.join(HERE, "..", "street-study")
RUNS = [("summary.json", "Normal: IP has the button's range", "#1f5fae"),
        ("summary_same.json", "Identical ranges", "#1baf7a"),
        ("summary_swapped.json", "Swapped: OOP has the button's range", "#eb6834")]
INK, INK2, MUTED, GRID = "#0b0b0b", "#52514e", "#8a8984", "#e6e5e1"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": MUTED, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
                     "figure.facecolor": "white", "axes.facecolor": "white", "legend.frameon": False})

data = [json.load(open(os.path.join(SS, f))) for f, _, _ in RUNS]
keys = list(data[0])
fig, ax = plt.subplots(figsize=(6.8, 3.0))
x = np.arange(len(keys))
w = 0.27
for i, (d, (_, label, color)) in enumerate(zip(data, RUNS)):
    share = [d[k]["ev"][1] / sum(d[k]["ev"]) if k in d else np.nan for k in keys]
    ax.bar(x + (i - 1) * w, share, w - 0.03, color=color, label=label)
    for xi, v in zip(x, share):
        if not np.isnan(v):
            ax.text(xi + (i - 1) * w, v + 0.01, f"{v:.0%}", ha="center", fontsize=6.5, color=INK2)
ax.axhline(0.5, color=INK, lw=0.8, ls=(0, (3, 2)))
ax.set_xticks(x, keys)
ax.set_ylim(0, 0.9)
ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
ax.set_ylabel("IP's share of the pot")
ax.yaxis.grid(True, color=GRID, lw=0.8)
ax.set_axisbelow(True)
ax.legend(fontsize=7.5, ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.12))
fig.tight_layout()
fig.savefig(os.path.join(HERE, "img", "fig6_position_test.png"), dpi=220)
print("chart ok")
