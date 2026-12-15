"""How players call large river bets: one bet size per solve, no raises, so facing a bet is fold or call.

For each board and size, both lines are measured: OOP leads and IP responds, and OOP checks, IP bets and OOP responds.
Writes results.json next to this script. Usage: python experiment.py <poker-solver dir>
"""
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, sys.argv[1])
from pokersolver.solver import Solver  # noqa: E402
from pokersolver.evaluator import CATEGORY_NAMES, category, evaluate  # noqa: E402
from pokersolver.spot import action_frequencies, build_spot, hand_weights  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
VARIANT = os.environ.get("RANGES", "")
BOARDSET = os.environ.get("BOARDSET", "")
OUT = os.path.join(HERE, "results" + "".join("_" + x for x in (BOARDSET, VARIANT) if x) + ".json")
# Single-raised pot ranges from the street study: big blind (OOP) against the button (IP).
OOP = "99-22,A9s-A2s,KTs-K9s,QTs,J9s+,T9s,98s,87s,76s,65s,54s,AJo-ATo,KJo,QJo"
IP = "AA-22,A2s+,K9s+,QTs+,JTs,T9s,98s,87s,76s,ATo+,KJo+,QJo"
if VARIANT == "same":                          # both players hold the button's range
    OOP = IP
BOARDS = [
    ("K8352", "Dry king-high, bricked", "Kh8d3c5s2d"),
    ("A72J4", "Ace-high, dry", "As7d2cJh4s"),
    ("T9642", "Connected, draws missed", "Th9h6c4d2s"),
    ("T9642h", "Connected, flush completes", "Th9h6c4d2h"),
]
if BOARDSET == "danger":
    # Danger rivers, each with a safe river on the same first four cards (group, role).
    BOARDS = [
        ("K8352", "Baseline: dry, bricked", "Kh8d3c5s2d", "pair", "safe"),
        ("K835K", "Top card pairs", "Kh8d3c5sKd", "pair", "danger"),
        ("K8355", "Low card pairs", "Kh8d3c5s5d", "pair", "danger"),
        ("T9642", "Baseline: wet, draws missed", "Th9h6c4d2s", "wetpair", "safe"),
        ("T9649", "Wet board pairs", "Th9h6c4d9s", "wetpair", "danger"),
        ("KhhX2c", "Baseline: flush draw misses", "Kh8h3c5d2c", "flush", "safe"),
        ("KhhX2h", "Flush completes", "Kh8h3c5d2h", "flush", "danger"),
        ("Khhh2h", "Four to a flush", "Kh8h3h5d2h", "flush4", "danger"),
        ("T9642h", "Flush completes (wet)", "Th9h6c4d2h", "wetpair", "danger"),
        ("J9432", "Baseline: straight draws miss", "Jc9d4h3s2c", "straight", "safe"),
        ("J943T", "Straight completes", "Jc9d4h3sTs", "straight", "danger"),
        ("8762Q", "Baseline: four-straight misses", "8c7d6h2sQd", "straight4", "safe"),
        ("87629", "Four to a straight", "8c7d6h2s9s", "straight4", "danger"),
    ]
BOARDS = [b if len(b) == 5 else (*b, "", "") for b in BOARDS]
SIZES = [0.33, 0.75, 1.25, 2.0, 4.0]          # 4.0 is all-in with pot 10 and stacks 40
BINS = np.linspace(0, 1, 11)


def caller_profile(s, report, caller, bettor, call_idx):
    """Calling behaviour of `caller` facing a bet, from the node report at the decision."""
    wc = hand_weights(report, caller)
    wb = hand_weights(report, bettor)
    eq_c = report["equity"][caller]
    eq_b = report["equity"][bettor]
    call = report["strategy"][call_idx]
    ok = wc > 0
    by_bin = []
    for lo, hi in zip(BINS[:-1], BINS[1:]):
        m = ok & (eq_c >= lo) & ((eq_c < hi) if hi < 1 else (eq_c <= hi))
        by_bin.append(dict(lo=float(lo), hi=float(hi), weight=float(wc[m].sum() / wc[ok].sum()),
                           call=float((call[m] * wc[m]).sum() / wc[m].sum()) if wc[m].sum() > 0 else None))
    okb = wb > 0
    bluff_share = float(wb[okb & (eq_b < 0.5)].sum() / wb[okb].sum())
    # Blockers: share of the bettor's value (equity >= 0.5) and bluff weight that holds one of the caller's cards.
    hb, hc = s.hands[bettor], s.hands[caller]
    value_w = np.where(eq_b >= 0.5, wb, 0.0)
    bluff_w = np.where(eq_b < 0.5, wb, 0.0)
    vb = 1 - (value_w[None, :] * hb.free[hc.c1] * hb.free[hc.c2]).sum(1) / max(value_w.sum(), 1e-12)
    bb = 1 - (bluff_w[None, :] * hb.free[hc.c1] * hb.free[hc.c2]).sum(1) / max(bluff_w.sum(), 1e-12)
    catcher = ok & (eq_c >= 0.25) & (eq_c <= 0.75) & (call > 0.02) & (call < 0.98)
    score = vb - bb
    blockers = None
    if catcher.sum() >= 6:
        idx = np.where(catcher)[0]
        order = idx[np.argsort(score[idx])]
        third = max(1, len(order) // 3)
        lo, hi = order[:third], order[-third:]
        mean = lambda ii: float((call[ii] * wc[ii]).sum() / wc[ii].sum())
        blockers = dict(n=int(catcher.sum()), call_unblocking=mean(lo), call_blocking=mean(hi),
                        corr=float(np.corrcoef(score[idx], call[idx])[0, 1]))
    # Examples: the caller's highest-weight mixed hands.
    labels = hc.labels
    mixed = [(labels[i], float(eq_c[i]), float(call[i]), float(vb[i]), float(bb[i]))
             for i in np.where(ok & (call > 0.1) & (call < 0.9))[0]]
    return dict(call=float((call[ok] * wc[ok]).sum() / wc[ok].sum()), bluff_share=bluff_share,
                by_bin=by_bin, blockers=blockers,
                caller_equity=float((eq_c[ok] * wc[ok]).sum() / wc[ok].sum()),
                mixed=sorted(mixed, key=lambda t: t[1])[:40])


results = json.load(open(OUT)) if os.path.exists(OUT) else {}
def categories(s, board, p):
    """Made-hand category index of each of player p's combos on this board (-1 if it collides with the board)."""
    hb = s.hands[p]
    out = np.full(len(hb), -1)
    for i, (a, b) in enumerate(hb.combos):
        if a not in board and b not in board:
            out[i] = CATEGORY_NAMES.index(category(evaluate(list(board) + [a, b])))
    return out


def cat_mix(cats, w):
    tot = w.sum()
    return {CATEGORY_NAMES[c]: float(w[cats == c].sum() / tot) for c in range(len(CATEGORY_NAMES))
            if tot > 0 and w[cats == c].sum() / tot > 0.005}


def cat_calls(cats, w, call):
    return {CATEGORY_NAMES[c]: [float(w[cats == c].sum() / w.sum()),
                                float((call[cats == c] * w[cats == c]).sum() / w[cats == c].sum())]
            for c in range(len(CATEGORY_NAMES)) if w[cats == c].sum() / max(w.sum(), 1e-12) > 0.005}


for key, name, board, group, role in BOARDS:
    for size in SIZES:
        rk = f"{key}@{size}"
        if rk in results:
            continue
        spot = dict(board=board, oop_range=OOP, ip_range=IP, pot=10, stack=40, allin_threshold=0.99,
                    bet_sizes={"river": [size]}, raise_sizes={"river": []}, max_raises=0, add_allin=False)
        s = Solver(*build_spot(spot))
        t0 = time.perf_counter()
        s.solve(1500, target=0.1, check_every=50)
        bet_label = s.root.actions[1]
        lead = action_frequencies(s.node_report([], with_equity=False))[1]
        ip_bet = action_frequencies(s.node_report([0], with_equity=False))[1]
        rep_ip = s.node_report([1])          # OOP bet, IP to respond
        rep_oop = s.node_report([0, 1])      # OOP checked, IP bet, OOP to respond
        ev = s.root_ev()
        # How often the bettor bets its pure air (equity under 10% against the caller's range).
        air = {}
        for who, path in (("oop", []), ("ip", [0])):
            rep = s.node_report(path)
            p = rep["node"].player
            w = hand_weights(rep, p)
            m = (w > 0) & (rep["equity"][p] < 0.1)
            air[who] = dict(share=float(w[m].sum() / w[w > 0].sum()),
                            bet=float((rep["strategy"][1][m] * w[m]).sum() / w[m].sum()) if m.any() else None)
        b_cards = s.board
        cats = [categories(s, b_cards, p) for p in (0, 1)]
        root = s.node_report([])
        nuts = [float(hand_weights(root, p)[root["equity"][p] > 0.8].sum() / hand_weights(root, p).sum()) for p in (0, 1)]
        mixes = {}
        for tag, rep, bettor, caller in (("ip_calls", rep_ip, 0, 1), ("oop_calls", rep_oop, 1, 0)):
            wb, wc = hand_weights(rep, bettor), hand_weights(rep, caller)
            mixes[tag] = dict(bets=cat_mix(cats[bettor], wb), caller=cat_calls(cats[caller], wc, rep["strategy"][1]))
        results[rk] = dict(key=key, name=name, board=board, group=group, role=role, size=size, bet=bet_label,
                           nuts=nuts, range_mix=[cat_mix(cats[p], hand_weights(root, p)) for p in (0, 1)], mixes=mixes,
                           mdf=1 / (1 + size), theory_bluff=size / (1 + 2 * size),
                           exploitability=s.history[-1][1], iterations=s.iterations,
                           oop_lead=float(lead), ip_bet=float(ip_bet), air=air, ev=[float(ev[0]), float(ev[1])],
                           ip_calls=caller_profile(s, rep_ip, 1, 0, 1),
                           oop_calls=caller_profile(s, rep_oop, 0, 1, 1))
        r = results[rk]
        print(f"{rk:12s} expl {r['exploitability']:.2f}% it {s.iterations} {time.perf_counter() - t0:.0f}s | "
              f"lead {lead:.0%} IP calls {r['ip_calls']['call']:.0%} | IP bets {ip_bet:.0%} OOP calls "
              f"{r['oop_calls']['call']:.0%} | MDF {r['mdf']:.0%}", flush=True)
        json.dump(results, open(OUT, "w"))
print("done")
