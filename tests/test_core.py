import itertools
import random

import numpy as np
import pytest

from pokersolver.cards import class_combos, parse_board, parse_cards
from pokersolver.evaluator import evaluate
from pokersolver.ranges import format_range, parse_range, top_percent
from pokersolver.solver import Solver
from pokersolver.tree import TreeConfig


def score(text):
    return evaluate(parse_cards(text))


@pytest.mark.parametrize("stronger, weaker", [
    ("AsKsQsJsTs", "9h9d9c9s2d"),      # royal flush > quads
    ("5c4c3c2cAc", "KhKdKc2s2d"),      # wheel straight flush > full house
    ("KhKdKc2s2d", "QhQdQc AsAd"),     # higher trips decide full houses
    ("2h5h7h9hJh", "AsKdQcJhTs"),      # flush > straight
    ("6s5d4c3h2s", "AsAdAc Kh Qd"),    # straight > trips
    ("AsKdQcJhTs", "5s4d3c2hAc"),      # broadway > wheel
    ("AsAdKcKh2s", "AsAdQcQh Kd"),     # two pair rank
    ("AsAdKcKh3s", "AhAcKdKs2c"),      # two pair kicker
    ("AsAd9c8h7s", "AsAd9c8h6s"),      # pair kickers
    ("AsKd9c8h7s", "AsKd9c8h6s"),      # high card kickers
])
def test_evaluator_ordering(stronger, weaker):
    assert score(stronger) > score(weaker)


def test_evaluator_picks_best_five_of_seven():
    assert score("AhKh QhJhTh 2c 3d") == score("AsKsQsJsTs")
    assert score("7c7d7h 2c2d 3c3d") == score("7s7d7h3s3h")  # trips + two pairs -> best full house


def test_range_parsing():
    r = parse_range("QQ+, ATs+, KQo:0.5, 22-33, AhKh")
    assert len([c for c in r]) == 3 * 6 + 4 * 4 + 12 + 2 * 6  # AhKh is already in AKs
    kqo = class_combos("KQo")
    assert all(r[c] == 0.5 for c in kqo)
    assert parse_range("AK") == parse_range("AKs,AKo")
    assert parse_range("A2s-A5s") == parse_range("A2s,A3s,A4s,A5s")
    assert parse_range("AA,AA:0") == {}
    assert parse_range(format_range(r)) == r
    assert len(parse_range(top_percent(100))) == 1326


@pytest.mark.parametrize("use_numba", [False, True])
def test_showdown_matches_bruteforce(use_numba):
    from pokersolver import fast
    if use_numba and not fast.AVAILABLE:
        pytest.skip("numba not installed")
    rng = random.Random(1)
    board = tuple(parse_board("Ks7d2cTh4h"))
    ranges = [{c: rng.random() for c in rng.sample(list(itertools.combinations(range(52), 2)), 300)} for _ in range(2)]
    ranges = [{(max(a, b), min(a, b)): w for (a, b), w in r.items()} for r in ranges]
    s = Solver(board, ranges, TreeConfig(pot=10, stack=10))
    s.use_numba = use_numba
    opp_reach = s.hands[1].weights * np.array([rng.random() for _ in s.hands[1].combos])
    win, tie, compat = (x[0] for x in s._win_tie(0, None, opp_reach[None, :]))
    for i, h in enumerate(s.hands[0].combos[:60]):
        hs = evaluate(board + h)
        w = t = c = 0.0
        for j, o in enumerate(s.hands[1].combos):
            if set(h) & set(o):
                continue
            os_ = evaluate(board + o)
            c += opp_reach[j]
            w += opp_reach[j] * (hs > os_)
            t += opp_reach[j] * (hs == os_)
        assert win[i] == pytest.approx(w) and tie[i] == pytest.approx(t) and compat[i] == pytest.approx(c)


def test_turn_equity_matches_enumeration():
    board = tuple(parse_board("Ks7d2cTh"))
    aa = parse_cards("AsAh")
    qq = parse_cards("QsQh")
    s = Solver(board, [{(max(aa), min(aa)): 1}, {(max(qq), min(qq)): 1}], TreeConfig(pot=10, stack=10))
    eq = s.equity(0, None, 0, s.hands[1].weights[None, :])[0, 0]
    wins = sum(evaluate(board + (c,) + tuple(aa)) > evaluate(board + (c,) + tuple(qq))
               for c in range(52) if c not in board + tuple(aa) + tuple(qq))
    assert eq == pytest.approx(wins / 44)


def test_polarized_river_converges_to_known_equilibrium():
    # IP holds 3 nut combos (KK) and 4 air combos (65s); OOP holds bluff-catchers (88).
    # With a pot-sized all-in, IP bluffs half as often as it value-bets and OOP calls half the time.
    board = parse_board("KsQd7c4h2s")
    cfg = TreeConfig(pot=10, stack=10, bet_sizes={"river": [1.0]}, raise_sizes={"river": []}, add_allin=False)
    s = Solver(board, [parse_range("88"), parse_range("KK,65s")], cfg)
    s.solve(1000)
    assert s.exploitability() < 0.5

    oop = s.root
    assert oop.actions[0] == "Check"
    assert (s.average_strategy(oop)[0, 0] > 0.97).all()

    check_path = [0]
    ip_node, _, sel, _ = s.walk(check_path)
    strat = s.average_strategy(ip_node, sel)[:, 0]
    bet = ip_node.actions.index(next(a for a in ip_node.actions if a.startswith("All-in")))
    labels = s.hands[1].labels
    value = [i for i, l in enumerate(labels) if l[0] == "K"]
    air = [i for i, l in enumerate(labels) if l[0] == "6"]
    assert strat[bet, value].mean() > 0.97
    assert strat[bet, air].mean() == pytest.approx(1.5 / 4, abs=0.04)

    call_node, _, sel, _ = s.walk(check_path + [bet])
    call = call_node.actions.index(next(a for a in call_node.actions if a.startswith("Call")))
    assert s.average_strategy(call_node, sel)[call, 0].mean() == pytest.approx(0.5, abs=0.04)

    ev = s.root_ev()
    assert sum(ev) == pytest.approx(cfg.pot)


def test_turn_solve_converges_and_round_trips(tmp_path):
    # Multi-street tree with all-in branches that one player often never enters: the average strategy
    # must stay weighted by the player's own reach on every iteration, or exploitability stalls (~1-3%).
    board = parse_board("Ks7d2cTh")
    cfg = TreeConfig(pot=10, stack=40, bet_sizes={"turn": [0.66], "river": [0.75]},
                     raise_sizes={"turn": [], "river": []})
    s = Solver(board, [parse_range("KQ,TT,77,QJs,A7s,98s"), parse_range("AK,KT,99,JTs,86s,AQs")], cfg)
    s.solve(300, check_every=100)
    assert s.history[-1][1] < 0.2
    path = tmp_path / "turn.solve"
    s.save(path)
    loaded = Solver.load(path)
    assert loaded.exploitability() == pytest.approx(s.history[-1][1])
    report = loaded.node_report([0, 0, parse_cards("3c")[0]], with_equity=False)
    assert report["node"].kind == "action" and len(report["board"]) == 5


def test_line_frequencies_average_over_runouts():
    # The tree view's frequencies must match the per-card frequencies, weighted by how often each card's spot occurs.
    from pokersolver.spot import action_frequencies, hand_weights
    board = parse_board("Ks7d2cTh")
    cfg = TreeConfig(pot=10, stack=40, bet_sizes={"turn": [0.66], "river": [0.75]},
                     raise_sizes={"turn": [], "river": []})
    s = Solver(board, [parse_range("KQ,TT,77,QJs,A7s,98s"), parse_range("AK,KT,99,JTs,86s,AQs")], cfg)
    s.solve(40, check_every=40)
    assert s.line_frequencies([]) == pytest.approx(action_frequencies(s.node_report([], with_equity=False)))

    line = [1, 1]  # OOP bets, IP calls -> river, OOP to act
    num, den = 0.0, 0.0
    for card in range(52):
        if card in board:
            continue
        report = s.node_report(line + [card], with_equity=False)
        w = hand_weights(report, 0).sum()
        num = num + action_frequencies(report) * w
        den += w
    assert s.line_frequencies(line) == pytest.approx(num / den)


def test_threaded_flop_matches_single_thread():
    # Worker threads each solve a block of turn cards; the result must not depend on how the work was split.
    board = parse_board("Ks7d2c")
    cfg = TreeConfig(pot=10, stack=30, bet_sizes={"flop": [0.5], "turn": [0.66], "river": [0.75]},
                     raise_sizes={"flop": [], "turn": [], "river": []}, add_allin=False, max_raises=0)
    ranges = [parse_range("QQ,77,KQs,98s"), parse_range("AA,KJs,T9s,22")]
    solvers = []
    for threads in (1, 4):
        s = Solver(board, ranges, cfg)
        s.threads = threads
        s.solve(3, check_every=3)
        solvers.append(s)
    single, threaded = solvers
    assert threaded.history == pytest.approx(single.history, rel=1e-9)
    for node_id, (regrets, sums) in single.store.items():
        assert np.allclose(threaded.store[node_id][0], regrets, rtol=1e-5, atol=1e-7)
        assert np.allclose(threaded.store[node_id][1], sums, rtol=1e-5, atol=1e-7)
