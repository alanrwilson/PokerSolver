"""Build 'How poker solvers work' (PDF) from results.json and the charts."""
import json
import os
import sys

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "flop-study"))
import layout  # noqa: E402
from layout import P, W, bullets, callout, figure, table  # noqa: E402

R = json.load(open(os.path.join(HERE, "results.json")))
IMG = os.path.join(HERE, "img")
OUT = sys.argv[1]
CODE = ParagraphStyle("code", fontName="Courier", fontSize=8, leading=10.5, textColor=layout.INK,
                      backColor=layout.TINT, borderPadding=(6, 6, 6, 6), leftIndent=6, rightIndent=6,
                      spaceBefore=6, spaceAfter=10)


def code(text):
    return Paragraph(text.replace(" ", "&nbsp;").replace("\n", "<br/>"), CODE)


toy = R["toy"]
last = toy["trajectory"][-1]
conv = R["convergence"]


def first_below(name, variant, th):
    return next((i for i, e in conv[name]["curves"][variant]["history"] if e <= th), None)


def final(name, variant):
    return conv[name]["curves"][variant]["history"][-1][1]


trees = R["trees"]

story = [
    P("How poker solvers work", "title"),
    P("A detailed explanation, using the pokersolver project's own code and experiments. December 2026.", "subtitle"),
    callout([
        "<b>The short version.</b> A solver writes out every way a hand can be played from a given point (the "
        "<i>game tree</i>), then plays that hand against itself millions of times over. After each pass it looks at "
        "every decision, for every hand it could hold, and asks: \"how much better would I have done with each "
        "other action?\" That shortfall is called <i>regret</i>. Next time it plays the actions it regrets not "
        "taking more often. Averaged over many passes, the strategies settle on a <i>Nash equilibrium</i>: a "
        "pair of strategies where neither player can gain by changing theirs. Everything else is engineering to "
        "make that loop fast enough to run on a flop.",
    ]),
]

# ---------------------------------------------------------------- 1
story += [
    P("1. What a solver is trying to find", "h1"),
    P("Poker is a game of <i>hidden information</i>. When you decide what to do with AsKd (ace of spades, king of diamonds), your opponent cannot "
      "see it: they only see your actions. So the right question is never \"what should I do with this hand?\" on "
      "its own, but \"what should I do with each hand I could have here, given that my opponent will respond to all "
      "of them together?\". A solver's answer is a <b>strategy</b>: for every decision point and every hand, a "
      "probability for each action (for example: with AsKd after a check, bet 75% of the pot 60% of the time, check "
      "40%)."),
    P("The target is a <b>Nash equilibrium</b>: a strategy for each player such that neither can do better by "
      "changing theirs while the other keeps theirs. In a two-player game where one player's gain is the other's "
      "loss (heads-up poker, ignoring rake), equilibrium strategies have a powerful guarantee: playing one, you "
      "cannot lose on average to <i>any</i> opponent strategy, beyond the built-in value of the spot (for example "
      "the disadvantage of acting first). That is what people mean by <i>GTO</i>, game-theory optimal."),
    P("Two things follow that surprise people:"),
]
story += bullets([
    "<b>Equilibrium is defensive, not maximally profitable.</b> It doesn't try to exploit a weak opponent's "
    "mistakes; it just makes sure it is never exploited itself. A player who folds too much loses money against it, "
    "but an exploitative strategy (bluffing that player more) would win more.",
    "<b>Mixed strategies are normal.</b> At equilibrium, many hands are exactly indifferent between two actions: "
    "both earn the same. The mix of frequencies is what keeps the opponent from exploiting you, not a preference for "
    "one action. Section 4 shows this in a small example.",
])

# ---------------------------------------------------------------- 2
story += [
    P("2. What goes in: the spot", "h1"),
    P("A solver doesn't play a whole hand from the deal. You give it a <b>spot</b>: a situation partway through a hand. "
      "In this project a spot is:"),
]
story.append(table([
    ["Input", "Example", "What it means"],
    ["Board", "Ks 7d 2c", "The cards dealt so far: a flop, turn or river"],
    ["Ranges", "OOP: TT-77, A7s, KQ…  IP: AA-88, AK…", "Every hand each player can hold here, with a weight "
     "(1 = always, 0.5 = half the time). These come from earlier betting, usually preflop."],
    ["Pot and stack", "Pot 10, stack 50", "Chips in the middle and the most either player can still bet"],
    ["Bet sizes", "Flop 33% and 75% of the pot", "The only sizes the solver may use; see section 3"],
    ["Raise sizes", "100% of the pot after calling", "Likewise for raises"],
    ["All-in", "On, threshold 67%", "Whether going all-in is an option, and when a bet is close enough to all-in to "
     "become one"],
], [26 * mm, 52 * mm, 92 * mm], align_right_from=9))
story += [
    P("<b>Why ranges, not hands.</b> Each player has a range, not one hand, because that is all their opponent can "
      "know about them. The solver works out a strategy for every hand in each range together. This is why ranges "
      "matter so much: a solver with wrong ranges answers the wrong question very precisely."),
    P("<b>Card removal.</b> Hands that share a card with the board are removed, and a hand blocks opponent hands "
      "that need the same cards. Holding the ace of spades makes it less likely your opponent has the nut flush on a spade board. "
      "The solver accounts for this exactly, hand by hand. These effects are called <i>blockers</i>."),
]

# ---------------------------------------------------------------- 3
story += [
    P("3. The game tree", "h1"),
    P("From the spot, the solver builds a <b>game tree</b>: every possible sequence of actions until the hand ends. "
      "There are three kinds of points (<i>nodes</i>) in it:"),
]
story += bullets([
    "<b>Decision nodes:</b> one player chooses an action (check, bet, call, fold, raise).",
    "<b>Chance nodes:</b> a card is dealt (the turn or the river). Each possible card leads to its own copy of the "
    "rest of the tree.",
    "<b>End nodes:</b> someone folds, or the hand reaches showdown and the better hand wins the pot.",
])
story.append(figure(f"{IMG}/fig1_tree.png",
                    "Figure 1. A river game tree with one bet size (75%) and one raise. OOP (out of position) acts first; "
                    "IP (in position) acts second. Every path ends in a fold or a showdown."))
story += [
    P("<b>Information sets.</b> A player choosing an action knows the board and the betting so far, but not the "
      "opponent's cards. So a strategy is defined per <i>information set</i>: everything a player knows at that "
      "point. In practice that means one strategy per decision node per hand the player could hold."),
    P("<b>How big the tree gets.</b> Real poker allows any bet size; a computer cannot handle that. Solvers use an "
      "<b>abstraction</b>: a short list of allowed sizes. Every size you add multiplies the tree, because each new "
      "bet creates new decisions for the other player, and the whole thing is repeated for every turn and river card. "
      "From a flop there are 49 possible turn cards and 49 × 48 = 2,352 turn-and-river combinations, so every "
      "turn decision exists 49 times and every river decision 2,352 times."),
]
story.append(figure(f"{IMG}/fig4_trees.png",
                    f"Figure 2. Tree size and memory for one flop (Ks 7d 2c, {trees[0]['combos'][0]} vs "
                    f"{trees[0]['combos'][1]} hands) as betting options are added. Memory grows roughly with the "
                    "number of decision nodes; wider ranges multiply it again."))
story.append(P(f"Going from one bet size and no raises ({trees[0]['nodes']} nodes) to two sizes on every street with "
               f"raises and all-in ({trees[4]['nodes']} nodes) multiplies the memory about "
               f"{trees[4]['mb'] / trees[0]['mb']:.0f} times. This is the main trade-off when setting up a solve: more "
               "options are closer to real poker but slower and hungrier."))

# ---------------------------------------------------------------- 4
story += [
    P("4. What \"solved\" means", "h1"),
    P("A solver can't check that a strategy is perfect directly, but it can measure how far from perfect it is. "
      "Given one player's strategy, the solver computes the <b>best response</b>: the strategy that wins the most "
      "against it, found by taking, at every decision, the action with the highest value for each hand. The gain "
      "the best response achieves over the equilibrium value is how much the strategy can be <i>exploited</i>."),
    P("<b>Exploitability</b>, the solver's main accuracy measure, is the average of that gain for the two players, "
      "shown as a percentage of the pot. At a true equilibrium it is 0. A solve with 0.5% exploitability means a "
      "perfect opponent could win at most half a percent of the pot more than they should, a negligible amount "
      "in practice."),
    P("4.1 A small example", "h2"),
    P(f"Take a river where OOP holds only a hand that beats a bluff but loses to any value hand (a pair of eights, "
      f"a <i>bluff-catcher</i>), and IP holds either the nuts (a set of kings, {toy['value_combos']} combinations) "
      f"or nothing (six-five, {toy['air_combos']} combinations). OOP checks; IP can check or bet the pot."),
    P("Poker theory gives the answer. IP should bet every nut hand, plus just enough bluffs that OOP is indifferent "
      "between calling and folding. When IP bets the pot, a call risks 1 pot to win 2, so OOP breaks even if one "
      "bet in three is a bluff: IP bluffs with half as many hands as it value-bets, "
      f"{toy['value_combos'] / 2:g} of its {toy['air_combos']} air combinations, or "
      f"{toy['value_combos'] / 2 / toy['air_combos']:.1%} of them. In turn OOP calls just often enough (50%) that "
      "IP's bluffs break even. Neither player can gain by changing, so this is the equilibrium."),
]
story.append(figure(f"{IMG}/fig2_toy.png",
                    "Figure 3. The solver finding that equilibrium on its own. Lines show the average strategy after each "
                    "iteration. It starts at 50/50 for everything and swings around before settling on the theoretical "
                    "values."))
story.append(P(f"After 300 iterations the solver bets {last['value_bet']:.0%} of its nut hands, bluffs with "
               f"{last['air_bet']:.1%} of its air and calls {last['call']:.1%} of the time; exploitability is "
               f"{toy['exploitability']:.2f}% of the pot. Nobody told it the formula. It found these numbers just "
               "by repeatedly adjusting toward the actions it regretted not taking."))

# ---------------------------------------------------------------- 5
story += [
    P("5. How the solver finds the equilibrium: CFR", "h1"),
    P("Almost every modern poker solver uses some form of <b>counterfactual regret minimisation</b> (CFR), "
      "introduced by Zinkevich and colleagues in 2007. It is a self-play loop built from three ideas."),
    P("5.1 Counterfactual value", "h2"),
    P("For a hand at a decision node, its <i>counterfactual value</i> is what the hand expects to win from here, "
      "weighted by how likely the opponent (and the deck) are to bring the game to this point. The word "
      "\"counterfactual\" is because it ignores the player's own probability of getting here: it asks \"if I were "
      "here with this hand, what would each action be worth?\" even for spots the player rarely reaches. The solver "
      "computes this value for each action and for the node as a whole (the actions' values weighted by the current "
      "strategy)."),
    P("5.2 Regret", "h2"),
    P("The <b>regret</b> for an action is how much better that action would have done than the current strategy did: "
      "action value minus node value. The solver keeps a running total of regret for every action, every node and "
      "every hand. A positive total means \"I would have done better by choosing this more often\"."),
    P("5.3 Regret matching", "h2"),
    P("The next strategy plays each action in proportion to its positive total regret. Actions with zero or negative "
      "regret are not played. If nothing has positive regret, the strategy plays every action equally. This rule "
      "is called <b>regret matching</b>. A worked example for one hand at one decision with three options:"),
]
story.append(table([
    ["", "Check", "Bet 33%", "Bet 75%", "Node value"],
    ["Iteration 1 strategy", "33%", "33%", "33%", ""],
    ["Iteration 1 action values", "+2", "+5", "-1", "+2 (the average)"],
    ["Regret this iteration (value - node)", "0", "+3", "-3", ""],
    ["Total regret", "0", "+3", "-3", ""],
    ["Iteration 2 strategy (regret matching)", "0%", "100%", "0%", ""],
    ["Iteration 2 action values (opponent adapted)", "+2", "+1", "+4", "+1 (pure Bet 33%)"],
    ["Regret this iteration", "+1", "0", "+3", ""],
    ["Total regret", "+1", "+3", "0", ""],
    ["Iteration 3 strategy", "25%", "75%", "0%", ""],
], [62 * mm, 22 * mm, 22 * mm, 22 * mm, 42 * mm]))
story += [
    P("Each iteration the opponent also updates, so action values keep shifting. The current strategy swings back and "
      "forth, as Figure 3 showed early on. What converges is the <b>average strategy</b> over all iterations, weighted "
      "by how often each hand reached the decision. That average is what the solver reports."),
    P("5.4 One iteration, step by step", "h2"),
]
story.append(code(
    "for each iteration t = 1, 2, 3, ...:\n"
    "    for each player p in (OOP, IP):\n"
    "        walk the tree from the root, carrying each player's reach probabilities\n"
    "            at a decision of p:   strategy = regret_matching(total regrets)\n"
    "                                  values   = walk each action\n"
    "                                  node     = sum(strategy * values)\n"
    "                                  regrets += values - node\n"
    "                                  strategy sums += own reach * strategy\n"
    "            at a decision of the opponent: weight their actions by their strategy\n"
    "            at a chance node:     deal every possible card, average the results\n"
    "            at an end node:       pay out the fold or showdown result\n"
    "report: strategy sums, normalised = the average strategy"))
story.append(P("Why does the average work? Regret matching guarantees that average regret shrinks toward zero as the "
               "iterations go on (roughly in proportion to one over the square root of the number of iterations). In a two-player zero-sum game, if both players' average "
               "regret is near zero, their average strategies are near a Nash equilibrium. That theorem is what makes "
               "the simple loop above a solver."))

# ---------------------------------------------------------------- 6
story += [
    P("6. Faster variants: CFR+, Linear CFR, DCFR", "h1"),
    P("Plain (\"vanilla\") CFR is slow because early iterations, when the strategy is still bad, count just as much "
      "as later ones, and a large negative regret can take a long time to recover. The improvements all change how "
      "regrets and averages are weighted:"),
]
story += bullets([
    "<b>CFR+</b> (Tammelin, 2014) never lets total regret go below zero, so an action that becomes good again comes "
    "back immediately, and it weights later iterations more in the average. It was used to essentially solve heads-up "
    "limit hold'em in 2015.",
    "<b>Linear CFR</b> (Brown and Sandholm, 2019) weights iteration t's regrets and strategy by t, so early mistakes "
    "fade away.",
    "<b>Discounted CFR (DCFR)</b>, from the same paper and used in this project, discounts positive regrets, negative "
    "regrets and the average separately (parameters alpha = 1.5, beta = 0, gamma = 2). Negative regrets are halved each "
    "iteration, so bad actions are dropped quickly but can return.",
])
story.append(figure(f"{IMG}/fig3_convergence.png",
                    "Figure 4. Exploitability against iterations for the four update rules, run with this project's solver "
                    "on its river and turn examples. Both axes are logarithmic; lower is better."))
story.append(table([
    ["Update rule", "River: iterations to 1%", "River after 600", "Turn: iterations to 1%", "Turn after 200"],
    *[[v, str(first_below("river", v, 1.0) or "> 600"), f"{final('river', v):.3f}%",
       str(first_below("turn", v, 1.0) or "> 200"), f"{final('turn', v):.2f}%"]
      for v in conv["river"]["curves"]],
], [48 * mm, 32 * mm, 28 * mm, 34 * mm, 28 * mm]))
story.append(P(f"On the turn example, DCFR was {final('turn', 'Vanilla CFR') / final('turn', 'DCFR (this project)'):.0f} "
               "times more accurate than vanilla CFR after the same 200 iterations, at the same cost per iteration. "
               "That difference is why the update rule matters as much as raw speed."))

# ---------------------------------------------------------------- 7
story += [
    P("7. Making it fast enough", "h1"),
    P("The algorithm is simple; the work is in doing it fast for hundreds of hands, thousands of boards and hundreds "
      "of decision nodes. These are the techniques this project uses, which are also standard in commercial solvers:"),
]
story += bullets([
    "<b>Whole ranges at once.</b> Instead of walking the tree separately for each hand, the solver walks it once "
    "carrying arrays: one number per hand for every board at that level. A turn node for a flop spot handles all 49 "
    "turn cards and all hands in a single array operation.",
    "<b>Fast showdowns.</b> Comparing every hand with every opposing hand is slow (hands × hands). Instead, both "
    "ranges are sorted by strength once per board; a single sweep then keeps a running total of the opponent's "
    "probability below each strength, so each hand's win and tie amounts come out in one pass.",
    "<b>Exact blockers in the same sweep.</b> The running totals are also kept per card. Subtracting the totals for "
    "the two cards in a hand removes every opposing hand that shares a card with it (and adds back the one identical "
    "hand that was subtracted twice). Card removal costs almost nothing extra.",
    "<b>Chance nodes in bulk.</b> Dealing the turn means multiplying each hand's probability by whether it holds that "
    "card, for all 49 cards at once; on the way back, results are averaged over the cards each hand doesn't block.",
    "<b>Parallel threads and compiled loops.</b> Flop solves split the turn cards across CPU cores, and the inner "
    "loops are compiled to machine code with numba. Together these took the example flop from about four minutes "
    "to about 30 seconds.",
    "<b>Memory.</b> For every action, at every decision node, for every board and every hand, the solver stores two "
    "numbers: the total regret and the strategy sum. That is what Figure 2 measures, and why wide ranges with many "
    "sizes can need gigabytes.",
])
story += [
    P("<b>What faster solvers add.</b> Commercial postflop solvers (for example PioSOLVER and GTO+) are written in "
      "C++ and use <b>suit isomorphism</b>: on a rainbow flop, many turn cards are strategically identical apart from "
      "their suit, so only one of each group needs solving. This saves a factor of about 1.5 on rainbow flops and more "
      "on two-tone and monotone ones. This project doesn't have it yet; it is the next major improvement. Some tools "
      "go further and use precomputed libraries or neural networks to estimate the values of later streets instead of "
      "solving them fully."),
]

# ---------------------------------------------------------------- 8
story += [
    P("8. Reading solver output sensibly", "h1"),
]
story += bullets([
    "<b>The answer is only as good as the inputs.</b> The ranges and allowed bet sizes define the question. In this "
    "project's experiments, forbidding a raise made the out-of-position player lead six times as often; allowing one "
    "removed most of it. Always ask whether a strange result is caused by the tree.",
    "<b>Mixed frequencies often mean \"it doesn't matter\".</b> If a hand bets 40% and checks 60%, both actions usually "
    "have almost the same EV. Compare the EVs before treating the exact split as important. In the flop study, the "
    "big blind's leads turned out to be worth nothing: checking every hand did as well, within 0.3% of the pot.",
    "<b>Small frequencies are noisy.</b> A line played 2% of the time is computed from little probability weight, so "
    "its strategy is less converged than the main lines.",
    "<b>EV is relative to the start of the spot.</b> In this project the two players' EVs add up to the starting pot.",
    "<b>Learn the patterns, not the numbers.</b> Polarised betting, bluff-to-value ratios set by bet size, range "
    "advantage driving bet frequency: these hold across spots. Memorising exact percentages for one spot doesn't "
    "transfer to others.",
])

# ---------------------------------------------------------------- 9
story += [
    P("9. Limits of solvers", "h1"),
]
story += bullets([
    "<b>Two players.</b> The equilibrium guarantee only holds heads-up. With three or more players, an equilibrium "
    "need not protect you, because two opponents' mistakes can cost you money. Multiway solvers exist but rely on "
    "heavy simplifications.",
    "<b>Preflop.</b> Solving from the deal means solving every flop, which is far larger. Preflop solutions use "
    "coarse abstractions, or are computed once with huge resources and stored.",
    "<b>Abstraction.</b> Real players can bet any amount; the solver can't. Results are an equilibrium of the simplified "
    "game, which is usually close to, but not the same as, the real one.",
    "<b>Humans aren't equilibrium players.</b> Against real opponents with clear tendencies, deviating from the solver "
    "to exploit them earns more. The solver tells you the baseline and how much a deviation risks.",
    "<b>Rake.</b> Most solvers, including this one, ignore rake, which makes calling and playing small pots slightly "
    "less attractive in practice than the solver suggests.",
])

# ---------------------------------------------------------------- glossary
story += [PageBreak(), P("Glossary", "h1")]
story.append(table([
    ["Term", "Meaning"],
    ["Range", "All the hands a player can hold at a point, with weights"],
    ["Game tree", "Every sequence of actions and cards from the spot to the end of the hand"],
    ["Information set", "Everything a player knows when deciding: board, betting and their own cards"],
    ["Nash equilibrium", "Strategies for both players such that neither can gain by changing alone"],
    ["GTO", "Game-theory optimal: playing an equilibrium strategy"],
    ["Best response", "The strategy that wins the most against a fixed opponent strategy"],
    ["Exploitability", "How much a best response gains against the solver's strategies, as % of the pot"],
    ["Counterfactual value", "What a hand expects to win at a decision, weighted by how likely the opponent and deck are "
     "to reach it"],
    ["Regret", "How much better an action would have done than the strategy actually used"],
    ["Regret matching", "Choosing actions in proportion to their positive total regret"],
    ["CFR / CFR+ / DCFR", "Counterfactual regret minimisation and its faster variants"],
    ["Indifference", "When two actions are worth the same for a hand, so mixing between them costs nothing"],
    ["Polarised", "A betting range made of strong hands and bluffs, with few medium hands"],
    ["Blockers", "Cards you hold that make some opponent hands impossible or less likely"],
    ["Abstraction", "The simplified game a solver actually solves (limited bet sizes)"],
    ["Suit isomorphism", "Treating cards that differ only by suit as the same, to save work"],
], [40 * mm, 130 * mm]))
story.append(P("The experiments in this report can be rerun with reports/how-solvers-work/experiments.py.", "caption"))


def footer(canvas, d):
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(layout.MUTED)
    canvas.drawString(20 * mm, 12 * mm, "How poker solvers work: the pokersolver project")
    canvas.drawRightString(A4[0] - 20 * mm, 12 * mm, f"Page {d.page}")
    canvas.restoreState()


doc = SimpleDocTemplate(OUT, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm,
                        bottomMargin=20 * mm, title="How poker solvers work", author="pokersolver")
doc.build(story, onFirstPage=footer, onLaterPages=footer)
print("built", OUT)
