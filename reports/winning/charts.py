"""Charts for 'Winning at heads-up and multiway poker'.

Heads-up charts come from earlier solver studies (street-study, problem-flops, river-calls); multiway charts from
multiway.json (Monte Carlo equities) and closed-form bluffing and defence arithmetic.
"""
import json
import os

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REP = os.path.join(HERE, "..")
OUT = os.path.join(HERE, "img")
os.makedirs(OUT, exist_ok=True)
OOPC, IPC, AQUA, VIOLET, YELLOW = "#eb6834", "#1f5fae", "#1baf7a", "#7a4fd6", "#e3a008"
INK, INK2, MUTED, GRID, NEUTRAL = "#0b0b0b", "#52514e", "#8a8984", "#e6e5e1", "#d3d1ca"
SEQ = ["#a9c8ee", "#6fa3e0", "#3b7dcc", "#1f5fae", "#0d3b75"]
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": MUTED, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
                     "figure.facecolor": "white", "axes.facecolor": "white", "legend.frameon": False})
pct = matplotlib.ticker.PercentFormatter(1.0, decimals=0)


def save(fig, name):
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, name + ".png"), dpi=220)
    plt.close(fig)


def grid_y(ax):
    ax.yaxis.grid(True, color=GRID, lw=0.7)
    ax.set_axisbelow(True)


def load(*parts):
    return json.load(open(os.path.join(REP, *parts)))


# ---------------------------------------------------------------- heads-up
# H1. Position against range strength (street-study swap test)
N, SAME, SWAP = (load("street-study", f) for f in ("summary.json", "summary_same.json", "summary_swapped.json"))
keys = list(N)
pos = [((N[k]["ev"][1] + SWAP[k]["ev"][1]) / 2 - 5) / 10 for k in keys]
rng = [(N[k]["ev"][1] - SWAP[k]["ev"][1]) / 2 / 10 for k in keys]
fig, ax = plt.subplots(figsize=(6.8, 2.7))
x = np.arange(len(keys))
ax.bar(x - 0.2, pos, 0.38, color=IPC, label="Position alone")
ax.bar(x + 0.2, rng, 0.38, color=VIOLET, label="Button's range edge")
for xi, a, b in zip(x, pos, rng):
    ax.text(xi - 0.2, a + 0.005, f"+{a * 100:.0f}", ha="center", fontsize=7, color=INK2)
    ax.text(xi + 0.2, b + (0.005 if b >= 0 else -0.02), f"{b * 100:+.0f}", ha="center", fontsize=7, color=INK2)
ax.axhline(0, color=INK, lw=0.8)
ax.set_xticks(x, keys)
ax.set_ylabel("Points of the pot to IP")
ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v * 100:.0f}"))
grid_y(ax)
ax.legend(fontsize=7.5, loc="upper right")
save(fig, "h1_position_range")

# H2. Range advantage drives who bets (problem-flops)
PF, PFS = load("problem-flops", "results.json"), load("problem-flops", "summary.json")


def g(f, prefix, size=None):
    return sum(v for k, v in f.items() if k.startswith(prefix) and (size is None or f"({size}%)" in k))


eq = {k: r["oop_root"]["range_equity"] for k, r in PF.items()}
ipbet = {k: 1 - r["ip_vs_check"]["freqs"]["Check"] for k, r in PF.items()}
lead = {k: 1 - r["oop_root"]["freqs"]["Check"] for k, r in PF.items()}
xr = {k: g(r["oop_vs_bet"][next(a for a in r["oop_vs_bet"] if "(33%)" in a)]["freqs"], "Raise")
      + g(r["oop_vs_bet"][next(a for a in r["oop_vs_bet"] if "(33%)" in a)]["freqs"], "All") for k, r in PF.items()}
fig, axes = plt.subplots(1, 2, figsize=(7.0, 2.9), sharex=True)
for ax, series, title in ((axes[0], [(ipbet, IPC, "IP bets when checked to")], "In position"),
                          (axes[1], [(lead, OOPC, "OOP leads"), (xr, VIOLET, "OOP check-raises a 33% bet")],
                           "Out of position")):
    for d, c, lab in series:
        xs = [eq[k] for k in PF]
        ys = [d[k] for k in PF]
        ax.scatter(xs, ys, color=c, s=30, label=lab, zorder=3)
        for k, xv, yv in zip(PF, xs, ys):
            ax.annotate(k, (xv, yv), (4, 3), textcoords="offset points", fontsize=6, color=INK2)
    ax.set_title(title, fontsize=8.5, color=INK2, loc="left")
    ax.set_xlabel("OOP's share of the equity on the flop")
    ax.xaxis.set_major_formatter(pct)
    ax.yaxis.set_major_formatter(pct)
    ax.set_ylim(0, 1.08)
    grid_y(ax)
    ax.legend(fontsize=6.8, loc="upper left" if ax is axes[1] else "lower left")
save(fig, "h2_range_advantage")

# H3. Hands seeing each street (problem-flops summaries)
fig, ax = plt.subplots(figsize=(6.8, 2.5))
kk = list(PFS)
for i, (lab, fn, c) in enumerate((("Ended on the flop", lambda b: 1 - b["reach"]["turn"], NEUTRAL),
                                  ("Ended on the turn", lambda b: b["reach"]["turn"] - b["reach"]["river"], SEQ[1]),
                                  ("Ended on the river (fold)", lambda b: b["reach"]["river"] - b["showdown"], SEQ[3]),
                                  ("Showdown", lambda b: b["showdown"], AQUA))):
    vals = [fn(PFS[k]) for k in kk]
    bottom = np.zeros(len(kk)) if i == 0 else bottom + prev
    ax.bar(np.arange(len(kk)), vals, 0.65, bottom=bottom, color=c, label=lab, edgecolor="white", lw=0.8)
    prev = np.array(vals)
ax.set_xticks(np.arange(len(kk)), kk, fontsize=7.5)
ax.yaxis.set_major_formatter(pct)
ax.legend(fontsize=6.8, ncol=4, loc="upper center", bbox_to_anchor=(0.5, 1.16))
save(fig, "h3_where_hands_end")

# ---------------------------------------------------------------- multiway
M = json.load(open(os.path.join(HERE, "multiway.json")))
n = np.arange(1, 6)

# M1. Preflop equity against more opponents, and equity relative to a fair share
pre = M["preflop"]["playable"]
show = ["AA", "KK", "AKs", "AKo", "AQo", "JTs", "76s", "22", "K9o"]
cols = dict(zip(show, ["#0d3b75", IPC, VIOLET, "#b48be8", MUTED, AQUA, "#7fd3b2", OOPC, "#c9a36b"]))
fig, axes = plt.subplots(1, 2, figsize=(7.0, 3.1))
for h in show:
    e = np.array(pre[h])
    axes[0].plot(n, e, color=cols[h], lw=1.8, marker="o", ms=3.5, label=h)
    axes[1].plot(n, e * (n + 1), color=cols[h], lw=1.8, marker="o", ms=3.5)
axes[0].plot(n, 1 / (n + 1), color=INK, lw=1, ls=(0, (3, 2)))
axes[0].text(1.05, 0.47, "fair share", fontsize=6.5, color=INK2)
axes[1].axhline(1, color=INK, lw=1, ls=(0, (3, 2)))
axes[0].set_title("Equity against opponents' playable hands", fontsize=8.2, color=INK2, loc="left")
axes[1].set_title("Equity as a multiple of a fair share", fontsize=8.2, color=INK2, loc="left")
axes[0].yaxis.set_major_formatter(pct)
axes[1].yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:.1f}x"))
fig.legend(*axes[0].get_legend_handles_labels(), ncol=9, fontsize=6.8, loc="lower center", bbox_to_anchor=(0.5, -0.02),
           handlelength=1.2, columnspacing=1.0)
fig.subplots_adjust(bottom=0.25)
for ax in axes:
    ax.set_xticks(n)
    ax.set_xlabel("Number of opponents")
    ax.set_xlim(0.8, 5.2)
    grid_y(ax)
fig.tight_layout(rect=(0, 0.07, 1, 1))
fig.savefig(os.path.join(OUT, "m1_preflop.png"), dpi=220)
plt.close(fig)

# M2. Flop equity against more opponents
F = M["flop"]
nf = np.arange(1, 5)
fig, ax = plt.subplots(figsize=(6.8, 3.0))
palette = ["#0d3b75", IPC, "#8cbcf0", VIOLET, MUTED, AQUA, YELLOW, OOPC]
for (name, d), c in zip(F["hands"].items(), palette):
    e = d["equity"]
    ax.plot(nf, e, color=c, lw=1.8, marker="o", ms=3.5, label=f"{name} ({d['cards']})")
ax.plot(nf, 1 / (nf + 1), color=INK, lw=1, ls=(0, (3, 2)))
ax.text(1.05, 0.44, "fair share", fontsize=6.5, color=INK2)
b = F["board"]
ax.set_title(f"Flop {b[:2]} {b[2:4]} {b[4:]}: equity to the river against playable hands", fontsize=8.2,
             color=INK2, loc="left")
ax.set_xticks(nf)
ax.set_xlim(0.85, 4.15)
ax.legend(fontsize=6.6, loc="center left", bbox_to_anchor=(1.01, 0.5))
ax.set_xlabel("Number of opponents")
ax.yaxis.set_major_formatter(pct)
grid_y(ax)
save(fig, "m2_flop")

# M3. Bluffing: how often each opponent must fold for a pure bluff to break even
nn = np.arange(1, 6)
fig, axes = plt.subplots(1, 2, figsize=(7.0, 2.8))
for s, c in zip((0.33, 0.75, 1.0, 1.5), SEQ[1:]):
    need = s / (1 + s)                        # all opponents together must fold this often
    axes[0].plot(nn, need ** (1 / nn), color=c, lw=2, marker="o", ms=4, label=f"bet {s:.0%} pot")
axes[0].set_title("Each opponent must fold at least...", fontsize=8.2, color=INK2, loc="left")
axes[0].set_ylim(0.2, 1.0)
for s, c in zip((0.33, 0.75, 1.0, 1.5), SEQ[1:]):
    mdf = 1 / (1 + s)
    axes[1].plot(nn, 1 - (1 - mdf) ** (1 / nn), color=c, lw=2, marker="o", ms=4, label=f"bet {s:.0%} pot")
axes[1].set_title("...so each player only needs to defend", fontsize=8.2, color=INK2, loc="left")
axes[1].set_ylim(0, 0.8)
for ax in axes:
    ax.set_xticks(nn)
    ax.set_xlabel("Players facing the bet")
    ax.yaxis.set_major_formatter(pct)
    grid_y(ax)
axes[0].legend(fontsize=6.8, loc="lower right")
save(fig, "m3_bluff_defend")

# M4. Drawing: the price of calling with callers already in, against a flush draw's equity
fig, ax = plt.subplots(figsize=(6.6, 2.7))
callers = np.arange(0, 4)
for s, c in zip((0.5, 0.75, 1.0), SEQ[1::2]):
    need = s / (1 + s + s * callers + s)
    ax.plot(callers, need, color=c, lw=2, marker="o", ms=4, label=f"bet {s:.0%} pot")
for eqv, lab in ((9 / 47, "flush draw, one card to come (19%)"), (1 - (38 / 47) * (37 / 46), "flush draw, two cards (35%)")):
    ax.axhline(eqv, color=AQUA, lw=1.1, ls=(0, (3, 2)))
    ax.text(3.0, eqv + 0.008, lab, fontsize=6.6, color=INK2, ha="right")
ax.set_xticks(callers)
ax.set_xlabel("Players who have already called the bet before you")
ax.set_ylabel("Equity needed to call")
ax.yaxis.set_major_formatter(pct)
ax.set_ylim(0, 0.4)
grid_y(ax)
ax.legend(fontsize=6.8, loc="upper right", bbox_to_anchor=(1.0, 0.82))
save(fig, "m4_drawing")

# M5. Someone behind has a premium hand
pb = M["premium_behind"]
fig, ax = plt.subplots(figsize=(6.4, 2.4))
xs = np.arange(1, len(pb) + 1)
ax.bar(xs, pb, 0.6, color=OOPC)
for xi, v in zip(xs, pb):
    ax.text(xi, v + 0.005, f"{v:.0%}", ha="center", fontsize=7, color=INK2)
ax.set_xticks(xs)
ax.set_xlabel("Players still to act behind you")
ax.set_ylabel("At least one has QQ+ or AK")
ax.yaxis.set_major_formatter(pct)
grid_y(ax)
save(fig, "m5_premium_behind")
print("charts ok")
