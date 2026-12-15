"""Diagrams for the illustrated solver guide, from data.json."""
import json
import os

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
D = json.load(open(os.path.join(HERE, "data.json")))
OUT = os.path.join(HERE, "img")
os.makedirs(OUT, exist_ok=True)
OOPC, IPC, AQUA, VIOLET, YELLOW = "#eb6834", "#1f5fae", "#1baf7a", "#7a4fd6", "#e3a008"
OOP_L, IP_L, AQUA_L, VIOLET_L = "#f6b08f", "#8cbcf0", "#a6e3cc", "#c7b3f0"
INK, INK2, MUTED, GRID, NEUTRAL, TINT = "#0b0b0b", "#52514e", "#8a8984", "#e6e5e1", "#d3d1ca", "#f4f3ef"
GOOD, BAD = "#1baf7a", "#d64545"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": MUTED, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
                     "figure.facecolor": "white", "axes.facecolor": "white", "legend.frameon": False})
pct = matplotlib.ticker.PercentFormatter(1.0, decimals=0)


def save(fig, name):
    fig.savefig(os.path.join(OUT, name + ".png"), dpi=220, bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)


def canvas(w, h, xlim, ylim):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    ax.axis("off")
    return fig, ax


def box(ax, x, y, w, h, text, fc, tc="white", fs=8, ec="none", bold=False, rounding=0.12):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle=f"round,pad=0.02,rounding_size={rounding}",
                                fc=fc, ec=ec, lw=1))
    ax.text(x, y, text, ha="center", va="center", fontsize=fs, color=tc, fontweight="bold" if bold else "normal",
            linespacing=1.35)


def arrow(ax, x0, y0, x1, y1, color=INK2, lw=1.4, rad=0.0, style="-|>", ms=10):
    ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle=style, mutation_scale=ms, color=color, lw=lw,
                                 connectionstyle=f"arc3,rad={rad}"))


# ---------------------------------------------------------------------------------------------------------------
# 1. The big picture
fig, ax = canvas(7.2, 3.4, (0, 15), (0, 7.1))
box(ax, 1.5, 3.6, 2.6, 4.8, "INPUTS\n\nBoard cards\n\nBoth players'\nranges\n\nPot and stacks\n\nBet sizes\nallowed", TINT,
    tc=INK, fs=7.6, ec=NEUTRAL)
arrow(ax, 2.85, 3.6, 3.3, 3.6)
box(ax, 4.3, 3.6, 1.9, 1.5, "1. Build\nthe game\ntree", IPC, fs=8, bold=True)
arrow(ax, 5.3, 3.6, 6.1, 3.6)
cx, cy, r = 8.3, 3.6, 2.1
ax.add_patch(Circle((cx, cy), r, fc="none", ec=NEUTRAL, lw=7, zorder=0))
for ang, txt, col in ((90, "2a. Play every hand\nagainst every hand", OOPC),
                      (-38, "2b. Measure regret:\n'what if I had...?'", VIOLET),
                      (218, "2c. Shift strategy\nto better actions", AQUA)):
    x, y = cx + r * np.cos(np.radians(ang)), cy + r * np.sin(np.radians(ang))
    box(ax, x, y, 2.55, 0.95, txt, col, fs=6.9)
for ang in (20, 160, 270):
    a0, a1 = np.radians(ang + 12), np.radians(ang - 12)
    arrow(ax, cx + r * np.cos(a0), cy + r * np.sin(a0), cx + r * np.cos(a1), cy + r * np.sin(a1), color=MUTED,
          lw=1.2, rad=-0.15)
ax.text(cx, cy, "repeat\nhundreds\nof times", ha="center", va="center", fontsize=7.8, color=INK2, style="italic")
arrow(ax, 10.45, 3.6, 11.8, 3.6)
box(ax, 13.3, 3.6, 2.9, 4.8, "OUTPUTS\n\nHow often to\ncheck / bet / raise\nwith every hand\nat every spot\n\nEV of each hand\n\n"
    "Exploitability:\nhow close to perfect", TINT, tc=INK, fs=7.6, ec=NEUTRAL)
ax.text(cx, 0.35, "3. The answer is the average of all the strategies used in the loop", ha="center", fontsize=7.5,
        color=INK2)
save(fig, "d01_big_picture")

# ---------------------------------------------------------------------------------------------------------------
# 2. Ranges as 13x13 grids
RANKS = "AKQJT98765432"


def grid(ax, weights, color, title):
    for r in range(13):
        for c in range(13):
            if r == c:
                lab = RANKS[r] * 2
            elif c > r:
                lab = RANKS[r] + RANKS[c] + "s"
            else:
                lab = RANKS[c] + RANKS[r] + "o"
            wgt = weights.get(lab, 0)
            ax.add_patch(Rectangle((c, 12 - r), 0.96, 0.96, fc=color if wgt > 0 else "#f1f0ec", ec="white", lw=0.6,
                                   alpha=1 if wgt > 0 else 1))
            ax.text(c + 0.48, 12 - r + 0.48, lab, ha="center", va="center", fontsize=4.2,
                    color="white" if wgt > 0 else "#b0aea7")
    combos = sum((6 if len(k) == 2 else 4 if k.endswith("s") else 12) * v for k, v in weights.items())
    ax.set_xlim(0, 13)
    ax.set_ylim(0, 13)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(f"{title}: {combos:.0f} combos", fontsize=8.5, color=INK2, loc="left")


fig, axes = plt.subplots(1, 2, figsize=(7.0, 3.6))
grid(axes[0], D["ranges"]["oop"], OOPC, "OOP (big blind)")
grid(axes[1], D["ranges"]["ip"], IPC, "IP (button)")
fig.text(0.5, 0.01, "Pairs on the diagonal (6 combos each), suited hands above it (4 each), offsuit below it (12 each).",
         ha="center", fontsize=7.5, color=INK2)
save(fig, "d02_ranges")

# ---------------------------------------------------------------------------------------------------------------
# 3. A game tree for one street, with the kinds of node
fig, ax = canvas(7.0, 3.9, (0, 14), (0, 7.8))
N = {"root": (7, 7.0, "OOP", OOPC)}


def node(key, x, y, label, color, tc="white", w=1.55):
    N[key] = (x, y)
    box(ax, x, y, w, 0.6, label, color, tc=tc, fs=7.2)


def edge(a, b, label, side=1):
    (x0, y0), (x1, y1) = N[a][:2], N[b][:2]
    ax.plot([x0, x1], [y0 - 0.3, y1 + 0.3], color=MUTED, lw=1)
    ax.text((x0 + x1) / 2 + 0.12 * side, (y0 + y1) / 2 + 0.05, label, fontsize=6.6, color=INK2,
            ha="left" if side > 0 else "right")


node("root", 7, 7.0, "OOP acts", OOPC)
node("c", 3.6, 5.3, "IP acts", IPC)
node("b", 10.4, 5.3, "IP acts", IPC)
edge("root", "c", "check", -1)
edge("root", "b", "bet 75%", 1)
node("cc", 1.4, 3.6, "next card\n(chance)", YELLOW, tc=INK)
node("cb", 5.0, 3.6, "OOP acts", OOPC)
edge("c", "cc", "check", -1)
edge("c", "cb", "bet 33%", 1)
node("bf", 8.4, 3.6, "OOP wins pot", NEUTRAL, tc=INK)
node("bc", 10.4, 3.6, "next card\n(chance)", YELLOW, tc=INK)
node("br", 12.6, 3.6, "OOP acts", OOPC)
edge("b", "bf", "fold", -1)
edge("b", "bc", "call", 1)
edge("b", "br", "raise", 1)
node("cbf", 3.8, 1.9, "IP wins pot", NEUTRAL, tc=INK)
node("cbc", 6.2, 1.9, "next card\n(chance)", YELLOW, tc=INK)
edge("cb", "cbf", "fold", -1)
edge("cb", "cbc", "call", 1)
for k in ("cc", "bc", "cbc"):
    x, y = N[k]
    for dx in (-0.5, -0.17, 0.17, 0.5):
        ax.plot([x, x + dx * 1.4], [y - 0.3, y - 1.0], color=YELLOW, lw=0.8)
    ax.text(x, y - 1.25, "one branch per card", ha="center", fontsize=6, color=INK2)
ax.plot([12.6, 12.6], [3.3, 2.5], color=MUTED, lw=1, ls=":")
ax.text(12.6, 2.25, "fold / call / ...", ha="center", fontsize=6.6, color=INK2)
for i, (lab, col, tc) in enumerate((("OOP decision", OOPC, "white"), ("IP decision", IPC, "white"),
                                    ("Chance: a card is dealt", YELLOW, INK), ("Terminal: someone folds", NEUTRAL, INK))):
    box(ax, 1.6 + i * 3.45, 0.3, 3.1, 0.45, lab, col, tc=tc, fs=6.8)
save(fig, "d03_tree")

# ---------------------------------------------------------------------------------------------------------------
# 4. How the tree fans out over the streets
fig, ax = canvas(7.0, 3.1, (0, 14), (-1.6, 5.8))
levels = [("Flop", 1, "1 board"), ("Turn", 49, "49 boards\n(one per unseen card)"),
          ("River", 49 * 48, "2,352 boards\n(49 turns x 48 rivers)")]
xs = [1.2, 6.0, 10.8]
for i, (name, n, txt) in enumerate(levels):
    x = xs[i]
    shown = min(n, 49)
    ys = np.linspace(5.0, 0.8, shown) if shown > 1 else [2.9]
    for yv in ys:
        ax.add_patch(Rectangle((x, yv - (0.03 if shown > 1 else 0.25)), 1.6, 0.06 if shown > 1 else 0.5,
                               fc=[IPC, AQUA, VIOLET][i], ec="none"))
        if i == 2:
            for k in range(6):
                ax.plot([x + 1.6, x + 2.3], [yv, yv + (k - 2.5) * 0.012], color=VIOLET, lw=0.25, alpha=0.6)
    ax.text(x + 0.8, 5.45, name, ha="center", fontsize=9, color=INK, fontweight="bold")
    ax.text(x + 0.8, 0.15, txt, ha="center", va="top", fontsize=7.3, color=INK2)
    if i < 2:
        arrow(ax, x + 2.0, 2.9, xs[i + 1] - 0.4, 2.9, color=MUTED, lw=1.2)
        ax.text((x + xs[i + 1]) / 2 + 1.0, 3.2, "deal a card", ha="center", fontsize=7, color=INK2)
ax.text(7, -1.45, "Every betting line repeats on every board below it, so the river level dominates time and memory.",
        ha="center", fontsize=7.5, color=INK2, style="italic")
save(fig, "d04_fanout")

# ---------------------------------------------------------------------------------------------------------------
# 5. Tree size by betting options
T = D["trees"]
fig, ax = plt.subplots(figsize=(6.8, 2.6))
y = np.arange(len(T))[::-1]
ax.barh(y, [t["mb"] for t in T], color=IPC, height=0.6)
for yi, t in zip(y, T):
    ax.text(t["mb"] + 8, yi, f"{t['nodes']:,} decision points, {t['mb']:,.0f} MB", va="center", fontsize=7.2, color=INK2)
ax.set_yticks(y, [t["label"] for t in T], fontsize=7.2)
ax.set_xlabel("Memory for regrets and strategy totals (MB), one flop spot")
ax.set_xlim(0, max(t["mb"] for t in T) * 1.6)
ax.xaxis.grid(True, color=GRID, lw=0.8)
ax.set_axisbelow(True)
save(fig, "d05_tree_size")

# ---------------------------------------------------------------------------------------------------------------
# 6. A strategy is a table: one row per hand at one decision
R = D["river"]
order = ["KK", "TT", "AKo", "AA", "KQo", "KJs", "QQ", "JJ", "99", "88", "AQo", "AJs", "98s", "QJs", "65s"]
note = {"KK": "set", "TT": "set", "AKo": "top pair, top kicker", "AA": "overpair", "KQo": "top pair",
        "KJs": "top pair, weaker kicker", "QQ": "pair below the K", "JJ": "pair below the K", "99": "middle pair",
        "88": "low pair", "AQo": "ace high", "AJs": "ace high", "98s": "missed draw", "QJs": "missed draw",
        "65s": "nothing"}
acts = R["actions"]
cols = [NEUTRAL, IP_L, IPC, "#0d3b75"]
fig, ax = plt.subplots(figsize=(6.8, 4.0))
yy = np.arange(len(order))[::-1]
for yi, h in zip(yy, order):
    left = 0
    for a, (f, c) in enumerate(zip(R["hands"][h]["strategy"], cols)):
        ax.barh(yi, f, left=left, color=c, height=0.72, edgecolor="white", lw=0.8)
        if f >= 0.12:
            ax.text(left + f / 2, yi, f"{f:.0%}", ha="center", va="center", fontsize=6.2,
                    color=INK if c in (NEUTRAL, IP_L) else "white")
        left += f
    ax.text(1.02, yi, f"EV {R['hands'][h]['ev']:.1f}", va="center", fontsize=6.6, color=INK2)
ax.set_yticks(yy, [f"{h}  ({note[h]})" for h in order], fontsize=7)
ax.set_xlim(0, 1.12)
ax.set_xticks([0, 0.25, 0.5, 0.75, 1.0])
ax.xaxis.set_major_formatter(pct)
from matplotlib.patches import Patch  # noqa: E402
ax.legend(handles=[Patch(color=c, label=a.replace("Bet 6.6", "Bet").replace("Bet 15", "Bet")) for a, c in zip(acts, cols)],
          ncol=4, fontsize=7, loc="upper center", bbox_to_anchor=(0.5, 1.09))
ax.set_title(f"Board {R['board'][:2]} {R['board'][2:4]} {R['board'][4:6]} {R['board'][6:8]} {R['board'][8:]}, "
             f"pot {R['pot']}: IP to act after OOP checks", fontsize=8, color=INK2, loc="left", pad=22)
save(fig, "d06_strategy_table")

# ---------------------------------------------------------------------------------------------------------------
# 7. Regret, step by step (one hand at one decision)
vals = {"Check": 4.0, "Bet small": 6.0, "Bet big": 7.5}
strat = {"Check": 0.6, "Bet small": 0.3, "Bet big": 0.1}
avg = sum(vals[a] * strat[a] for a in vals)
reg = {a: vals[a] - avg for a in vals}
cum_before = {"Check": 2.0, "Bet small": -1.0, "Bet big": 0.5}
cum = {a: cum_before[a] + reg[a] for a in vals}
pos = {a: max(v, 0) for a, v in cum.items()}
new = {a: pos[a] / sum(pos.values()) for a in vals}
names = list(vals)
fig, axes = plt.subplots(1, 4, figsize=(7.2, 2.7))
ax = axes[0]
ax.bar(names, [strat[a] for a in names], color=[NEUTRAL, IP_L, IPC])
ax.set_title("1. Current strategy", fontsize=8, loc="left", color=INK)
ax.yaxis.set_major_formatter(pct)
ax = axes[1]
ax.bar(names, [vals[a] for a in names], color=[NEUTRAL, IP_L, IPC])
ax.axhline(avg, color=INK, ls=(0, (3, 2)), lw=1)
ax.set_ylim(0, 8.6)
ax.text(1.0, 8.1, f"dashed: mixture\naverages {avg:.2f}", fontsize=6, ha="center", va="center", color=INK2)
ax.set_title("2. Value of each action", fontsize=8, loc="left", color=INK)
ax = axes[2]
cvals = [cum[a] for a in names]
ax.bar(names, [cum_before[a] for a in names], color=MUTED, alpha=0.35, label="before")
ax.bar(names, cvals, color=[GOOD if v > 0 else BAD for v in cvals], width=0.45, label="after")
ax.axhline(0, color=INK, lw=0.8)
for i, a in enumerate(names):
    ax.text(i, cvals[i] + (0.15 if cvals[i] >= 0 else -0.45), f"{reg[a]:+.2f}", ha="center", fontsize=6.3, color=INK2)
ax.set_title("3. Add regret to totals", fontsize=8, loc="left", color=INK)
ax.legend(fontsize=6, loc="lower right")
ax = axes[3]
ax.bar(names, [new[a] for a in names], color=[NEUTRAL, IP_L, IPC])
ax.yaxis.set_major_formatter(pct)
ax.set_title("4. New strategy", fontsize=8, loc="left", color=INK)
for ax in axes:
    ax.tick_params(axis="x", labelsize=6.3, rotation=30)
    ax.tick_params(axis="y", labelsize=6.5)
    ax.yaxis.grid(True, color=GRID, lw=0.7)
    ax.set_axisbelow(True)
fig.tight_layout()
save(fig, "d07_regret_steps")
REGRET_EXAMPLE = dict(vals=vals, strat=strat, avg=avg, reg=reg, cum_before=cum_before, cum=cum, new=new)

# ---------------------------------------------------------------------------------------------------------------
# 8. Rock-paper-scissors: the current strategy circles, the average settles
rps = D["rps"]
t = [r["t"] for r in rps]
fig, axes = plt.subplots(1, 2, figsize=(7.0, 2.6), sharey=True)
for ax, key, title in ((axes[0], "current", "Strategy used at each iteration"),
                       (axes[1], "average", "Average of all strategies so far")):
    for i, (lab, c) in enumerate((("Rock", OOPC), ("Paper", IPC), ("Scissors", AQUA))):
        ax.plot(t, [r[key][i] for r in rps], color=c, lw=1.4, label=lab)
    ax.axhline(1 / 3, color=INK, lw=0.8, ls=(0, (3, 2)))
    ax.set_title(title, fontsize=8.5, color=INK2, loc="left")
    ax.set_xlabel("Iteration")
    ax.yaxis.set_major_formatter(pct)
    ax.yaxis.grid(True, color=GRID, lw=0.7)
    ax.set_axisbelow(True)
axes[1].text(t[-1], 1 / 3 + 0.04, "equilibrium 33%", ha="right", fontsize=7, color=INK2)
axes[0].legend(fontsize=7, loc="upper right")
fig.tight_layout()
save(fig, "d08_rps")

# ---------------------------------------------------------------------------------------------------------------
# 9. One iteration: reach probabilities flow down, values flow up
fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.3))
pos_ = {"A": (5, 6.2), "B": (2.4, 4.0), "C": (7.6, 4.0), "D": (1.2, 1.6), "E": (3.6, 1.6), "F": (6.4, 1.6), "G": (8.8, 1.6)}
kinds = {"A": OOPC, "B": IPC, "C": IPC, "D": NEUTRAL, "E": NEUTRAL, "F": NEUTRAL, "G": NEUTRAL}
labels = {"A": "OOP", "B": "IP", "C": "IP", "D": "showdown", "E": "OOP\nfolds", "F": "IP\nfolds", "G": "showdown"}
edges = [("A", "B", "check", 0.6), ("A", "C", "bet", 0.4), ("B", "D", "check", 0.7), ("B", "E", "bet", 0.3),
         ("C", "F", "fold", 0.5), ("C", "G", "call", 0.5)]
reachv = {"A": 1.0}
for a, b, _, p in edges:
    reachv[b] = reachv[a] * p
valv = {"D": 2.0, "E": -1.0, "F": 10.0, "G": 3.0}
for a in ("B", "C", "A"):
    valv[a] = sum(p * valv[b] for x, b, _, p in edges if x == a)
for ax, mode in zip(axes, ("down", "up")):
    ax.set_xlim(0, 10)
    ax.set_ylim(0.5, 7.4)
    ax.axis("off")
    for a, b, lab, p in edges:
        (x0, y0), (x1, y1) = pos_[a], pos_[b]
        if mode == "down":
            arrow(ax, x0, y0 - 0.38, x1, y1 + 0.38, color=IPC, lw=1.2 + 2.5 * reachv[b])
            ax.text((x0 + x1) / 2 + (0.15 if x1 > x0 else -0.15), (y0 + y1) / 2 + 0.1, f"{lab} {p:.0%}",
                    fontsize=6.4, color=INK2, ha="left" if x1 > x0 else "right")
        else:
            arrow(ax, x1, y1 + 0.38, x0, y0 - 0.38, color=VIOLET, lw=1.6)
    for k, (x, y) in pos_.items():
        box(ax, x, y, 1.35, 0.7, labels[k], kinds[k], tc="white" if kinds[k] != NEUTRAL else INK, fs=6.6)
        txt = f"reach {reachv[k]:.2f}" if mode == "down" else f"value {valv[k]:+.1f}"
        if k in "DEFG":
            tx, ty, ha = x, y - 0.6, "center"
        elif k == "A":
            tx, ty, ha = x, y + 0.55, "center"
        else:
            tx, ty, ha = (x - 0.8, y, "right") if k == "B" else (x + 0.8, y, "left")
        ax.text(tx, ty, txt, ha=ha, va="center", fontsize=6.4, color=IPC if mode == "down" else VIOLET,
                fontweight="bold")
    ax.set_title("1. Down: how likely each spot is" if mode == "down" else "2. Up: what each spot is worth",
                 fontsize=8.5, color=INK, loc="left")
save(fig, "d09_down_up")

# ---------------------------------------------------------------------------------------------------------------
# 10. Showdown: my hand against the opponent's range, sorted by strength
SD = D["showdown"]
opp = SD["opp"]
fig, ax = plt.subplots(figsize=(7.0, 1.9))
for i, d in enumerate(opp):
    c = NEUTRAL if d["blocked"] else {"win": GOOD, "tie": YELLOW, "lose": BAD}[d["result"]]
    ax.add_patch(Rectangle((i, 0), 0.92, 1, fc=c, ec="none"))
first_lose = next(i for i, d in enumerate(opp) if d["result"] != "win")
ax.annotate(f"my hand: {SD['mine']}", (first_lose, 1.05), (first_lose, 1.75), ha="center", fontsize=7.5, color=INK,
            arrowprops=dict(arrowstyle="-|>", color=INK, lw=1))
ax.set_xlim(-1, len(opp) + 1)
ax.set_ylim(-0.9, 2.1)
ax.axis("off")
ax.text(0, -0.35, "weakest opponent hands", fontsize=7, color=INK2)
ax.text(len(opp), -0.35, "strongest", fontsize=7, color=INK2, ha="right")
for i, (lab, c) in enumerate((("I win", GOOD), ("tie", YELLOW), ("I lose", BAD), ("impossible: shares my card", NEUTRAL))):
    ax.add_patch(Rectangle((i * 22, -0.85), 1.6, 0.3, fc=c, ec="none"))
    ax.text(i * 22 + 2.2, -0.7, lab, fontsize=7, va="center", color=INK2)
save(fig, "d10_showdown")

# ---------------------------------------------------------------------------------------------------------------
# 11. Toy river game converging to theory
TOY = D["toy"]
tr = TOY["trajectory"]
it = [r["it"] for r in tr]
vc, ac = TOY["value_combos"], TOY["air_combos"]
theory = min(1.0, vc / 2 / ac)
fig, ax = plt.subplots(figsize=(6.6, 2.7))
ax.plot(it, [r["value_bet"] for r in tr], color=IPC, lw=2, label="IP bets its nut hands")
ax.plot(it, [r["air_bet"] for r in tr], color=AQUA, lw=2, label="IP bluffs with its air")
ax.plot(it, [r["call"] for r in tr], color=OOPC, lw=2, label="OOP calls with its bluff-catcher")
for yv, c in ((theory, AQUA), (0.5, OOPC)):
    ax.axhline(yv, color=c, lw=1, ls=(0, (3, 2)))
ax.text(it[-1], theory + 0.03, f"theory {theory:.0%}", ha="right", fontsize=7, color=INK2)
ax.text(it[-1], 0.53, "theory 50%", ha="right", fontsize=7, color=INK2)
ax.set_xscale("log")
ax.set_xlim(1, it[-1])
ax.set_ylim(0, 1.05)
ax.yaxis.set_major_formatter(pct)
ax.set_xlabel("Iteration (log scale)")
ax.yaxis.grid(True, color=GRID, lw=0.7)
ax.set_axisbelow(True)
ax.legend(fontsize=7, loc="center right", bbox_to_anchor=(1.0, 0.72))
save(fig, "d11_toy")

# ---------------------------------------------------------------------------------------------------------------
# 12. Exploitability: what a perfect opponent could win, falling with iterations
C = D["convergence"]
COL = {"Vanilla CFR": MUTED, "CFR+": AQUA, "Linear CFR": VIOLET, "DCFR (this project)": IPC}
fig, axes = plt.subplots(1, 2, figsize=(7.0, 2.7))
ax = axes[0]
ax.set_xlim(0, 10)
ax.set_ylim(0, 10)
ax.axis("off")
box(ax, 2.4, 7.6, 3.6, 1.3, "Our strategy\n(fixed)", IPC, fs=7.5)
box(ax, 7.6, 7.6, 3.6, 1.3, "Perfect opponent\nwho knows it", OOPC, fs=7.5)
arrow(ax, 4.3, 7.6, 5.7, 7.6, color=INK2)
box(ax, 5.0, 3.6, 8.6, 2.6, "Exploitability = how much that opponent\nwins on average beyond fair value.\n\n"
    "0% of the pot = a perfect (equilibrium) strategy.", TINT, tc=INK, fs=7.3, ec=NEUTRAL)
arrow(ax, 7.6, 6.9, 6.2, 4.95, color=INK2, rad=-0.2)
ax.set_title("The yardstick", fontsize=8.5, color=INK, loc="left")
ax = axes[1]
for v, h in C["turn"]["curves"].items():
    h = np.array(h)
    ax.plot(h[:, 0], np.maximum(h[:, 1], 1e-3), color=COL[v], lw=2 if "DCFR" in v else 1.4, label=v)
ax.set_xscale("log")
ax.set_yscale("log")
ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda yv, _: f"{yv:g}%"))
ax.set_xlabel("Iteration")
ax.set_ylabel("Exploitability (% of pot)")
ax.yaxis.grid(True, color=GRID, lw=0.7)
ax.set_axisbelow(True)
ax.legend(fontsize=6.5, loc="lower left")
ax.set_title("A turn spot: four update rules", fontsize=8.5, color=INK, loc="left")
fig.tight_layout()
save(fig, "d12_exploitability")

# ---------------------------------------------------------------------------------------------------------------
# 13. Discounting: how much each iteration counts in the final average (200 iterations)
Tn = 200
ts = np.arange(1, Tn + 1)
fig, axes = plt.subplots(1, 2, figsize=(7.0, 2.6))
ax = axes[0]
for gam, lab, c in ((0, "Vanilla CFR (every iteration equal)", MUTED), (1, "Linear CFR (weight t)", VIOLET),
                    (2, "DCFR, this project (weight t²)", IPC)):
    wts = ((ts + 1) / (Tn + 1)) ** gam if gam else np.ones(Tn)
    ax.plot(ts, wts / wts.sum(), color=c, lw=2, label=lab)
ax.set_xlabel("Iteration")
ax.set_ylabel("Share of the final average")
ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=1))
ax.legend(fontsize=6.3, loc="upper left")
ax.set_title("Averaging: early guesses count less", fontsize=8.5, color=INK, loc="left")
ax.yaxis.grid(True, color=GRID, lw=0.7)
ax.set_axisbelow(True)
ax = axes[1]
pos_keep = ts ** 1.5 / (ts ** 1.5 + 1)
ax.plot(ts, pos_keep, color=GOOD, lw=2, label="positive regret kept (t^1.5 / (t^1.5 + 1))")
ax.plot(ts, np.full(Tn, 0.5), color=BAD, lw=2, label="negative regret kept (1/2)")
ax.set_ylim(0, 1.05)
ax.set_xscale("log")
ax.yaxis.set_major_formatter(pct)
ax.set_xlabel("Iteration (log scale)")
ax.legend(fontsize=6.3, loc="lower right")
ax.set_title("Regrets: bad actions are forgotten fast", fontsize=8.5, color=INK, loc="left")
ax.yaxis.grid(True, color=GRID, lw=0.7)
ax.set_axisbelow(True)
fig.tight_layout()
save(fig, "d13_discounting")

# ---------------------------------------------------------------------------------------------------------------
# 14. Vectorization: one array per decision point
fig, ax = canvas(7.0, 3.2, (0, 14), (0, 6.2))
for k, (col, lab) in enumerate(((NEUTRAL, "check"), (IP_L, "bet 33%"), (IPC, "bet 75%"))):
    ox, oy = 0.8 + k * 0.55, 0.6 + k * 0.45
    ax.add_patch(Rectangle((ox, oy), 4.6, 3.6, fc=col, ec="white", lw=1.2, zorder=1 + 2 * k))
    for gx in range(1, 12):
        ax.plot([ox + gx * 4.6 / 12] * 2, [oy, oy + 3.6], color="white", lw=0.4, zorder=2 + 2 * k)
    for gy in range(1, 9):
        ax.plot([ox, ox + 4.6], [oy + gy * 3.6 / 9] * 2, color="white", lw=0.4, zorder=2 + 2 * k)
ax.text(0.85, 5.15, "one layer per action:\ncheck, bet 33%, bet 75%", fontsize=7, color=INK2, va="bottom")
ax.text(2.0 + 1.1, 0.15, "combos in the range (e.g. 217) →", fontsize=7.5, color=INK2, ha="center")
ax.text(0.45, 2.4, "boards at this level\n(1, 49 or 2,352) →", fontsize=7.5, color=INK2, rotation=90, va="center",
        ha="center")
ax.text(10.1, 5.0, "Each decision point stores two such arrays:", fontsize=7.5, color=INK, ha="center", fontweight="bold")
for i, txt in enumerate(("Regret totals: how much better each action\nwould have done, per board and per hand",
                         "Strategy totals: how often each action was\nplayed, summed over iterations (the answer)",
                         "One update touches the whole array at once,\nso every hand on every runout learns together")):
    box(ax, 9.9, 3.7 - i * 1.35, 6.8, 1.05, txt, [VIOLET, AQUA, TINT][i], tc="white" if i < 2 else INK, fs=7.2,
        ec="none" if i < 2 else NEUTRAL)
save(fig, "d14_arrays")

# ---------------------------------------------------------------------------------------------------------------
# 15. Reading a flop answer by hand class
F = D["flop_classes"]["node"]
CL = ["Two pair or better", "Overpair", "Top pair", "Middle or low pair", "Nothing"]
fig, ax = plt.subplots(figsize=(6.8, 2.5))
yy = np.arange(len(CL))[::-1]
act = F["actions"]
colmap = {"Check": NEUTRAL}
pal = [IP_L, IPC, "#0d3b75"]
k = 0
for a in act:
    if a not in colmap:
        colmap[a] = pal[min(k, 2)]
        k += 1
for yi, c in zip(yy, CL):
    d = F["by_class"].get(c)
    if not d:
        continue
    left = 0
    for a in act:
        f = d.get(a, 0)
        ax.barh(yi, f, left=left, color=colmap[a], height=0.65, edgecolor="white", lw=0.8)
        if f >= 0.1:
            ax.text(left + f / 2, yi, f"{f:.0%}", ha="center", va="center", fontsize=6.5,
                    color=INK if colmap[a] in (NEUTRAL, IP_L) else "white")
        left += f
    ax.text(1.02, yi, f"{d['share']:.0%} of range", va="center", fontsize=6.6, color=INK2)
ax.set_yticks(yy, CL, fontsize=7.2)
ax.set_xlim(0, 1.17)
ax.set_xticks([0, 0.5, 1.0])
ax.xaxis.set_major_formatter(pct)
ax.legend(handles=[Patch(color=colmap[a], label=a) for a in act],
          ncol=len(act), fontsize=7, loc="upper center", bbox_to_anchor=(0.5, 1.2))
save(fig, "d15_flop_classes")
json.dump(REGRET_EXAMPLE, open(os.path.join(HERE, "regret_example.json"), "w"))
print("diagrams ok")
