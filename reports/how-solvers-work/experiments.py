"""Small experiments that illustrate how the solver works. Writes results.json next to this script."""
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
from pokersolver import solver as S  # noqa: E402
from pokersolver.solver import Solver  # noqa: E402
from pokersolver.spot import build_spot, hand_weights  # noqa: E402

out = {}


def make(spot):
    b, r, cfg = build_spot(spot)
    return Solver(b, r, cfg)


# A. Textbook river: OOP holds only a bluff-catcher (88); IP holds the nuts (KK, a set) or air (65s).
#    One pot-sized bet. Theory: IP bets all value plus half as many bluffs; OOP calls half the time.
toy = dict(board="KsQd7c4h2s", oop_range="88", ip_range="KK,65s", pot=10, stack=100,
           bet_sizes={"river": [1.0]}, raise_sizes={"river": []}, add_allin=False, max_raises=0,
           allin_threshold=1.0)
s = make(toy)
traj = []
for it in range(1, 301):
    s.solve(1, check_every=10 ** 9)
    ip = s.node_report([0], with_equity=False)          # OOP checked, IP to act
    w = hand_weights(ip, 1)
    labels = [c for c in s.hands[1].labels]
    air = np.array([lab[0] == "6" for lab in labels])
    bet = ip["strategy"][1]
    bluff = float((bet[air] * w[air]).sum() / w[air].sum())
    value = float((bet[~air] * w[~air]).sum() / w[~air].sum())
    oop = s.node_report([0, 1], with_equity=False)      # IP bet, OOP to act
    call = float((oop["strategy"][1] * hand_weights(oop, 0)).sum() / hand_weights(oop, 0).sum())
    traj.append(dict(it=it, value_bet=value, air_bet=bluff, call=call))
out["toy"] = dict(trajectory=traj, combos=[len(s.hands[0]), len(s.hands[1])],
                  value_combos=int((~air).sum()), air_combos=int(air.sum()),
                  exploitability=s.exploitability())
print("toy", traj[-1], out["toy"]["exploitability"], flush=True)

# B. Convergence of CFR variants (alpha, beta, gamma of the discounted update).
VARIANTS = {"Vanilla CFR": (50.0, 50.0, 0.0), "CFR+": (50.0, -50.0, 1.0),
            "Linear CFR": (1.0, 1.0, 1.0), "DCFR (this project)": (1.5, 0.0, 2.0)}
river = json.load(open(os.path.join(HERE, "..", "..", "examples", "river.json")))
turn = json.load(open(os.path.join(HERE, "..", "..", "examples", "turn.json")))
out["convergence"] = {}
for name, spot, iters, every in (("river", river, 600, 5), ("turn", turn, 200, 10)):
    curves = {}
    for v, (a, b, g) in VARIANTS.items():
        S.DCFR_ALPHA, S.DCFR_BETA, S.DCFR_GAMMA = a, b, g
        s = make(spot)
        t0 = time.perf_counter()
        s.solve(iters, check_every=every)
        curves[v] = dict(history=s.history, seconds=time.perf_counter() - t0)
        print(name, v, s.history[-1], f"{time.perf_counter() - t0:.0f}s", flush=True)
    out["convergence"][name] = dict(curves=curves, combos=[len(s.hands[0]), len(s.hands[1])],
                                    nodes=s.node_count)
S.DCFR_ALPHA, S.DCFR_BETA, S.DCFR_GAMMA = 1.5, 0.0, 2.0

# C. How the tree grows with betting options (flop spot, ranges from examples/flop.json).
flop = json.load(open(os.path.join(HERE, "..", "..", "examples", "flop.json")))
configs = [
    ("1 size per street, no raises", {"flop": [0.5]}, {"flop": [], "turn": [], "river": []}, False, 0),
    ("+ one raise per street", {"flop": [0.5]}, {"flop": [1.0], "turn": [1.0], "river": [1.0]}, False, 1),
    ("+ all-in option", {"flop": [0.5]}, {"flop": [1.0], "turn": [1.0], "river": [1.0]}, True, 1),
    ("2 flop sizes, raises, all-in", {"flop": [0.33, 0.75]}, {"flop": [1.0], "turn": [1.0], "river": [1.0]}, True, 1),
    ("2 sizes every street, raises, all-in", {"flop": [0.33, 0.75], "turn": [0.5, 1.0], "river": [0.5, 1.0]},
     {"flop": [1.0], "turn": [1.0], "river": [1.0]}, True, 1),
    ("2 sizes every street, 2 raises, all-in", {"flop": [0.33, 0.75], "turn": [0.5, 1.0], "river": [0.5, 1.0]},
     {"flop": [1.0], "turn": [1.0], "river": [1.0]}, True, 2),
]
out["trees"] = []
for label, bets, raises, allin, maxr in configs:
    spot = {**flop, "bet_sizes": {**{"turn": [0.66], "river": [0.75]}, **bets}, "raise_sizes": raises,
            "add_allin": allin, "max_raises": maxr, "allin_threshold": 0.67}
    s = make(spot)
    out["trees"].append(dict(label=label, nodes=s.node_count, mb=s.memory_estimate() / 2 ** 20,
                             combos=[len(s.hands[0]), len(s.hands[1])],
                             boards=[len(l) for l in s.levels]))
    print("tree", out["trees"][-1], flush=True)

json.dump(out, open(os.path.join(HERE, "results.json"), "w"))
print("saved")
