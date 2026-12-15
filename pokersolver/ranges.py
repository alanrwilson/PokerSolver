"""Range text parsing and formatting.

Syntax (comma or space separated, later tokens override earlier ones):
  AA  AKs  AKo  AK        hand classes (AK means both suited and offsuit)
  QQ+  ATs+  KTo+  A9+    pairs upward, or the second card upward
  22-55  A2s-A5s          inclusive spans
  AhKh                    a single combo
  token:0.5               weight from 0 to 1 (values above 1 are percentages)
"""

import re

from .cards import RANKS, GRID_LABELS, class_combos, combo_str, hand_class, make_combo, parse_card

_COMBO_RE = re.compile(r"^[2-9TJQKA][cdhs][2-9TJQKA][cdhs]$", re.I)
_CLASS_RE = re.compile(r"^([2-9TJQKA])([2-9TJQKA])([so]?)$", re.I)


def _norm_class(token):
    m = _CLASS_RE.match(token)
    if not m:
        raise ValueError(f"invalid hand: {token!r}")
    a, b, kind = m.group(1).upper(), m.group(2).upper(), m.group(3).lower()
    if RANKS.index(a) < RANKS.index(b):
        a, b = b, a
    if a == b:
        if kind:
            raise ValueError(f"pairs cannot be suited or offsuit: {token!r}")
        return a, b, ""
    return a, b, kind


def _labels(a, b, kind):
    if a == b:
        return [a + b]
    return [a + b + k for k in ((kind,) if kind else ("s", "o"))]


def _expand(token):
    if _COMBO_RE.match(token):
        return [make_combo(parse_card(token[:2]), parse_card(token[2:]))]
    labels = []
    if "-" in token:
        left, right = token.split("-", 1)
        a1, b1, k1 = _norm_class(left)
        a2, b2, k2 = _norm_class(right)
        if k1 != k2:
            raise ValueError(f"span ends differ in suitedness: {token!r}")
        if a1 == b1 and a2 == b2:
            lo, hi = sorted((RANKS.index(a1), RANKS.index(a2)))
            for r in range(lo, hi + 1):
                labels += _labels(RANKS[r], RANKS[r], "")
        elif a1 == a2:
            lo, hi = sorted((RANKS.index(b1), RANKS.index(b2)))
            for r in range(lo, hi + 1):
                labels += _labels(a1, RANKS[r], k1)
        else:
            raise ValueError(f"span must share the first card or be pairs: {token!r}")
    elif token.endswith("+"):
        a, b, kind = _norm_class(token[:-1])
        if a == b:
            for r in range(RANKS.index(a), 13):
                labels += _labels(RANKS[r], RANKS[r], "")
        else:
            for r in range(RANKS.index(b), RANKS.index(a)):
                labels += _labels(a, RANKS[r], kind)
    else:
        labels = _labels(*_norm_class(token))
    return [combo for label in labels for combo in class_combos(label)]


def parse_range(text):
    """Return {combo: weight} for a range string. Zero weights remove combos."""
    weights = {}
    for raw in re.split(r"[,\s]+", text.strip()):
        if not raw:
            continue
        token, weight = raw, 1.0
        if ":" in raw:
            token, w = raw.split(":", 1)
            weight = float(w)
            if weight > 1:
                weight /= 100.0
            if not 0 <= weight <= 1:
                raise ValueError(f"weight out of range in {raw!r}")
        for combo in _expand(token):
            if weight > 0:
                weights[combo] = weight
            else:
                weights.pop(combo, None)
    return weights


def _fmt(label, weight):
    return label if abs(weight - 1) < 1e-9 else f"{label}:{weight:.3g}"


def format_range(weights):
    """Format {combo: weight} compactly by hand class, in grid order."""
    parts = []
    for row in GRID_LABELS:
        for label in row:
            combos = class_combos(label)
            present = [weights.get(c, 0.0) for c in combos]
            if not any(present):
                continue
            if all(abs(w - present[0]) < 1e-9 for w in present):
                parts.append(_fmt(label, present[0]))
            else:
                parts += [_fmt(combo_str(c), w) for c, w in zip(combos, present) if w > 0]
    return ",".join(parts)


def class_weights(weights):
    """Average weight per hand class: {label: weight 0..1}."""
    out = {}
    for row in GRID_LABELS:
        for label in row:
            combos = class_combos(label)
            out[label] = sum(weights.get(c, 0.0) for c in combos) / len(combos)
    return out


def chen_score(label):
    """Bill Chen's preflop heuristic, used to order hands for 'top X%' selection."""
    points = {"A": 10, "K": 8, "Q": 7, "J": 6}
    a, b = label[0], label[1]
    ra, rb = RANKS.index(a), RANKS.index(b)
    score = points.get(a, (ra + 2) / 2)
    if a == b:
        return max(5.0, score * 2)
    if label.endswith("s"):
        score += 2
    gap = ra - rb - 1
    score -= {0: 0, 1: 1, 2: 2, 3: 4}.get(gap, 5)
    if gap <= 1 and ra < RANKS.index("Q"):
        score += 1
    return score


def top_percent(percent):
    """Range string holding the strongest classes covering about `percent` of all combos."""
    labels = sorted((l for row in GRID_LABELS for l in row),
                    key=lambda l: (chen_score(l), RANKS.index(l[0]), RANKS.index(l[1])),
                    reverse=True)
    target, total, chosen = 1326 * percent / 100.0, 0, []
    for label in labels:
        if total >= target - 1e-9:
            break
        chosen.append(label)
        total += len(class_combos(label))
    return ",".join(chosen)


__all__ = ["parse_range", "format_range", "class_weights", "top_percent", "chen_score", "hand_class"]
