"""Charts for the flop-texture report (print-oriented, light surface)."""
import json, sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

R = json.load(open(sys.argv[1]))
OUT = sys.argv[2]
B = list(R.values())
LIGHT, DARK, ORANGE, NEUTRAL = "#8cbcf0", "#1f5fae", "#eb6834", "#d3d1ca"
INK, INK2, MUTED, GRID = "#0b0b0b", "#52514e", "#8a8984", "#e6e5e1"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": MUTED, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
                     "figure.facecolor": "white", "axes.facecolor": "white", "legend.frameon": False})
pctfmt = matplotlib.ticker.PercentFormatter(1.0, decimals=0)

def get(freqs, prefix, frac=None):
    return sum(v for k, v in freqs.items() if k.startswith(prefix) and (frac is None or f"({frac}%)" in k))

def label(b):
    return f"{b['key']}  ({b['name'].split(',')[0].lower()})"

def save(fig, name):
    fig.tight_layout(); fig.savefig(f"{OUT}/{name}.png", dpi=220); plt.close(fig)

def stacked(ax, rows, names, parts, colors, legend_labels):
    y = np.arange(len(rows))[::-1]
    left = np.zeros(len(rows))
    for j, (c, lab) in enumerate(zip(colors, legend_labels)):
        vals = np.array([r[j] for r in rows])
        ax.barh(y, vals, left=left, color=c, height=0.66, edgecolor="white", linewidth=1.5, label=lab)
        for yi, v, l in zip(y, vals, left):
            if v >= 0.07:
                ax.text(l + v / 2, yi, f"{v:.0%}", ha="center", va="center", fontsize=7.5,
                        color="white" if c in (DARK, ORANGE) else INK)
        left += vals
    ax.set_yticks(y, names)
    ax.set_xlim(0, 1); ax.xaxis.set_major_formatter(pctfmt)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8); ax.set_axisbelow(True)
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=len(colors), fontsize=8)

# 1. IP after a check, sorted by total betting
order = sorted(B, key=lambda b: -(1 - b["ip_vs_check"]["freqs"]["Check"]))
fig, ax = plt.subplots(figsize=(6.6, 3.6))
rows = [[get(b["ip_vs_check"]["freqs"], "Bet", 75), get(b["ip_vs_check"]["freqs"], "Bet", 33), b["ip_vs_check"]["freqs"]["Check"]] for b in order]
stacked(ax, rows, [label(b) for b in order], 3, [DARK, LIGHT, NEUTRAL], ["Bet 75% pot", "Bet 33% pot", "Check"])
save(fig, "fig1_ip_cbet")

# 2. OOP first action
order2 = sorted(B, key=lambda b: -(1 - b["oop_root"]["freqs"]["Check"]))
fig, ax = plt.subplots(figsize=(6.6, 3.6))
rows = [[get(b["oop_root"]["freqs"], "Bet", 75), get(b["oop_root"]["freqs"], "Bet", 33), b["oop_root"]["freqs"]["Check"]] for b in order2]
stacked(ax, rows, [label(b) for b in order2], 3, [DARK, LIGHT, NEUTRAL], ["Lead 75% pot", "Lead 33% pot", "Check"])
save(fig, "fig2_oop_lead")

# 3. Range equity vs betting after a check
fig, ax = plt.subplots(figsize=(6.4, 3.0))
xs = [b["ip_vs_check"]["range_equity"] for b in B]; ys = [1 - b["ip_vs_check"]["freqs"]["Check"] for b in B]
ax.scatter(xs, ys, s=46, color=DARK, edgecolor="white", linewidth=1.5, zorder=3)
for b, x, y in zip(B, xs, ys):
    ax.annotate(b["key"], (x, y), xytext=(6, -3), textcoords="offset points", fontsize=7.5, color=INK2)
ax.set_xlabel("IP's share of the equity (all-in, both full ranges)"); ax.set_ylabel("IP bets after a check")
ax.xaxis.set_major_formatter(pctfmt); ax.yaxis.set_major_formatter(pctfmt)
ax.yaxis.grid(True, color=GRID, linewidth=0.8); ax.set_axisbelow(True)
print("corr equity vs bet", np.corrcoef(xs, ys)[0, 1])
save(fig, "fig3_advantage")

# 3b. EV share per board
fig, ax = plt.subplots(figsize=(6.4, 3.0))
order3 = sorted(B, key=lambda b: b["ev"][0])
y = np.arange(len(order3))
ax.barh(y, [b["ev"][0] / 10 for b in order3], color=ORANGE, height=0.62, edgecolor="white", linewidth=1.5)
for yi, b in zip(y, order3):
    ax.text(b["ev"][0] / 10 + 0.008, yi, f"{b['ev'][0]/10:.0%}", va="center", fontsize=7.5, color=INK)
ax.axvline(0.5, color=MUTED, linewidth=1, linestyle=(0, (3, 2)))
ax.text(0.5, len(order3) - 0.4, " even split", fontsize=7.5, color=INK2, va="bottom")
ax.set_yticks(y, [label(b) for b in order3]); ax.set_xlim(0, 0.6); ax.xaxis.set_major_formatter(pctfmt)
ax.set_xlabel("Share of the pot OOP wins on average with best play")
ax.xaxis.grid(True, color=GRID, linewidth=0.8); ax.set_axisbelow(True)
save(fig, "fig3b_oop_ev")

# 4. OOP vs IP's 33% bet
fig, ax = plt.subplots(figsize=(6.6, 3.6))
def resp(b, size):
    k = next(k for k in b["oop_vs_bet"] if f"({size}%)" in k)
    f = b["oop_vs_bet"][k]["freqs"]
    return [get(f, "Raise"), get(f, "Call"), get(f, "Fold")]
order4 = sorted(B, key=lambda b: resp(b, 33)[2])
stacked(ax, [resp(b, 33) for b in order4], [label(b) for b in order4], 3, [ORANGE, LIGHT, NEUTRAL], ["Check-raise", "Call", "Fold"])
save(fig, "fig4_oop_defend33")

# 5. Hand class heatmap: IP bet frequency after check
CL = ["Two pair or better", "Overpair", "Top pair", "Middle or low pair", "Draw", "Nothing"]
SHORT = ["Two pair+", "Overpair", "Top pair", "Mid/low pair", "Draw", "Nothing"]
def heat(name, key, aggressive_prefix, title):
    fig, ax = plt.subplots(figsize=(6.6, 3.7))
    M = np.full((len(B), len(CL)), np.nan)
    for i, b in enumerate(B):
        node = b[key] if isinstance(key, str) else key(b)
        for j, c in enumerate(CL):
            d = node["by_class"].get(c)
            if d and d["share"] >= 0.01:
                M[i, j] = sum(v for k, v in d.items() if k.startswith(aggressive_prefix))
    cmap = matplotlib.colors.LinearSegmentedColormap.from_list("blue", ["#f2f6fc", "#8cbcf0", "#1f5fae", "#0d2f5c"])
    cmap.set_bad("white")
    ax.imshow(M, cmap=cmap, vmin=0, vmax=1, aspect="auto")
    for i in range(M.shape[0]):
        for j in range(M.shape[1]):
            if not np.isnan(M[i, j]):
                ax.text(j, i, f"{M[i, j]:.0%}", ha="center", va="center", fontsize=7.5, color="white" if M[i, j] > 0.55 else INK)
            else:
                ax.text(j, i, "–", ha="center", va="center", fontsize=7.5, color=MUTED)
    ax.set_xticks(range(len(CL)), SHORT, fontsize=8); ax.set_yticks(range(len(B)), [b["key"] for b in B])
    ax.tick_params(length=0); [s.set_visible(False) for s in ax.spines.values()]
    ax.xaxis.tick_top()
    save(fig, name)
    return M
heat("fig5_ip_class", "ip_vs_check", ("Bet",), "")
heat("fig6_oop_class33", lambda b: b["oop_vs_bet"][next(k for k in b["oop_vs_bet"] if "(33%)" in k)], ("Call", "Raise"), "")

# 7. Polarisation: IP betting by strength decile, dry vs connected
fig, ax = plt.subplots(figsize=(6.4, 3.0))
picks = [("K83r", DARK), ("T96tt", ORANGE), ("654r", "#1baf7a")]
for key, c in picks:
    if key not in R: continue
    d = R[key]["ip_vs_check"]["deciles"]
    ax.plot(range(10), d, color=c, linewidth=2, marker="o", markersize=5, label=f"{key} ({R[key]['name'].lower()})")
ax.set_xticks(range(10), [f"{10*d}–{10*d+10}" for d in range(10)], fontsize=7.5)
ax.set_xlabel("Hand strength percentile within IP's range (weakest → strongest)")
ax.set_ylabel("How often IP bets"); ax.yaxis.set_major_formatter(pctfmt); ax.set_ylim(0, 1.02)
ax.yaxis.grid(True, color=GRID, linewidth=0.8); ax.set_axisbelow(True)
ax.legend(loc="lower left", fontsize=8)
save(fig, "fig7_deciles")
print("charts ok")
