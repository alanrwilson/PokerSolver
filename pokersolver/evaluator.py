"""Best-hand evaluation for 5 to 7 cards. Higher scores are stronger hands."""

HIGH_CARD, PAIR, TWO_PAIR, TRIPS, STRAIGHT, FLUSH, FULL_HOUSE, QUADS, STRAIGHT_FLUSH = range(9)
CATEGORY_NAMES = ["High card", "Pair", "Two pair", "Trips", "Straight", "Flush",
                  "Full house", "Quads", "Straight flush"]


def _straight_high(mask):
    """Rank of the top card of the best straight in a 13-bit rank mask, or -1."""
    ext = (mask << 1) | ((mask >> 12) & 1)  # bit 0 is the ace played low
    for top in range(13, 3, -1):
        if (ext >> (top - 4)) & 0x1F == 0x1F:
            return top - 1
    return -1


def _score(category, ranks):
    value = category << 20
    for i, r in enumerate(ranks):
        value |= r << (16 - 4 * i)
    return value


def _top(mask, n, exclude=()):
    out = []
    for r in range(12, -1, -1):
        if mask >> r & 1 and r not in exclude:
            out.append(r)
            if len(out) == n:
                break
    return out


def evaluate(cards):
    counts = [0] * 13
    suit_masks = [0, 0, 0, 0]
    mask = 0
    for c in cards:
        r = c >> 2
        counts[r] += 1
        suit_masks[c & 3] |= 1 << r
        mask |= 1 << r

    flush = 0
    for sm in suit_masks:
        if sm.bit_count() >= 5:
            high = _straight_high(sm)
            if high >= 0:
                return _score(STRAIGHT_FLUSH, [high])
            flush = sm
            break

    quads, trips, pairs = [], [], []
    for r in range(12, -1, -1):
        n = counts[r]
        if n == 4:
            quads.append(r)
        elif n == 3:
            trips.append(r)
        elif n == 2:
            pairs.append(r)

    if quads:
        return _score(QUADS, [quads[0]] + _top(mask, 1, quads))
    if trips and (len(trips) > 1 or pairs):
        second = max(trips[1] if len(trips) > 1 else -1, pairs[0] if pairs else -1)
        return _score(FULL_HOUSE, [trips[0], second])
    if flush:
        return _score(FLUSH, _top(flush, 5))
    high = _straight_high(mask)
    if high >= 0:
        return _score(STRAIGHT, [high])
    if trips:
        return _score(TRIPS, [trips[0]] + _top(mask, 2, trips))
    if len(pairs) >= 2:
        top_two = pairs[:2]
        return _score(TWO_PAIR, top_two + _top(mask, 1, top_two))
    if pairs:
        return _score(PAIR, pairs[:1] + _top(mask, 3, pairs[:1]))
    return _score(HIGH_CARD, _top(mask, 5))


def category(score):
    return CATEGORY_NAMES[score >> 20]
