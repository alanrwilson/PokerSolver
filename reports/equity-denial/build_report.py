"""Report: how betting, calling and raising decide who reaches showdown, and how position shapes it.

Numbers come from the street study (reports/street-study/summary.json); charts from charts.py.
"""
import json
import os
import sys

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, SimpleDocTemplate

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "flop-study"))
from layout import MUTED, P, W, bullets, callout, figure, table  # noqa: E402

SS = os.path.join(HERE, "..", "street-study")
S = json.load(open(os.path.join(SS, "summary.json")))
SAME = json.load(open(os.path.join(SS, "summary_same.json")))
SWAP = json.load(open(os.path.join(SS, "summary_swapped.json")))
B = list(S.values())
IMG = os.path.join(HERE, "img")
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "equity-and-showdown.pdf")


def pc(x):
    return f"{x:.0%}"


def street(b, s, who):
    return b["streets"][s][who]


def rng(values):
    return f"{min(values):.0%} to {max(values):.0%}"


sd = [b["showdown"] for b in B]
oop_fold = [street(b, "flop", "OOP")["vs_bet"]["fold"] for b in B]
ip_fold = [street(b, "flop", "IP")["vs_bet"]["fold"] for b in B]
river_fold = [street(b, "river", w)["vs_bet"]["fold"] for b in B for w in ("OOP", "IP")]

story = [
    P("Betting, Equity and Showdown", "title"),
    P("How bets, calls and raises decide which hands get to showdown, how that carries across the streets, "
      "and why position matters so much. A summary of today's discussion, backed by the six street-study solves.",
      "subtitle"),
    callout([
        "<b>Key points</b>",
        f"&bull; Few hands reach showdown. Across the six boards only {rng(sd)} of hands get there; "
        "the rest end with a fold.",
        "&bull; A bet charges the opponent to keep their equity. Hands that can't pay fold, and their equity is lost to them.",
        "&bull; Calling doesn't raise your equity. It makes the pot bigger, but you pay for that out of your own stack.",
        "&bull; A raise charges a player who has already put chips in, and pushes the pot towards all-in.",
        f"&bull; Position decides who gets denied: OOP folds {rng(oop_fold)} of the time when facing a flop bet; "
        f"IP folds {rng(ip_fold)}.",
        "&bull; With identical ranges, position alone is worth 3 to 5 points of the pot to IP. Range strength swings "
        "the result much more, by up to about 20 points on dry high boards.",
    ]),

    P("1. Equity, realization and showdown", "h1"),
    P("A hand's <b>equity</b> is its share of the pot if the hand were checked down to the end. A weak pair with 35% "
      "equity in a 10-chip pot is worth 3.5 chips, but only if it gets to showdown. Collecting that share is called "
      "<b>realizing</b> equity."),
    P("A bet forces a choice. Folding gives up the whole share. Calling pays to keep it. Raising sends the pressure "
      "back. Hands with equity but little strength, such as weak pairs and draws, often can't pay, so they fold. "
      "The bettor then wins hands it would have lost at showdown. That's <b>fold equity</b>, and the opponent's "
      "lost share is <b>equity denial</b>."),
    figure(os.path.join(IMG, "fig1_funnel.png"),
           "Figure 1. Share of all hands that reach the turn, the river and showdown in each solve "
           "(pot 10, stacks 50, IP is the preflop raiser)."),
    KeepTogether([P("How often a hand ends with a fold on each street:"), table([["Board", "Ends on the flop", "Ends on the turn", "Ends on the river", "Showdown"]] +
          [[b["key"], pc(b["fold_on"]["flop"]), pc(b["fold_on"]["turn"]), pc(b["fold_on"]["river"]),
            pc(b["showdown"])] for b in B],
          [W * 0.2] + [W * 0.2] * 4)]),

    P("2. How it carries across the streets", "h1"),
    *bullets([
        "<b>The flop removes the most hands.</b> Cheap bets hit the opponent's weakest holdings. On K83r, 58% of all "
        "hands end on the flop, against 10 to 12% on each later street.",
        "<b>Each call filters both ranges.</b> The caller's range becomes capped and condensed: its strongest hands "
        "would often have raised, and its weakest folded. The bettor's range becomes polarized into strong hands and "
        "bluffs.",
        "<b>A capped caller invites more bets.</b> After a called flop bet, the bettor fires the turn about 37 to 55% "
        "of the time, and after a called turn bet it fires the river 53 to 63% of the time.",
        "<b>Bets grow the pot geometrically.</b> A 75% bet multiplies the pot by 2.5 when called. Calling three times "
        "costs a medium hand far more than calling once, so medium hands are squeezed out by the river.",
        f"<b>River bets apply the most pressure.</b> Facing a river bet, players fold {rng(river_fold)} of the time. "
        "That is close to what theory predicts when the bettor mixes value hands and bluffs in the right "
        "proportion.",
    ]),
    table([["Board", "IP bets flop when checked to", "Bets turn after flop call", "Bets river after turn call"]] +
          [[b["key"], pc(b["barrels"]["flop"]), pc(b["barrels"]["turn"]), pc(b["barrels"]["river"])] for b in B],
          [W * 0.25] * 4),

    P("3. How position changes it", "h1"),
    P("The in-position player (IP) acts last on every street. That gives it two advantages:"),
    *bullets([
        "<b>It sees what OOP did first.</b> When OOP checks, it has usually shown weakness, and IP can bet into that "
        "weakness at low risk. With a medium hand IP can instead check behind, which ends the street for free "
        "and, on the river, goes straight to showdown. IP can choose to realize its equity.",
        "<b>OOP can never guarantee a free card.</b> If OOP checks, IP can still bet. OOP's medium hands keep facing "
        "bets they can't call, so OOP's equity is the one that gets denied.",
    ]),
    table([["Board", "OOP leads flop", "IP bets when checked to", "OOP folds to a bet", "IP folds to a bet",
            "EV OOP / IP"]] +
          [[b["key"], pc(street(b, "flop", "OOP")["bet_when_unopened"]), pc(street(b, "flop", "IP")["bet_when_unopened"]),
            pc(street(b, "flop", "OOP")["vs_bet"]["fold"]), pc(street(b, "flop", "IP")["vs_bet"]["fold"]),
            f"{b['ev'][0]:.1f} / {b['ev'][1]:.1f}"] for b in B],
          [W * 0.13, W * 0.16, W * 0.2, W * 0.18, W * 0.16, W * 0.17]),
    figure(os.path.join(IMG, "fig2_position.png"),
           "Figure 2. Left: how often each player folds when facing a flop bet. Right: each player's expected share of "
           "the 10-chip pot."),
    *bullets([
        "OOP checks almost everything and hands IP the initiative. IP bets 65 to 100% of the time when checked to.",
        "OOP folds roughly twice as often as IP when facing a bet.",
        "The gap is smallest on connected low boards (654r, T96tt). There OOP's range hits harder, so it can lead "
        "itself, and it gets close to a coin flip.",
        "By the river both players bet at similar rates, but IP has already won the earlier streets: OOP has folded "
        "more hands on the way.",
    ]),

    P("4. Calling and the size of the pot", "h1"),
    P("Calling makes the pot bigger, but it doesn't increase your equity. What changes is how many chips that "
      "percentage is worth, and how much you paid to keep it. Start with a 10-chip pot where OOP holds 35% equity:"),
    table([["What happens", "Pot at showdown", "OOP gets back", "OOP paid this street", "Net for OOP"],
           ["Checked down", "10", "3.5", "0", "<b>+3.5</b>"],
           ["IP bets 7.5, OOP calls", "25", "8.75", "7.5", "<b>+1.25</b>"],
           ["IP bets 7.5, OOP folds", "-", "0", "0", "<b>0</b>"]],
          [W * 0.3, W * 0.17, W * 0.17, W * 0.19, W * 0.17]),
    P("The bet took 2.25 chips of value away from OOP even though OOP called. Calling isn't a gain: it saves part "
      "of what the bet took, and it beats folding."),
    P("A call pays off when equity is greater than the call divided by the pot after calling. For a 75% bet that is "
      "7.5 / 25 = 30%. Bigger bets push more hands below that line, and a pure bluff needs more folds to break even."),
    figure(os.path.join(IMG, "fig3_potodds.png"),
           "Figure 3. Equity a caller needs (bet / (pot + 2 x bet)) and folds a pure bluff needs (bet / (pot + bet)), "
           "by bet size."),
    P("What matters in practice is <b>realized</b> equity. A hand that calls the flop may face more bets later and "
      "fold before showdown, so it never collects its share. That is why out-of-position hands need more equity to "
      "call profitably."),
    P("Where the bigger pot really helps the caller: the stack-to-pot ratio", "h2"),
    P("Pot odds stay at 30% for every 75% bet, because the bet grows with the pot. What changes is the pot compared "
      "with the chips still behind. With 50-chip stacks and a 75% bet called on each street, the river shove is only "
      "23.75 into 62.5, so the last call needs just 22% equity."),
    figure(os.path.join(IMG, "fig4_spr.png"),
           "Figure 4. Pot and remaining stack before each bet when a 75% bet is called every street (pot 10, stacks 50)."),
    *bullets([
        "<b>For the caller</b>, a big pot with small stacks means it can't be bluffed off on the river. "
        "Bluff-catchers get a cheap look at showdown.",
        "<b>For the bettor</b>, that is the plan: grow the pot early so the river shove has to be called. Strong "
        "hands bet every street, sized so the stack runs out on the river.",
        "<b>Chips already in the pot belong to nobody.</b> Expected value is roughly pot x (equity - 50%), so "
        "a bigger pot magnifies whatever edge each player has. The player ahead wants it bigger. A medium hand in "
        "position prefers to check back and keep it small.",
    ]),

    P("5. Raises", "h1"),
    P("A raise is a second round of equity denial on the same street, aimed at a player who has already put chips in. "
      "If the bettor folds, it loses its equity and its own bet, which becomes dead money for the raiser."),
    table([["Example: pot 10, IP bets 7.5, OOP raises to 25", "Risks", "To win", "Needs"],
           ["OOP, raising as a pure bluff", "25", "17.5", "IP folds 59%"],
           ["IP, calling the raise", "17.5 more", "60", "29% equity"],
           ["Compare: a plain 75% bet as a bluff", "7.5", "10", "43% folds"]],
          [W * 0.46, W * 0.16, W * 0.16, W * 0.22]),
    *bullets([
        "<b>Raise bluffs are expensive.</b> They need a lot of folds, and the bettor's range isn't capped, so it won't "
        "fold that often.",
        "<b>The bettor gets good odds to continue</b> because its own bet is already in the pot.",
        "<b>So raising ranges are value hands plus semi-bluffs.</b> A draw has two ways to win: a fold now, or hitting "
        "if it gets called. Pure air almost never raises.",
    ]),
    figure(os.path.join(IMG, "fig5_raises.png"),
           "Figure 5. How often each player raises when facing a bet, averaged over the six boards.", width=W * 0.8),
    *bullets([
        "<b>Raises are rare but shape everything else.</b> The threat of OOP's check-raise stops IP betting every "
        "hand when checked to. Without it, IP would bet everything and OOP would lose even more.",
        "<b>A raise roughly triples the pot</b> on one street, so the stack-to-pot ratio collapses. With 50-chip "
        "stacks, a flop check-raise often leaves the turn and river as all-in or fold.",
        "<b>Medium hands don't survive raised pots.</b> Raised pots end in a fold or a big showdown between "
        "strong hands and draws that got there. Only 4 to 10% of hands reach the turn in a raised pot.",
        "<b>Position again:</b> OOP's check-raise is its main counter to IP's positional edge. IP raises less "
        "on the flop and turn because it doesn't need to: it can check back to reach a cheap showdown.",
    ]),

    P("6. Position versus range: the swap test", "h1"),
    P("In every spot above, IP is also the preflop raiser, so it has the stronger range as well as position. To "
      "separate the two, each board was solved twice more with the same tree: once with <b>identical ranges</b> "
      "(both players hold the button's opening range) and once with the ranges <b>swapped</b> (OOP holds the "
      "button's range, IP holds the big blind's). All twelve extra solves are within 0.75% of the pot of "
      "equilibrium."),
    figure(os.path.join(IMG, "fig6_position_test.png"),
           "Figure 6. IP's expected share of the pot with normal, identical and swapped ranges. The dashed line is an "
           "even split.", width=W * 0.72),
    P("With normal ranges IP gets position plus range; swapped, it gets position minus range. Averaging the two "
      "isolates position, and half the difference isolates the range edge:"),
    table([["Board", "Normal", "Identical", "Swapped", "Position alone", "Range edge"]] +
          [[k, pc(S[k]["ev"][1] / 10), pc(SAME[k]["ev"][1] / 10), pc(SWAP[k]["ev"][1] / 10),
            f"+{((S[k]['ev'][1] + SWAP[k]['ev'][1]) / 2 - 5) * 10:.1f} pts",
            f"{(S[k]['ev'][1] - SWAP[k]['ev'][1]) / 2 * 10:+.1f} pts"] for k in S],
          [W * 0.14, W * 0.15, W * 0.15, W * 0.15, W * 0.2, W * 0.21]),
    *bullets([
        "<b>Position alone is worth 3 to 5 points of the pot to IP, on every board.</b> With identical ranges IP "
        "gets 54 to 56%. That is a steady gap of 8 to 12 points between the players, and it barely depends "
        "on the texture.",
        "<b>Range strength is the big swing factor.</b> It is worth 16 to 22 points on dry high boards (K83r, KQJr), "
        "where the button's range has the big pairs and top pairs. On connected low boards it nearly vanishes, and "
        "on 654r it favours the big blind's range.",
        "<b>A strong range can outweigh position.</b> With the ranges swapped, OOP wins 68% of the pot on K83r and 63% "
        "on KQJr despite acting first.",
        "<b>Range advantage decides who bets.</b> Holding the button's range, OOP leads K83r, KQJr and TT4r 96 to "
        "100% of the time, while IP with the big blind's range bets only 30 to 57% when checked to. With identical "
        "ranges OOP leads 41 to 66%.",
        "<b>Position decides who folds.</b> In all three versions OOP folds more often to a flop bet than IP does. "
        "With identical ranges it is 39 to 49% for OOP against 14 to 26% for IP. Acting first makes it harder "
        "to keep your equity, whatever cards you hold.",
    ]),

    P("7. Limits of these numbers", "h1"),
    *bullets([
        "Sections 1 to 5 use the normal ranges, so their IP numbers include IP's stronger range as well as position. "
        "Section 6 separates the two.",
        "The trees are simplified: flop bets of 33% and 75%, 75% on the turn and river, one raise of pot size, "
        "and all-in allowed. Real play has more sizes.",
        "Six boards only, with stacks of 50 behind a 10-chip pot (five pots deep). Every solve is within 0.8% of the pot of equilibrium.",
    ]),
    callout([
        "<b>In one line</b>",
        "A bet charges the opponent to keep their equity, a call pays that charge, and a raise charges again after "
        "they've committed. Acting last lets you choose when to charge and when to take a free showdown, so the "
        "out-of-position player is the one whose equity gets denied. That is worth a steady few points of the pot; "
        "which player holds the stronger range on the board can be worth far more.",
    ]),
]


def footer(canvas, d):
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(20 * mm, 12 * mm, "Betting, equity and showdown: notes from the pokersolver project")
    canvas.drawRightString(A4[0] - 20 * mm, 12 * mm, f"Page {d.page}")
    canvas.restoreState()


doc = SimpleDocTemplate(OUT, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm,
                        bottomMargin=20 * mm, title="Betting, Equity and Showdown", author="pokersolver")
doc.build(story, onFirstPage=footer, onLaterPages=footer)
print("wrote", OUT)
