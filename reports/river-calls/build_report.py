"""Report: how OOP and IP call large river bets. Built from results.json / results_same.json and the charts."""
import json
import os
import sys

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, SimpleDocTemplate

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "flop-study"))
from layout import MUTED, P, S as STYLES, W, bullets, callout, figure, table  # noqa: E402

STYLES["h1"].keepWithNext = STYLES["h2"].keepWithNext = 1

R = json.load(open(os.path.join(HERE, "results.json")))
RS = json.load(open(os.path.join(HERE, "results_same.json")))
D = json.load(open(os.path.join(HERE, "results_danger.json")))
IMG = os.path.join(HERE, "img")
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "river-calls.pdf")
SIZES = sorted({r["size"] for r in R.values()})
BOARDS = list(dict.fromkeys(r["key"] for r in R.values()))
SIZE_NAME = {0.33: "33%", 0.75: "75%", 1.25: "125%", 2.0: "200%", 4.0: "All-in (400%)"}
BOARD_TEXT = {"K8352": "K♥8♦3♣5♠2♦", "A72J4": "A♠7♦2♣J♥4♠", "T9642": "T♥9♥6♣4♦2♠", "T9642h": "T♥9♥6♣4♦2♥"}


def pc(x):
    return f"{x:.0%}"


def rng(values):
    lo, hi = min(values), max(values)
    return f"{lo:.0%}" if round(lo, 2) == round(hi, 2) else f"{lo:.0%} to {hi:.0%}"


def at(res, size, fn):
    return [fn(r) for r in res.values() if r["size"] == size]


expl = max(r["exploitability"] for res in (R, RS, D) for r in res.values())
DKEYS = list(dict.fromkeys(r["key"] for r in D.values()))
BASE = {"pair": "K8352", "wetpair": "T9642", "flush": "KhhX2c", "flush4": "KhhX2c", "straight": "J9432",
        "straight4": "8762Q"}


def dcall(key, size, cls):
    v = D[f"{key}@{size}"]["mixes"]["oop_calls"]["caller"].get(cls)
    return "–" if v is None or v[0] < 0.01 else pc(v[1])


def dbets(key, size):
    m = D[f"{key}@{size}"]["mixes"]["oop_calls"]["bets"]
    return ", ".join(f"{c.lower()} {v:.0%}" for c, v in sorted(m.items(), key=lambda t: -t[1]) if v >= 0.05)

story = [
    P("Calling Large River Bets", "title"),
    P("How often the in-position and out-of-position players call river bets from a third of the pot up to a 4x "
      "all-in, which hands they call with, and why, including paired and draw-completing rivers.", "subtitle"),
    callout([
        "<b>Key findings</b>",
        "&bull; Callers defend close to, and slightly under, the minimum defence frequency (MDF): about 70% against "
        "a third-pot bet, about 17% against an all-in.",
        "&bull; MDF only binds while the bettor has spare bluffs. On dry high boards the bettor already bluffs all of its "
        "air, so the caller can fold well beyond MDF.",
        "&bull; Which hands call is set by pot odds: a hand calls when its equity against the betting range beats "
        "bet / (pot + 2 x bet). Only hands near that line mix.",
        "&bull; Among those borderline hands, blockers decide: hands that remove the bettor's value hands call far more "
        "than hands that remove its bluffs.",
        "&bull; OOP calls less than IP. Part of that is OOP's weaker range, but even with identical ranges OOP calls "
        "3 to 8 points less, because its best hands have already led out. The gap closes against all-ins.",
        "&bull; Danger rivers (paired boards, completed flushes and straights) hardly change how often you call. They "
        "change which hands call, polarize the betting range, and shift the advantage to whichever range made "
        "the strong hands.",
    ]),

    P("1. Set-up", "h1"),
    P("Each solve is a single river decision. OOP checks or bets; if OOP checks, IP checks or bets; the player facing a "
      "bet can only fold or call. Each tree allows exactly one bet size, so the size can be studied on its own. "
      f"Pot 10, stacks 40, so the 400% bet is all-in. Every solve is within {expl:.2f}% of the pot of equilibrium."),
    table([["Board", "Cards", "Character"]] +
          [[b, BOARD_TEXT[b].replace("♥", "h").replace("♦", "d").replace("♣", "c").replace("♠", "s"),
            R[f"{b}@0.33"]["name"]] for b in BOARDS],
          [W * 0.18, W * 0.3, W * 0.52]),
    P("Ranges are the street study's single-raised-pot ranges: big blind (OOP) against the button (IP). A second run "
      "gives both players the button's range so that position can be separated from range strength."),

    P("2. How much of the range calls", "h1"),
    P("The minimum defence frequency is pot / (pot + bet): the share of its range a player must continue with so that "
      "a pure bluff doesn't profit automatically. The solves track it closely at every size:"),
    figure(os.path.join(IMG, "fig1_mdf.png"),
           "Figure 1. Share of the range that calls, averaged over the four boards, against MDF."),
    table([["Bet size", "MDF", "IP calls a lead", "OOP calls, normal ranges", "OOP calls, identical ranges"]] +
          [[SIZE_NAME[s], pc(1 / (1 + s)), rng(at(R, s, lambda r: r["ip_calls"]["call"])),
            rng(at(R, s, lambda r: r["oop_calls"]["call"])), rng(at(RS, s, lambda r: r["oop_calls"]["call"]))]
           for s in SIZES],
          [W * 0.18, W * 0.12, W * 0.2, W * 0.25, W * 0.25]),
    *bullets([
        "Calling falls in step with bet size, from about 70% against a third-pot bet to about 17% against an all-in.",
        "Nobody calls more than MDF. IP stays within a few points of it; OOP sits further below, most of all on "
        "the dry boards.",
        "The bettor's bluff share rises with size, close to the theoretical bet / (pot + 2 x bet): about 30% of bets "
        "at 75%, about 40% at 200% and above.",
    ]),

    P("3. When MDF doesn't bind: spare bluffs", "h1"),
    P("MDF assumes the bettor can add more bluffs if the caller folds too much. That is only true while it has weak "
      "hands left that it hasn't already bluffed with."),
    figure(os.path.join(IMG, "fig2_spare_bluffs.png"),
           "Figure 2. Left: share of IP's pure air (under 10% equity) that bets 75% after OOP checks. Right: how often "
           "OOP then calls, against the 57% MDF."),
    *bullets([
        "<b>Dry high boards (K8352, A72J4):</b> IP's range is strong and has only 6% air, and it bets every one of "
        "those hands. With no spare bluffs, IP can't punish over-folding, so OOP calls just 41 to 44% against a 57% "
        "MDF.",
        "<b>Connected boards where draws missed:</b> IP has 15 to 23% air and bluffs only part of it. If OOP folded "
        "too much, IP would simply bluff more, so OOP defends nearer MDF (49 to 51%).",
        "<b>The practical rule:</b> against a range that is short of bluffs, folding more than MDF is correct. "
        "Missed draws are what give a bettor spare bluffs.",
    ]),

    P("4. Which hands call: pot odds", "h1"),
    P("With no raising, calling is worth equity x (pot + 2 x bet) - bet, so a call needs equity above "
      "bet / (pot + 2 x bet) against the betting range: 20%, 30%, 36%, 40% and 44% for the five sizes."),
    figure(os.path.join(IMG, "fig3_threshold.png"),
           "Figure 3. Calling frequency by the caller's equity against the betting range, pooled over boards and both "
           "positions. Dotted lines mark the equity each size needs."),
    *bullets([
        "Each size produces a sharp switch close to its dotted line. Hands comfortably above it always call; hands "
        "below it always fold.",
        "Bigger bets push the line to the right. Against an all-in, hands with more than 50% equity against the "
        "betting range always call, while hands with 40 to 50% call only 12 to 19% of the time.",
        "The few hands right at the line mix their calls. Those are the bluff-catchers, and section 5 shows what "
        "decides them.",
    ]),

    P("5. Blockers decide the borderline hands", "h1"),
    P("For each spot the mixed bluff-catchers (equity 25 to 75%, calling between 2% and 98%) were ranked by a blocker "
      "score: the share of the bettor's value hands their cards remove, minus the share of its bluffs they remove. "
      "Figure 4 compares the best-blocking third with the worst-blocking third."),
    figure(os.path.join(IMG, "fig4_blockers.png"),
           "Figure 4. Call frequency of the worst- and best-blocking third of the mixed bluff-catchers. Spots with at least "
           "15 such hands; IP spots only where OOP leads at least 10% of the time.", width=W * 0.85),
    *bullets([
        "In 17 of 18 spots, the hands that block value and unblock bluffs call more, often by 40 to 80 points. "
        "On K8352 facing a 125% bet, OOP's best-blocking third calls 94% against 13% for the worst.",
        "Against big bets, which cards you hold matters more than a small difference in hand strength.",
    ]),

    P("6. Position", "h1"),
    *bullets([
        "<b>With normal ranges</b>, OOP calls up to 14 points less than IP at the same size. Much of that is OOP "
        "holding the big blind's weaker range.",
        "<b>With identical ranges</b>, OOP still calls 3 to 8 points less. On the river, acting first means "
        "splitting the range: OOP leads some of its best hands, so the range it checks and then defends is weaker. "
        "IP, facing a lead, defends its whole range.",
        "<b>The gap closes as bets grow.</b> Against an all-in both call 15 to 18%, because only the strongest hands "
        "and the best-blocking bluff-catchers can continue.",
    ]),

    KeepTogether([P("7. Which size pays best", "h1"),
                  figure(os.path.join(IMG, "fig5_ev.png"),
                         "Figure 5. IP's expected value by bet size when only that one size is available "
                         "(circles mark the best).")]),
    *bullets([
        "With one size available, 75 to 125% earns IP the most on every board. Overbets get fewer calls and need more "
        "bluffs to back them, which a strong but air-light range doesn't have.",
        "Real strategies mix several sizes. Overbets usually work as one option within a mixed strategy, taken by "
        "the most polarized part of the range.",
    ]),

    P("8. Danger rivers: paired boards and completed draws", "h1"),
    P("A second set of solves repeats the experiment on rivers that pair the board or complete an obvious flush or "
      "straight. Each is matched with a safe river on the same first four cards, so the river card is the only "
      "difference."),
    table([["Board", "Cards", "River", "Compared with"]] +
          [[k, D[f"{k}@0.75"]["board"], D[f"{k}@0.75"]["name"],
            "–" if D[f"{k}@0.75"]["role"] == "safe" else BASE[D[f"{k}@0.75"]["group"]]] for k in DKEYS],
          [W * 0.15, W * 0.22, W * 0.4, W * 0.23]),
    KeepTogether([P("Danger rivers don't change how often you call", "h2"),
                  figure(os.path.join(IMG, "fig6_danger_calls.png"),
                         "Figure 6. How often OOP calls on each danger river and on its safe counterpart, facing 75% "
                         "and 200% bets.")]),
    P("The calling frequency barely moves: it stays within a few points of the safe river and below MDF at every "
      "size. How many hands call is still set by the bet size and by how many bluffs the bettor has. Folding more just "
      "because the card looks scary would let the bettor's bluffs, which are now more believable, win too often."),
    P("They change which hands call", "h2"),
    P("The calling threshold moves up the hand rankings. Hands that were value bets become bluff-catchers, and "
      "bluff-catchers become folds. OOP's calling frequency by hand class:"),
    table([["Board", "Bet", "One pair", "Two pair", "Trips", "Straight", "Flush"]] +
          [[k, SIZE_NAME[sz]] + [dcall(k, sz, c) for c in ("Pair", "Two pair", "Trips", "Straight", "Flush")]
           for k, sz in (("K8352", 0.75), ("K835K", 0.75), ("T9649", 2.0), ("Khhh2h", 2.0), ("87629", 2.0))],
          [W * 0.16, W * 0.12, W * 0.144, W * 0.144, W * 0.144, W * 0.144, W * 0.144]),
    *bullets([
        "<b>Paired rivers:</b> one pair becomes the bottom of the range and two pair becomes the bluff-catcher. "
        "Against a 200% bet, two pair calls only 26 to 32%.",
        "<b>Four to a flush:</b> against a 200% bet, sets and straights fold, and even flushes call only 66% because "
        "the small flushes mix.",
        "<b>Four to a straight:</b> against a 200% bet, two pair (1%) and sets (9%) are folds, and only straights "
        "continue.",
    ]),
    P("Betting ranges polarize", "h2"),
    P("The bettor's medium hands drop out, because they can't bet for value into a range that only continues with "
      "better. What IP bets at 200% after OOP checks:"),
    table([["Board", "IP's betting range at 200%"]] +
          [[k, dbets(k, 2.0)] for k in ("J9432", "J943T", "KhhX2c", "Khhh2h", "8762Q", "87629")],
          [W * 0.18, W * 0.82]),
    KeepTogether([P("Whose range the river card helps matters most", "h2"),
                  figure(os.path.join(IMG, "fig7_who_it_helps.png"),
                         "Figure 7. Left: each player's share of hands with 80%+ equity against the other's range, from "
                         "the safe river to the danger river. Right: the change in IP's expected value (75% bet, pot 10).")]),
    *bullets([
        "<b>A river can be dangerous for the bettor.</b> On 87629 the big blind's suited connectors make straights: "
        "OOP's strong share rises from 18% to 31%, IP loses 1.7 chips of a 10-chip pot, and OOP leads 52% of the "
        "time into a 75% size.",
        "<b>A river can also help the bettor.</b> On J943T the button holds KQ and Q8: IP's strong share rises "
        "from 22% to 33%, IP gains 1.4 chips, and OOP almost stops leading (31% to 6%).",
        "<b>A flush completing on K8 two-tone</b> evens up the strong hands (about 20% each), costing IP about half "
        "a chip.",
        "<b>Paired rivers are the least dangerous.</b> They hardly change who is ahead; they move one pair to the "
        "bottom of the range.",
    ]),
    figure(os.path.join(IMG, "fig8_danger_sizes.png"),
           "Figure 8. IP's EV at each size relative to the 75% bet. When the river gives IP more strong hands, bigger "
           "bets stop losing value; on the matching safe rivers they lose it steadily."),
    P("When the river gives the bettor the strong hands, the best size moves up. On the four-flush board IP's EV "
      "peaks at 125 to 200%, and on J943T it is highest all-in, while the matching safe rivers peak at 75%. "
      "With identical ranges, OOP's calling frequency on danger boards is the same as on safe ones (47 to 51% "
      "against 75%), so it is range composition, not position, that makes these rivers hard."),

    P("9. Limits", "h1"),
    *bullets([
        "These are single-street river solves using preflop ranges. Real river ranges have been narrowed by earlier "
        "streets, and are usually more polarized for the bettor and more capped for the caller.",
        "That matters most for the danger rivers: in practice, the "
        "player who called the flop and turn holds most of the draws. So in a real hand, completed draws usually help "
        "the caller more than shown here.",
        "No raises are allowed, so the caller can't check-raise, which simplifies OOP's position.",
        "IP's calling numbers at 125% and above come from lines OOP rarely uses (it leads 0 to 13% of the time there).",
        "Equity buckets and the blocker score are measured against the betting range at the decision, as the solver "
        "sees it.",
    ]),
    callout([
        "<b>In one line</b>",
        "Call when your equity against the betting range beats bet / (pot + 2 x bet); defend about pot / (pot + bet) "
        "of your range unless the bettor has run out of bluffs; among the borderline hands, call with the ones "
        "that block the bettor's value; and on a scary river, call just as often but with stronger hands.",
    ]),
]


def footer(canvas, d):
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(20 * mm, 12 * mm, "Calling large river bets: notes from the pokersolver project")
    canvas.drawRightString(A4[0] - 20 * mm, 12 * mm, f"Page {d.page}")
    canvas.restoreState()


doc = SimpleDocTemplate(OUT, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm,
                        bottomMargin=20 * mm, title="Calling Large River Bets", author="pokersolver")
doc.build(story, onFirstPage=footer, onLaterPages=footer)
print("wrote", OUT)
