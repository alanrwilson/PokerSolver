"""Charts for the problem-flops report, from results.json and summary.json."""
import json
import os

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
R = json.load(open(os.path.join(HERE, "results.json")))
S = json.load(open(os.path.join(HERE, "summary.json")))
OUT = os.path.join(HERE, "img")
os.makedirs(OUT, exist_ok=True)
OOPC, IPC, NEUTRAL = "#eb6834", "#1f5fae", "#d3d1ca"
OOP_LIGHT, IP_LIGHT = "#f6b08f", "#8cbcf0"
INK, INK2, MUTED, GRID = "#0b0b0b", "#52514e", "#8a8984", "#e6e5e1"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": MUTED, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
                     "figure.facecolor": "white", "axes.facecolor": "white", "legend.frameon": False})
pct = matplotlib.ticker.PercentFormatter(1.0, decimals=0)
KEYS = list(R)
GROUP_NAME = {"baseline": "Dry", "paired": "Paired", "monotone": "Monotone", "straight": "3-straight"}


def g(f, prefix, size=None):
    return sum(v for k, v in f.items() if k.startswith(prefix) and (size is None or f"({size}%)" in k))


def save(fig, name):
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, name + ".png"), dpi=220)
    plt.close(fig)


def group_axis(ax, x):
    """Board labels plus a family label under each group, with light separators."""
    ax.set_xticks(x, KEYS, fontsize=7.5)
    groups = [R[k]["group"] for k in KEYS]
    start = 0
    for i in range(1, len(KEYS) + 1):
        if i == len(KEYS) or groups[i] != groups[start]:
            mid = (x[start] + x[i - 1]) / 2
            ax.text(mid, -0.13, GROUP_NAME[groups[start]], transform=ax.get_xaxis_transform(), ha="center",
                    fontsize=7.5, color=INK2, fontweight="bold")
            if i < len(KEYS):
                ax.axvline((x[i - 1] + x[i]) / 2, color=GRID, lw=1, zorder=0)
            start = i


x = np.arange(len(KEYS))

# 1. OOP's equity against OOP's share of the pot
fig, ax = plt.subplots(figsize=(6.8, 3.0))
eq = [R[k]["oop_root"]["range_equity"] for k in KEYS]
ev = [R[k]["ev"][0] / 10 for k in KEYS]
ax.bar(x - 0.2, eq, 0.38, color=OOP_LIGHT, label="OOP's raw equity")
ax.bar(x + 0.2, ev, 0.38, color=OOPC, label="OOP's share of the pot (EV)")
for xi, e, v in zip(x, eq, ev):
    ax.text(xi + 0.2, v + 0.01, f"{v:.0%}", ha="center", fontsize=6.5, color=INK2)
ax.axhline(0.5, color=INK, lw=0.8, ls=(0, (3, 2)))
ax.set_ylim(0, 0.62)
ax.yaxis.set_major_formatter(pct)
ax.yaxis.grid(True, color=GRID, lw=0.8)
ax.set_axisbelow(True)
group_axis(ax, x)
ax.legend(fontsize=7.5, ncol=2, loc="upper left")
save(fig, "fig1_ev")

# 2. First actions on the flop
fig, axes = plt.subplots(1, 2, figsize=(6.8, 3.0), sharey=True)
y = np.arange(len(KEYS))[::-1]
for ax, node, who, colors in ((axes[0], "oop_root", "OOP first to act", (NEUTRAL, OOP_LIGHT, OOPC)),
                              (axes[1], "ip_vs_check", "IP after OOP checks", (NEUTRAL, IP_LIGHT, IPC))):
    f = [R[k][node]["freqs"] for k in KEYS]
    parts = [[fr["Check"] for fr in f], [g(fr, "Bet", 33) for fr in f], [g(fr, "Bet", 75) for fr in f]]
    left = np.zeros(len(KEYS))
    for vals, color, label in zip(parts, colors, ("Check", "Bet 33%", "Bet 75%")):
        ax.barh(y, vals, left=left, color=color, height=0.65, label=label, edgecolor="white", lw=1)
        for yi, l0, v in zip(y, left, vals):
            if v >= 0.12:
                ax.text(l0 + v / 2, yi, f"{v:.0%}", ha="center", va="center", fontsize=6.5,
                        color=INK if color == NEUTRAL else "white")
        left += vals
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(pct)
    ax.set_title(who, fontsize=8.5, color=INK2, loc="left")
    ax.legend(fontsize=6.5, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.1))
axes[0].set_yticks(y, [f"{k}  ({GROUP_NAME[R[k]['group']].lower()})" for k in KEYS], fontsize=7)
save(fig, "fig2_first_actions")

# 3. OOP's response to a 33% c-bet
fig, ax = plt.subplots(figsize=(6.8, 2.9))
resp = [R[k]["oop_vs_bet"][next(a for a in R[k]["oop_vs_bet"] if "(33%)" in a)]["freqs"] for k in KEYS]
parts = [[g(f, "Fold") for f in resp], [g(f, "Call") for f in resp], [g(f, "Raise") + g(f, "All") for f in resp]]
bottom = np.zeros(len(KEYS))
for vals, color, label in zip(parts, (NEUTRAL, OOP_LIGHT, OOPC), ("Fold", "Call", "Check-raise")):
    ax.bar(x, vals, 0.65, bottom=bottom, color=color, label=label, edgecolor="white", lw=1)
    for xi, b0, v in zip(x, bottom, vals):
        if v >= 0.06:
            ax.text(xi, b0 + v / 2, f"{v:.0%}", ha="center", va="center", fontsize=6.5,
                    color=INK if color == NEUTRAL else "white")
    bottom += vals
ax.set_ylim(0, 1)
ax.yaxis.set_major_formatter(pct)
group_axis(ax, x)
ax.legend(fontsize=7.5, ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.13))
save(fig, "fig3_vs_cbet")

# 4. How far hands get
fig, ax = plt.subplots(figsize=(6.8, 2.9))
stages = [("Reach turn", lambda b: b["reach"]["turn"], "#1f5fae"), ("Reach river", lambda b: b["reach"]["river"], "#5b93d6"),
          ("Showdown", lambda b: b["showdown"], "#a9c8ee")]
for i, (label, fn, color) in enumerate(stages):
    vals = [fn(S[k]) for k in KEYS]
    ax.bar(x + (i - 1) * 0.27, vals, 0.24, color=color, label=label)
    if label == "Showdown":
        for xi, v in zip(x, vals):
            ax.text(xi + 0.27, v + 0.015, f"{v:.0%}", ha="center", fontsize=6.5, color=INK2)
ax.set_ylim(0, 1)
ax.yaxis.set_major_formatter(pct)
ax.yaxis.grid(True, color=GRID, lw=0.8)
ax.set_axisbelow(True)
group_axis(ax, x)
ax.legend(fontsize=7.5, ncol=3, loc="upper right")
save(fig, "fig4_flow")
print("charts ok")
