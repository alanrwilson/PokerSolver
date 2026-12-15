"""Charts for the river-calling report, from results.json (normal ranges) and results_same.json (identical ranges)."""
import json
import os

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
R = json.load(open(os.path.join(HERE, "results.json")))
RS = json.load(open(os.path.join(HERE, "results_same.json")))
OUT = os.path.join(HERE, "img")
os.makedirs(OUT, exist_ok=True)
OOPC, IPC, AQUA, VIOLET = "#eb6834", "#1f5fae", "#1baf7a", "#7a4fd6"
INK, INK2, MUTED, GRID, NEUTRAL = "#0b0b0b", "#52514e", "#8a8984", "#e6e5e1", "#d3d1ca"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": MUTED, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
                     "figure.facecolor": "white", "axes.facecolor": "white", "legend.frameon": False})
pct = matplotlib.ticker.PercentFormatter(1.0, decimals=0)
SIZES = sorted({r["size"] for r in R.values()})
BOARDS = list(dict.fromkeys(r["key"] for r in R.values()))
SIZE_LABEL = {0.33: "33%", 0.75: "75%", 1.25: "125%", 2.0: "200%", 4.0: "All-in\n(400%)"}


def save(fig, name):
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, name + ".png"), dpi=220)
    plt.close(fig)


def ygrid(ax):
    ax.yaxis.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)


def mean_over_boards(res, fn, size):
    return float(np.mean([fn(r) for r in res.values() if r["size"] == size]))


# 1. Call frequency against MDF by bet size
x = np.arange(len(SIZES))
fig, ax = plt.subplots(figsize=(6.6, 3.0))
ax.plot(x, [1 / (1 + s) for s in SIZES], color=INK, lw=1.2, ls=(0, (3, 2)), label="MDF")
ax.plot(x, [mean_over_boards(R, lambda r: r["ip_calls"]["call"], s) for s in SIZES], color=IPC, lw=2, marker="o",
        ms=5, label="IP calls a lead")
ax.plot(x, [mean_over_boards(R, lambda r: r["oop_calls"]["call"], s) for s in SIZES], color=OOPC, lw=2, marker="o",
        ms=5, label="OOP calls after checking")
ax.plot(x, [mean_over_boards(RS, lambda r: r["oop_calls"]["call"], s) for s in SIZES], color=OOPC, lw=1.5,
        marker="o", ms=4, ls=(0, (1, 1.5)), label="OOP calls, identical ranges")
ax.set_xticks(x, [SIZE_LABEL[s] for s in SIZES])
ax.set_xlabel("River bet size (fraction of pot)")
ax.set_ylim(0, 0.85)
ax.yaxis.set_major_formatter(pct)
ax.set_ylabel("Share of range that calls")
ygrid(ax)
ax.legend(fontsize=7.5)
save(fig, "fig1_mdf")

# 2. Spare bluffs: IP's air and how much of it bets, and OOP's calls against MDF (75% bet, normal ranges)
fig, axes = plt.subplots(1, 2, figsize=(6.8, 2.8))
rows = [R[f"{b}@0.75"] for b in BOARDS]
xb = np.arange(len(BOARDS))
ax = axes[0]
ax.bar(xb, [r["air"]["ip"]["bet"] for r in rows], 0.6, color=IPC)
for xi, r in zip(xb, rows):
    ax.text(xi, r["air"]["ip"]["bet"] + 0.02, f"{r['air']['ip']['bet']:.0%}", ha="center", fontsize=7, color=INK2)
    ax.text(xi, 0.04, f"air {r['air']['ip']['share']:.0%}\nof range", ha="center", fontsize=6.5, color="white")
ax.set_xticks(xb, BOARDS, fontsize=7.5)
ax.set_ylim(0, 1.12)
ax.yaxis.set_major_formatter(pct)
ax.set_title("How much of its air IP bets", fontsize=8.5, color=INK2, loc="left")
ygrid(ax)
ax = axes[1]
ax.bar(xb, [r["oop_calls"]["call"] for r in rows], 0.6, color=OOPC, label="OOP calls")
ax.axhline(rows[0]["mdf"], color=INK, lw=1.2, ls=(0, (3, 2)))
ax.text(len(BOARDS) - 0.5, rows[0]["mdf"] + 0.02, "MDF 57%", ha="right", fontsize=7, color=INK2)
for xi, r in zip(xb, rows):
    ax.text(xi, r["oop_calls"]["call"] - 0.06, f"{r['oop_calls']['call']:.0%}", ha="center", fontsize=7, color="white")
ax.set_xticks(xb, BOARDS, fontsize=7.5)
ax.set_ylim(0, 0.7)
ax.yaxis.set_major_formatter(pct)
ax.set_title("How often OOP calls a 75% bet", fontsize=8.5, color=INK2, loc="left")
ygrid(ax)
save(fig, "fig2_spare_bluffs")

# 3. Call frequency by the caller's equity against the betting range (OOP caller, normal ranges, pooled)
SEQ = ["#a9c8ee", "#6fa3e0", "#3b7dcc", "#1f5fae", "#0d3b75"]
fig, ax = plt.subplots(figsize=(6.6, 3.0))
centers = np.arange(0.05, 1.0, 0.1)
for color, s in zip(SEQ, SIZES):
    tot_w, tot_c = np.zeros(10), np.zeros(10)
    for r in R.values():
        if r["size"] != s:
            continue
        for who in ("oop_calls", "ip_calls"):
            for i, b in enumerate(r[who]["by_bin"]):
                if b["call"] is not None:
                    tot_w[i] += b["weight"]
                    tot_c[i] += b["weight"] * b["call"]
    ok = tot_w > 0.02
    ax.plot(centers[ok], tot_c[ok] / tot_w[ok], color=color, lw=2, marker="o", ms=4,
            label=f"{SIZE_LABEL[s].splitlines()[0]} (needs {s / (1 + 2 * s):.0%})")
    ax.axvline(s / (1 + 2 * s), color=color, lw=0.9, ls=(0, (2, 2)))
ax.set_xlim(0, 1)
ax.set_ylim(-0.02, 1.05)
ax.xaxis.set_major_formatter(pct)
ax.yaxis.set_major_formatter(pct)
ax.set_xlabel("Caller's equity against the betting range (decile midpoints)")
ax.set_ylabel("Calls")
ygrid(ax)
ax.legend(fontsize=7, loc="lower right", title="Bet size", title_fontsize=7.5)
save(fig, "fig3_threshold")

# 4. Blockers: call rate of the best- and worst-blocking third of mixed bluff-catchers
spots = []
for res in (R,):
    for k, r in res.items():
        for who, tag in (("oop_calls", "OOP"), ("ip_calls", "IP")):
            b = r[who]["blockers"]
            if b and b["n"] >= 15 and (who == "oop_calls" or r["oop_lead"] >= 0.1):
                spots.append((f"{r['key']}, {SIZE_LABEL[r['size']].splitlines()[0]}, {tag} calls", b["call_unblocking"], b["call_blocking"]))
spots.sort(key=lambda t: t[2] - t[1])
fig, ax = plt.subplots(figsize=(6.6, 0.22 * len(spots) + 0.9))
y = np.arange(len(spots))
for yi, (_, lo, hi) in zip(y, spots):
    ax.plot([lo, hi], [yi, yi], color=NEUTRAL, lw=2, zorder=1)
ax.scatter([s[1] for s in spots], y, color=MUTED, s=28, zorder=2, label="Worst blockers (third)")
ax.scatter([s[2] for s in spots], y, color=VIOLET, s=28, zorder=2, label="Best blockers (third)")
ax.set_yticks(y, [s[0] for s in spots], fontsize=6.5)
ax.set_xlim(0, 1)
ax.xaxis.set_major_formatter(pct)
ax.set_xlabel("Call frequency among mixed bluff-catchers")
ax.xaxis.grid(True, color=GRID, lw=0.8)
ax.set_axisbelow(True)
ax.legend(fontsize=7, loc="lower right")
save(fig, "fig4_blockers")

# 5. IP's EV by bet size
fig, ax = plt.subplots(figsize=(6.4, 2.7))
for color, b in zip([IPC, AQUA, OOPC, VIOLET], BOARDS):
    ev = [R[f"{b}@{s}"]["ev"][1] for s in SIZES]
    ax.plot(x, ev, color=color, lw=2, marker="o", ms=4, label=b)
    best = int(np.argmax(ev))
    ax.scatter([best], [ev[best]], s=70, facecolor="none", edgecolor=color, lw=1.5)
ax.set_xticks(x, [SIZE_LABEL[s] for s in SIZES])
ax.set_ylabel("IP's EV (chips, pot 10)")
ygrid(ax)
ax.legend(fontsize=7.5, ncol=4, loc="upper center", bbox_to_anchor=(0.5, 1.15))
save(fig, "fig5_ev")
print("charts ok", len(spots), "blocker spots")

# ---------- Danger rivers ----------
D = json.load(open(os.path.join(HERE, "results_danger.json")))
DKEYS = list(dict.fromkeys(r["key"] for r in D.values()))
BASE = {"pair": "K8352", "wetpair": "T9642", "flush": "KhhX2c", "flush4": "KhhX2c", "straight": "J9432",
        "straight4": "8762Q"}
DANGER = [k for k in DKEYS if D[f"{k}@0.75"]["role"] == "danger"]
SHORT = {"K835K": "K835K\npairs top", "K8355": "K8355\npairs low", "T9649": "T9649\nwet pairs",
         "KhhX2h": "K8 hh 2h\nflush", "Khhh2h": "K83 hhh 2h\nfour-flush", "T9642h": "T9642h\nflush (wet)",
         "J943T": "J943T\nstraight", "87629": "87629\nfour-straight"}


def base_of(k):
    return BASE[D[f"{k}@0.75"]["group"]]


# 6. OOP call frequency, danger river against its safe river, at 75% and 200%
fig, axes = plt.subplots(1, 2, figsize=(6.8, 3.0), sharey=True)
xd = np.arange(len(DANGER))
for ax, size in zip(axes, (0.75, 2.0)):
    safe = [D[f"{base_of(k)}@{size}"]["oop_calls"]["call"] for k in DANGER]
    dang = [D[f"{k}@{size}"]["oop_calls"]["call"] for k in DANGER]
    ax.bar(xd - 0.2, safe, 0.38, color=NEUTRAL, label="Safe river, same first four cards")
    ax.bar(xd + 0.2, dang, 0.38, color=OOPC, label="Danger river")
    ax.axhline(1 / (1 + size), color=INK, lw=1.1, ls=(0, (3, 2)))
    ax.text(len(DANGER) - 0.5, 1 / (1 + size) + 0.015, f"MDF {1 / (1 + size):.0%}", ha="right", fontsize=7,
            color=INK2)
    ax.set_xticks(xd, [k for k in DANGER], fontsize=6.5, rotation=45, ha="right")
    ax.set_title(f"OOP calls a {size:.0%} bet", fontsize=8.5, color=INK2, loc="left")
    ax.yaxis.set_major_formatter(pct)
    ax.set_ylim(0, 0.68)
    ygrid(ax)
axes[0].legend(fontsize=7, loc="upper left", bbox_to_anchor=(0, 1.0))
save(fig, "fig6_danger_calls")

# 7. Who the river helps: nut shares and IP's EV change (75% bet)
fig, axes = plt.subplots(1, 2, figsize=(6.8, 3.1), gridspec_kw=dict(width_ratios=[1.25, 1]))
ax = axes[0]
yd = np.arange(len(DANGER))[::-1]
for yi, k in zip(yd, DANGER):
    b, d = D[f"{base_of(k)}@0.75"]["nuts"], D[f"{k}@0.75"]["nuts"]
    for p, color, off in ((0, OOPC, 0.12), (1, IPC, -0.12)):
        ax.annotate("", (d[p], yi + off), (b[p], yi + off),
                    arrowprops=dict(arrowstyle="->", color=color, lw=1.6, shrinkA=0, shrinkB=0))
        ax.scatter([b[p]], [yi + off], color=color, s=12, zorder=3)
ax.set_yticks(yd, [SHORT[k].replace("\n", "  ") for k in DANGER], fontsize=6.5)
ax.xaxis.set_major_formatter(pct)
ax.set_xlim(0.05, 0.4)
ax.set_title("Share of range with 80%+ equity, safe -> danger", fontsize=8, color=INK2, loc="left")
ax.plot([], [], color=OOPC, lw=1.6, label="OOP")
ax.plot([], [], color=IPC, lw=1.6, label="IP")
ax.legend(fontsize=7, loc="lower right")
ax.xaxis.grid(True, color=GRID, lw=0.8)
ax.set_axisbelow(True)
ax = axes[1]
delta = [D[f"{k}@0.75"]["ev"][1] - D[f"{base_of(k)}@0.75"]["ev"][1] for k in DANGER]
ax.barh(yd, delta, color=[IPC if v >= 0 else OOPC for v in delta], height=0.6)
for yi, v in zip(yd, delta):
    ax.text(v + (0.05 if v >= 0 else -0.05), yi, f"{v:+.2f}", va="center", ha="left" if v >= 0 else "right",
            fontsize=7, color=INK2)
ax.axvline(0, color=INK, lw=0.8)
ax.set_yticks(yd, [])
ax.set_xlim(-2.3, 2.0)
ax.set_title("IP's EV change (chips, 75% bet)", fontsize=8, color=INK2, loc="left")
ax.xaxis.grid(True, color=GRID, lw=0.8)
ax.set_axisbelow(True)
save(fig, "fig7_who_it_helps")

# 8. Best bet size moves up when the bettor gains the nuts
fig, ax = plt.subplots(figsize=(6.4, 2.7))
for k, color, ls in (("J9432", IPC, (0, (3, 2))), ("J943T", IPC, "-"), ("KhhX2c", VIOLET, (0, (3, 2))),
                     ("Khhh2h", VIOLET, "-")):
    ev = [D[f"{k}@{s}"]["ev"][1] for s in SIZES]
    ev = [e - ev[1] for e in ev]                  # relative to the 75% bet
    ax.plot(x, ev, color=color, ls=ls, lw=2, marker="o", ms=4,
            label=f"{k} ({D[f'{k}@0.75']['role']})")
ax.axhline(0, color=MUTED, lw=0.8)
ax.set_xticks(x, [SIZE_LABEL[s] for s in SIZES])
ax.set_ylabel("IP's EV vs the 75% bet (chips)")
ygrid(ax)
ax.legend(fontsize=7, ncol=2, loc="lower center")
save(fig, "fig8_danger_sizes")
print("danger charts ok")
