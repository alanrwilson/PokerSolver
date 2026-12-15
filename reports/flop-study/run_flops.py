"""Solve a set of common flop textures and record strategy summaries for both players."""
import json, os, sys, time
import numpy as np
sys.path.insert(0, sys.argv[1])
from pokersolver.spot import build_spot, hand_weights
from pokersolver.solver import Solver
from pokersolver.evaluator import evaluate
from pokersolver.cards import parse_board, hand_class

OUT = sys.argv[2]
ONLY = sys.argv[3].split(",") if len(sys.argv) > 3 else None
# Single-raised pot, button opens, big blind calls. BB 3-bets its best hands, so its range is capped.
OOP = "99-22,A9s-A2s,KTs-K9s,QTs,J9s+,T9s,98s,87s,76s,65s,54s,AJo-ATo,KJo,QJo"
IP = "AA-22,A2s+,K9s+,QTs+,JTs,T9s,98s,87s,76s,ATo+,KJo+,QJo"
BOARDS = [
    ("A72r", "Ace-high, dry", "As7d2c"),
    ("K83r", "King-high, dry", "Kh8d3c"),
    ("Q63r", "Queen-high, dry", "Qd6c3s"),
    ("842r", "Low, disconnected", "8d4c2s"),
    ("KQJr", "Broadway, connected", "KhQdJc"),
    ("T96tt", "Middle, connected, two-tone", "Th9h6c"),
    ("654r", "Low, connected", "6s5d4c"),
    ("TT4r", "Paired", "TcTd4s"),
    ("K83m", "Monotone", "Ks8s3s"),
]
CLASSES = ["Two pair or better", "Overpair", "Top pair", "Middle or low pair", "Draw", "Nothing"]

def classify(board, combo):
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
    if any(br.count(r) == 2 for r in matches):
        return CLASSES[0]  # trips with a paired board
    if len(set(matches)) == 2:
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
    outs = 0
    for c in range(52):
        if c in cards:
            continue
        if (evaluate(tuple(cards + [c])) >> 20) == 4 and (evaluate(tuple(list(board) + [c])) >> 20) != 4:
            outs += 1
    return CLASSES[4] if outs >= 8 else CLASSES[5]

def find(actions, prefix, frac=None, node=None):
    for i, l in enumerate(actions):
        if l.startswith(prefix) and (frac is None or f"({round(frac*100)}%)" in l):
            return i
    return None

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
        if wm <= 0:
            continue
        by_class[c] = dict(share=float(wm / tot), **{l: float((strat[a][m] * w[m]).sum() / wm) for a, l in enumerate(n.actions)})
    eq = rep["equity"][p]
    ok = (w > 0) & ~np.isnan(eq)
    order = np.argsort(eq[ok]); ws = w[ok][order]
    pct = np.empty(ok.sum()); pct[order] = (np.cumsum(ws) - ws / 2) / ws.sum()
    aggressive = sum(strat[a] for a, l in enumerate(n.actions) if l.startswith(("Bet", "Raise", "All-in")))
    deciles = []
    for d in range(10):
        m = (pct >= d / 10) & (pct < (d + 1) / 10)
        wm = w[ok][m]
        deciles.append(float((aggressive[ok][m] * wm).sum() / wm.sum()) if wm.sum() > 0 else None)
    # top hands by aggressive weight, per action
    examples = {}
    for a, l in enumerate(n.actions):
        agg = {}
        for i in np.nonzero(w > 0)[0]:
            hc = hand_class(s.hands[p].combos[i])
            x = agg.setdefault(hc, [0.0, 0.0]); x[0] += strat[a, i] * w[i]; x[1] += w[i]
        examples[l] = sorted(((k, v[0] / v[1], v[1] / tot) for k, v in agg.items() if v[1] > 0), key=lambda t: -t[1])
    return dict(player=["OOP", "IP"][p], actions=n.actions, freqs=freqs, by_class=by_class, deciles=deciles,
                examples=examples, range_equity=float((eq[ok] * w[ok]).sum() / w[ok].sum()))

results = json.load(open(OUT)) if os.path.exists(OUT) else {}
for key, name, board in BOARDS:
    if key in results or (ONLY and key not in ONLY):
        continue
    spot = dict(board=board, oop_range=OOP, ip_range=IP, pot=10, stack=50, allin_threshold=1.0,
                bet_sizes={"flop": [0.33, 0.75], "turn": [0.75], "river": [0.75]},
                raise_sizes={"flop": [1.0], "turn": [], "river": []}, max_raises=1, add_allin=False)
    b, r, cfg = build_spot(spot)
    s = Solver(b, r, cfg)
    t0 = time.perf_counter()
    s.solve(int(os.environ.get("ITERS", 200)), target=0.75, check_every=25,
            callback=lambda t, e: e is not None and print(f"  {key} it {t} expl {e:.3f}% {time.perf_counter()-t0:.0f}s", flush=True))
    secs = time.perf_counter() - t0
    classes = [[classify(b, c) for c in s.hands[p].combos] for p in (0, 1)]
    ev = s.root_ev()
    root = summarize(s, [], classes)
    ip = summarize(s, [0], classes)
    out = dict(key=key, name=name, board=board, combos=[len(s.hands[0]), len(s.hands[1])], iterations=s.iterations,
               exploitability=s.history[-1][1], seconds=secs, ev=[float(ev[0]), float(ev[1])], oop_root=root, ip_vs_check=ip)
    # OOP response to each IP bet, and IP response to OOP leads
    out["oop_vs_bet"] = {}
    for a, l in enumerate(ip["actions"]):
        if l.startswith("Bet"):
            out["oop_vs_bet"][l] = summarize(s, [0, a], classes)
    out["ip_vs_lead"] = {}
    for a, l in enumerate(root["actions"]):
        if l.startswith("Bet") and root["freqs"][l] > 0.01:
            out["ip_vs_lead"][l] = summarize(s, [a], classes)
    results[key] = out
    json.dump(results, open(OUT, "w"), indent=1)
    print(f"{key:6s} expl {out['exploitability']:.2f}% it {s.iterations} {secs:.0f}s EV OOP {ev[0]:.2f} IP {ev[1]:.2f} | "
          f"OOP {root['freqs']} | IP {ip['freqs']}", flush=True)
print("done")
