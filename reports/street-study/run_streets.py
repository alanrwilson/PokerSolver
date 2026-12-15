"""Solve flops through the river and measure betting frequencies on every street.

For each board the whole solved tree is walked with both players' reach over every turn and river card,
so each decision is weighted by how often it really happens. Writes results.json next to this script.
Usage: python run_streets.py <poker-solver dir> [board keys...]
"""
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, sys.argv[1])
from pokersolver.solver import Solver  # noqa: E402
from pokersolver.spot import build_spot  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, os.environ.get("STREET_OUT", "results.json"))
ONLY = sys.argv[2:]
# Single-raised pot, button opens, big blind calls (same ranges as the flop-texture study).
OOP = "99-22,A9s-A2s,KTs-K9s,QTs,J9s+,T9s,98s,87s,76s,65s,54s,AJo-ATo,KJo,QJo"
IP = "AA-22,A2s+,K9s+,QTs+,JTs,T9s,98s,87s,76s,ATo+,KJo+,QJo"
# Position study: RANGES=swapped gives OOP the button's range and IP the big blind's; RANGES=same gives both the button's.
OOP, IP = {"swapped": (IP, OOP), "same": (IP, IP)}.get(os.environ.get("RANGES", ""), (OOP, IP))
BOARDS = [
    ("A72r", "Ace-high, dry", "As7d2c"),
    ("K83r", "King-high, dry", "Kh8d3c"),
    ("KQJr", "Broadway, connected", "KhQdJc"),
    ("T96tt", "Middle, connected, two-tone", "Th9h6c"),
    ("654r", "Low, connected", "6s5d4c"),
    ("TT4r", "Paired", "TcTd4s"),
]
STREET = {3: "flop", 4: "turn", 5: "river"}
AGGRESSIVE = ("Bet", "Raise", "All-in")


def walk(s):
    """Visit every action and terminal node with reach over all runouts; return per-node records."""
    records, terminals = [], []
    norm = {}

    def joint(level_reach):
        return float((level_reach[0] * s._compat(0, level_reach[1])).sum())

    def expand(node, reach):
        _, cards = s._expand(s.level_of(node) - 1, None)
        k, m = cards.shape
        return [(reach[q][:, None, :] * s.hands[q].free[cards]).reshape(k * m, -1) for q in (0, 1)]

    # Normaliser per street: the joint weight of every deal reaching that street if nobody ever folded.
    reach = s._root_reach()
    norm[3] = joint(reach)
    node = s.root
    while True:  # follow any path to find the chance nodes' levels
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
            terminals.append(dict(street=STREET[node.street], folder=node.folder,
                                  prob=joint(reach) / norm[node.street]))
            return
        p = node.player
        w = reach[p] * s._compat(p, reach[1 - p])
        mass = float(w.sum())
        if mass <= 0:
            return
        sigma = s.average_strategy(node)
        freqs = (sigma * w).sum((1, 2)) / mass
        facing = node.commits[p] < max(node.commits)
        records.append(dict(street=STREET[node.street], player=p, facing=bool(facing),
                            actions=list(node.actions), freqs=[float(f) for f in freqs],
                            prob=mass / norm[node.street], history=history,
                            this_street=list(street_hist[-1]),
                            prev_street=list(street_hist[-2]) if len(street_hist) > 1 else None))
        for a, label in enumerate(node.actions):
            if freqs[a] <= 1e-6:
                continue
            child_reach = list(reach)
            child_reach[p] = reach[p] * sigma[a]
            tag = f"{['OOP', 'IP'][p]} {label.split(' (')[0].split(' ')[0]}"
            rec(node.children[a], child_reach, history + [tag], street_hist[:-1] + [street_hist[-1] + [tag]])

    rec(s.root, s._root_reach(), [], [[]])
    return records, terminals


results = json.load(open(OUT)) if os.path.exists(OUT) else {}
for key, name, board in BOARDS:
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
    t1 = time.perf_counter()
    records, terminals = walk(s)
    ev = s.root_ev()
    results[key] = dict(key=key, name=name, board=board, combos=[len(s.hands[0]), len(s.hands[1])],
                        iterations=s.iterations, exploitability=s.history[-1][1], seconds=secs,
                        ev=[float(ev[0]), float(ev[1])], records=records, terminals=terminals)
    json.dump(results, open(OUT, "w"))
    print(f"{key:6s} expl {s.history[-1][1]:.2f}% it {s.iterations} solve {secs:.0f}s walk "
          f"{time.perf_counter() - t1:.0f}s nodes {len(records)}", flush=True)
print("done")
