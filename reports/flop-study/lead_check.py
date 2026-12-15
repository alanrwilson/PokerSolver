"""How much OOP's flop leads are worth: EV of the solved strategy vs always checking (IP's strategy held fixed)."""
import json, sys
import numpy as np
sys.path.insert(0, sys.argv[1])
from pokersolver.spot import build_spot, hand_weights
from pokersolver.solver import Solver
OOP = "99-22,A9s-A2s,KTs-K9s,QTs,J9s+,T9s,98s,87s,76s,65s,54s,AJo-ATo,KJo,QJo"
IP = "AA-22,A2s+,K9s+,QTs+,JTs,T9s,98s,87s,76s,ATo+,KJo+,QJo"
out = {}
for key, board in [x.split("=") for x in sys.argv[3].split(",")]:
    spot = dict(board=board, oop_range=OOP, ip_range=IP, pot=10, stack=50, allin_threshold=1.0,
                bet_sizes={"flop": [0.33, 0.75], "turn": [0.75], "river": [0.75]},
                raise_sizes={"flop": [1.0], "turn": [], "river": []}, max_raises=1, add_allin=False)
    b, r, cfg = build_spot(spot)
    s = Solver(b, r, cfg)
    s.solve(200, target=0.75, check_every=25)
    root = s.node_report([], with_equity=False)
    w = hand_weights(root, 0); w = w / w.sum()
    ev_root = np.nansum(root["ev"][0] * w)
    evs = {}
    for a, l in enumerate(root["node"].actions):
        evs[l] = float(np.nansum(s.node_report([a], with_equity=False)["ev"][0] * w))
    lead = 1 - float((root["strategy"][0] * hand_weights(root, 0)).sum() / hand_weights(root, 0).sum())
    out[key] = dict(ev_solved=float(ev_root), ev_by_action=evs, lead=lead,
                    gain_pct_pot=float((ev_root - evs["Check"]) / 10 * 100), expl=s.history[-1][1])
    print(key, out[key], flush=True)
json.dump(out, open(sys.argv[2], "w"), indent=1)
