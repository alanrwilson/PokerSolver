"""Spot configuration (JSON-friendly) and node summaries shared by the CLI and GUI."""

import numpy as np

from .cards import hand_class, parse_board
from .ranges import parse_range
from .tree import TreeConfig

DEFAULT_SPOT = {
    "board": "Ks7d2cTh",
    "oop_range": "TT-77,A7s,KQ,KJs,KTs,QJs,JTs,T9s,98s,87s",
    "ip_range": "AA-88,AK,AQ,AJs,KQ,KJs,QJs,JTs",
    "pot": 15.0,
    "stack": 60.0,
    "bet_sizes": {"flop": [0.33, 0.75], "turn": [0.66], "river": [0.75]},
    "raise_sizes": {"flop": [1.0], "turn": [1.0], "river": [1.0]},
    "allin_threshold": 0.67,
    "add_allin": True,
    "max_raises": 1,
    "iterations": 300,
    "target": 0.5,
}


def build_spot(spot):
    """Return (board, [oop_weights, ip_weights], TreeConfig) from a spot dict."""
    merged = {**DEFAULT_SPOT, **spot}
    board = parse_board(merged["board"])
    ranges = [parse_range(merged["oop_range"]), parse_range(merged["ip_range"])]
    cfg = TreeConfig(pot=float(merged["pot"]), stack=float(merged["stack"]),
                     bet_sizes={k: [float(x) for x in v] for k, v in merged["bet_sizes"].items()},
                     raise_sizes={k: [float(x) for x in v] for k, v in merged["raise_sizes"].items()},
                     allin_threshold=float(merged["allin_threshold"]), add_allin=bool(merged["add_allin"]),
                     max_raises=int(merged["max_raises"]))
    if cfg.pot <= 0 or cfg.stack < 0:
        raise ValueError("pot must be positive and stack non-negative")
    return board, ranges, cfg


def hand_weights(report, player):
    """Probability weight of each of the player's combos at this node (own reach x compatible opponent reach)."""
    return report["reach"][player] * report["compat"][player]


def action_frequencies(report):
    """Overall frequency of each action for the acting player, weighted by combo likelihood."""
    player = report["node"].player
    w = hand_weights(report, player)
    total = w.sum()
    if total <= 0:
        return np.zeros(len(report["node"].actions))
    return (report["strategy"] * w).sum(1) / total


def class_summary(solver, report, player):
    """{hand class: (weight share 0..1, strategy per action or None, mean EV, mean equity)}."""
    w = hand_weights(report, player)
    reach = report["reach"][player]
    strategy = report.get("strategy") if report["node"].kind == "action" and report["node"].player == player else None
    groups = {}
    for i, combo in enumerate(solver.hands[player].combos):
        groups.setdefault(hand_class(combo), []).append(i)
    out = {}
    for label, idx in groups.items():
        idx = np.array(idx)
        wi = w[idx]
        tot = wi.sum()
        n_class = 6 if len(label) == 2 else (4 if label[2] == "s" else 12)
        share = float(reach[idx].sum() / n_class)
        if tot <= 0:
            out[label] = (share, None, float("nan"), float("nan"))
            continue
        strat = (strategy[:, idx] * wi).sum(1) / tot if strategy is not None else None
        ev = report["ev"][player][idx]
        ok = ~np.isnan(ev)
        mean_ev = float((ev[ok] * wi[ok]).sum() / wi[ok].sum()) if ok.any() and wi[ok].sum() > 0 else float("nan")
        eq = report["equity"][player]
        mean_eq = float("nan")
        if eq is not None:
            ok = ~np.isnan(eq[idx])
            if ok.any() and wi[ok].sum() > 0:
                mean_eq = float((eq[idx][ok] * wi[ok]).sum() / wi[ok].sum())
        out[label] = (share, strat, mean_ev, mean_eq)
    return out


def range_equity(board, oop_range, ip_range):
    """All-in equity of the OOP range against the IP range: (overall, per-combo array, OOP combo labels)."""
    from .solver import Solver
    solver = Solver(board, [oop_range, ip_range], TreeConfig(pot=1, stack=0))
    reach = solver._root_reach()
    eq = solver.equity(0, None, 0, reach[1])[0]
    w = reach[0][0] * solver._compat(0, reach[1])[0]
    ok = ~np.isnan(eq) & (w > 0)
    return float((eq[ok] * w[ok]).sum() / w[ok].sum()), eq, solver.hands[0].labels


def range_ev_equity(report, player):
    w = hand_weights(report, player)
    ev, eq = report["ev"][player], report["equity"][player]
    def mean(values):
        if values is None:
            return float("nan")
        ok = ~np.isnan(values) & (w > 0)
        return float((values[ok] * w[ok]).sum() / w[ok].sum()) if ok.any() else float("nan")
    return mean(ev), mean(eq)
