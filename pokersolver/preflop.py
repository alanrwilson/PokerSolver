"""Heads-up preflop solver over the 169 hand classes (Discounted CFR, as in solver.py).

Two players: the opener (first to act preflop) and a defender acting after them; in a 6-max game everyone
else has folded, so their blinds and the antes are dead money. Play after the flop is not solved: a pot
that is called before anyone is all-in is shared by equity with realization (the player out of position
realizes less of their equity than the one in position), and an all-in that is called goes to showdown
on raw equity. Card removal between the two hands is exact: each pair of classes is weighted by the
number of combo pairs that share no card.

Amounts are in big blinds. Values are net chips relative to the start of the hand, counting only
the blinds each player posts (antes are sunk), so the two players' values add up to the dead money.
"""

from dataclasses import asdict, dataclass

import numpy as np

from . import preflop_equity
from .preflop_equity import CLASSES, COMBO_COUNTS
from .ranges import _fmt

POSITIONS_6MAX = ["UTG", "HJ", "CO", "BTN", "SB", "BB"]  # preflop order
POSTFLOP_ORDER = ["SB", "BB", "UTG", "HJ", "CO", "BTN"]  # first to act after the flop is out of position
BLINDS = {"SB": 0.5, "BB": 1.0}
PLAYER = ("opener", "defender")

DCFR_ALPHA, DCFR_BETA, DCFR_GAMMA = 1.5, 0.0, 2.0


@dataclass
class PreflopConfig:
    format: str = "6max"          # "6max": opener vs defender, others folded; "hu": SB (the button) vs BB
    opener: str = "BTN"
    defender: str = "BB"
    stack: float = 100.0          # effective stack in big blinds, blinds included
    ante: float = 0.0             # per player at the table
    open_size: float = 2.5        # first raise, raise-to in big blinds
    threebet_ip: float = 3.0      # later raises: raise-to as a multiple of the bet faced
    threebet_oop: float = 4.0
    fourbet: float = 2.3          # 4-bets and above
    max_raises: int = 3           # sized raises including the open; after that only all-in
    add_allin: bool = True
    allin_threshold: float = 0.67  # a raise putting in this share of the stack becomes all-in
    limp: bool = False            # the opener may call the big blind instead of raising
    push_fold: bool = False       # all-in or fold only
    realize_ip: float = 1.0       # equity realization after a called pot, in position
    realize_oop: float = 0.85     # and out of position
    realize_slope: float = 0.8    # stronger hands realize more: + slope x (equity - 50%)

    def to_dict(self):
        return asdict(self)

    def seats(self):
        """(opener position, defender position, number of players dealt in)."""
        if self.format == "hu":
            return "SB", "BB", 2
        if self.opener not in POSITIONS_6MAX or self.defender not in POSITIONS_6MAX:
            raise ValueError("positions must be among " + ", ".join(POSITIONS_6MAX))
        if POSITIONS_6MAX.index(self.opener) >= POSITIONS_6MAX.index(self.defender):
            raise ValueError("the defender must act after the opener preflop")
        return self.opener, self.defender, 6

    def ip_player(self):
        """0 if the opener is in position after the flop, else 1."""
        opener, defender, _ = self.seats()
        if self.format == "hu":
            return 0  # heads-up the small blind is the button
        return 0 if POSTFLOP_ORDER.index(opener) > POSTFLOP_ORDER.index(defender) else 1


class Node:
    def __init__(self, kind, commits, player=None, folder=None):
        self.kind, self.commits, self.player, self.folder = kind, commits, player, folder
        self.actions, self.children = [], []
        self.id = None


def _fmt_bb(x):
    return f"{x:.1f}".rstrip("0").rstrip(".")


def build_tree(cfg):
    """Betting tree; terminals are 'fold', 'flop' (called, play continues postflop) or 'showdown' (all-in)."""
    opener, defender, _ = cfg.seats()
    stack = cfg.stack
    ip = cfg.ip_player()

    def raise_to(player, bet, raises, first_in):
        if first_in:
            target = cfg.open_size
        else:
            mult = (cfg.threebet_ip if player == ip else cfg.threebet_oop) if raises <= 1 else cfg.fourbet
            target = bet * mult
        if target >= cfg.allin_threshold * stack:
            target = stack
        return min(target, stack)

    def raise_label(target, raises, first_in):
        if target >= stack - 1e-9:
            return f"All-in {_fmt_bb(stack)}"
        if first_in:
            return f"Raise {_fmt_bb(target)}"
        return {0: "Raise to", 1: "3-bet to", 2: "4-bet to"}.get(raises, f"{raises + 2}-bet to") + f" {_fmt_bb(target)}"

    def decision(player, c, raises, first_in, closes):
        """player to act with commits c; `closes`: a call ends the betting (the other player has acted)."""
        node = Node("action", c, player=player)
        opp = 1 - player
        bet = max(c[0], c[1], 1.0)  # the big blind is the price to enter even when the BB has folded
        to_call = bet - c[player]

        def add(label, child):
            node.actions.append(label)
            node.children.append(child)

        if to_call > 1e-9:
            add("Fold", Node("fold", c, folder=player))
        nc = list(c)
        nc[player] = min(bet, stack)
        called = tuple(nc)
        if to_call > 1e-9:
            if closes:
                add(f"Call {_fmt_bb(min(bet, stack))}",
                    Node("showdown" if called[player] >= stack - 1e-9 else "flop", called))
            elif cfg.limp:  # the opener calls the big blind; the defender acts next
                add("Limp", decision(opp, called, raises, False, True))
        else:
            add("Check", Node("flop", c) if closes else decision(opp, c, raises, False, True))
        if c[opp] >= stack - 1e-9 or c[player] >= stack - 1e-9:
            return node  # facing all-in: fold or call only
        targets = []
        if not cfg.push_fold and raises < cfg.max_raises:
            targets.append(raise_to(player, bet, raises, first_in))
        if cfg.add_allin or cfg.push_fold:
            targets.append(stack)
        for target in sorted({t for t in targets if t > bet + 1e-9}):
            nc = list(c)
            nc[player] = target
            add(raise_label(target, raises, first_in), decision(opp, tuple(nc), raises + 1, False, True))
        return node

    c0 = BLINDS.get(opener, 0.0) if cfg.format == "6max" else 0.5
    c1 = BLINDS.get(defender, 0.0) if cfg.format == "6max" else 1.0
    root = decision(0, (c0, c1), 0, True, False)
    count = [0]

    def number(node):
        node.id = count[0]
        count[0] += 1
        for child in node.children:
            number(child)
    number(root)
    return root, count[0]


def dead_money(cfg):
    """Chips in the pot that neither player can win back: antes and the blinds of players who folded."""
    opener, defender, n = cfg.seats()
    if cfg.format == "hu":
        return 2 * cfg.ante
    return n * cfg.ante + sum(v for pos, v in BLINDS.items() if pos not in (opener, defender))


class PreflopSolver:
    def __init__(self, cfg):
        self.cfg = cfg
        self.root, self.node_count = build_tree(cfg)
        self.dead = dead_money(cfg)
        self.ip = cfg.ip_player()
        equity, pairs = preflop_equity.load()
        # Both tables are indexed [my class, their class] whichever seat I am in (pairs is symmetric and
        # equity[b, a] = 1 - equity[a, b]), so the same arrays serve both players.
        self.pairs = [pairs, pairs]
        self.equity = [equity, equity]
        self.pair_total = float(pairs.sum())
        self.store = {}
        self.locks = {}  # node id -> (actions, 169) strategy fixed by the user (node locking)
        self.iterations = 0
        self.history = []  # (iteration, exploitability in big blinds per hand)
        self._terminals = {}
        self._prepare(self.root)

    # ---------- payoffs ----------
    def _share(self, p):
        """(169, 169) share of a called pot that player p (holding the row class) wins after the flop.

        Each player realizes base + slope x (equity - 0.5) of their equity: in position more than out of
        position, and strong hands more than weak ones (a weak hand often gives up before showdown). The two
        realized equities are scaled to add up to the pot."""
        cfg = self.cfg
        e = self.equity[p]
        base = (cfg.realize_ip, cfg.realize_oop) if p == self.ip else (cfg.realize_oop, cfg.realize_ip)
        mine = e * np.clip(base[0] + cfg.realize_slope * (e - 0.5), 0.05, None)
        theirs = (1 - e) * np.clip(base[1] + cfg.realize_slope * (0.5 - e), 0.05, None)
        den = mine + theirs
        return np.where(den > 0, mine / np.where(den > 0, den, 1), 0.5)

    def _prepare(self, node):
        if node.kind == "action":
            self.store[node.id] = [np.zeros((len(node.actions), 169)), np.zeros((len(node.actions), 169))]
            for child in node.children:
                self._prepare(child)
            return
        pot = node.commits[0] + node.commits[1] + self.dead
        weighted = []
        for p in (0, 1):
            if node.kind == "fold":
                u = np.full((169, 169), -node.commits[p] if node.folder == p else pot - node.commits[p])
            elif node.kind == "showdown":
                u = self.equity[p] * pot - node.commits[p]
            else:
                u = self._share(p) * pot - node.commits[p]
            weighted.append(self.pairs[p] * u)  # summed against the opponent's reach gives counterfactual values
        self._terminals[node.id] = weighted

    # ---------- CFR ----------
    @staticmethod
    def _regret_match(regrets):
        positive = np.maximum(regrets, 0)
        norm = positive.sum(0)
        return np.where(norm > 0, positive / np.where(norm > 0, norm, 1), 1.0 / len(regrets))

    # ---------- node locking ----------
    def lock(self, path, strategy):
        """Fix the strategy at the decision reached by `path` to (actions, 169) action weights per hand class;
        each class's weights are scaled to add up to 1. The rest of the game is solved around it."""
        node, _ = self.walk(path)
        if node.kind != "action":
            raise ValueError("only a decision can be locked")
        strategy = np.asarray(strategy, dtype=np.float64)
        if strategy.shape != (len(node.actions), 169) or (strategy < 0).any():
            raise ValueError("a locked strategy needs a non-negative weight per action and hand class")
        total = strategy.sum(0)
        if (total <= 0).any():
            raise ValueError("every hand class needs some weight on at least one action")
        self.locks[node.id] = strategy / total

    def node_at(self, path):
        return self.walk(path)[0]

    def average_strategy(self, node):
        if node.id in self.locks:
            return self.locks[node.id]
        sums = self.store[node.id][1]
        total = sums.sum(0)
        return np.where(total > 0, sums / np.where(total > 0, total, 1), 1.0 / len(node.actions))

    def _traverse(self, node, p, reach, t, mode):
        """Counterfactual values (169,) for player p. mode: 'train', 'br' or 'ev'."""
        if node.kind != "action":
            return self._terminals[node.id][p] @ reach[1 - p]
        regrets, sums = self.store[node.id]
        locked = node.id in self.locks
        sigma = self.locks[node.id] if locked else             self._regret_match(regrets) if mode == "train" else self.average_strategy(node)
        q = node.player
        if q == p:
            values = np.stack([self._traverse(child, p, [reach[0] * sigma[a], reach[1]] if q == 0
                                              else [reach[0], reach[1] * sigma[a]], t, mode)
                               for a, child in enumerate(node.children)])
            if mode == "br" and not locked:  # a locked decision cannot deviate, even in a best response
                return values.max(0)
            node_value = (sigma * values).sum(0)
            if mode == "train" and not locked:
                ta, tb = t ** DCFR_ALPHA, t ** DCFR_BETA
                regrets *= np.where(regrets > 0, ta / (ta + 1), tb / (tb + 1))
                regrets += values - node_value
                sums *= (t / (t + 1)) ** DCFR_GAMMA
                sums += sigma * reach[p]
            return node_value
        total = 0
        for a, child in enumerate(node.children):
            child_reach = list(reach)
            child_reach[q] = reach[q] * sigma[a]
            total = total + self._traverse(child, p, child_reach, t, mode)
        return total

    def _root_values(self, mode):
        ones = [np.ones(169), np.ones(169)]
        return [float(self._traverse(self.root, p, ones, 0, mode).sum() / self.pair_total) for p in (0, 1)]

    def exploitability(self):
        """Average gain of a best response against each player, in big blinds per hand. Locked decisions
        keep their strategy in the best response, so this measures how far the rest is from solved."""
        br = self._root_values("br")
        return max(0.0, (br[0] + br[1] - self.dead) / 2)

    def solve(self, iterations=2000, target=0.005, check_every=100, callback=None, stop=None):
        expl = None
        for i in range(iterations):
            t = self.iterations + 1
            for p in (0, 1):
                self._traverse(self.root, p, [np.ones(169), np.ones(169)], t, "train")
            self.iterations = t
            last = i == iterations - 1 or (stop is not None and stop.is_set())
            checked = t % check_every == 0 or last
            if checked:
                expl = self.exploitability()
                self.history.append((t, expl))
            if callback:
                callback(t, expl if checked else None)
            if last or (checked and target is not None and expl <= target):
                break
        return expl

    # ---------- inspection ----------
    def walk(self, path):
        """(node, reach) after following action indexes; reach[p] is the share of each class still in."""
        node, reach = self.root, [np.ones(169), np.ones(169)]
        for a in path:
            if node.kind != "action":
                raise ValueError("cannot step past the end of the betting")
            reach[node.player] = reach[node.player] * self.average_strategy(node)[a]
            node = node.children[a]
        return node, reach

    def node_report(self, path):
        node, reach = self.walk(path)
        report = {"node": node, "reach": reach, "path": list(path)}
        # Each class's weight against what the opponent still holds (combos and card removal included)
        report["weight"] = [reach[p] * (self.pairs[p] @ reach[1 - p]) for p in (0, 1)]
        ev = []
        for p in (0, 1):
            opp_mass = self.pairs[p] @ reach[1 - p]
            values = self._traverse(node, p, reach, 0, "ev")
            ev.append(np.where(opp_mass > 0, values / np.where(opp_mass > 0, opp_mass, 1), np.nan))
        report["ev"] = ev
        if node.kind == "action":
            # What each action is worth to each hand of the player acting (bb, against the opponent's range
            # here and both players' strategies further down)
            q = node.player
            opp_mass = self.pairs[q] @ reach[1 - q]
            safe = np.where(opp_mass > 0, opp_mass, 1)
            report["action_ev"] = np.stack([
                np.where(opp_mass > 0, self._traverse(child, q, reach, 0, "ev") / safe, np.nan)
                for child in node.children])
            report["strategy"] = self.average_strategy(node)
            w = report["weight"][node.player]
            total = w.sum()
            report["frequencies"] = (report["strategy"] * w).sum(1) / total if total > 0 else \
                np.zeros(len(node.actions))
        return report

    def line_stats(self, path):
        """At the decision reached by `path`: how often each action is taken (weighted by the hands that
        get there and card removal), and the share of all the acting player's hands that take each line."""
        node, reach = self.walk(path)
        q = node.player
        strat = self.average_strategy(node)
        w = reach[q] * (self.pairs[q] @ reach[1 - q])
        total = w.sum()
        freqs = (strat * w).sum(1) / total if total > 0 else np.zeros(len(node.actions))
        return freqs, [range_share(reach[q] * strat[a]) for a in range(len(node.actions))]

    def describe_path(self, path):
        names = self.names()
        node, parts = self.root, []
        for a in path:
            parts.append(f"{names[node.player]} {node.actions[a]}")
            node = node.children[a]
        return ", ".join(parts) if parts else "start of the hand"

    def names(self):
        opener, defender, _ = self.cfg.seats()
        return (opener, defender) if self.cfg.format == "6max" else ("SB", "BB")

    def flop_spot(self, path):
        """Postflop spot after a called pot: ranges as OOP / IP, pot and stack, for the postflop solver."""
        node, reach = self.walk(path)
        if node.kind != "flop":
            raise ValueError("the line does not end with a called pot")
        oop = 1 - self.ip
        return {"oop_range": range_text(reach[oop]), "ip_range": range_text(reach[self.ip]),
                "pot": round(node.commits[0] + node.commits[1] + self.dead, 2),
                "stack": round(self.cfg.stack - node.commits[0], 2),
                "oop_name": self.names()[oop], "ip_name": self.names()[self.ip]}


def range_text(weights, floor=0.005):
    """Class weights (169,) -> 'AA,AKs:0.5,...' in grid order; weights under `floor` are dropped."""
    parts = []
    for label, w in zip(CLASSES, weights):
        if w >= floor:
            parts.append(_fmt(label, 1.0 if w > 0.995 else round(float(w), 3)))
    return ",".join(parts)


def range_share(weights):
    """Share of all 1326 combos the class weights (169,) cover."""
    return float((np.asarray(weights) * COMBO_COUNTS).sum() / 1326)
