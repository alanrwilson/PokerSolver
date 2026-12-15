"""Charts for the street study (print-oriented, light surface)."""
import json
import os

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
S = json.load(open(os.path.join(HERE, "summary.json")))
OUT = os.path.join(HERE, "img")
os.makedirs(OUT, exist_ok=True)
B = list(S.values())
STREETS = ["flop", "turn", "river"]
OOPC, IPC, NEUTRAL, ORANGE, LIGHT = "#eb6834", "#1f5fae", "#d3d1ca", "#eb6834", "#8cbcf0"
INK, INK2, MUTED, GRID = "#0b0b0b", "#52514e", "#8a8984", "#e6e5e1"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": MUTED, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
                     "figure.facecolor": "white", "axes.facecolor": "white", "legend.frameon": False})
pct = matplotlib.ticker.PercentFormatter(1.0, decimals=0)


def avg(values):
    v = [x for x in values if x is not None]
    return sum(v) / len(v) if v else 0.0


def save(fig, name):
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, name + ".png"), dpi=220)
    plt.close(fig)


def grid(ax, axis="y"):
    (ax.yaxis if axis == "y" else ax.xaxis).grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


# 1. Bet frequency when no bet is faced, by street (average over boards, dots per board)
fig, ax = plt.subplots(figsize=(6.4, 3.1))
x = np.arange(3)
for off, who, c, lab in ((-0.18, "OOP", OOPC, "OOP, first to act"), (0.18, "IP", IPC, "IP, after a check")):
    vals = [[b["streets"][s][who]["bet_when_unopened"] for b in B] for s in STREETS]
    means = [avg(v) for v in vals]
    ax.bar(x + off, means, width=0.34, color=c, label=lab, edgecolor="white", linewidth=1.5)
    for xi, v, m in zip(x, vals, means):
        ax.scatter([xi + off] * len(v), v, s=12, color=INK, zorder=3, alpha=0.55, linewidth=0)
        ax.text(xi + off, 0.025, f"{m:.0%}", ha="center", fontsize=8, color="white", fontweight="bold")
ax.set_xticks(x, [s.capitalize() for s in STREETS])
ax.set_ylim(0, 1); ax.yaxis.set_major_formatter(pct); ax.set_ylabel("How often it bets")
ax.legend(loc="upper right", fontsize=8); grid(ax)
save(fig, "fig1_bet_by_street")

# 2. Where hands end: funnel averaged over boards
fig, ax = plt.subplots(figsize=(6.4, 2.6))
rows = [("Reach the flop", 1.0), ("Reach the turn", avg([b["reach"]["turn"] for b in B])),
        ("Reach the river", avg([b["reach"]["river"] for b in B])),
        ("Go to showdown", avg([b["showdown"] for b in B]))]
y = np.arange(len(rows))[::-1]
ax.barh(y, [v for _, v in rows], color=IPC, height=0.6, edgecolor="white", linewidth=1.5)
for yi, (_, v) in zip(y, rows):
    ax.text(v + 0.01, yi, f"{v:.0%}", va="center", fontsize=8, color=INK)
ax.set_yticks(y, [r for r, _ in rows]); ax.set_xlim(0, 1.08); ax.xaxis.set_major_formatter(pct)
ax.set_xlabel("Share of hands dealt (average of the six boards)"); grid(ax, "x")
save(fig, "fig2_funnel")

# 3. River: share of all hands in which each player bets or raises the river, per board (both can happen
#    in one hand, e.g. OOP bets and IP raises, so the bars are side by side, not stacked)
fig, ax = plt.subplots(figsize=(6.4, 3.6))
order = sorted(B, key=lambda b: -b["reach"]["river"])
y = np.arange(len(order))[::-1] * 1.0
h = 0.26
series = (("Hand reaches the river", NEUTRAL, lambda b: b["reach"]["river"]),
          ("IP bets or raises the river", IPC, lambda b: b["streets"]["river"]["IP"]["aggr_share"]),
          ("OOP bets or raises the river", OOPC, lambda b: b["streets"]["river"]["OOP"]["aggr_share"]))
for j, (lab, c, fn) in enumerate(series):
    vals = [fn(b) for b in order]
    ax.barh(y + (1 - j) * h, vals, height=h, color=c, label=lab, edgecolor="white", linewidth=1)
    for yi, v in zip(y, vals):
        ax.text(v + 0.006, yi + (1 - j) * h, f"{v:.0%}", va="center", fontsize=7)
ax.set_yticks(y, [b["key"] for b in order]); ax.set_xlim(0, 0.7); ax.xaxis.set_major_formatter(pct)
ax.set_xlabel("Share of all hands dealt"); grid(ax, "x")
ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=3, fontsize=7.5)
save(fig, "fig3_river_share")

# 4. Turn and river betting by what happened on the street before
LINES = ["IP bet, OOP called", "checked through", "OOP bet, IP called"]
fig, axes = plt.subplots(1, 2, figsize=(6.8, 2.9), sharey=True)
for ax, s in zip(axes, ("turn", "river")):
    xx = np.arange(len(LINES))
    for off, who, c in ((-0.18, "OOP", OOPC), (0.18, "IP", IPC)):
        vals = [avg([b["streets"][s][who]["by_line"].get(l, {}).get("bet") for b in B]) for l in LINES]
        ax.bar(xx + off, vals, width=0.34, color=c, label=f"{who} bets (no bet faced)", edgecolor="white", linewidth=1.5)
        for xi, v in zip(xx, vals):
            ax.text(xi + off, v + 0.02, f"{v:.0%}", ha="center", fontsize=7.5)
    ax.set_xticks(xx, ["IP bet,\nOOP called", "checked\nthrough", "OOP bet,\nIP called"], fontsize=7.5)
    ax.set_title(f"{s.capitalize()}: previous street was…", fontsize=8.5, color=INK2, loc="left")
    ax.set_ylim(0, 1); ax.yaxis.set_major_formatter(pct); grid(ax)
axes[0].legend(loc="upper left", fontsize=7.5)
save(fig, "fig4_by_line")

# 5. Facing a bet, by street: fold / call / raise for each player
fig, axes = plt.subplots(1, 2, figsize=(6.8, 2.6), sharey=True)
for ax, who in zip(axes, ("OOP", "IP")):
    left = np.zeros(3)
    for k, c, lab in (("fold", NEUTRAL, "Fold"), ("call", LIGHT, "Call"), ("aggr", ORANGE, "Raise")):
        vals = np.array([avg([(b["streets"][s][who]["vs_bet"] or {}).get(k) for b in B]) for s in STREETS])
        ax.barh(np.arange(3)[::-1], vals, left=left, color=c, height=0.6, edgecolor="white", linewidth=1.5, label=lab)
        for yi, v, l0 in zip(np.arange(3)[::-1], vals, left):
            if v >= 0.07:
                ax.text(l0 + v / 2, yi, f"{v:.0%}", ha="center", va="center", fontsize=7.5,
                        color="white" if c == ORANGE else INK)
        left += vals
    ax.set_yticks(np.arange(3)[::-1], [s.capitalize() for s in STREETS])
    ax.set_xlim(0, 1); ax.xaxis.set_major_formatter(pct)
    ax.set_title(f"{who} facing a bet", fontsize=8.5, color=INK2, loc="left")
axes[1].legend(loc="lower center", bbox_to_anchor=(-0.1, -0.42), ncol=3, fontsize=7.5)
save(fig, "fig5_vs_bet")
print("charts ok")
