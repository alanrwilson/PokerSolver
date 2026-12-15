"""Vectorized Discounted CFR (Brown & Sandholm, 2019) for heads-up postflop spots.

Each player holds a list of combos. All runouts of a street are processed together: the boards
reachable after k dealt cards form "level" k, and every action node at that level keeps regret and
strategy-sum arrays shaped (actions, boards, combos). One pass over the betting tree therefore
updates every combo on every runout at once.

Values are counterfactual and in net chips relative to the start of the solve: the winner of a hand
gains the starting pot plus the loser's commitments, so the two players' values sum to the pot.
"""

import os
import pickle
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from . import fast
from .cards import card_str, combo_str
from .evaluator import evaluate
from .tree import STREET_NAMES as STREET, TreeConfig, build_tree, count_action_nodes

PLAYER = ("OOP", "IP")

DCFR_ALPHA, DCFR_BETA, DCFR_GAMMA = 1.5, 0.0, 2.0
_ROW_SHIFT = 1 << 25  # larger than any evaluator score + 1


class _PassTrace:
    """What one training pass did at each node, merged across worker threads, for the solve log."""

    def __init__(self, solver, trav, all_streets):
        self.solver, self.trav = solver, trav
        self.max_street = 5 if all_streets else solver.base_len
        self.lock = threading.Lock()
        self.stats = {}

    def wants(self, node):
        street = node.street - 1 if node.kind == "chance" else node.street  # a deal belongs to the street before
        return street <= self.max_street

    def add(self, node, **values):
        with self.lock:
            stats = self.stats.setdefault(node.id, {})
            for key, value in values.items():
                stats[key] = stats[key] + value if key in stats else value

    def render(self):
        lines = []

        def walk(node, label, depth):
            st = self.stats.get(node.id)
            if st is None:
                return
            pad = "    " + "  " * depth
            took = f"{st['seconds'] * 1000:.0f} ms"
            if node.kind == "chance":
                blocks = f" in {st['blocks']} thread blocks" if st["blocks"] > st["calls"] else ""
                lines.append(f"{pad}{label}deal the {STREET[node.street]}: {st['boards']} board(s) -> "
                             f"{st['dealt']} boards{blocks}  [{took}]")
                walk(node.child, "", depth + 1)
            elif node.kind == "terminal":
                what = f"{PLAYER[node.folder]} folds, fixed payoff" if node.is_fold else "showdown, hand strengths compared"
                lines.append(f"{pad}{label}{what} on {st['boards']} boards  [{took}]")
            else:
                lines.append(f"{pad}{label}{self._describe(node, st)}  [{st['boards']} boards, {took}]")
                for action, child in zip(node.actions, node.children):
                    walk(child, f"{PLAYER[node.player]} {action.split(' (')[0]} > ", depth + 1)

        walk(self.solver.root, "", 0)
        return lines

    @staticmethod
    def _describe(node, st):
        names = [a.split(" (")[0] for a in node.actions]
        who = PLAYER[node.player]
        if st["w"] <= 0:
            return f"{who} decision: unreached this pass (no hand pairs get here under the current strategies)"
        freq = st["freq"] / st["w"]
        if "value" not in st:
            return f"{who} plays its current strategy: " + ", ".join(f"{n} {f:.1%}" for n, f in zip(names, freq))
        value, after = st["value"] / st["w"], st["after"] / st["w"]
        node_value = float((freq * value).sum())
        return (f"{who} updates: value per hand " + ", ".join(f"{n} {v:+.3f}" for n, v in zip(names, value))
                + f" (node {node_value:+.3f}); regret this pass "
                + ", ".join(f"{n} {v - node_value:+.3f}" for n, v in zip(names, value))
                + "; strategy " + ", ".join(f"{n} {a:.1%}->{b:.1%}" for n, a, b in zip(names, freq, after)))


class Hands:
    def __init__(self, weights, board):
        blocked = set(board)
        combos = sorted(c for c, w in weights.items() if w > 0 and c[0] not in blocked and c[1] not in blocked)
        if not combos:
            raise ValueError("range is empty after removing combos that conflict with the board")
        self.combos = combos
        self.index = {c: i for i, c in enumerate(combos)}
        self.c1 = np.array([c[0] for c in combos], dtype=np.int64)
        self.c2 = np.array([c[1] for c in combos], dtype=np.int64)
        self.weights = np.array([weights[c] for c in combos], dtype=np.float64)
        self.labels = [combo_str(c) for c in combos]
        n = len(combos)
        self.free = np.ones((52, n))  # free[card] is 0 for combos holding that card
        self.free[self.c1, np.arange(n)] = 0.0
        self.free[self.c2, np.arange(n)] = 0.0
        self.card_onehot = 1.0 - self.free.T  # (combos, 52)
        # holders[card] lists combos holding the card, padded with n (a dummy zero-weight slot)
        groups = [np.nonzero(self.free[c] == 0)[0] for c in range(52)]
        width = max(1, max(len(g) for g in groups))
        self.holders = np.full((52, width), n, dtype=np.int64)
        for c, g in enumerate(groups):
            self.holders[c, :len(g)] = g

    def __len__(self):
        return len(self.combos)


class Level:
    """All boards reachable after a fixed number of dealt cards, in (parent, card) order."""

    def __init__(self, boards, parent=None, card=None):
        self.boards = boards
        self.parent, self.card = parent, card
        self.child_pos = None

    def __len__(self):
        return len(self.boards)


class Solver:
    def __init__(self, board, ranges, cfg):
        self.board = tuple(board)
        self.base_len = len(self.board)
        self.ranges = [dict(r) for r in ranges]
        self.cfg = cfg
        self.pot0 = float(cfg.pot)
        self.hands = [Hands(ranges[0], self.board), Hands(ranges[1], self.board)]
        self.root, self.node_count = build_tree(cfg, self.base_len)
        self.levels = [Level([self.board])]
        for _ in range(5 - self.base_len):
            self._add_level()
        self.store = {}
        # Worker threads for flop runouts; 1 solves on the calling thread. Measured on a 12-thread CPU: with numpy,
        # 4 threads were fastest (more were memory-bound); with the compiled kernels, 8 were fastest on wide spots.
        self.threads = min(8 if fast.AVAILABLE else 4, os.cpu_count() or 1)
        self._pool = None
        self.iterations = 0
        self.history = []  # (iteration, exploitability % of pot)
        self._sd = {}
        self._trace = None  # a _PassTrace while a logged training pass runs
        self._strengths = None
        self._order = None
        self.use_numba = fast.AVAILABLE  # compiled showdowns; False uses the numpy implementation
        self._same = []
        for p in (0, 1):
            other = self.hands[1 - p].index
            same = np.array([other.get(c, -1) for c in self.hands[p].combos])
            self._same.append((np.maximum(same, 0), (same >= 0).astype(np.float64)))
        root_reach = self._root_reach()
        self._pair_total = float((root_reach[0] * self._compat(0, root_reach[1])).sum())
        if self._pair_total <= 0:
            raise ValueError("the two ranges have no compatible combo pairs")

    def _add_level(self):
        parent_level = self.levels[-1]
        boards, parent, card = [], [], []
        child_pos = np.full((len(parent_level), 52), -1, dtype=np.int64)
        for i, b in enumerate(parent_level.boards):
            used = set(b)
            for c in range(52):
                if c not in used:
                    child_pos[i, c] = len(boards)
                    boards.append(b + (c,))
                    parent.append(i)
                    card.append(c)
        parent_level.child_pos = child_pos
        self.levels.append(Level(boards, np.array(parent), np.array(card)))

    def level_of(self, node):
        return node.street - self.base_len

    # ---------- sizing ----------
    def memory_estimate(self):
        """Bytes for regret and strategy-sum arrays (float32) plus river showdown tables."""
        counts = count_action_nodes(self.root, self.base_len)
        strategy = sum(counts["actions"][p] * len(self.hands[p]) for p in (0, 1)) * 4 * 2
        river = len(self.levels[-1]) * (len(self.hands[0]) + len(self.hands[1]))
        return strategy + river * (8 + 2 * 7 * 8)

    # ---------- showdown machinery ----------
    def _river_strengths(self):
        """Per-player (boards, combos) int64 scores at the river level, shifted so blocked combos are 0."""
        if self._strengths is None:
            level = self.levels[-1]
            out = [np.zeros((len(level), len(h)), dtype=np.int64) for h in self.hands]
            seen = {}
            union = sorted(set(self.hands[0].combos) | set(self.hands[1].combos))
            for r, board in enumerate(level.boards):
                key = tuple(sorted(board))
                scores = seen.get(key)
                if scores is None:
                    used = set(board)
                    scores = seen[key] = {c: evaluate(key + c) + 1 for c in union
                                          if c[0] not in used and c[1] not in used}
                for p, hands in enumerate(self.hands):
                    out[p][r] = [scores.get(c, 0) for c in hands.combos]
            self._strengths = out
        return self._strengths

    def _sd_prep(self, trav):
        """Sorting tables for showdowns at the river level, cached per traverser."""
        cached = self._sd.get(trav)
        if cached is not None:
            return cached
        strengths = self._river_strengths()
        s_opp, s_me = strengths[1 - trav], strengths[trav]
        opp, me = self.hands[1 - trav], self.hands[trav]
        k, n_opp = s_opp.shape
        rows = np.arange(k)[:, None]
        order = np.argsort(s_opp, axis=1, kind="stable")
        flat = (s_opp[rows, order] + rows * _ROW_SHIFT).ravel()
        query = s_me + rows * _ROW_SHIFT
        lo = (np.searchsorted(flat, query, "left") - rows * n_opp).astype(np.intp)
        hi = (np.searchsorted(flat, query, "right") - rows * n_opp).astype(np.intp)

        # Per card: opponent combos holding it, sorted by strength, and where each of my combos lands.
        width = opp.holders.shape[1]
        padded = np.concatenate([s_opp, np.full((k, 1), _ROW_SHIFT - 1)], axis=1)
        held = padded[:, opp.holders]  # (boards, 52, width)
        held_order = np.argsort(held, axis=2, kind="stable")
        held_idx = opp.holders[np.arange(52)[:, None], held_order]  # (boards, 52, width)
        slot = rows[:, :, None] * 52 + np.arange(52)[None, :, None]
        flat_held = (np.take_along_axis(held, held_order, axis=2) + slot * _ROW_SHIFT).ravel()
        tables = {"order": order.astype(np.intp), "lo": lo, "hi": hi, "held_idx": held_idx.astype(np.intp)}
        for name, cards in (("a", me.c1), ("b", me.c2)):
            base = (rows * 52 + cards[None, :]) * _ROW_SHIFT
            start = (rows * 52 + cards[None, :]) * width
            tables[f"{name}_lo"] = (np.searchsorted(flat_held, s_me + base, "left") - start).astype(np.intp)
            tables[f"{name}_hi"] = (np.searchsorted(flat_held, s_me + base, "right") - start).astype(np.intp)
        self._sd[trav] = tables
        return tables

    def _strength_order(self):
        """Per-player (boards, combos) combo indexes sorted by river strength, for the compiled showdown."""
        if self._order is None:
            self._order = [np.argsort(s, axis=1, kind="stable") for s in self._river_strengths()]
        return self._order

    def _prepare_showdowns(self, trav):
        """Build the cached showdown tables before worker threads need them."""
        if self.use_numba:
            self._strength_order()
        else:
            self._sd_prep(trav)

    def _compat(self, trav, opp_reach):
        """Opponent reach over combos sharing no card with each of trav's combos; arrays are (boards, combos)."""
        opp, me = self.hands[1 - trav], self.hands[trav]
        same_idx, same_ok = self._same[trav]
        if self.use_numba:
            return fast.compat(opp_reach, opp.c1, opp.c2, me.c1, me.c2, same_idx, same_ok)
        per_card = opp_reach @ opp.card_onehot
        return (opp_reach.sum(1, keepdims=True) - per_card[:, me.c1] - per_card[:, me.c2]
                + opp_reach[:, same_idx] * same_ok)

    def _win_tie(self, trav, sel, opp_reach):
        """Reach-weighted opponent mass that trav's combos beat and tie, per river board in `sel`."""
        if self.use_numba:
            strengths, order = self._river_strengths(), self._strength_order()
            rows = slice(None) if sel is None else sel
            me, opp = self.hands[trav], self.hands[1 - trav]
            same_idx, same_ok = self._same[trav]
            return fast.win_tie(strengths[1 - trav][rows], order[1 - trav][rows], strengths[trav][rows],
                                order[trav][rows], opp_reach, opp.c1, opp.c2, me.c1, me.c2, same_idx, same_ok)
        t = self._sd_prep(trav)
        if sel is not None:
            t = {name: table[sel] for name, table in t.items()}
        k, n_opp = opp_reach.shape
        width = t["held_idx"].shape[2]
        r = np.arange(k)[:, None]
        # All gathers below use flat indexes into raveled arrays, which is far faster than nd fancy indexing.
        sorted_w = np.take(opp_reach, t["order"] + r * n_opp)
        cum = np.zeros((k, n_opp + 1))
        np.cumsum(sorted_w, axis=1, out=cum[:, 1:])
        padded = np.zeros((k, n_opp + 1))
        padded[:, :n_opp] = opp_reach
        held_w = np.take(padded, t["held_idx"] + r[:, :, None] * (n_opp + 1))  # (boards, 52, width)
        held_cum = np.zeros((k, 52, width + 1))
        np.cumsum(held_w, axis=2, out=held_cum[:, :, 1:])
        cum_at = lambda idx: np.take(cum, idx + r * (n_opp + 1))
        held_at = lambda base, idx: np.take(held_cum, base + idx)
        me = self.hands[trav]
        board_off = r * (52 * (width + 1))  # offset of (card, slot 0) in the raveled (boards, 52, width + 1) table
        base_a, base_b = me.c1 * (width + 1) + board_off, me.c2 * (width + 1) + board_off
        below = cum_at(t["lo"]) - held_at(base_a, t["a_lo"]) - held_at(base_b, t["b_lo"])
        above = (cum[:, -1:] - cum_at(t["hi"])) \
            - (held_at(base_a, width) - held_at(base_a, t["a_hi"])) \
            - (held_at(base_b, width) - held_at(base_b, t["b_hi"]))
        compat = self._compat(trav, opp_reach)
        return below, compat - below - above, compat

    # ---------- tree traversal ----------
    def _expand(self, level_idx, sel):
        """Child selection and dealt cards (rows, cards) for a chance step from `level_idx`."""
        level, child = self.levels[level_idx], self.levels[level_idx + 1]
        m = 52 - len(level.boards[0])
        if sel is None:
            return None, child.card.reshape(len(level), m)
        if isinstance(sel, slice):
            # Children are stored parent by parent, m per parent, so a block of parents maps to a block of children.
            child_sel = slice(sel.start * m, sel.stop * m)
            return child_sel, child.card[child_sel].reshape(sel.stop - sel.start, m)
        pos = level.child_pos[sel]
        child_sel = pos[pos >= 0].reshape(len(sel), m)
        return child_sel.ravel(), child.card[child_sel]

    def _executor(self):
        if self._pool is None:
            self._pool = ThreadPoolExecutor(self.threads, thread_name_prefix="pokersolver")
        return self._pool

    def _create_entries(self, node):
        """Allocate every action node's arrays up front so worker threads never race to create one."""
        if node.kind == "action":
            self._entry(node)
            for child in node.children:
                self._create_entries(child)
        elif node.kind == "chance":
            self._create_entries(node.child)

    def _entry(self, node):
        entry = self.store.get(node.id)
        if entry is None:
            shape = (len(node.actions), len(self.levels[self.level_of(node)]), len(self.hands[node.player]))
            entry = self.store[node.id] = [np.zeros(shape, np.float32), np.zeros(shape, np.float32)]
        return entry

    def average_strategy(self, node, sel=None):
        """(actions, boards, combos) average strategy for the boards in `sel` (all when None)."""
        entry = self.store.get(node.id)
        if sel is None:
            rows = len(self.levels[self.level_of(node)])
        else:
            rows = sel.stop - sel.start if isinstance(sel, slice) else len(sel)
        n_act = len(node.actions)
        if entry is None:
            return np.full((n_act, rows, len(self.hands[node.player])), 1.0 / n_act)
        sums = entry[1] if sel is None else entry[1][:, sel]
        total = sums.sum(0)
        return np.where(total > 0, sums / np.where(total > 0, total, 1), 1.0 / n_act)

    def _regret_match(self, regrets):
        if self.use_numba:
            return fast.regret_match(regrets)
        positive = np.maximum(regrets, 0)
        norm = positive.sum(0)
        return np.where(norm > 0, positive / np.where(norm > 0, norm, 1), 1.0 / len(regrets))

    def _traverse(self, node, sel, trav, reach, t, mode):
        """Counterfactual values (boards, combos) for trav. mode: 'train', 'br' (best response) or 'ev'."""
        trace = self._trace if mode == "train" else None
        if trace is None or not trace.wants(node):
            return self._traverse_node(node, sel, trav, reach, t, mode, None)
        start = time.perf_counter()
        value = self._traverse_node(node, sel, trav, reach, t, mode, trace)
        trace.add(node, calls=1, seconds=time.perf_counter() - start, boards=reach[trav].shape[0])
        return value

    def _trace_stats(self, node, sigma, reach, values=None):
        """Reach-weighted strategy (and, at trav's own decisions, action values) summed over boards and combos."""
        p = node.player
        w = reach[p] * self._compat(p, reach[1 - p])
        stats = {"w": float(w.sum()), "freq": (sigma * w).sum((1, 2))}
        if values is not None:  # counterfactual values already carry the opponent's reach
            stats["value"] = (values * reach[p]).sum((1, 2))
        return stats, w

    def _traverse_node(self, node, sel, trav, reach, t, mode, trace):
        opp = 1 - trav
        # Unreached subtrees have zero counterfactual value, but training must still visit them so the
        # traverser's strategy sums count every iteration there, not only those where the opponent arrives.
        if mode != "train" and not reach[opp].any():
            return np.zeros((reach[trav].shape[0], len(self.hands[trav])))
        c = node.commits
        if node.kind == "terminal":
            if node.is_fold:
                payoff = -c[trav] if node.folder == trav else self.pot0 + c[opp]
                return payoff * self._compat(trav, reach[opp])
            win, tie, compat = self._win_tie(trav, sel, reach[opp])
            return win * (self.pot0 + c[opp]) + tie * ((self.pot0 + c[0] + c[1]) / 2 - c[trav]) \
                - (compat - win - tie) * c[trav]
        if node.kind == "chance":
            level_idx = self.level_of(node) - 1
            child_sel, cards = self._expand(level_idx, sel)
            k, m = cards.shape
            if self.use_numba:
                child_reach = [fast.deal(reach[q], self.hands[q].free, cards) for q in (0, 1)]
            else:
                child_reach = [(reach[q][:, None, :] * self.hands[q].free[cards]).reshape(k * m, -1) for q in (0, 1)]
            blocks = 1
            if sel is None and self.threads > 1 and level_idx + 2 < len(self.levels):
                # Runouts are independent: give each thread a contiguous block of them. Blocks write to
                # disjoint rows of the regret and strategy arrays, and numpy releases the GIL while it works.
                # Only worth it when each block holds whole subtrees with another card to come (the flop's
                # turn card); for a single street of runouts the hand-off costs more than it saves.
                self._prepare_showdowns(trav)
                bounds = np.linspace(0, k * m, min(self.threads, k * m) + 1).astype(int)
                jobs = [self._executor().submit(self._traverse, node.child, slice(a, b), trav,
                                                [r[a:b] for r in child_reach], t, mode)
                        for a, b in zip(bounds[:-1], bounds[1:])]
                values = np.concatenate([job.result() for job in jobs])
                blocks = len(jobs)
            else:
                values = self._traverse(node.child, child_sel, trav, child_reach, t, mode)
            if trace is not None:
                trace.add(node, dealt=k * m, blocks=blocks)
            if self.use_numba:
                return fast.collect(values, self.hands[trav].free, cards, m - 4)
            values = values.reshape(k, m, -1)
            return (values * self.hands[trav].free[cards]).sum(1) / (m - 4)

        p = node.player
        if mode == "train":
            entry = self._entry(node)
            if sel is not None:  # a thread's block of runouts: slices are views, so updates land in place
                entry = [entry[0][:, sel], entry[1][:, sel]]
            sigma = self._regret_match(entry[0])
        else:
            sigma = self.average_strategy(node, sel)

        if p == trav:
            # Counterfactual values ignore trav's own reach, but the average strategy deeper down needs it.
            values = np.stack([
                self._traverse(ch, sel, trav, [reach[0] * sigma[a], reach[1]] if p == 0 else [reach[0], reach[1] * sigma[a]],
                               t, mode)
                for a, ch in enumerate(node.children)])
            if mode == "br":
                return values.max(0)
            if trace is not None:
                stats, w = self._trace_stats(node, sigma, reach, values)
            if mode == "train" and self.use_numba:
                ta, tb = t ** DCFR_ALPHA, t ** DCFR_BETA
                node_value = fast.update(entry[0], entry[1], values, sigma, reach[p], ta / (ta + 1), tb / (tb + 1),
                                         (t / (t + 1)) ** DCFR_GAMMA)
            else:
                node_value = (sigma * values).sum(0)
            if mode == "train" and not self.use_numba:
                ta, tb = t ** DCFR_ALPHA, t ** DCFR_BETA
                regrets = entry[0]
                regrets *= np.where(regrets > 0, ta / (ta + 1), tb / (tb + 1))
                regrets += values - node_value
                # Halving untouched negative regrets each iteration reaches float32 subnormals, which are
                # very slow to compute with; such values carry no strategic information.
                regrets[np.abs(regrets) < 1e-30] = 0
                entry[1] *= (t / (t + 1)) ** DCFR_GAMMA
                entry[1] += sigma * reach[p]
            if trace is not None:
                stats["after"] = (self._regret_match(entry[0]) * w).sum((1, 2))
                trace.add(node, **stats)
            return node_value

        if trace is not None:
            trace.add(node, **self._trace_stats(node, sigma, reach)[0])
        total = None
        for a, child in enumerate(node.children):
            child_reach = list(reach)
            child_reach[p] = reach[p] * sigma[a]
            v = self._traverse(child, sel, trav, child_reach, t, mode)
            total = v if total is None else total + v
        return total

    # ---------- solving ----------
    def _root_reach(self):
        return [self.hands[0].weights[None, :].copy(), self.hands[1].weights[None, :].copy()]

    def _range_value(self, player, cfv):
        return float((self.hands[player].weights * cfv[0]).sum() / self._pair_total)

    def _root_values(self, mode):
        return [self._range_value(p, self._traverse(self.root, None, p, self._root_reach(), 0, mode)) for p in (0, 1)]

    def root_ev(self):
        return self._root_values("ev")

    def exploitability(self):
        """Average gain of a best response against each player, as a percentage of the starting pot."""
        return self._exploitability_detail()[0]

    def _exploitability_detail(self):
        """(exploitability % of pot, [best-response value of OOP, of IP])."""
        br = self._root_values("br")
        return max(0.0, (br[0] + br[1] - self.pot0) / 2) / self.pot0 * 100, br

    def describe(self):
        """Lines describing the problem size, for the solve log."""
        counts = count_action_nodes(self.root, self.base_len)
        runouts = ", ".join(f"{STREET[self.base_len + k]} {len(lv)}" for k, lv in enumerate(self.levels))
        engine = "numba kernels" if self.use_numba else "numpy (install numba for ~8x speed)"
        return [
            f"Board {' '.join(card_str(c) for c in self.board)}; combos OOP {len(self.hands[0])}, IP {len(self.hands[1])}; "
            f"{self._pair_total:.0f} compatible pairs (weighted)",
            f"Tree: {self.node_count} nodes; {counts['nodes']} decision points counting every runout "
            f"(OOP {counts['actions'][0]} / IP {counts['actions'][1]} action slots)",
            f"Boards per street: {runouts}",
            f"Memory ~{self.memory_estimate() / 2 ** 20:.0f} MB; engine {engine}; {self.threads} threads",
            f"Discounted CFR: positive regrets x t^{DCFR_ALPHA:g}/(t^{DCFR_ALPHA:g}+1), negative regrets x "
            f"{0.5 if DCFR_BETA == 0 else 't^%g/(t^%g+1)' % (DCFR_BETA, DCFR_BETA)}, "
            f"strategy sums x (t/(t+1))^{DCFR_GAMMA:g}",
        ]

    def solve(self, iterations, target=None, check_every=25, callback=None, stop=None, log=None, trace=None):
        """Run up to `iterations` DCFR iterations. log(text), if given, receives a running commentary;
        trace ('first' street or 'all' streets) adds what each training pass did node by node."""
        expl = None
        log = log or (lambda text: None)
        start = time.perf_counter()
        log(f"Allocating regret and strategy arrays for {self.node_count} nodes…")
        self._create_entries(self.root)
        log(f"Allocated in {time.perf_counter() - start:.2f}s. Starting at iteration {self.iterations + 1}, "
            f"up to {iterations} iterations, exploitability check every {check_every}"
            + (f", stop at {target:g}% of pot" if target is not None else ""))
        if trace and log:
            log("Each traced pass: one player (the traverser) visits every action at its own decisions and "
                "updates its regrets there; the other player's decisions follow its current strategy. Values "
                "are chips per hand reaching the node; [boards, ms] counts every runout below, ms includes "
                "everything below the node (summed over threads). Tracing slows the solve a little and runs "
                "on the first iteration, every check, and at most once a second between.")
        last_line, last_trace, prev_expl, reason = 0.0, 0.0, None, "iteration limit reached"
        for i in range(iterations):
            t = self.iterations + 1
            traced = bool(trace and log) and (i == 0 or i == iterations - 1 or t % check_every == 0
                                              or time.perf_counter() - last_trace >= 1.0)
            passes = []
            for trav in (0, 1):
                if traced:
                    ta, tb = t ** DCFR_ALPHA, t ** DCFR_BETA
                    log(f"iter {t} pass {trav + 1}/2: {PLAYER[trav]} updates, {PLAYER[1 - trav]} held fixed; "
                        f"discounts: positive regrets x{ta / (ta + 1):.4f}, negative x{tb / (tb + 1):.3f}, "
                        f"strategy sums x{(t / (t + 1)) ** DCFR_GAMMA:.4f}")
                    self._trace = _PassTrace(self, trav, trace == "all")
                t0 = time.perf_counter()
                try:
                    self._traverse(self.root, None, trav, self._root_reach(), t, "train")
                finally:
                    pass_trace, self._trace = self._trace, None
                passes.append(time.perf_counter() - t0)
                if traced:
                    for line in pass_trace.render():
                        log(line)
                    last_trace = time.perf_counter()
            self.iterations = t
            now = time.perf_counter()
            stopped = stop is not None and stop.is_set()
            last = i == iterations - 1 or stopped
            checked = t % check_every == 0 or last
            if now - last_line >= 1.0 or checked:  # throttle: fast river iterations would flood the log
                log(f"iter {t:5d}: OOP pass {passes[0] * 1000:7.0f} ms, IP pass {passes[1] * 1000:7.0f} ms")
                last_line = now
            if checked:
                t0 = time.perf_counter()
                expl, br = self._exploitability_detail()
                self.history.append((t, expl))
                change = "" if prev_expl is None else f" ({expl - prev_expl:+.3f})"
                log(f"  check @ {t}: exploitability {expl:.3f}% of pot{change}; best response OOP {br[0]:.3f}, "
                    f"IP {br[1]:.3f} (sum {br[0] + br[1]:.3f} vs pot {self.pot0:g}); "
                    f"took {time.perf_counter() - t0:.2f}s")
                freqs = self.line_frequencies([])
                log("  root " + PLAYER[self.root.player] + ": " +
                    ", ".join(f"{a} {f:.1%}" for a, f in zip(self.root.actions, freqs)))
                prev_expl = expl
            if callback:
                callback(t, expl if checked else None)
            if stopped:
                reason = "stopped by user"
            elif checked and target is not None and expl <= target:
                reason = f"target {target:g}% reached"
            if last or reason != "iteration limit reached":
                break
        took = time.perf_counter() - start
        done = max(1, i + 1) if iterations else 0
        log(f"Finished ({reason}) after {self.iterations} iterations in {took:.1f}s"
            + (f", {took / done:.2f}s per iteration" if done else "")
            + (f"; exploitability {expl:.3f}% of pot" if expl is not None else ""))
        return expl

    # ---------- inspection ----------
    def walk(self, path):
        """Follow action indexes (at action nodes) and cards (at chance nodes).

        Returns (node, board, sel, reach) where sel selects the single board at the node's level."""
        node, sel, reach = self.root, np.array([0]), self._root_reach()
        for step in path:
            if node.kind == "action":
                sigma = self.average_strategy(node, sel)
                reach[node.player] = reach[node.player] * sigma[step]
                node = node.children[step]
            elif node.kind == "chance":
                level = self.levels[self.level_of(node) - 1]
                pos = level.child_pos[sel[0], step]
                if pos < 0:
                    raise ValueError("card already on the board")
                reach = [reach[q] * self.hands[q].free[step] for q in (0, 1)]
                sel = np.array([pos])
                node = node.child
            else:
                raise ValueError("cannot step past a terminal node")
        board = self.levels[self.level_of(node)].boards[sel[0]] if node.kind != "chance" \
            else self.levels[self.level_of(node) - 1].boards[sel[0]]
        return node, board, sel, reach

    def line_reach(self, actions):
        """Follow action indexes from the root, dealing every card at chance nodes instead of one.

        Returns (node, reach) with reach arrays shaped (boards, combos) over all runouts at the node's level."""
        node, reach, steps = self.root, self._root_reach(), iter(actions)
        while True:
            if node.kind == "chance":
                _, cards = self._expand(self.level_of(node) - 1, None)
                k, m = cards.shape
                reach = [(reach[q][:, None, :] * self.hands[q].free[cards]).reshape(k * m, -1) for q in (0, 1)]
                node = node.child
                continue
            a = next(steps, None)
            if a is None:
                return node, reach
            if node.kind != "action":
                raise ValueError("cannot step past a terminal node")
            reach[node.player] = reach[node.player] * self.average_strategy(node)[a]
            node = node.children[a]

    def line_frequencies(self, actions):
        """Overall frequency of each action at the decision reached by `actions`, averaged over all runouts."""
        node, reach = self.line_reach(actions)
        p = node.player
        w = reach[p] * self._compat(p, reach[1 - p])
        total = w.sum()
        if total <= 0:
            return np.zeros(len(node.actions))
        return (self.average_strategy(node) * w).sum((1, 2)) / total

    def _equity_sums(self, level_idx, sel, trav, opp_reach):
        if level_idx == len(self.levels) - 1:
            win, tie, compat = self._win_tie(trav, sel, opp_reach)
            return win + tie / 2, compat
        child_sel, cards = self._expand(level_idx, sel)
        k, m = cards.shape
        mine = self.hands[trav].free[cards]
        theirs = (opp_reach[:, None, :] * self.hands[1 - trav].free[cards]).reshape(k * m, -1)
        num, den = self._equity_sums(level_idx + 1, child_sel, trav, theirs)
        return (num.reshape(k, m, -1) * mine).sum(1), (den.reshape(k, m, -1) * mine).sum(1)

    def equity(self, level_idx, sel, trav, opp_reach):
        """Per-combo all-in equity (boards, combos) against the opponent's reach, over all runouts."""
        num, den = self._equity_sums(level_idx, sel, trav, opp_reach)
        return np.where(den > 0, num / np.where(den > 0, den, 1), np.nan)

    def node_report(self, path, with_equity=True):
        """Per-combo EV, equity, reach and (at action nodes) strategy at the node reached by `path`."""
        node, board, sel, reach = self.walk(path)
        level_idx = len(board) - self.base_len
        report = {"node": node, "board": board, "reach": [r[0] for r in reach], "ev": [], "equity": [], "compat": []}
        if node.kind == "chance":
            return report
        for p in (0, 1):
            compat = self._compat(p, reach[1 - p])[0] * self._blocked_mask(p, board)
            cfv = self._traverse(node, sel, p, reach, 0, "ev")[0]
            report["ev"].append(np.where(compat > 0, cfv / np.where(compat > 0, compat, 1), np.nan))
            report["compat"].append(compat)
            report["equity"].append(self.equity(level_idx, sel, p, reach[1 - p])[0] if with_equity else None)
        if node.kind == "action":
            report["strategy"] = self.average_strategy(node, sel)[:, 0]
        return report

    def _blocked_mask(self, player, board):
        mask = np.ones(len(self.hands[player]))
        for card in board[self.base_len:]:
            mask = mask * self.hands[player].free[card]
        return mask

    # ---------- persistence (only load files you saved yourself: pickle can run code) ----------
    def save(self, path):
        with open(path, "wb") as f:
            pickle.dump({"version": 2, "board": self.board, "ranges": self.ranges, "cfg": self.cfg.to_dict(),
                         "store": self.store, "iterations": self.iterations, "history": self.history}, f)

    @classmethod
    def load(cls, path):
        with open(path, "rb") as f:
            data = pickle.load(f)
        if data.get("version") != 2:
            raise ValueError("unsupported solve file version")
        solver = cls(data["board"], data["ranges"], TreeConfig.from_dict(data["cfg"]))
        solver.store, solver.iterations, solver.history = data["store"], data["iterations"], data["history"]
        return solver
