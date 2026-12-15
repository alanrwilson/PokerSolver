"""Heads-up postflop betting tree.

Player 0 is out of position (acts first on every street), player 1 is in position.
Commitments are chips each player adds during the solve, on top of the starting pot.
"""

from dataclasses import dataclass, field

STREET_NAMES = {3: "flop", 4: "turn", 5: "river"}


@dataclass
class TreeConfig:
    pot: float
    stack: float
    bet_sizes: dict = field(default_factory=lambda: {"flop": [0.33, 0.75], "turn": [0.66], "river": [0.75]})
    raise_sizes: dict = field(default_factory=lambda: {"flop": [1.0], "turn": [1.0], "river": [1.0]})
    allin_threshold: float = 0.67  # a bet or raise this big a share of the remaining stack becomes all-in
    add_allin: bool = True
    max_raises: int = 3

    def to_dict(self):
        return dict(pot=self.pot, stack=self.stack, bet_sizes=self.bet_sizes, raise_sizes=self.raise_sizes,
                    allin_threshold=self.allin_threshold, add_allin=self.add_allin, max_raises=self.max_raises)

    @classmethod
    def from_dict(cls, data):
        return cls(**data)


class ActionNode:
    kind = "action"

    def __init__(self, nid, player, street, commits, pot):
        self.id, self.player, self.street, self.commits, self.pot = nid, player, street, commits, pot
        self.actions, self.children = [], []


class ChanceNode:
    kind = "chance"

    def __init__(self, nid, street, commits, pot, child=None):
        self.id, self.street, self.commits, self.pot, self.child = nid, street, commits, pot, child


class TerminalNode:
    kind = "terminal"

    def __init__(self, nid, street, commits, pot, folder=None):
        self.id, self.street, self.commits, self.pot, self.folder = nid, street, commits, pot, folder

    @property
    def is_fold(self):
        return self.folder is not None


def _fmt(x):
    return f"{x:.1f}".rstrip("0").rstrip(".")


def build_tree(cfg, board_len):
    counter = [0]
    stack, pot0 = cfg.stack, cfg.pot

    def nid():
        counter[0] += 1
        return counter[0] - 1

    def sizes(street, key):
        return getattr(cfg, key).get(STREET_NAMES[street], [])

    def end_street(street, c):
        pot = pot0 + c[0] + c[1]
        if street == 5:
            return TerminalNode(nid(), street, c, pot)
        node = ChanceNode(nid(), street + 1, c, pot)
        if max(c) >= stack - 1e-9:
            node.child = end_street(street + 1, c)
        else:
            node.child = action(street + 1, c, 0, 0)
        return node

    def action(street, c, actor, raises):
        opp = 1 - actor
        pot = pot0 + c[0] + c[1]
        node = ActionNode(nid(), actor, street, c, pot)
        to_call = c[opp] - c[actor]
        left = stack - c[actor]

        def add(label, child):
            node.actions.append(label)
            node.children.append(child)

        if to_call <= 1e-9:
            add("Check", action(street, c, 1, 0) if actor == 0 else end_street(street, c))
            amounts = []
            for f in sizes(street, "bet_sizes"):
                amt = round(f * pot, 2)
                if amt >= cfg.allin_threshold * left:
                    amt = left
                amounts.append(min(amt, left))
            if cfg.add_allin:
                amounts.append(left)
            for amt in sorted({a for a in amounts if a > 1e-9}):
                nc = list(c)
                nc[actor] += amt
                label = f"All-in {_fmt(amt)}" if amt >= left - 1e-9 else f"Bet {_fmt(amt)} ({amt / pot:.0%})"
                add(label, action(street, tuple(nc), opp, 0))
        else:
            add("Fold", TerminalNode(nid(), street, c, pot, folder=actor))
            nc = list(c)
            nc[actor] += min(to_call, left)
            add(f"Call {_fmt(min(to_call, left))}", end_street(street, tuple(nc)))
            opp_left = stack - c[opp]
            if raises < cfg.max_raises and left > to_call + 1e-9 and opp_left > 1e-9:
                targets = []
                for f in sizes(street, "raise_sizes"):
                    target = round(c[opp] + f * (pot + to_call), 2)
                    if target - c[actor] >= cfg.allin_threshold * left:
                        target = stack
                    targets.append(min(target, stack))
                if cfg.add_allin:
                    targets.append(stack)
                for target in sorted({t for t in targets if t > c[opp] + 1e-9}):
                    nc = list(c)
                    nc[actor] = target
                    label = f"All-in {_fmt(target - c[actor])}" if target >= stack - 1e-9 else f"Raise to {_fmt(target)}"
                    add(label, action(street, tuple(nc), opp, raises + 1))
        return node

    root = action(board_len, (0.0, 0.0), 0, 0)
    return root, counter[0]


def count_action_nodes(root, board_len):
    """Count action nodes and actions per player, multiplied by the runouts they are solved for."""
    runouts = {board_len: 1}
    for s in range(board_len + 1, 6):
        runouts[s] = runouts[s - 1] * (52 - (s - 1))
    totals = {"nodes": 0, "actions": [0, 0]}

    def walk(node):
        if node.kind == "action":
            mult = runouts[node.street]
            totals["nodes"] += mult
            totals["actions"][node.player] += mult * len(node.actions)
            for child in node.children:
                walk(child)
        elif node.kind == "chance":
            walk(node.child)

    walk(root)
    return totals
