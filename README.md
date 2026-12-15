# pokersolver

A heads-up No-Limit Hold'em solver in Python, with a Tkinter GUI and a command-line tool.
It computes approximate Nash-equilibrium strategies for flop, turn, and river spots using
vectorized **Discounted CFR** (Brown & Sandholm, 2019), and solves preflop ranges with a simplified
model of play after the flop.

This is an original implementation of public game-theory methods. It contains no code or data from
any other solver.

## Requirements

- Python 3.10+
- numpy (`pip install numpy`); tkinter ships with the standard Windows/macOS Python installers
- Optional: numba (`pip install numba`, or `pip install -e .[fast]`) compiles the inner loops for
  about 8x faster flop solves. Without it the solver uses its numpy code. Both reach the
  same exploitability and EVs; hands that are indifferent between actions can settle on different mixes.
- pytest to run the tests

## Quick start

```powershell
python run_gui.pyw                                   # GUI (or double-click run_gui.pyw)
python -m pokersolver solve examples/river.json      # CLI solve
python -m pokersolver solve examples/turn.json --save turn.solve --json root.json
python -m pokersolver equity --board Ks7d2cTh --hero "TT-77,KQ" --villain "AA-88,AK" --per-combo
python -m pytest
```

`pip install -e .` adds `pokersolver` and `pokersolver-gui` commands.

`python run_gui.pyw --spot spot.json` opens the GUI with a spot already loaded. The holdemdatabase project
uses this for its **Send to Solver** button: the spot can carry a `players` entry with each side's name and
known hole cards, which the GUI shows under the board; after solving it selects that hand.

## Features

**Solver**
- Ranges with per-combo weights; card removal (blockers) handled exactly
- Betting tree: bet sizes per street (% pot), raise sizes per street (% of pot after calling),
  all-in option, all-in threshold, max raises per street
- All runouts of a street are solved in one batch of numpy operations; flop solves split the turn
  cards across worker threads, and numba-compiled kernels handle showdowns and regret updates
- Exploitability (best-response distance, % of pot) tracked while solving; stops at a target
- Per-combo strategy, EV, and all-in equity at any node, including after specific turn/river cards
- Save/load solves (`.solve`) and spots (`.json`)

**Preflop** (GUI: **Preflop…** button)
- 6-max opener vs one defender (players in between fold), heads-up SB (button) vs BB, or push/fold only
- Stack, antes, open size, 3-bet sizes in and out of position, 4-bet size, max raises, limping, all-in
- Play after the flop is not solved: a called pot is shared by equity, adjusted for realization
  (out of position and weak hands realize less: base + slope x (equity - 50%)); an all-in that is called
  goes to showdown. Heads-up 10bb push/fold reproduces the known equilibrium (SB shoves ~58%, BB calls ~37%)
- Solved over the 169 hand classes with exact card removal between the two hands, using a precomputed
  equity table (`pokersolver/data/preflop_equity.npz`, rebuild with `python -m pokersolver.preflop_equity`)
- Browse each decision on the 13x13 grid, copy any range as range text, and send the ranges, pot and
  stack of a called pot to the postflop solver

**GUI**
- 13x13 grid that switches between strategy (action mix per hand class), EV, equity, and range weight,
  for either player
- Board strip showing the flop, turn and river: click a street to jump to it, click a turn or river
  card to change it; the action history is grouped by street
- Click action buttons (with overall frequencies) to walk the tree; deal turn/river cards from a card grid
- Tree tab listing every betting line with how often each action is taken
- Combo table sorted by EV, filtered by clicking a grid cell; export to CSV
- Range editor: paint hand classes with a weight, or select the top X% of hands (Chen-formula ordering)
- Range-vs-range equity calculator; tree size and memory check before solving

## Range syntax

`AA, AKs, AKo, AK` hand classes · `QQ+`, `ATs+` upward · `22-55`, `A2s-A5s` spans ·
`AhKh` single combo · `token:0.5` weight (values above 1 are read as %). Later tokens override earlier ones.

## Conventions

- Player 0 (OOP) acts first on every street; player 1 is IP. Stacks are effective stacks at the start of the spot.
- **EV** is net chips relative to the start of the solve: winning the hand earns the starting pot plus
  the opponent's bets. OOP EV + IP EV = starting pot.
- **Exploitability** is the average amount a perfect counter-strategy would gain against each player,
  as a % of the starting pot. Below about 0.5% is a good solve for practical use.

## Performance

Measured on a 12-thread laptop CPU. Flop solves split the turn cards across worker threads
(`Solver.threads`, default 8 with numba and 4 without; set it to 1 to solve on one core).

| Spot (example) | numba installed | numpy only |
| --- | --- | --- |
| River, 65 vs 104 combos, 2 sizes + raise (`examples/river.json`) | under 0.1 s to 0.2% | 0.2 s |
| Turn, 55 vs 90 combos, 1 size per street (`examples/turn.json`) | 7 s to 0.1% | 26 s |
| Flop, 54 vs 74 combos, 1 size per street, no raises (`examples/flop.json`) | 31 s to 0.45% | about 4 min |
| Flop, 185 vs 257 combos, 2 flop sizes, raises, all-in (`examples/flop_wide.json`) | 15 min to 0.9% | about 2 h (43 s per iteration) |

Wider ranges, more sizes and more raises grow the tree quickly and can use several GB of memory. Use
**Check tree** in the GUI to see tree size and memory before solving. Compiled C++ solvers that also
use suit isomorphism are still much faster.

## Limits

- Heads-up only: no multiway pots. Preflop solves one opener against one defender, so 6-max opening
  ranges ignore the players still to act behind the defender, and squeezes are not modelled
- Preflop values play after the flop with an equity-realization formula, not by solving it
- No suit-isomorphism compression yet
- `.solve` files use pickle: only open files you created yourself

## Layout

```
pokersolver/
  cards.py       card/combo/hand-class representation
  evaluator.py   5-7 card hand evaluator
  ranges.py      range parsing/formatting, top-X% selection
  tree.py        betting tree builder
  solver.py      Discounted CFR, best response, EV/equity, save/load
  preflop.py     preflop game tree and solver over the 169 hand classes
  preflop_equity.py  169x169 preflop equity table (data/preflop_equity.npz) and its generator
  spot.py        spot config + summaries shared by CLI and GUI
  cli.py         command-line interface
  gui/           Tkinter app and range editor
tests/           evaluator, ranges, brute-force showdown checks, known-equilibrium and convergence tests
examples/        river.json, turn.json
```
