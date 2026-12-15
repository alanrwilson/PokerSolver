"""Monte Carlo equities for the multiway section: how hands hold up as opponents are added.

Writes multiway.json next to this script. Usage: python multiway.py <poker-solver dir>
"""
import json
import os
import random
import sys
import time

sys.path.insert(0, sys.argv[1])
from pokersolver.cards import class_combos, parse_cards  # noqa: E402
from pokersolver.evaluator import evaluate  # noqa: E402
from pokersolver.ranges import top_percent  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
random.seed(7)
TRIALS = int(os.environ.get("TRIALS", 20000))
PLAYABLE = [c for label in top_percent(40).split(",") for c in class_combos(label)]   # hands that see a flop


def deal_opponents(n, dead, model):
    """n opponent hands avoiding dead cards: random two-card hands, or combos drawn from the playable range."""
    hands, used = [], set(dead)
    while len(hands) < n:
        if model == "random":
            a, b = random.sample([c for c in range(52) if c not in used], 2)
        else:
            a, b = random.choice(PLAYABLE)
            if a in used or b in used:
                continue
        hands.append((a, b))
        used.update((a, b))
    return hands, used


def equity(hero, board, n, model, trials=TRIALS):
    """Hero's share of the pot (ties split) against n opponents, running the board out to five cards."""
    total = 0.0
    for _ in range(trials):
        opps, used = deal_opponents(n, list(hero) + list(board), model)
        rest = random.sample([c for c in range(52) if c not in used], 5 - len(board))
        full = list(board) + rest
        me = evaluate(tuple(full + list(hero)))
        best, ties = me, 1
        for o in opps:
            s = evaluate(tuple(full + list(o)))
            if s > best:
                best, ties = s, 0
                break
            if s == best:
                ties += 1
        if best == me and ties:
            total += 1.0 / ties
    return total / trials


out = {"trials": TRIALS, "playable_range": top_percent(40)}
t0 = time.time()
PRE = ["AA", "KK", "QQ", "AKs", "AKo", "AQo", "JTs", "76s", "A5s", "22", "K9o"]
HAND = {"AA": "AsAh", "KK": "KsKh", "QQ": "QsQh", "AKs": "AsKs", "AKo": "AsKh", "AQo": "AsQh", "JTs": "JsTs",
        "76s": "7s6s", "A5s": "As5s", "22": "2s2h", "K9o": "Ks9h"}
out["preflop"] = {}
for model in ("random", "playable"):
    out["preflop"][model] = {}
    for h in PRE:
        hero = parse_cards(HAND[h])
        out["preflop"][model][h] = [equity(hero, [], n, model, TRIALS // 2) for n in range(1, 6)]
    print("preflop", model, f"{time.time() - t0:.0f}s", flush=True)

BOARD = "Ks9h4h"
FLOP = [("Set of nines", "9s9c"), ("Top pair, ace kicker", "AcKd"), ("Top pair, weak kicker", "KdTc"),
        ("Overpair (aces)", "AsAd"), ("Middle pair", "Tc9c"), ("Nut flush draw", "Ah5h"),
        ("Open-ended straight draw", "JcTd"), ("Flush draw + gutshot", "QhJh")]
out["flop"] = dict(board=BOARD, hands={})
board = parse_cards(BOARD)
for name, cards in FLOP:
    hero = parse_cards(cards)
    out["flop"]["hands"][name] = dict(cards=cards, equity=[equity(hero, board, n, "playable") for n in range(1, 5)])
    print("flop", name, [round(x, 3) for x in out["flop"]["hands"][name]["equity"]], f"{time.time() - t0:.0f}s",
          flush=True)

# How often at least one of n other players holds a premium hand (QQ+ or AK), given a hero hand that doesn't block.
PREMIUM = {c for lab in ("AA", "KK", "QQ", "AKs", "AKo") for c in class_combos(lab)}
hero = parse_cards("9s8s")
out["premium_behind"] = []
for n in range(1, 9):
    hits = 0
    for _ in range(TRIALS):
        hands, _ = deal_opponents(n, hero, "random")
        hits += any(tuple(sorted(h, reverse=True)) in PREMIUM or tuple(sorted(h)) in PREMIUM for h in hands)
    out["premium_behind"].append(hits / TRIALS)
print("premium", [round(x, 3) for x in out["premium_behind"]], flush=True)
json.dump(out, open(os.path.join(HERE, "multiway.json"), "w"), indent=1)
print("done", f"{time.time() - t0:.0f}s")
