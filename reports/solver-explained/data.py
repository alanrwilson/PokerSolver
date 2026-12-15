"""Collect the real numbers the illustrated guide's diagrams use. Writes data.json next to this script.

Usage: python data.py <poker-solver dir>
"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, sys.argv[1])
from pokersolver.cards import combo_str, hand_class  # noqa: E402
from pokersolver.evaluator import evaluate  # noqa: E402
from pokersolver.ranges import class_weights, parse_range  # noqa: E402
from pokersolver.solver import Solver  # noqa: E402
from pokersolver.spot import build_spot, hand_weights  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = sys.argv[1]
out = {}

# 1. The study ranges as 13x13 grids of weights.
OOP = "99-22,A9s-A2s,KTs-K9s,QTs,J9s+,T9s,98s,87s,76s,65s,54s,AJo-ATo,KJo,QJo"
IP = "AA-22,A2s+,K9s+,QTs+,JTs,T9s,98s,87s,76s,ATo+,KJo+,QJo"
out["ranges"] = {"oop": class_weights(parse_range(OOP)), "ip": class_weights(parse_range(IP)), "oop_text": OOP, "ip_text": IP}

# 2. A real river solve: strategy and EV per hand at IP's decision after OOP checks.
spot = json.load(open(os.path.join(ROOT, "examples", "river.json")))
s = Solver(*build_spot(spot))
s.solve(600, target=0.1, check_every=50)
rep = s.node_report([0])
p = rep["node"].player
w = hand_weights(rep, p)
rows = {}
for i in np.nonzero(w > 0)[0]:
    c = hand_class(s.hands[p].combos[i])
    r = rows.setdefault(c, dict(w=0.0, strat=np.zeros(len(rep["node"].actions)), ev=0.0, eq=0.0))
    r["w"] += w[i]
    r["strat"] += rep["strategy"][:, i] * w[i]
    r["ev"] += rep["ev"][p][i] * w[i]
    r["eq"] += rep["equity"][p][i] * w[i]
out["river"] = dict(board=spot["board"], pot=spot["pot"], actions=list(rep["node"].actions),
                    exploitability=s.history[-1][1],
                    hands={c: dict(weight=float(r["w"]), strategy=(r["strat"] / r["w"]).tolist(),
                                   ev=float(r["ev"] / r["w"]), equity=float(r["eq"] / r["w"]))
                           for c, r in rows.items()})

# 3. Showdown picture: the opponent's (IP's) combos on that board sorted by strength, and which a given hand beats.
board = list(s.board)
mine = next(i for i, c in enumerate(s.hands[0].combos) if combo_str(c) in ("KcJc", "JcKc"))
mc = set(s.hands[0].combos[mine])
my_score = evaluate(tuple(board + list(s.hands[0].combos[mine])))
opp = []
for i, c in enumerate(s.hands[1].combos):
    if set(c) & set(board):
        continue
    sc = evaluate(tuple(board + list(c)))
    opp.append(dict(label=combo_str(c), cls=hand_class(c), score=int(sc), blocked=bool(set(c) & mc),
                    result="win" if sc < my_score else "tie" if sc == my_score else "lose"))
opp.sort(key=lambda d: d["score"])
out["showdown"] = dict(mine=combo_str(s.hands[0].combos[mine]), opp=opp)

# 4. Rock-paper-scissors self-play with regret matching: current vs average strategy.
pay = np.array([[0, -1, 1], [1, 0, -1], [-1, 1, 0]], float)
reg = [np.array([3.0, 0.0, 0.0]), np.array([0.0, 0.0, 1.0])]
sums = [np.zeros(3), np.zeros(3)]
traj = []
for t in range(1, 401):
    strat = []
    for q in (0, 1):
        pos = np.maximum(reg[q], 0)
        strat.append(pos / pos.sum() if pos.sum() > 0 else np.full(3, 1 / 3))
    v0 = pay @ strat[1]
    v1 = pay @ strat[0]
    reg[0] += v0 - strat[0] @ v0
    reg[1] += v1 - strat[1] @ v1
    for q in (0, 1):
        sums[q] += strat[q]
    traj.append(dict(t=t, current=strat[0].tolist(), average=(sums[0] / sums[0].sum()).tolist()))
out["rps"] = traj

# 5. Earlier experiments (toy game, convergence of CFR variants, tree sizes) from the how-solvers-work study.
prev = json.load(open(os.path.join(HERE, "..", "how-solvers-work", "results.json")))
out["toy"] = prev["toy"]
out["convergence"] = {k: dict(combos=v["combos"], curves={n: c["history"] for n, c in v["curves"].items()})
                      for k, v in prev["convergence"].items()}
out["trees"] = prev["trees"]

# 6. A flop result read by hand class (problem-flops study, K83r, IP after OOP checks).
pf = json.load(open(os.path.join(HERE, "..", "problem-flops", "results.json")))
out["flop_classes"] = dict(board=pf["K83r"]["board"], node=pf["K83r"]["ip_vs_check"])
json.dump(out, open(os.path.join(HERE, "data.json"), "w"))
print("river expl", out["river"]["exploitability"], "actions", out["river"]["actions"])
for c, r in sorted(out["river"]["hands"].items(), key=lambda t: -t[1]["equity"]):
    print(f"  {c:5s} w {r['weight']:.3f} eq {r['equity']:.2f} ev {r['ev']:.1f} strat {[round(x, 2) for x in r['strategy']]}")
print("showdown", out["showdown"]["mine"], len(out["showdown"]["opp"]),
      {k: sum(1 for d in out["showdown"]["opp"] if d["result"] == k) for k in ("win", "tie", "lose")},
      "blocked", sum(d["blocked"] for d in out["showdown"]["opp"]))
print("rps final avg", out["rps"][-1]["average"])
