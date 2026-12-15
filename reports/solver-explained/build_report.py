"""Illustrated guide: how a poker solver works, step by step, built from data.json and the diagrams."""
import json
import os
import sys

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, PageBreak, Paragraph, SimpleDocTemplate

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "flop-study"))
from layout import MUTED, P, W, bullets, callout, figure, table  # noqa: E402

D = json.load(open(os.path.join(HERE, "data.json")))
RX = json.load(open(os.path.join(HERE, "regret_example.json")))
IMG = os.path.join(HERE, "img")
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "how-a-solver-works-illustrated.pdf")


def fig(name, caption, width=W):
    return figure(os.path.join(IMG, name + ".png"), caption, width)


def pc(x):
    return f"{x:.0%}"


R = D["river"]
SD = D["showdown"]
n_win = sum(d["result"] == "win" and not d["blocked"] for d in SD["opp"])
n_lose = sum(d["result"] == "lose" and not d["blocked"] for d in SD["opp"])
n_tie = sum(d["result"] == "tie" and not d["blocked"] for d in SD["opp"])
n_blk = sum(d["blocked"] for d in SD["opp"])
toy = D["toy"]["trajectory"][-1]
conv = {k: v[-1][1] for k, v in D["convergence"]["turn"]["curves"].items()}
names = list(RX["vals"])

story = [
    P("How a Poker Solver Works", "title"),
    P("An illustrated, step-by-step guide to what happens inside a solver like this project's, from the inputs you "
      "give it to the strategy it hands back. Each idea comes with a diagram, and most use real output from this "
      "solver.", "subtitle"),
    callout([
        "<b>The whole idea in five sentences</b>",
        "1. You describe a spot: the board, both players' ranges, the pot, the stacks and the bet sizes allowed.",
        "2. The solver writes out every way the hand could go as a tree of decisions and dealt cards.",
        "3. It starts with a random strategy, then plays every hand against every hand through that tree, over and over.",
        "4. After each pass, each hand asks at each decision \"what if I had done something else?\" and leans "
        "towards the actions it regrets not taking.",
        "5. The average of all those passes settles on a strategy neither player can improve: the equilibrium.",
    ]),

    P("1. What a solver is trying to find", "h1"),
    P("Poker is a game of hidden information: you know your cards, not your opponent's. So there is no single right "
      "play for a hand on its own. The right play depends on what you'd do with all your other hands, because "
      "that is what your opponent is up against. A solver therefore works with <b>whole ranges</b> at once."),
    P("Its target is a <b>Nash equilibrium</b>: a pair of strategies, one per player, where neither player can gain "
      "by changing theirs while the other keeps theirs. Play it and no opponent can beat you in the long run. "
      "That is why it's called <i>game theory optimal</i> (GTO). It doesn't try to exploit anyone; it just can't be "
      "exploited."),
    P("2. The big picture", "h1"),
    fig("d01_big_picture", "Figure 1. A solver in one picture. Step 1 happens once; step 2 repeats hundreds of times; "
        "the answer is the average of step 2's strategies."),
    P("The rest of this guide walks through each box in turn."),

    P("3. The inputs", "h1"),
    P("Ranges", "h2"),
    P("A range is the set of hands a player could hold here, usually drawn as a 13x13 grid. These are the ranges "
      "used in this project's studies: the big blind after calling a button open, and the button's opening range."),
    fig("d02_ranges", "Figure 2. The two ranges as hand grids. Each coloured square is a hand class; the solver "
        "splits it into individual combos (AhKh, AhKs, and so on), since suits matter for flushes and blockers.",
        width=W * 0.95),
    P("Each hand class becomes several combos: 6 for a pair, 4 for a suited hand and 12 for an offsuit hand. "
      "Combos that share a card with the board are removed. The solver tracks every combo separately, so a "
      "range of about 200 combos means about 200 rows of numbers at every decision."),
    P("The rest of the spot", "h2"),
    *bullets([
        "<b>Board:</b> the cards already dealt (3 for a flop, 4 for a turn, 5 for a river).",
        "<b>Pot and stacks:</b> how much is already in the middle and how much each player has left.",
        "<b>Bet sizes:</b> the menu of sizes each player may use on each street, for example 33% and 75% of the pot, "
        "a pot-sized raise and all-in. Real poker allows any size, but a solver needs a short list. This "
        "simplification is called <b>abstraction</b>, and it is the main way a solver's answer differs from "
        "perfect play.",
    ]),

    P("4. Step 1: build the game tree", "h1"),
    P("The solver writes out every possible sequence of actions as a tree. There are three kinds of point in it:"),
    fig("d03_tree", "Figure 3. One street of a game tree. Decisions branch into actions, chance points branch into "
        "every possible next card, and terminals are where the hand ends."),
    *bullets([
        "<b>Decision points</b> (orange for OOP, blue for IP): one branch per allowed action.",
        "<b>Chance points</b> (yellow): a card is dealt, with one branch for every card still in the deck.",
        "<b>Terminals</b> (grey): someone folds, or the river betting ends and the hands go to showdown.",
    ]),
    P("The chance points make the tree grow fast. From a flop there are 49 possible turn cards, and 48 river cards "
      "after each one:"),
    fig("d04_fanout", "Figure 4. How the boards multiply. The betting tree for the turn exists once per turn card, and "
        "the river's once per turn-and-river pair."),
    P("Every bet size you add multiplies the tree again. Here is the memory needed for the same flop spot as the "
      "betting menu grows:"),
    fig("d05_tree_size", "Figure 5. Size of the solver's tables for one flop spot under different betting menus "
        "(from this project's solver)."),
    P("That is why bet sizes are chosen carefully: each extra option makes the solve slower and hungrier for "
      "memory, often for very little change in the answer."),

    P("5. What the answer looks like", "h1"),
    P("Before looking at how the solver learns, it helps to see what it produces. At every decision point it gives, "
      "for every combo, a probability for each action. Here is a real river decision solved by this project:"),
    fig("d06_strategy_table", f"Figure 6. IP's strategy after OOP checks the river on Ks 7d 2c Th 4s "
        f"(pot {R['pot']}, stacks 40). Each bar is one hand class; the colours show how often it takes each action. "
        f"EV is in chips. Solved to {R['exploitability']:.2f}% of the pot."),
    *bullets([
        "<b>Strong hands bet</b>, mostly big: sets, AK and AA. They want to be called.",
        "<b>Medium hands check:</b> KJ, QQ, JJ and the small pairs. They win at showdown often enough but would only "
        "be called by better.",
        "<b>The weakest hands bluff:</b> QJs and 65s bet almost every time. They can't win at showdown, so betting "
        "is their only way to win the pot.",
        "<b>Some hands mix.</b> AQo checks about two times in three and bets the rest. A mixed strategy like this "
        "isn't indecision: it keeps the betting range balanced so the opponent can't simply fold or call against "
        "it.",
    ]),
    P("This shape, strong hands and bluffs betting while the middle checks, is called a <b>polarized</b> range. "
      "Nobody told the solver to do it; it found it."),

    P("6. Step 2: learning from regret", "h1"),
    P("The solver learns with an algorithm called <b>CFR</b> (counterfactual regret minimization). Its key idea is "
      "<b>regret</b>: after each pass through the tree, every hand at every decision compares what each action would "
      "have earned with what its current mixture of actions earned. Here is one update for one hand at one "
      "decision:"),
    fig("d07_regret_steps", "Figure 7. One regret update. The labels in panel 3 are this round's regrets; the bars are "
        "the running totals."),
    table([["Action", "Played", "Earned", "Regret this round", "Total before", "Total after", "New strategy"]] +
          [[a, pc(RX["strat"][a]), f"{RX['vals'][a]:.2f}", f"{RX['reg'][a]:+.2f}", f"{RX['cum_before'][a]:+.2f}",
            f"{RX['cum'][a]:+.2f}", pc(RX["new"][a])] for a in names],
          [W * 0.15, W * 0.12, W * 0.12, W * 0.16, W * 0.15, W * 0.14, W * 0.16]),
    *bullets([
        f"<b>Panel 2:</b> the current mixture earns {RX['avg']:.2f} on average (60% x 4 + 30% x 6 + 10% x 7.5).",
        "<b>Panel 3:</b> regret is each action's value minus that average. Betting big would have earned 2.55 more, "
        "so it gains 2.55 of regret. Checking earned 0.95 less, so its regret drops.",
        "<b>Panel 4</b> is <b>regret matching</b>: the new strategy plays each action in proportion to its positive "
        "regret total. Actions with zero or negative totals aren't played at all. If no action has positive regret, "
        "the hand plays every action equally.",
    ]),
    P("Repeat this at every decision, for every combo, on every board, and the whole strategy improves a little "
      "each time."),

    P("7. Why the answer is an average", "h1"),
    P("The strategy actually used in each pass doesn't settle down. It keeps over-correcting. The <b>average</b> of "
      "all the strategies used so far is what converges. Rock-paper-scissors shows this clearly. Two players "
      "start lopsided and update by regret matching:"),
    fig("d08_rps", "Figure 8. Rock-paper-scissors with regret matching. Left: each round's strategy keeps jumping "
        "between rock, paper and scissors. Right: the running average spirals in to the equilibrium of one third each."),
    P("Poker works the same way. The solver keeps a running total of how often each action was played (the "
      "<b>strategy totals</b>) alongside the regret totals, and the final answer comes from those."),

    P("8. One pass through the tree", "h1"),
    P("Each iteration is two sweeps through the tree, one down and one back up:"),
    fig("d09_down_up", "Figure 9. A simplified tree for one OOP hand. Left: reach probabilities multiply down the "
        "tree. Right: values are averaged back up using the same probabilities. Values are from OOP's side, in chips."),
    *bullets([
        "<b>Down: reach.</b> Starting from the top, each branch multiplies by the probability of the action taken. "
        "If OOP checks 60% and IP then bets 30%, that spot is reached 0.6 x 0.3 = 18% of the time. The solver tracks "
        "this for every combo of both players at once.",
        "<b>At the bottom: payoffs.</b> At a fold the pot goes to the other player. At showdown, the hand's value "
        "depends on how much of the opponent's range (weighted by reach) it beats (see section 9).",
        "<b>Up: values.</b> Each decision's value is the average of its children's values, weighted by its strategy: "
        "0.7 x 2.0 + 0.3 x (-1.0) = +1.1. Along the way every decision has each action's value and the "
        "strategy's average, which are exactly what the regret update in section 6 needs.",
    ]),
    P("Counterfactual value", "h2"),
    P("The \"counterfactual\" in CFR means that when a hand judges a decision, it ignores how likely <i>its own</i> "
      "earlier choices were to get there. It asks: <i>if I had played to reach this spot, what would each action be "
      "worth?</i> It still weights everything by how often the <i>opponent's</i> hands and the dealt cards lead "
      "there. This means a hand learns what to do in a spot even when its current strategy rarely goes there. "
      "The two players take turns: one pass updates OOP's regrets, the next updates IP's."),

    P("9. Showdown: every hand against every hand", "h1"),
    P("At a showdown terminal, each of my combos needs its value against the opponent's whole range. The solver "
      "sorts the opponent's combos by strength and, for each of mine, adds up the reach of the hands it beats and the "
      "hands that beat it:"),
    fig("d10_showdown", f"Figure 10. My KcJc on Ks 7d 2c Th 4s against IP's range, sorted from weakest to strongest. "
        f"Of the combos it could face, it beats {n_win}, ties {n_tie} and loses to {n_lose}; {n_blk} are impossible "
        f"because they hold the Kc or the Jc."),
    P("Two details matter:"),
    *bullets([
        "<b>Card removal (blockers).</b> Opponent combos that share a card with my hand can't exist when I hold it, "
        "so they are skipped. That's how blockers enter the solver's thinking with no special rule.",
        "<b>Sorting makes it fast.</b> Rather than comparing each of my combos with each of theirs one by one, the "
        "solver sweeps both sorted lists once while keeping running totals. With about 200 combos each, that turns "
        "some 40,000 comparisons per board into a few hundred steps.",
    ]),

    P("10. Watching it converge", "h1"),
    P("A toy river game shows the whole process. OOP holds only a bluff-catcher; IP holds either the nuts or air, "
      "and can bet the pot. Theory says IP should bet all its nut hands, bluff with enough air to make OOP "
      "indifferent, and OOP should call half the time:"),
    fig("d11_toy", "Figure 11. The toy game. From a random start, the average strategy settles on the textbook answer "
        "within a few hundred iterations."),
    P(f"After 300 iterations IP bets its nut hands {pc(toy['value_bet'])} of the time and bluffs "
      f"{pc(toy['air_bet'])} of its air, and OOP calls {pc(toy['call'])}, matching the theory."),
    P("Exploitability: how close is it?", "h2"),
    P("In a real spot nobody knows the answer in advance, so the solver measures its own progress. It computes a "
      "<b>best response</b>: the strategy a perfect opponent would use against the current one. How much that "
      "opponent gains is the <b>exploitability</b>, given as a percentage of the pot. At equilibrium it is zero."),
    fig("d12_exploitability", "Figure 12. Left: what exploitability measures. Right: exploitability over iterations "
        "on a turn spot for four versions of CFR (log scales)."),
    P(f"After 200 iterations the turn spot is at {conv['DCFR (this project)']:.2f}% of the pot with this project's "
      f"method, against {conv['Vanilla CFR']:.1f}% for the original CFR. A solve is usually stopped once "
      "exploitability falls below about 0.5 to 1% of the pot; this project's flop studies stopped at 0.75%."),

    P("11. Making it fast", "h1"),
    P("Discounting: forget the early mistakes", "h2"),
    P("Early iterations are mostly noise, so modern solvers give them less weight. This project uses <b>Discounted "
      "CFR</b> (DCFR) with three rules:"),
    fig("d13_discounting", "Figure 13. Left: how much each of 200 iterations counts in the final average strategy. "
        "Right: how much of the previous regret total each iteration keeps."),
    *bullets([
        "<b>Positive regrets</b> are multiplied by t<super>1.5</super> / (t<super>1.5</super> + 1) each iteration t: "
        "trimmed early, then kept almost whole.",
        "<b>Negative regrets are halved</b> every iteration, so an action that looked bad early can come back "
        "quickly once it becomes good.",
        "<b>The strategy totals</b> are multiplied by (t / (t + 1))<super>2</super> each iteration, which makes "
        "iteration t count in proportion to t<super>2</super>. The last iterations, the best ones, dominate "
        "the average.",
    ]),
    P("Together these make DCFR converge much faster than the original CFR (Figure 12)."),
    P("Vectorization: update everything at once", "h2"),
    fig("d14_arrays", "Figure 14. What a decision point stores: one layer per action, one row per board, one column "
        "per combo."),
    P("Instead of handling one hand on one board at a time, this solver keeps each decision's numbers in arrays "
      "covering every board and every combo, and updates them in single operations. One sweep through the betting "
      "tree therefore updates every hand on every runout together. That's what lets a full flop solve, with "
      "thousands of runouts, finish in minutes on an ordinary computer."),

    P("12. Reading the answer", "h1"),
    P("A full solve contains millions of numbers, so in practice you read it in summaries. Grouping hands by what "
      "they made on the board is the most useful:"),
    fig("d15_flop_classes", f"Figure 15. IP's flop strategy on {D['flop_classes']['board'][:2]} "
        f"{D['flop_classes']['board'][2:4]} {D['flop_classes']['board'][4:]} after OOP checks, by hand class "
        f"(from the problem-flops study)."),
    P("On this dry king-high flop the button bets its whole range, nearly always small. Its range has so many "
      "strong hands compared with the big blind's that even its weakest hands profit from a cheap bet. Summaries "
      "like this, and the hand grid in this project's GUI, turn the solver's tables into strategy you can use."),

    P("13. What a solver can't tell you", "h1"),
    *bullets([
        "<b>It solves the game you describe.</b> If the ranges or bet sizes you give it are unrealistic, the answer "
        "is precise but about the wrong spot.",
        "<b>It assumes a perfect opponent.</b> An equilibrium strategy can't lose in the long run, but it doesn't "
        "punish an opponent's mistakes as hard as a strategy built to exploit them would.",
        "<b>Mixed strategies are real.</b> When a hand plays 60/40, both actions are worth almost exactly the same. "
        "Choosing one consistently costs very little; what matters is the range as a whole.",
        "<b>It is approximate.</b> It stops at a small exploitability, and the bet-size menu simplifies the real game. "
        "Small differences in the answer are often just noise.",
    ]),

    PageBreak(),
    P("Glossary", "h1"),
    table([["Term", "Meaning"],
           ["Range", "All the hands a player could hold in a spot, with how likely each is."],
           ["Combo", "One specific two-card hand, such as AhKh. A hand class like AKs has 4 combos."],
           ["Game tree", "Every possible sequence of actions and dealt cards from this spot to the end of the hand."],
           ["Abstraction", "The simplified menu of bet sizes the solver uses instead of every possible size."],
           ["Strategy", "For every decision and every combo, how often to take each action."],
           ["Nash equilibrium", "Strategies where neither player can gain by changing theirs alone. GTO."],
           ["Regret", "How much more an action would have earned than the strategy actually used."],
           ["Regret matching", "Playing each action in proportion to its positive total regret."],
           ["CFR", "Counterfactual regret minimization: the repeat-and-update loop solvers use."],
           ["Counterfactual value", "What a spot is worth to a hand if it had chosen to reach it, weighted by the "
                                    "opponent's and chance's probabilities."],
           ["Reach probability", "How often a hand gets to a spot, given both players' strategies."],
           ["Average strategy", "The strategy totals divided out. This is the solver's answer."],
           ["Best response", "The most profitable strategy against a fixed opponent strategy."],
           ["Exploitability", "How much a best response wins against a strategy, as a percentage of the pot."],
           ["DCFR", "Discounted CFR: down-weights early iterations and negative regrets to converge faster."],
           ["Blocker", "A card in your hand that makes some of the opponent's combos impossible."],
           ["Polarized", "A betting range made of strong hands and bluffs, with the medium hands checking."]],
          [W * 0.24, W * 0.76]),
]


def glue(flowables):
    """Keep each heading (and a lead-in ending with ':') on the same page as the flowable after it."""
    out, i = [], 0
    while i < len(flowables):
        group = [flowables[i]]
        while (isinstance(group[-1], Paragraph) and i + 1 < len(flowables)
               and (group[-1].style.name in ("h1", "h2") or group[-1].getPlainText().rstrip().endswith(":"))):
            i += 1
            nxt = flowables[i]
            group.extend(nxt._content if isinstance(nxt, KeepTogether) else [nxt])
        out.append(KeepTogether(group) if len(group) > 1 else group[0])
        i += 1
    return out


story = glue(story)


def footer(canvas, d):
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(20 * mm, 12 * mm, "How a poker solver works: an illustrated guide (pokersolver project)")
    canvas.drawRightString(A4[0] - 20 * mm, 12 * mm, f"Page {d.page}")
    canvas.restoreState()


doc = SimpleDocTemplate(OUT, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm,
                        bottomMargin=20 * mm, title="How a Poker Solver Works", author="pokersolver")
doc.build(story, onFirstPage=footer, onLaterPages=footer)
print("wrote", OUT)
