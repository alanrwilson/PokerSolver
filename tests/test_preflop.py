import numpy as np
import pytest

from pokersolver import preflop_equity
from pokersolver.preflop import PreflopConfig, PreflopSolver, build_tree, dead_money, range_share, range_text
from pokersolver.preflop_equity import CLASS_INDEX


def eq(a, b):
    equity, _ = preflop_equity.load()
    return equity[CLASS_INDEX[a], CLASS_INDEX[b]]


def test_equity_table_known_matchups():
    # Exact values from full enumeration; the table is Monte Carlo, good to a few tenths of a percent
    assert eq("AA", "KK") == pytest.approx(0.8195, abs=0.005)
    assert eq("AKo", "QQ") == pytest.approx(0.4303, abs=0.005)
    assert eq("AKs", "22") == pytest.approx(0.4979, abs=0.005)
    assert eq("72o", "AA") == pytest.approx(0.1174, abs=0.005)
    equity, pairs = preflop_equity.load()
    assert np.allclose(equity + equity.T, 1.0)
    assert pairs[CLASS_INDEX["AA"], CLASS_INDEX["AA"]] == 6
    assert pairs[CLASS_INDEX["AKs"], CLASS_INDEX["AKs"]] == 12
    assert pairs.sum() == 1326 * 1225  # every ordered pair of disjoint combos


def test_tree_and_dead_money():
    cfg = PreflopConfig(opener="CO", defender="BTN")
    assert dead_money(cfg) == 1.5  # both blinds folded
    assert cfg.ip_player() == 1
    root, _ = build_tree(cfg)
    assert root.actions[0] == "Fold" and root.actions[1] == "Raise 2.5"
    hu = PreflopConfig(format="hu", push_fold=True, stack=10)
    root, n = build_tree(hu)
    assert root.actions == ["Fold", "All-in 10"] and n == 5
    with pytest.raises(ValueError):
        PreflopConfig(opener="BB", defender="SB").seats()


def test_push_fold_matches_known_equilibrium():
    # Heads-up 10bb push/fold equilibrium: the small blind shoves about 58% and the big blind calls about 37%
    s = PreflopSolver(PreflopConfig(format="hu", push_fold=True, stack=10))
    expl = s.solve(2000, target=0.0005)
    assert expl < 0.001
    push = s.node_report([])["frequencies"][1]
    call = s.node_report([1])["frequencies"][1]
    assert push == pytest.approx(0.58, abs=0.03)
    assert call == pytest.approx(0.37, abs=0.03)
    report = s.node_report([1])
    assert report["reach"][0][CLASS_INDEX["AA"]] == pytest.approx(1.0, abs=0.01)  # aces always shove


def test_values_are_constant_sum_and_flop_spot():
    cfg = PreflopConfig(stack=40, ante=0.1)
    s = PreflopSolver(cfg)
    s.solve(600, target=0.002)
    ev = s._root_values("ev")
    assert ev[0] + ev[1] == pytest.approx(s.dead, abs=1e-6)
    call = next(i for i, a in enumerate(s.root.children[1].actions) if a.startswith("Call"))
    spot = s.flop_spot([1, call])
    assert spot["pot"] == pytest.approx(2.5 * 2 + 0.5 + 0.6)  # both opens, the dead small blind, six antes
    assert spot["stack"] == pytest.approx(37.5)
    assert spot["oop_name"] == "BB" and spot["ip_name"] == "BTN"
    from pokersolver.ranges import parse_range
    assert parse_range(spot["oop_range"]) and parse_range(spot["ip_range"])


def test_range_text_and_share():
    w = np.zeros(169)
    w[CLASS_INDEX["AA"]] = 1.0
    w[CLASS_INDEX["AKs"]] = 0.5
    w[CLASS_INDEX["72o"]] = 0.001
    assert range_text(w) == "AA,AKs:0.5"
    assert range_share(w) == pytest.approx((6 + 2 + 12 * 0.001) / 1326)


def test_node_lock_tighter_opener_is_exploited():
    cfg = PreflopConfig(format="hu", limp=True)
    gto = PreflopSolver(cfg)
    gto.solve(3000, target=0.0005)
    bb_gto = gto._root_values("ev")[1]
    # Lock the small blind to raising only pocket pairs and broadway hands, folding the rest
    strong = set(range_text(np.ones(169)).split(","))
    tight = {c for c in strong if c[0] == c[1] or (c[0] in "AKQJT" and c[1] in "AKQJT")}
    strategy = np.zeros((len(gto.root.actions), 169))
    for label, k in CLASS_INDEX.items():
        strategy[2 if label in tight else 0, k] = 1.0  # Raise 2.5 or Fold
    s = PreflopSolver(cfg)
    s.lock([], strategy)
    expl = s.solve(3000, target=0.0005)
    assert expl < 0.002  # the unlocked part is solved around the lock
    assert np.allclose(s.average_strategy(s.root), strategy)  # the lock holds
    assert s._root_values("ev")[1] > bb_gto + 0.05  # the big blind profits from the tighter opener
    assert s.node_report([2])["frequencies"][0] > gto.node_report([2])["frequencies"][0]  # and folds more
    with pytest.raises(ValueError):
        s.lock([], np.zeros((len(s.root.actions), 169)))
