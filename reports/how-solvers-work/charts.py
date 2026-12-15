"""Figures for the 'How poker solvers work' report."""
import json
import os

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
R = json.load(open(os.path.join(HERE, "results.json")))
OUT = os.path.join(HERE, "img")
os.makedirs(OUT, exist_ok=True)
OOPC, IPC, AQUA, VIOLET = "#eb6834", "#1f5fae", "#1baf7a", "#7a4fd6"
INK, INK2, MUTED, GRID, NEUTRAL = "#0b0b0b", "#52514e", "#8a8984", "#e6e5e1", "#d3d1ca"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": MUTED, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
                     "figure.facecolor": "white", "axes.facecolor": "white", "legend.frameon": False})
pct = matplotlib.ticker.PercentFormatter(1.0, decimals=0)


def save(fig, name):
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, name + ".png"), dpi=220)
    plt.close(fig)


# 1. A small river game tree
fig, ax = plt.subplots(figsize=(6.8, 3.6))
ax.set_xlim(0, 10.2); ax.set_ylim(0, 6); ax.axis("off")


def box(x, y, text, color, w=1.35, h=0.55, text_color="white"):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.02,rounding_size=0.12",
                                fc=color, ec="none"))
    ax.text(x, y, text, ha="center", va="center", fontsize=7.5, color=text_color)


def edge(x0, y0, x1, y1, label):
    ax.annotate("", (x1, y1 + 0.3), (x0, y0 - 0.3), arrowprops=dict(arrowstyle="-", color=MUTED, lw=1))
    ax.text((x0 + x1) / 2 + (0.08 if x1 >= x0 else -0.08), (y0 + y1) / 2 + 0.05, label, fontsize=7,
            color=INK2, ha="left" if x1 >= x0 else "right")


box(5, 5.4, "OOP to act", OOPC)
box(2.6, 3.9, "IP to act", IPC); edge(5, 5.4, 2.6, 3.9, "Check")
box(7.6, 3.9, "IP to act", IPC); edge(5, 5.4, 7.6, 3.9, "Bet 75%")
box(1.2, 2.4, "Showdown", NEUTRAL, text_color=INK); edge(2.6, 3.9, 1.2, 2.4, "Check")
box(3.9, 2.4, "OOP to act", OOPC); edge(2.6, 3.9, 3.9, 2.4, "Bet 75%")
box(5.95, 2.4, "OOP wins", NEUTRAL, text_color=INK); edge(7.6, 3.9, 5.95, 2.4, "Fold")
box(7.6, 2.4, "Showdown", NEUTRAL, text_color=INK); edge(7.6, 3.9, 7.6, 2.4, "Call")
box(9.25, 2.4, "OOP to act", OOPC); edge(7.6, 3.9, 9.25, 2.4, "Raise")
box(3.0, 0.9, "IP wins", NEUTRAL, text_color=INK); edge(3.9, 2.4, 3.0, 0.9, "Fold")
box(4.8, 0.9, "Showdown", NEUTRAL, text_color=INK); edge(3.9, 2.4, 4.8, 0.9, "Call")
box(9.25, 0.9, "…", NEUTRAL, w=0.8, text_color=INK); edge(9.25, 2.4, 9.25, 0.9, "")
save(fig, "fig1_tree")

# 2. Toy game: average strategy over iterations
T = R["toy"]["trajectory"]
it = [t["it"] for t in T]
vc, ac = R["toy"]["value_combos"], R["toy"]["air_combos"]
theory_bluff = min(1.0, vc / 2 / ac)
fig, ax = plt.subplots(figsize=(6.4, 3.0))
ax.plot(it, [t["value_bet"] for t in T], color=IPC, lw=2, label="IP bets its nut hands")
ax.plot(it, [t["air_bet"] for t in T], color=AQUA, lw=2, label="IP bets (bluffs) its air")
ax.plot(it, [t["call"] for t in T], color=OOPC, lw=2, label="OOP calls with its bluff-catcher")
for y, c in ((theory_bluff, AQUA), (0.5, OOPC)):
    ax.axhline(y, color=c, lw=1, ls=(0, (3, 2)))
ax.text(it[-1], theory_bluff + 0.03, f"theory {theory_bluff:.1%}", ha="right", fontsize=7.5, color=INK2)
ax.text(it[-1], 0.53, "theory 50%", ha="right", fontsize=7.5, color=INK2)
ax.set_xscale("log"); ax.set_xlim(1, it[-1]); ax.set_ylim(0, 1.05)
ax.yaxis.set_major_formatter(pct); ax.set_xlabel("Iteration (log scale)"); ax.set_ylabel("Average strategy")
ax.yaxis.grid(True, color=GRID, lw=0.8); ax.set_axisbelow(True)
ax.legend(loc="center right", fontsize=7.5, bbox_to_anchor=(1.0, 0.72))
save(fig, "fig2_toy")

# 3. Convergence of CFR variants
COLORS = {"Vanilla CFR": MUTED, "CFR+": AQUA, "Linear CFR": VIOLET, "DCFR (this project)": IPC}
fig, axes = plt.subplots(1, 2, figsize=(6.8, 3.0))
for ax, name in zip(axes, ("river", "turn")):
    C = R["convergence"][name]
    for v, d in C["curves"].items():
        h = np.array(d["history"])
        ax.plot(h[:, 0], np.maximum(h[:, 1], 1e-3), color=COLORS[v], lw=2 if "DCFR" in v else 1.5, label=v)
    ax.set_yscale("log"); ax.set_xscale("log")
    ax.set_xlabel("Iteration"); ax.yaxis.grid(True, color=GRID, lw=0.8, which="major"); ax.set_axisbelow(True)
    ax.set_title(f"{name.capitalize()} spot ({C['combos'][0]} vs {C['combos'][1]} combos)", fontsize=8.5,
                 color=INK2, loc="left")
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda y, _: f"{y:g}%"))
axes[0].set_ylabel("Exploitability (% of pot)")
axes[1].legend(loc="lower left", fontsize=7)
save(fig, "fig3_convergence")

# 4. Tree growth
fig, ax = plt.subplots(figsize=(6.4, 2.8))
trees = R["trees"]
y = np.arange(len(trees))[::-1]
ax.barh(y, [t["mb"] for t in trees], color=IPC, height=0.6, edgecolor="white", lw=1.5)
for yi, t in zip(y, trees):
    ax.text(t["mb"] + 8, yi, f"{t['nodes']:,} nodes, {t['mb']:,.0f} MB", va="center", fontsize=7.5)
ax.set_yticks(y, [t["label"] for t in trees], fontsize=7.5)
ax.set_xlabel("Memory for regrets and strategy sums (MB)")
ax.set_xlim(0, max(t["mb"] for t in trees) * 1.55)
ax.xaxis.grid(True, color=GRID, lw=0.8); ax.set_axisbelow(True)
save(fig, "fig4_trees")
print("charts ok")
