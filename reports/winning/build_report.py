"""Report: winning at heads-up and multiway poker. Heads-up from solver studies, multiway from equity simulations."""
import json
import os
import sys

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate

HERE = os.path.dirname(os.path.abspath(__file__))
REP = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(REP, "flop-study"))
from layout import MUTED, P, W, bullets, callout, figure, table  # noqa: E402

M = json.load(open(os.path.join(HERE, "multiway.json")))
IMG = os.path.join(HERE, "img")
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(REP, "winning-heads-up-and-multiway.pdf")


def fig(name, caption, width=W, folder=IMG):
    return figure(os.path.join(folder, name + ".png"), caption, width)


def pc(x):
    return f"{x:.0%}"


pre = M["preflop"]["playable"]
fl = M["flop"]["hands"]
pb = M["premium_behind"]


def fair(h, n):
    return pre[h][n - 1] * (n + 1)


story = [
    P("Winning at Heads-Up and Multiway Poker", "title"),
    P("A practical strategy guide in two halves. The heads-up half is built on this project's solver results; the "
      "multiway half on equity simulations and the arithmetic of betting against several players, since no solver "
      "can find an equilibrium for three or more players.", "subtitle"),
    callout([
        "<b>The rules in brief</b>",
        "<b>Heads-up:</b> bet when your range is ahead on the board, not just when your hand is good. Bet small and "
        "often when you hold the advantage; check more, lead or check-raise when the board hits the other range. "
        "Polarize on later streets and size up when you hold the nuts. Defend close to the minimum defence "
        "frequency, but fold more against an opponent who has run out of bluffs.",
        "<b>Multiway:</b> equity is split more ways, so play tighter and more straightforwardly. Big pairs and "
        "strong draws gain value; one pair and offsuit broadway hands lose it. Bluff rarely, because everyone has "
        "to fold. Defend less, because the defence is shared. Value-bet your strong hands bigger and stop "
        "value-betting thin.",
    ]),

    P("Part 1. Where winnings come from", "h1"),
    P("Every chip you win comes from one of three places:"),
    *bullets([
        "<b>Better ranges.</b> Choosing which hands to bring to the flop gives you a range that does better on more "
        "boards. That is preflop discipline.",
        "<b>Position.</b> Acting last lets you see what the other player did first, take free showdowns, and bet into "
        "weakness. It is worth a steady few percent of every pot you play.",
        "<b>Better decisions than your opponents.</b> Every time an opponent folds too much, calls too much, bluffs "
        "too much or too little, that edge comes back to you. Against real players this is usually the biggest "
        "source of profit.",
    ]),
    P("Two ideas run through everything below. <b>Pot odds:</b> a call of C into a final pot of T needs equity above "
      "C / T. <b>Equity realization:</b> your share of the pot only counts if your hand gets to showdown. Hands that "
      "face bets they can't call give up equity they \"had\". Most strategy is about collecting more of your own "
      "equity and denying the opponent theirs."),

    P("Part 2. Heads-up", "h1"),
    P("2.1 What decides a heads-up pot", "h2"),
    P("Solving the same flops with normal ranges, identical ranges and swapped ranges separates the two structural "
      "edges:"),
    fig("h1_position_range", "Figure 1. How many points of the pot the in-position player gains from position alone, "
        "and from holding the button's opening range rather than the big blind's calling range (six flops, from the "
        "street study)."),
    *bullets([
        "<b>Position alone is worth 3 to 5 points of the pot on every board</b>, so the gap between the two players is "
        "about 6 to 10 points. It hardly depends on the board.",
        "<b>Range strength is the bigger, swingier edge:</b> up to 22 points on dry high boards (K83), but negative on "
        "low connected boards (654) that hit the big blind's range.",
        "<b>Lesson:</b> before deciding how to play a hand, ask whose range the board favours. That one question tells "
        "you more than the strength of your own hand.",
    ]),
    P("2.2 The flop: bet when your range is ahead", "h2"),
    fig("h2_range_advantage", "Figure 2. Nine flops from the problem-flops study. Left: how often IP bets when checked "
        "to. Right: how often OOP leads, and how often it check-raises a small bet. The x-axis is OOP's share of the "
        "equity: further right means the board favours OOP more."),
    *bullets([
        "<b>When your range is well ahead (dry high boards like K83, KK5, JT9), bet almost every hand, small.</b> "
        "The solver bets 95 to 100% of the time, mostly 33% pot. Even your weakest hands profit, because the opponent "
        "has to fold so much.",
        "<b>Use the big size only where your advantage is in the strongest hands</b>, as on KK5 (21% at 75% pot).",
        "<b>When the board hits the other range, slow down.</b> On 987 and 654 IP checks back about a third of the "
        "time, and on the dry monotone K83 about a fifth. Middle pairs check back about half the time.",
        "<b>Monotone boards:</b> bet small and less often; nobody folds much when one card of the suit gives equity.",
    ]),
    P("2.3 Out of position: fighting back", "h2"),
    *bullets([
        "<b>Check most hands on boards that favour the raiser.</b> OOP leads only 3% on JT9 and 12% on KK5.",
        "<b>Lead when the board is yours.</b> On middle and low connected boards (987, 654) the big blind leads 50 to "
        "66% of the time, almost always small, and the raiser can't punish it: IP folds only 8 to 14% and raises 7 to "
        "9%.",
        "<b>Check-raise on middle and low paired or connected boards.</b> OOP check-raises 20 to 23% of the time "
        "against a small c-bet there, against 3 to 7% on dry high boards. Raise trips and two pair for value, along "
        "with draws and some pairs needing protection.",
        "<b>Defend more against small bets.</b> Against a 33% c-bet you need to continue with about 75% of your range "
        "in theory. In practice OOP folds 36 to 62% depending on the board, because the raiser's range is so strong.",
    ]),
    P("2.4 Turn and river: polarize", "h2"),
    fig("h3_where_hands_end", "Figure 3. Where heads-up hands end, by flop (problem-flops study)."),
    *bullets([
        "<b>Barrel about half the time.</b> After a called flop bet the solver bets the turn 31 to 53% of the time "
        "and the river after a called turn 51 to 60%. Keep betting the hands that improve or block the "
        "caller's continuing hands; give up with the rest.",
        "<b>Your betting range should split into strong hands and bluffs.</b> Medium hands check and try to "
        "reach a cheap showdown. On a river with a 75% bet, about 30% of bets should be bluffs.",
        "<b>Size up when the river gives you the nuts.</b> When a completed straight or flush favours your range, "
        "the best single size moves from about 75% pot to 125% or more.",
        "<b>Most heads-up pots never reach showdown:</b> only 21 to 38% do. Folding and making the other player fold "
        "is the game.",
    ]),
    P("2.5 Calling bets", "h2"),
    fig("fig1_mdf", "Figure 4. Calling frequency against the minimum defence frequency (MDF), from the river-calls "
        "study.", folder=os.path.join(REP, "river-calls", "img")),
    *bullets([
        "<b>Defend close to MDF = pot / (pot + bet)</b>: about 57% against a 75% bet, about 20% against a 4x all-in.",
        "<b>But fold more against a player who has run out of bluffs.</b> On dry boards where the bettor already "
        "bluffs all its air, the correct call frequency was 41% against a 57% MDF.",
        "<b>Call with hands whose equity against the betting range beats bet / (pot + 2 x bet).</b> That is 30% for "
        "a 75% bet and 44% for an all-in.",
        "<b>Among borderline hands, call with the ones that block the bettor's value hands</b> and don't block its "
        "bluffs.",
        "<b>On scary rivers (paired boards, completed draws), call just as often but with stronger hands.</b> "
        "Two pair becomes a bluff-catcher on a paired board; sets fold against overbets on four-flush boards.",
    ]),
    P("2.6 Beating real heads-up opponents", "h2"),
    P("The solver's strategy can't lose, but real opponents leave money on the table that equilibrium play doesn't "
      "collect. These adjustments are standard poker theory rather than solver output:"),
    table([["Opponent tendency", "How you spot it", "Adjustment"],
           ["Folds too much", "Rarely calls the turn and river, gives up after a check-raise",
            "Bluff more, especially on scary turns and rivers; c-bet wider; value-bet a little thinner is fine"],
           ["Calls too much", "Calls down with weak pairs, rarely raises",
            "Stop bluffing; bet medium-strength hands for value; use bigger sizes with strong hands"],
           ["Too aggressive", "Bets whenever checked to, raises often",
            "Check strong hands to let them bluff; call down lighter; check-raise more for value"],
           ["Too passive", "Bets mostly with strong hands, checks back a lot",
            "Fold more to their bets and raises; take free cards; bet more when checked to"]],
          [W * 0.18, W * 0.32, W * 0.5]),

    P("Part 3. Multiway", "h1"),
    P("With three or more players there is no solver equilibrium to copy: CFR is only guaranteed to find one with "
      "two players, and this project's solver is heads-up only. The guidance below comes from Monte Carlo equities "
      f"({M['trials']:,} deals per point, with each opponent's hand drawn from a 'playable' top-40% range) and from "
      "the arithmetic of betting into several players."),
    P("3.1 Equity gets split", "h2"),
    fig("m1_preflop", "Figure 5. Preflop all-in equity against 1 to 5 opponents (left), and the same equity divided by a "
        "fair share, 1 / (players), on the right."),
    *bullets([
        f"<b>Big pairs gain relative value.</b> AA's equity falls from {pc(pre['AA'][0])} to {pc(pre['AA'][4])} "
        f"against five opponents, but that is {fair('AA', 5):.1f} times a fair share, up from {fair('AA', 1):.1f}.",
        f"<b>Offsuit broadway hands lose it.</b> K9o drops to {fair('K9o', 5):.1f} times a fair share, and AQo "
        f"falls from {fair('AQo', 1):.2f} to {fair('AQo', 5):.2f}. These hands make second-best pairs that lose big "
        "pots to better kickers.",
        f"<b>Suited connectors and small pairs climb</b> (76s from {fair('76s', 1):.2f} to {fair('76s', 5):.2f}). "
        "Raw equity understates them: when they hit straights, flushes or sets in a multiway pot, several players "
        "can pay them off.",
        "<b>Lesson:</b> when you expect several players, tighten up on offsuit hands like K9o and AQo, and play "
        "pairs and suited connectors for their big-hand potential.",
    ]),
    P("3.2 Players behind you", "h2"),
    fig("m5_premium_behind", "Figure 6. Chance that at least one player still to act holds QQ+ or AK, by number of "
        "players behind (random hands).", width=W * 0.85),
    P(f"With one player behind, a premium hand is waiting {pc(pb[0])} of the time; with eight, {pc(pb[7])}. That is "
      "why opening ranges are tighter from early position, and why a raise from a player who has many others "
      "behind deserves more respect."),
    P("3.3 On the flop: made hands shrink, strong draws hold", "h2"),
    fig("m2_flop", "Figure 7. Equity to the river on Ks 9h 4h against 1 to 4 opponents holding playable hands."),
    *bullets([
        f"<b>One pair loses value fast.</b> Top pair with a weak kicker falls from "
        f"{pc(fl['Top pair, weak kicker']['equity'][0])} against one player to "
        f"{pc(fl['Top pair, weak kicker']['equity'][3])} against four; middle pair from "
        f"{pc(fl['Middle pair']['equity'][0])} to {pc(fl['Middle pair']['equity'][3])}, below a fair share.",
        f"<b>Strong draws hold up.</b> The nut flush draw drops only from {pc(fl['Nut flush draw']['equity'][0])} to "
        f"{pc(fl['Nut flush draw']['equity'][3])}, still nearly twice a fair share against four. A made flush usually "
        "wins however many players are in.",
        f"<b>Sets stay dominant</b> ({pc(fl['Set of nines']['equity'][3])} against four).",
        "<b>Lesson:</b> multiway, value comes from two pair or better and from strong draws. One pair, even top pair, "
        "becomes a hand for pot control.",
    ]),
    P("3.4 Bluffing and defending", "h2"),
    fig("m3_bluff_defend", "Figure 8. Left: how often each opponent must fold for a pure bluff to break even, assuming "
        "they decide independently. Right: the matching share each player needs to defend so the bluff doesn't profit."),
    *bullets([
        "<b>A bluff must get through everyone.</b> A pot-sized bluff needs 50% folds from one opponent, but 71% from "
        "each of two and 79% from each of three. Real players fold even less multiway, because each one hopes "
        "another will call. <b>So bluff rarely, and mainly with draws that can still win when called.</b>",
        "<b>Defence is shared.</b> Against a pot-sized bet, one opponent must defend 50%, but each of three only "
        "about 21%. <b>So fold more multiway</b>, especially early in the order with players still to act behind "
        "you, and leave bluff-catching to the last player.",
    ]),
    P("3.5 Drawing", "h2"),
    fig("m4_drawing", "Figure 9. Equity needed to call when other players have already called the bet in front of you, "
        "against a flush draw's chance of completing."),
    *bullets([
        "<b>Callers in front improve your price.</b> With two callers ahead, a 75% bet needs only about 19% equity, "
        "so a flush draw can call on direct odds alone.",
        "<b>Draw to the nuts.</b> In a multiway pot someone else often holds a better draw. A low flush or the "
        "low end of a straight can complete and still lose a big pot.",
        "<b>Implied odds are bigger</b> because several opponents can pay you off when you hit.",
    ]),
    P("3.6 Position and value", "h2"),
    *bullets([
        "<b>Position matters even more.</b> Acting last, you see everyone's decision. In the middle you can be "
        "\"sandwiched\": you call a bet, then someone behind raises.",
        "<b>Initiative counts for less.</b> A preflop raiser's range advantage fades with each extra caller, so "
        "c-bet far less often multiway. Bet strong hands and strong draws; check most of the rest.",
        "<b>Value-bet strong hands bigger.</b> Several opponents means more chances that someone has something to "
        "call with, and draws must pay to see cards. Thin value bets with one pair disappear.",
    ]),

    P("Part 4. Side by side", "h1"),
    table([["", "Heads-up", "Multiway"],
           ["Preflop hands", "Wide; position and range matter most", "Tighter; favour pairs, suited aces and connectors; "
            "avoid dominated offsuit hands"],
           ["Flop c-bet", "Often, small, when your range is ahead", "Rarely; strong hands and strong draws"],
           ["Bluffing", "Balanced, about a third of river bets", "Rare; semi-bluffs mostly"],
           ["Defending", "Close to MDF, adjusted for bluff supply", "Much less per player; the last player defends most"],
           ["Value betting", "Thin value with top pair works", "Two pair or better; bet bigger"],
           ["Drawing", "Price from one bettor; check-raise draws as semi-bluffs",
            "Better direct and implied odds; draw to the nuts"],
           ["Key question", "Whose range does this board favour?", "Is my hand good against everyone?"]],
          [W * 0.18, W * 0.38, W * 0.44]),

    P("Part 5. Winning away from the table", "h1"),
    *bullets([
        "<b>Game selection is the biggest edge of all.</b> Your win rate depends on the gap between you and your "
        "opponents more than on your absolute skill.",
        "<b>Bankroll.</b> Variance is large even for winning players. Keep enough buy-ins that a normal downswing "
        "doesn't force you down in stakes or out of the game.",
        "<b>Tilt.</b> Most losing sessions are decided by a few emotional decisions. Stop when you notice them.",
        "<b>Review your hands.</b> Use the solver and the database on your own hands: find the spots you play "
        "differently from equilibrium, and check whether the difference is a deliberate exploit or a leak.",
    ]),

    P("Limits", "h1"),
    *bullets([
        "Heads-up figures come from simplified solves: one preflop scenario (big blind against the button), two flop "
        "sizes, one size on later streets and one raise per street.",
        "Multiway equities are all-in equities. They don't include implied odds, reverse implied odds or how "
        "well hands play after the flop, and opponents' hands are drawn independently from one fixed range.",
        "The bluffing and defence arithmetic assumes players fold independently; real players adjust to each other.",
        "Part 2.6 and Part 5 are standard poker theory, not solver output.",
    ]),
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
    canvas.drawString(20 * mm, 12 * mm, "Winning at heads-up and multiway poker: notes from the pokersolver project")
    canvas.drawRightString(A4[0] - 20 * mm, 12 * mm, f"Page {d.page}")
    canvas.restoreState()


doc = SimpleDocTemplate(OUT, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm,
                        bottomMargin=20 * mm, title="Winning at Heads-Up and Multiway Poker", author="pokersolver")
doc.build(story, onFirstPage=footer, onLaterPages=footer)
print("wrote", OUT)
