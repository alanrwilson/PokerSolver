"""Assemble the street-by-street betting report from summary.json and the charts."""
import json
import os
import sys

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "flop-study"))
import layout  # noqa: E402
from layout import P, W, bullets, callout, figure, table  # noqa: E402

S = json.load(open(os.path.join(HERE, "summary.json")))
B = list(S.values())
IMG = os.path.join(HERE, "img")
OUT = sys.argv[1]
STREETS = ["flop", "turn", "river"]


def pc(x):
    return "–" if x is None else f"{x:.0%}"


def vals(fn):
    return [fn(b) for b in B if fn(b) is not None]


def rng(fn):
    v = vals(fn)
    return f"{min(v):.0%} to {max(v):.0%}"


def mean(fn):
    v = vals(fn)
    return sum(v) / len(v)


def unopened(s, who):
    return lambda b: b["streets"][s][who]["bet_when_unopened"]


def line(s, who, ln):
    return lambda b: b["streets"][s][who]["by_line"].get(ln, {}).get("bet")


def share(s, who):
    return lambda b: b["streets"][s][who]["aggr_share"]


def of_river(who):
    return lambda b: b["streets"]["river"][who]["aggr_share"] / b["reach"]["river"]


def vs(s, who, k):
    return lambda b: (b["streets"][s][who]["vs_bet"] or {}).get(k)


n = len(B)
story = [
    P("Betting on every street", "title"),
    P(f"How often each player should bet on the flop, turn and river, and how many hands are still betting "
      f"by the river. {n} flops solved to the end of the hand with the pokersolver project, December 2026.",
      "subtitle"),
    callout([
        "<b>The short version.</b> The player in position bets most flops when checked to "
        f"({pc(mean(unopened('flop', 'IP')))} on average) but far fewer turns "
        f"({pc(mean(unopened('turn', 'IP')))}) and rivers ({pc(mean(unopened('river', 'IP')))}). "
        f"Only about {pc(mean(lambda b: b['reach']['river']))} of hands reach the river. "
        f"By then each player bets or raises in about {pc(mean(share('river', 'IP')))} (IP) and "
        f"{pc(mean(share('river', 'OOP')))} (OOP) of all hands dealt: roughly one river in three for each "
        "player. Whoever bet and was called on the turn keeps betting the river more than half the time; the "
        "player who called almost never leads.",
    ]),
    P("Key findings", "h1"),
]
story += bullets([
    f"<b>Flop: the button bets a lot.</b> After a check it bet {rng(unopened('flop', 'IP'))} of the time. "
    f"The big blind led {rng(unopened('flop', 'OOP'))}, highest on 6-5-4. (The earlier flop study found these "
    "leads gain almost nothing over checking.)",
    f"<b>Turn: betting halves.</b> The button bet {rng(unopened('turn', 'IP'))} when checked to. After its flop "
    f"bet was called it fired a second barrel {rng(line('turn', 'IP', 'IP bet, OOP called'))} of the time.",
    f"<b>River: the aggressor keeps going, the caller doesn't.</b> After betting the turn and being called, "
    f"the button bet the river {rng(line('river', 'IP', 'IP bet, OOP called'))} of the time when checked to; the "
    f"big blind, having called, led only {rng(line('river', 'OOP', 'IP bet, OOP called'))}.",
    f"<b>Checked-through rivers are contested by both.</b> When the turn went check-check, the big blind bet the "
    f"river {rng(line('river', 'OOP', 'checked through'))} and the button {rng(line('river', 'IP', 'checked through'))} "
    "when checked to. After a checked turn neither player has shown strength, so both bet a mix of value and bluffs about a third of the time.",
    f"<b>Few hands are left by the river.</b> {rng(lambda b: b['reach']['river'])} of hands reached the river and "
    f"{rng(lambda b: b['showdown'])} reached showdown. The dry K-8-3 board ended earliest; the connected boards and A-7-2 "
    "went furthest.",
    f"<b>River betting as a share of everything dealt.</b> The button bet or raised the river in "
    f"{rng(share('river', 'IP'))} of all hands, the big blind in {rng(share('river', 'OOP'))}. As a share of the hands "
    f"that got there, that is {rng(of_river('IP'))} for the button and {rng(of_river('OOP'))} for the big blind.",
    f"<b>Folding goes up street by street.</b> Facing a bet, the big blind folded {pc(mean(vs('flop', 'OOP', 'fold')))} "
    f"on the flop, {pc(mean(vs('turn', 'OOP', 'fold')))} on the turn and {pc(mean(vs('river', 'OOP', 'fold')))} on the "
    "river (averages), because bets get bigger relative to the pot and ranges get more polarised.",
])

story += [P("1. How the simulations worked", "h1"),
          P("The same single-raised pot as the flop-texture study: button (IP) opened, big blind (OOP) called, pot 10, "
            "stacks 50 behind. Ranges: big blind 99-22, A9s-A2s, KTs-K9s, QTs, J9s+, T9s-54s, AJo-ATo, KJo, QJo "
            "(no 3-bet hands); button AA-22, A2s+, K9s+, QTs+, JTs, T9s-76s, ATo+, KJo+, QJo."),
          P("<b>Betting options.</b> Flop: 33% or 75% of the pot. Turn and river: 75%. One raise to the size of the "
            "pot on every street, plus all-in. Each board was solved until a perfect counter-strategy could gain "
            "less than 0.75% of the pot (5 to 13 minutes per board)."),
          P("<b>Counting.</b> After solving, the whole game tree was walked with both players' strategies over every "
            "turn and river card, so each decision is weighted by how often it actually happens. \"Bets when "
            "checked to\" or \"leads\" means the player could bet without facing a bet; \"share of hands dealt\" "
            "counts every hand that started on the flop, including those that ended earlier.")]
rows = [["Board", "Type", "Reach turn", "Reach river", "Showdown", "Expl."]]
for b in B:
    rows.append([f"{b['key']} ({' '.join(b['board'][i:i + 2] for i in (0, 2, 4))})", b["name"], pc(b["reach"]["turn"]),
                 pc(b["reach"]["river"]), pc(b["showdown"]), f"{b['exploitability']:.2f}%"])
story.append(table(rows, [36 * mm, 50 * mm, 22 * mm, 22 * mm, 22 * mm, 18 * mm]))

story += [P("2. How often each player bets, street by street", "h1")]
story.append(figure(f"{IMG}/fig1_bet_by_street.png",
                    "Figure 1. How often each player bets when no bet is in front of them. Bars are the average of "
                    "the boards; dots are the individual boards."))
rows = [["Board", "Flop OOP", "Flop IP", "Turn OOP", "Turn IP", "River OOP", "River IP"]]
for b in B:
    rows.append([b["key"]] + [pc(b["streets"][s][w]["bet_when_unopened"]) for s in STREETS for w in ("OOP", "IP")])
story.append(table(rows, [28 * mm] + [23.5 * mm] * 6))
story.append(P("OOP = how often the big blind bets first on that street; IP = how often the button bets when "
               "checked to.", "caption"))

story += [P("3. It depends on who bet last", "h1"),
          P("Turn and river betting depends heavily on what happened on the street before. The player who bet and "
            "was called keeps the initiative; the player who called rarely bets into them.")]
story.append(figure(f"{IMG}/fig4_by_line.png",
                    "Figure 2. Betting frequency (no bet faced) on the turn and river, split by how the previous street "
                    "went. Averages of the boards."))
story += bullets([
    f"<b>Barrelling.</b> The button c-bet the flop {rng(lambda b: b['barrels']['flop'])}, bet the turn again "
    f"{rng(lambda b: b['barrels']['turn'])} after being called, and the river {rng(lambda b: b['barrels']['river'])} "
    "after being called twice. The river barrel rate is higher than the turn one because the turn bet already "
    "split the range: by the river the button has strong hands and busted draws, and both want to bet.",
    f"<b>The caller doesn't lead.</b> After calling the button's bet, the big blind led the turn "
    f"{rng(line('turn', 'OOP', 'IP bet, OOP called'))} and the river {rng(line('river', 'OOP', 'IP bet, OOP called'))} "
    "of the time.",
    f"<b>The big blind's own barrels.</b> When the big blind bet and was called, it bet again "
    f"{rng(line('turn', 'OOP', 'OOP bet, IP called'))} on the turn and {rng(line('river', 'OOP', 'OOP bet, IP called'))} "
    "on the river.",
])

story += [P("4. What is left by the river", "h1")]
story.append(figure(f"{IMG}/fig2_funnel.png", "Figure 3. How far hands get, averaged over the boards."))
story.append(figure(f"{IMG}/fig3_river_share.png",
                    "Figure 4. For each board: the share of all hands dealt that reach the river, and the share in "
                    "which each player bets or raises the river. Both can bet in the same hand (a bet and a raise)."))
rows = [["Board", "Reach river", "IP bets/raises river", "OOP bets/raises river", "IP, of river hands",
         "OOP, of river hands"]]
for b in B:
    r = b["reach"]["river"]
    ip, oop = b["streets"]["river"]["IP"]["aggr_share"], b["streets"]["river"]["OOP"]["aggr_share"]
    rows.append([b["key"], pc(r), pc(ip), pc(oop), pc(ip / r), pc(oop / r)])
story.append(table(rows, [24 * mm, 24 * mm, 32 * mm, 34 * mm, 28 * mm, 28 * mm]))

story += [P("5. Facing a bet", "h1")]
story.append(figure(f"{IMG}/fig5_vs_bet.png",
                    "Figure 5. What each player does when facing a bet, by street (averages of the boards)."))
story += bullets([
    "Both players fold more as the hand goes on. Flop bets are small and ranges are wide, so most pairs and "
    "draws continue; by the river bets are 75% of the pot into polarised ranges, and only hands that beat "
    "the bluffs can call.",
    "The button folds less than the big blind on the flop: its range is stronger and it closes the action.",
])

story += [P("6. Practical guide", "h1")]
rows = [["Situation", "Button (IP)", "Big blind (OOP)"],
        ["Flop, first decision", f"Bet {pc(mean(unopened('flop', 'IP')))} when checked to (mostly small)",
         f"Mostly check. The solver leads {pc(mean(unopened('flop', 'OOP')))}, but leading gains little"],
        ["Turn after button's flop bet was called", f"Bet again about {pc(mean(line('turn', 'IP', 'IP bet, OOP called')))}",
         f"Check almost always (leads {pc(mean(line('turn', 'OOP', 'IP bet, OOP called')))})"],
        ["Turn after flop checked through", f"Bet about {pc(mean(line('turn', 'IP', 'checked through')))}",
         f"Bet about {pc(mean(line('turn', 'OOP', 'checked through')))}"],
        ["River after button bet turn and was called", f"Bet about {pc(mean(line('river', 'IP', 'IP bet, OOP called')))}",
         f"Check almost always (leads {pc(mean(line('river', 'OOP', 'IP bet, OOP called')))})"],
        ["River after turn checked through", f"Bet about {pc(mean(line('river', 'IP', 'checked through')))}",
         f"Bet about {pc(mean(line('river', 'OOP', 'checked through')))}"],
        ["Facing a 75% river bet", f"Fold about {pc(mean(vs('river', 'IP', 'fold')))}",
         f"Fold about {pc(mean(vs('river', 'OOP', 'fold')))}"]]
story.append(table(rows, [58 * mm, 56 * mm, 56 * mm]))
story += [P("7. Limits", "h1")]
story += bullets([
    "One pair of ranges, one stack depth (stacks five times the pot) and a small set of bet sizes. Deeper stacks "
    "and more sizes change the numbers, especially on the turn and river.",
    f"{n} boards. They cover the common families (ace-high, king-high, broadway, middling two-tone, low connected, "
    "paired) but not every texture.",
    "Exploitability under 0.75% of the pot. Rare lines (a few percent of hands) carry more noise than common ones.",
])

doc = SimpleDocTemplate(OUT, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm,
                        bottomMargin=20 * mm, title="Betting on every street", author="pokersolver")


def footer(canvas, d):
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(layout.MUTED)
    canvas.drawString(20 * mm, 12 * mm, "Betting on every street: findings from the pokersolver project")
    canvas.drawRightString(A4[0] - 20 * mm, 12 * mm, f"Page {d.page}")
    canvas.restoreState()


doc.build(story, onFirstPage=footer, onLaterPages=footer)
print("built", OUT)
