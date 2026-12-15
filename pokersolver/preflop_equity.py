"""Preflop equity of every hand class against every other.

The 169 classes are numbered in grid order (row by row of GRID_LABELS). For each pair of classes the table
holds the equity of the first against the second, averaged over every pair of combos that share no card and
every five-card board (ties count half), and the number of such combo pairs. Equities come from Monte Carlo
sampling with a compiled evaluator; the table ships as data/preflop_equity.npz and is rebuilt with
`python -m pokersolver.preflop_equity` (needs numba).
"""

import os
import sys
import time

import numpy as np

from .cards import GRID_LABELS, class_combos

CLASSES = [label for row in GRID_LABELS for label in row]
CLASS_INDEX = {label: i for i, label in enumerate(CLASSES)}
CLASS_COMBOS = [class_combos(label) for label in CLASSES]
COMBO_COUNTS = np.array([len(c) for c in CLASS_COMBOS], dtype=np.float64)
TABLE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "preflop_equity.npz")

_table = None


def pair_counts():
    """(169, 169) number of combo pairs, one from each class, that share no card."""
    counts = np.zeros((169, 169))
    for i, ci in enumerate(CLASS_COMBOS):
        for j, cj in enumerate(CLASS_COMBOS):
            counts[i, j] = sum(1 for a in ci for b in cj if not set(a) & set(b))
    return counts


def load():
    """(equity, pairs): equity[i, j] of class i against class j, and compatible combo pairs."""
    global _table
    if _table is None:
        if not os.path.exists(TABLE_PATH):
            raise FileNotFoundError(f"preflop equity table missing: {TABLE_PATH}. "
                                    "Build it with 'python -m pokersolver.preflop_equity'.")
        data = np.load(TABLE_PATH)
        _table = data["equity"].astype(np.float64), data["pairs"].astype(np.float64)
    return _table


# ---------------- table generation (numba) ----------------
def _kernels():
    from numba import njit, prange

    @njit(cache=True)
    def straight_high(mask):
        ext = (mask << 1) | ((mask >> 12) & 1)  # bit 0 is the ace played low
        for top in range(13, 3, -1):
            if (ext >> (top - 4)) & 0x1F == 0x1F:
                return top - 1
        return -1

    @njit(cache=True)
    def top_ranks(mask, n, ex1, ex2):
        """Pack the n highest ranks in mask (skipping ex1, ex2) as 4-bit fields, highest first."""
        out, got = 0, 0
        for r in range(12, -1, -1):
            if (mask >> r) & 1 and r != ex1 and r != ex2:
                out = (out << 4) | r
                got += 1
                if got == n:
                    break
        return out << (4 * (5 - got))

    @njit(cache=True)
    def eval7(cards):
        """Same ordering as evaluator.evaluate: category << 20, then ranks in 4-bit fields."""
        counts = np.zeros(13, np.int64)
        suits = np.zeros(4, np.int64)
        mask = 0
        for c in cards:
            r = c >> 2
            counts[r] += 1
            suits[c & 3] |= 1 << r
            mask |= 1 << r
        flush = 0
        for s in range(4):
            sm = suits[s]
            n = 0
            for r in range(13):
                n += (sm >> r) & 1
            if n >= 5:
                high = straight_high(sm)
                if high >= 0:
                    return (8 << 20) | (high << 16)
                flush = sm
        quad, trip1, trip2, pair1, pair2 = -1, -1, -1, -1, -1
        for r in range(12, -1, -1):
            n = counts[r]
            if n == 4:
                quad = r
            elif n == 3:
                if trip1 < 0:
                    trip1 = r
                elif trip2 < 0:
                    trip2 = r
            elif n == 2:
                if pair1 < 0:
                    pair1 = r
                elif pair2 < 0:
                    pair2 = r
        if quad >= 0:
            return (7 << 20) | (quad << 16) | (top_ranks(mask, 1, quad, -1) >> 4)
        if trip1 >= 0 and (trip2 >= 0 or pair1 >= 0):
            second = max(trip2, pair1)
            return (6 << 20) | (trip1 << 16) | (second << 12)
        if flush:
            return (5 << 20) | top_ranks(flush, 5, -1, -1)
        high = straight_high(mask)
        if high >= 0:
            return (4 << 20) | (high << 16)
        if trip1 >= 0:
            return (3 << 20) | (trip1 << 16) | (top_ranks(mask, 2, trip1, -1) >> 4)
        if pair2 >= 0:
            return (2 << 20) | (pair1 << 16) | (pair2 << 12) | (top_ranks(mask, 1, pair1, pair2) >> 8)
        if pair1 >= 0:
            return (1 << 20) | (pair1 << 16) | (top_ranks(mask, 3, pair1, -1) >> 4)
        return top_ranks(mask, 5, -1, -1)

    @njit(parallel=True, cache=True)
    def equities(pairs_i, pairs_j, combos, starts, sizes, samples, seed):
        """Monte Carlo equity of class pairs_i[k] against pairs_j[k]."""
        out = np.empty(len(pairs_i))
        for k in prange(len(pairs_i)):
            np.random.seed(seed + k)
            ci, cj = pairs_i[k], pairs_j[k]
            hand = np.empty(7, np.int64)
            other = np.empty(7, np.int64)
            used = np.zeros(52, np.bool_)
            total = 0.0
            n = 0
            while n < samples:
                a = combos[starts[ci] + np.random.randint(sizes[ci])]
                b = combos[starts[cj] + np.random.randint(sizes[cj])]
                if a[0] == b[0] or a[0] == b[1] or a[1] == b[0] or a[1] == b[1]:
                    continue  # uniform over compatible combo pairs: resample conflicting ones
                used[:] = False
                used[a[0]] = used[a[1]] = used[b[0]] = used[b[1]] = True
                hand[0], hand[1], other[0], other[1] = a[0], a[1], b[0], b[1]
                m = 0
                while m < 5:
                    c = np.random.randint(52)
                    if not used[c]:
                        used[c] = True
                        hand[2 + m] = other[2 + m] = c
                        m += 1
                s1, s2 = eval7(hand), eval7(other)
                total += 1.0 if s1 > s2 else 0.5 if s1 == s2 else 0.0
                n += 1
            out[k] = total / samples
        return out

    return eval7, equities


def build(samples=200_000, seed=1, path=TABLE_PATH):
    """Compute and save the table. About a minute with numba on a 12-thread CPU at 200k samples per pair."""
    _, equities = _kernels()
    flat = [c for combos in CLASS_COMBOS for c in combos]
    combos = np.array(flat, dtype=np.int64)
    sizes = np.array([len(c) for c in CLASS_COMBOS], dtype=np.int64)
    starts = np.concatenate([[0], np.cumsum(sizes)[:-1]]).astype(np.int64)
    pairs = pair_counts()
    ii, jj = np.triu_indices(169)  # i <= j; the lower half is 1 - the upper
    start = time.perf_counter()
    eq_upper = equities(ii.astype(np.int64), jj.astype(np.int64), combos, starts, sizes, samples, seed)
    equity = np.full((169, 169), 0.5)
    equity[ii, jj] = eq_upper
    equity[jj, ii] = 1 - eq_upper
    np.fill_diagonal(equity, 0.5)  # a class against itself is symmetric
    os.makedirs(os.path.dirname(path), exist_ok=True)
    np.savez_compressed(path, equity=equity.astype(np.float32), pairs=pairs.astype(np.int16),
                        samples=samples, seed=seed)
    return time.perf_counter() - start


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 200_000
    print(f"Building the preflop equity table with {n} samples per class pair…")
    print(f"Done in {build(n):.0f}s: {TABLE_PATH}")
