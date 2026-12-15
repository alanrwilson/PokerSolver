"""Card, combo, and hand-class representations.

A card is an int 0..51: rank * 4 + suit, with ranks 2..A -> 0..12 and suits c, d, h, s -> 0..3.
A combo is a tuple (hi, lo) of two distinct cards with hi > lo.
"""

RANKS = "23456789TJQKA"
SUITS = "cdhs"


def parse_card(text):
    text = text.strip()
    if len(text) != 2 or text[0].upper() not in RANKS or text[1].lower() not in SUITS:
        raise ValueError(f"invalid card: {text!r}")
    return RANKS.index(text[0].upper()) * 4 + SUITS.index(text[1].lower())


def card_str(card):
    return RANKS[card >> 2] + SUITS[card & 3]


def parse_cards(text):
    """Parse a card list such as 'Ks7d2c', 'Ks 7d 2c' or 'Ks,7d,2c'."""
    compact = "".join(ch for ch in text if ch not in " ,;")
    if len(compact) % 2:
        raise ValueError(f"invalid card list: {text!r}")
    cards = [parse_card(compact[i:i + 2]) for i in range(0, len(compact), 2)]
    if len(set(cards)) != len(cards):
        raise ValueError(f"duplicate card in {text!r}")
    return cards


def parse_board(text):
    cards = parse_cards(text)
    if len(cards) not in (3, 4, 5):
        raise ValueError("board must have 3, 4 or 5 cards")
    return cards


def make_combo(a, b):
    if a == b:
        raise ValueError("combo needs two distinct cards")
    return (a, b) if a > b else (b, a)


def combo_str(combo):
    return card_str(combo[0]) + card_str(combo[1])


ALL_COMBOS = [(a, b) for a in range(52) for b in range(a)]


def hand_class(combo):
    """Return the 169-class label of a combo, e.g. 'AA', 'AKs', 'T9o'."""
    hi, lo = combo
    rh, rl = hi >> 2, lo >> 2
    if rh == rl:
        return RANKS[rh] * 2
    if rh < rl:
        rh, rl = rl, rh
    return RANKS[rh] + RANKS[rl] + ("s" if (hi & 3) == (lo & 3) else "o")


def grid_label(row, col):
    """13x13 grid: index 0 is the ace; pairs on the diagonal, suited above it, offsuit below."""
    hi, lo = RANKS[12 - min(row, col)], RANKS[12 - max(row, col)]
    if row == col:
        return hi + lo
    return hi + lo + ("s" if row < col else "o")


def grid_position(label):
    rh, rl = 12 - RANKS.index(label[0]), 12 - RANKS.index(label[1])
    if len(label) == 2 or label[2] == "s":
        return rh, rl
    return rl, rh


def class_combos(label):
    rh, rl = RANKS.index(label[0]), RANKS.index(label[1])
    kind = label[2] if len(label) == 3 else ("p" if rh == rl else "")
    combos = []
    for s1 in range(4):
        for s2 in range(4):
            a, b = rh * 4 + s1, rl * 4 + s2
            if a == b:
                continue
            if kind == "p" and s1 >= s2:
                continue
            if kind == "s" and s1 != s2:
                continue
            if kind == "o" and s1 == s2:
                continue
            combos.append(make_combo(a, b))
    return combos


GRID_LABELS = [[grid_label(r, c) for c in range(13)] for r in range(13)]
