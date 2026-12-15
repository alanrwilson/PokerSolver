"""Charts for the equity-denial report. Data comes from the street study's summary.json plus worked arithmetic."""
import json
import os

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
S = json.load(open(os.path.join(HERE, "..", "street-study", "summary.json")))
OUT = os.path.join(HERE, "img")
os.makedirs(OUT, exist_ok=True)
B = list(S.values())
OOPC, IPC, AQUA, VIOLET = "#eb6834", "#1f5fae", "#1baf7a", "#7a4fd6"
INK, INK2, MUTED, GRID, NEUTRAL = "#0b0b0b", "#52514e", "#8a8984", "#e6e5e1", "#d3d1ca"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": MUTED, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
                     "figure.facecolor": "white", "axes.facecolor": "white", "legend.frameon": False})
pct = matplotlib.ticker.PercentFormatter(1.0, decimals=0)
names = [b["key"] for b in B]


def save(fig, name):
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, name + ".png"), dpi=220)
    plt.close(fig)


def ygrid(ax):
    ax.yaxis.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)


# 1. Funnel: share of all hands still live at each point
stages = [("Turn", lambda b: b["reach"]["turn"]), ("River", lambda b: b["reach"]["river"]),
          ("Showdown", lambda b: b["showdown"])]
colors = [IPC, "#5b93d6", "#a9c8ee"]
fig, ax = plt.subplots(figsize=(6.6, 2.9))
x = np.arange(len(B))
w = 0.26
for i, (lab, fn) in enumerate(stages):
    vals = [fn(b) for b in B]
    ax.bar(x + (i - 1) * w, vals, w - 0.03, color=colors[i], label=f"Reach {lab.lower()}" if lab != "Showdown" else "Showdown")
    if lab == "Showdown":
        for xi, v in zip(x, vals):
            ax.text(xi + w, v + 0.015, f"{v:.0%}", ha="center", fontsize=7, color=INK2)
ax.set_xticks(x, names)
ax.set_ylim(0, 1)
ax.yaxis.set_major_formatter(pct)
ax.set_ylabel("Share of all hands")
ygrid(ax)
ax.legend(ncol=3, fontsize=7.5, loc="upper right")
save(fig, "fig1_funnel")

# 2. Position: fold to a flop bet, and EV share
fig, axes = plt.subplots(1, 2, figsize=(6.8, 2.9))
ax = axes[0]
oop = [b["streets"]["flop"]["OOP"]["vs_bet"]["fold"] for b in B]
ip = [b["streets"]["flop"]["IP"]["vs_bet"]["fold"] for b in B]
ax.bar(x - 0.2, oop, 0.38, color=OOPC, label="OOP")
ax.bar(x + 0.2, ip, 0.38, color=IPC, label="IP")
ax.set_xticks(x, names, fontsize=7.5)
ax.yaxis.set_major_formatter(pct)
ax.set_ylim(0, 0.75)
ax.set_title("Folds when facing a flop bet", fontsize=8.5, color=INK2, loc="left")
ygrid(ax)
ax.legend(fontsize=7.5)
ax = axes[1]
ev_oop = [b["ev"][0] / 10 for b in B]
ax.barh(x, ev_oop, color=OOPC, height=0.6, label="OOP")
ax.barh(x, [1 - e for e in ev_oop], left=ev_oop, color=IPC, height=0.6, label="IP")
for xi, e in zip(x, ev_oop):
    ax.text(e - 0.02, xi, f"{e:.0%}", ha="right", va="center", fontsize=7, color="white")
    ax.text(e + 0.02, xi, f"{1 - e:.0%}", ha="left", va="center", fontsize=7, color="white")
ax.axvline(0.5, color=INK, lw=0.8, ls=(0, (3, 2)))
ax.set_yticks(x, names, fontsize=7.5)
ax.invert_yaxis()
ax.set_xlim(0, 1)
ax.xaxis.set_major_formatter(pct)
ax.set_title("Share of the pot each player expects to win", fontsize=8.5, color=INK2, loc="left")
save(fig, "fig2_position")

# 3. Bet size -> equity a caller needs, and folds a pure bluff needs
f = np.linspace(0.1, 2.0, 200)
fig, ax = plt.subplots(figsize=(6.4, 2.8))
ax.plot(f, f / (1 + 2 * f), color=OOPC, lw=2, label="Caller needs this much equity")
ax.plot(f, f / (1 + f), color=IPC, lw=2, label="A pure bluff needs this many folds")
for s in (0.33, 0.75, 1.0):
    ax.axvline(s, color=GRID, lw=0.8, zorder=0)
    ax.text(s, 0.69, f"{s:.0%} pot", ha="center", fontsize=7, color=INK2)
ax.set_xlim(0.1, 2.0)
ax.set_ylim(0, 0.72)
ax.xaxis.set_major_formatter(pct)
ax.yaxis.set_major_formatter(pct)
ax.set_xlabel("Bet size (fraction of pot)")
ygrid(ax)
ax.legend(fontsize=7.5, loc="lower right")
save(fig, "fig3_potodds")

# 4. Pot vs stack when a 75% bet is called each street (pot 10, stacks 50)
pot, stack, rows = 10.0, 50.0, []
for street in ("Flop", "Turn", "River"):
    bet = min(0.75 * pot, stack)
    rows.append((street, pot, stack, bet, bet / (pot + 2 * bet)))
    pot += 2 * bet
    stack -= bet
fig, ax = plt.subplots(figsize=(6.4, 2.6))
y = np.arange(3)
ax.bar(y - 0.2, [r[1] for r in rows], 0.38, color=VIOLET, label="Pot before the bet")
ax.bar(y + 0.2, [r[2] for r in rows], 0.38, color=NEUTRAL, label="Stack behind")
for yi, r in zip(y, rows):
    ax.text(yi, max(r[1], r[2]) + 3, f"bet {r[3]:.2f}, caller needs {r[4]:.0%}", ha="center", fontsize=7.5, color=INK)
ax.set_xticks(y, [r[0] for r in rows])
ax.set_ylim(0, 75)
ax.set_ylabel("Chips")
ygrid(ax)
ax.legend(fontsize=7.5, loc="upper left")
save(fig, "fig4_spr")

# 5. Raise frequency when facing a bet, by street (mean over boards)
fig, ax = plt.subplots(figsize=(6.4, 2.5))
st = ["flop", "turn", "river"]
mo = [np.mean([b["streets"][s]["OOP"]["vs_bet"]["aggr"] for b in B]) for s in st]
mi = [np.mean([b["streets"][s]["IP"]["vs_bet"]["aggr"] for b in B]) for s in st]
xs = np.arange(3)
ax.bar(xs - 0.2, mo, 0.38, color=OOPC, label="OOP raises (check-raise)")
ax.bar(xs + 0.2, mi, 0.38, color=IPC, label="IP raises")
for xi, a, b in zip(xs, mo, mi):
    ax.text(xi - 0.2, a + 0.004, f"{a:.0%}", ha="center", fontsize=7, color=INK2)
    ax.text(xi + 0.2, b + 0.004, f"{b:.0%}", ha="center", fontsize=7, color=INK2)
ax.set_xticks(xs, [s.capitalize() for s in st])
ax.yaxis.set_major_formatter(pct)
ax.yaxis.set_major_locator(matplotlib.ticker.MultipleLocator(0.04))
ax.set_ylabel("Raise when facing a bet")
ygrid(ax)
ax.legend(fontsize=7.5)
save(fig, "fig5_raises")
print("charts ok")
