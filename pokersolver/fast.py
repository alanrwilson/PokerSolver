"""Optional compiled kernels (numba). The solver falls back to its numpy code when numba is not installed."""

import numpy as np

try:
    from numba import njit
except ImportError:  # pragma: no cover - exercised only without numba
    njit = None

AVAILABLE = njit is not None


def _win_tie(s_opp, opp_order, s_me, me_order, reach, oc1, oc2, mc1, mc2, same_idx, same_ok):
    """Reach-weighted opponent mass each of my combos beats, ties and does not conflict with, per board.

    One sweep per board: my combos and the opponent's are both visited in strength order, keeping running
    totals of opponent reach below (and at or below) my strength, overall and per card. Subtracting the
    per-card totals for my two cards removes opponent combos that share a card with mine; a combo identical
    to mine holds both cards, so it is subtracted twice and added back once.
    """
    k, n_me = s_me.shape
    n_opp = s_opp.shape[1]
    win = np.empty((k, n_me))
    tie = np.empty((k, n_me))
    compat = np.empty((k, n_me))
    lt_card = np.empty(52)
    le_card = np.empty(52)
    all_card = np.empty(52)
    for b in range(k):
        lt_card[:] = 0.0
        le_card[:] = 0.0
        all_card[:] = 0.0
        total = 0.0
        for j in range(n_opp):
            r = reach[b, j]
            total += r
            all_card[oc1[j]] += r
            all_card[oc2[j]] += r
        lt = 0.0
        le = 0.0
        i_lt = 0
        i_le = 0
        for ii in range(n_me):
            i = me_order[b, ii]
            s = s_me[b, i]
            while i_lt < n_opp and s_opp[b, opp_order[b, i_lt]] < s:
                j = opp_order[b, i_lt]
                r = reach[b, j]
                lt += r
                lt_card[oc1[j]] += r
                lt_card[oc2[j]] += r
                i_lt += 1
            while i_le < n_opp and s_opp[b, opp_order[b, i_le]] <= s:
                j = opp_order[b, i_le]
                r = reach[b, j]
                le += r
                le_card[oc1[j]] += r
                le_card[oc2[j]] += r
                i_le += 1
            a = mc1[i]
            c = mc2[i]
            same = reach[b, same_idx[i]] * same_ok[i]
            w = lt - lt_card[a] - lt_card[c]
            win[b, i] = w
            tie[b, i] = le - le_card[a] - le_card[c] + same - w
            compat[b, i] = total - all_card[a] - all_card[c] + same
    return win, tie, compat


def _compat(reach, oc1, oc2, mc1, mc2, same_idx, same_ok):
    """Opponent reach over combos sharing no card with each of my combos, per board."""
    k, n_opp = reach.shape
    n_me = mc1.shape[0]
    out = np.empty((k, n_me))
    per_card = np.empty(52)
    for b in range(k):
        per_card[:] = 0.0
        total = 0.0
        for j in range(n_opp):
            r = reach[b, j]
            total += r
            per_card[oc1[j]] += r
            per_card[oc2[j]] += r
        for i in range(n_me):
            out[b, i] = total - per_card[mc1[i]] - per_card[mc2[i]] + reach[b, same_idx[i]] * same_ok[i]
    return out


def _regret_match(regrets):
    """Current strategy (actions, boards, combos): positive regrets normalised, uniform when none are positive."""
    n_act, k, n = regrets.shape
    sigma = np.empty((n_act, k, n))
    for b in range(k):
        for i in range(n):
            total = 0.0
            for a in range(n_act):
                r = regrets[a, b, i]
                if r > 0:
                    total += r
            for a in range(n_act):
                if total > 0:
                    r = regrets[a, b, i]
                    sigma[a, b, i] = r / total if r > 0 else 0.0
                else:
                    sigma[a, b, i] = 1.0 / n_act
    return sigma


def _update(regrets, sums, values, sigma, reach, pos_scale, neg_scale, sum_scale):
    """DCFR update in place: discount regrets by sign, add this iteration's regrets, discount and add to the
    strategy sums. Returns the node value (boards, combos)."""
    n_act, k, n = regrets.shape
    node_value = np.empty((k, n))
    for b in range(k):
        for i in range(n):
            v = 0.0
            for a in range(n_act):
                v += sigma[a, b, i] * values[a, b, i]
            node_value[b, i] = v
            for a in range(n_act):
                r = regrets[a, b, i]
                r = r * (pos_scale if r > 0 else neg_scale) + (values[a, b, i] - v)
                # Halving untouched negative regrets reaches float32 subnormals, which are very slow to compute with.
                regrets[a, b, i] = 0.0 if abs(r) < 1e-30 else r
                sums[a, b, i] = sums[a, b, i] * sum_scale + sigma[a, b, i] * reach[b, i]
    return node_value


def _deal(reach, free, cards):
    """Reach after dealing each card: (boards * cards, combos), zero for combos holding the dealt card."""
    k, m = cards.shape
    n = reach.shape[1]
    out = np.empty((k * m, n))
    for b in range(k):
        for j in range(m):
            row = free[cards[b, j]]
            for i in range(n):
                out[b * m + j, i] = reach[b, i] * row[i]
    return out


def _collect(values, free, cards, divisor):
    """Average child values over the dealt cards, skipping cards each combo holds: (boards, combos)."""
    k, m = cards.shape
    n = values.shape[1]
    out = np.zeros((k, n))
    for b in range(k):
        for j in range(m):
            row = free[cards[b, j]]
            for i in range(n):
                out[b, i] += values[b * m + j, i] * row[i]
        for i in range(n):
            out[b, i] /= divisor
    return out


if AVAILABLE:
    # nogil lets the solver's worker threads run these at the same time; cache keeps the compiled code on disk.
    win_tie, compat, regret_match, update, deal, collect = (
        njit(nogil=True, cache=True)(f) for f in (_win_tie, _compat, _regret_match, _update, _deal, _collect))
else:
    win_tie = compat = regret_match = update = deal = collect = None
