"""Solve 'problem' flops (paired, monotone, three to a straight) against a dry baseline, through the river.

For each board records: flop strategies by hand class for every first decision, and a reach-weighted walk of the whole
tree (as in the street study) for street-by-street betting. Writes results.json next to this script.
Usage: python run_problem.py <poker-solver dir> [board keys...]
"""
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, sys.argv[1])
from pokersolver.evaluator import evaluate  # noqa: E402
from pokersolver.solver import Solver  # noqa: E402
from pokersolver.spot import build_spot, hand_weights  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "results.json")
ONLY = sys.argv[2:]
OOP = "99-22,A9s-A2s,KTs-K9s,QTs,J9s+,T9s,98s,87s,76s,65s,54s,AJo-ATo,KJo,QJo"
IP = "AA-22,A2s+,K9s+,QTs+,JTs,T9s,98s,87s,76s,ATo+,KJo+,QJo"
BOARDS = [
    ("K83r", "Baseline: king-high, dry", "Kh8d3c", "baseline"),
    ("KK5r", "Paired, high", "KhKd5c", "paired"),
    ("TT4r", "Paired, middle", "TcTd4s", "paired"),
    ("552r", "Paired, low", "5h5d2c", "paired"),
    ("K83m", "Monotone, dry", "Ks8s3s", "monotone"),
    ("975m", "Monotone, connected", "9h7h5h", "monotone"),
    ("JT9r", "Three to a straight, high", "JhTd9c", "straight"),
    ("987r", "Three to a straight, middle", "9c8d7h", "straight"),
    ("654r", "Three to a straight, low", "6s5d4c", "straight"),
]
CLASSES = ["Two pair or better", "Overpair", "Top pair", "Middle or low pair", "Draw", "Nothing"]
STREET = {3: "flop", 4: "turn", 5: "river"}


def classify(board, combo):
    """Flop hand class; a draw is a flush draw or 8+ straight outs. Flushes and straights count as two pair or better."""
    cards = list(board) + list(combo)
    cat = evaluate(tuple(cards)) >> 20
    br = [c >> 2 for c in board]
    hr = [c >> 2 for c in combo]
    if cat >= 4:
        return CLASSES[0]
    pocket = hr[0] == hr[1]
    if pocket and hr[0] in br:
        return CLASSES[0]
    matches = [r for r in hr if r in br]
    if any(br.count(r) == 2 for r in matches) or len(set(matches)) == 2:
        return CLASSES[0]
    if pocket and hr[0] > max(br):
        return CLASSES[1]
    if matches and max(matches) == max(br):
        return CLASSES[2]
    if matches or pocket:
        return CLASSES[3]
    suits = [c & 3 for c in cards]
    if any(suits.count(s) == 4 and s in [c & 3 for c in combo] for s in range(4)):
        return CLASSES[4]
    outs = sum(1 for c in range(52) if c not in cards and (evaluate(tuple(cards + [c])) >> 20) == 4
               and (evaluate(tuple(list(board) + [c])) >> 20) != 4)
    return CLASSES[4] if outs >= 8 else CLASSES[5]


def summarize(s, path, classes):
    rep = s.node_report(path)
    n, p = rep["node"], rep["node"].player
    w = hand_weights(rep, p)
    tot = w.sum()
    strat = rep["strategy"]
    freqs = {l: float((strat[a] * w).sum() / tot) for a, l in enumerate(n.actions)}
    by_class = {}
    for c in CLASSES:
        m = np.array([classes[p][i] == c for i in range(len(w))])
        wm = w[m].sum()
        if wm > 0:
            by_class[c] = dict(share=float(wm / tot), **{l: float((strat[a][m] * w[m]).sum() / wm)
                                                         for a, l in enumerate(n.actions)})
    eq = rep["equity"][p]
    ok = (w > 0) & ~np.isnan(eq)
    return dict(player=["OOP", "IP"][p], actions=n.actions, freqs=freqs, by_class=by_class,
                range_equity=float((eq[ok] * w[ok]).sum() / w[ok].sum()))


def walk(s):
    """Every action node and terminal with reach over all runouts (same method as the street study)."""
    records, terminals, norm = [], [], {}

    def joint(r):
        return float((r[0] * s._compat(0, r[1])).sum())

    def expand(node, reach):
        _, cards = s._expand(s.level_of(node) - 1, None)
        k, m = cards.shape
        return [(reach[q][:, None, :] * s.hands[q].free[cards]).reshape(k * m, -1) for q in (0, 1)]

    reach = s._root_reach()
    norm[3] = joint(reach)
    node = s.root
    while True:
        if node.kind == "chance":
            reach = expand(node, reach)
            norm[node.street] = joint(reach)
            node = node.child
        elif node.kind == "action":
            node = node.children[[l.startswith(("Check", "Call")) for l in node.actions].index(True)]
        else:
            break

    def rec(node, reach, history, street_hist):
        if node.kind == "chance":
            return rec(node.child, expand(node, reach), history, street_hist + [[]])
        if node.kind == "terminal":
            terminals.append(dict(street=STREET[node.street], folder=node.folder, prob=joint(reach) / norm[node.street]))
            return
        p = node.player
        w = reach[p] * s._compat(p, reach[1 - p])
        mass = float(w.sum())
        if mass <= 0:
            return
        sigma = s.average_strategy(node)
        freqs = (sigma * w).sum((1, 2)) / mass
        records.append(dict(street=STREET[node.street], player=p, facing=bool(node.commits[p] < max(node.commits)),
                            actions=list(node.actions), freqs=[float(f) for f in freqs],
                            prob=mass / norm[node.street], history=history, this_street=list(street_hist[-1]),
                            prev_street=list(street_hist[-2]) if len(street_hist) > 1 else None))
        for a, label in enumerate(node.actions):
            if freqs[a] <= 1e-6:
                continue
            child = list(reach)
            child[p] = reach[p] * sigma[a]
            tag = f"{['OOP', 'IP'][p]} {label.split(' (')[0].split(' ')[0]}"
            rec(node.children[a], child, history + [tag], street_hist[:-1] + [street_hist[-1] + [tag]])

    rec(s.root, s._root_reach(), [], [[]])
    return records, terminals


results = json.load(open(OUT)) if os.path.exists(OUT) else {}
for key, name, board, group in BOARDS:
    if key in results or (ONLY and key not in ONLY):
        continue
    spot = dict(board=board, oop_range=OOP, ip_range=IP, pot=10, stack=50, allin_threshold=0.67,
                bet_sizes={"flop": [0.33, 0.75], "turn": [0.75], "river": [0.75]},
                raise_sizes={"flop": [1.0], "turn": [1.0], "river": [1.0]}, max_raises=1, add_allin=True)
    b, r, cfg = build_spot(spot)
    s = Solver(b, r, cfg)
    t0 = time.perf_counter()
    s.solve(int(os.environ.get("ITERS", 200)), target=0.75, check_every=25,
            callback=lambda t, e: e is not None and print(f"  {key} it {t} expl {e:.3f}% "
                                                          f"{time.perf_counter() - t0:.0f}s", flush=True))
    secs = time.perf_counter() - t0
    classes = [[classify(b, c) for c in s.hands[p].combos] for p in (0, 1)]
    root = summarize(s, [], classes)
    ipc = summarize(s, [0], classes)
    vs_bet = {l: summarize(s, [0, a], classes) for a, l in enumerate(ipc["actions"]) if l.startswith("Bet")}
    vs_lead = {l: summarize(s, [a], classes) for a, l in enumerate(root["actions"])
               if l.startswith("Bet") and root["freqs"][l] > 0.01}
    records, terminals = walk(s)
    ev = s.root_ev()
    results[key] = dict(key=key, name=name, board=board, group=group, combos=[len(s.hands[0]), len(s.hands[1])],
                        iterations=s.iterations, exploitability=s.history[-1][1], seconds=secs,
                        ev=[float(ev[0]), float(ev[1])], oop_root=root, ip_vs_check=ipc, oop_vs_bet=vs_bet,
                        ip_vs_lead=vs_lead, records=records, terminals=terminals)
    json.dump(results, open(OUT, "w"))
    print(f"{key:6s} expl {s.history[-1][1]:.2f}% it {s.iterations} {secs:.0f}s EV OOP {ev[0]:.2f} IP {ev[1]:.2f} "
          f"| equity OOP {root['range_equity']:.1%}", flush=True)
print("done")
