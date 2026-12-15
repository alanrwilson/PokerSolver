"""Report: how paired, monotone and three-to-a-straight flops play, against a dry baseline."""
import json
import os
import sys

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "flop-study"))
from layout import MUTED, P, S as STYLES, W, bullets, callout, figure, table  # noqa: E402



R = json.load(open(os.path.join(HERE, "results.json")))
S = json.load(open(os.path.join(HERE, "summary.json")))
IMG = os.path.join(HERE, "img")
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "problem-flops.pdf")
KEYS = list(R)
CLASSES = ["Two pair or better", "Overpair", "Top pair", "Middle or low pair", "Draw", "Nothing"]


def pc(x):
    return f"{x:.0%}"


def g(f, prefix, size=None):
    return sum(v for k, v in f.items() if k.startswith(prefix) and (size is None or f"({size}%)" in k))


def vs33(k):
    return R[k]["oop_vs_bet"][next(a for a in R[k]["oop_vs_bet"] if "(33%)" in a)]


def class_table(k):
    """Per hand class: share of each range, how often IP bets it when checked to, OOP's response to a 33% bet."""
    o, i, v = R[k]["oop_root"]["by_class"], R[k]["ip_vs_check"]["by_class"], vs33(k)["by_class"]
    rows = [["Hand class", "Share of OOP / IP", "OOP leads", "IP bets when checked to", "OOP vs 33%: fold / raise"]]
    for c in CLASSES:
        oc, ic, vc = o.get(c), i.get(c), v.get(c)
        if not ((oc and oc["share"] >= 0.01) or (ic and ic["share"] >= 0.01)):
            continue
        rows.append([c, f"{pc(oc['share']) if oc else '0%'} / {pc(ic['share']) if ic else '0%'}",
                     pc(g(oc, "Bet")) if oc and oc["share"] >= 0.01 else "–",
                     pc(g(ic, "Bet")) if ic and ic["share"] >= 0.01 else "–",
                     f"{pc(g(vc, 'Fold'))} / {pc(g(vc, 'Raise') + g(vc, 'All'))}" if vc and vc["share"] >= 0.01 else "–"])
    return table(rows, [W * 0.24, W * 0.18, W * 0.14, W * 0.22, W * 0.22])


expl = max(r["exploitability"] for r in R.values())

story = [
    P("Problem Flops", "title"),
    P("How paired, monotone and three-to-a-straight flops play compared with a dry king-high flop, solved through "
      "the river: who the board favours, how each player bets and responds, and how hands play out over the "
      "turn and river.", "subtitle"),
    callout([
        "<b>Key findings</b>",
        "&bull; A problem flop is a problem for the player it misses. High paired and high connected flops (KK5, JT9) play "
        "like a dry king-high board: IP bets almost everything and takes about 76% of the pot.",
        "&bull; Middle and low paired or connected flops (TT4, 552, 987, 654) hit the big blind's pairs and suited "
        "connectors. OOP's share of the pot rises from 25% to between 37% and 50%.",
        "&bull; On those boards OOP fights back: it check-raises 20 to 23% against a small c-bet, and on 987 and 654 "
        "it leads into the raiser more than half the time.",
        "&bull; Monotone flops slow both players down: IP checks back more and bets small, OOP folds less and rarely "
        "raises, and a third of hands reach showdown.",
    ]),

    P("1. Set-up", "h1"),
    P("Nine flops: a dry baseline, three paired, two monotone and three with three to a straight. Big blind (OOP) "
      "against the button (IP) in a single-raised pot. Pot 10, stacks 50. The flop offers 33% and 75% bets; "
      "the turn and river offer 75%; one pot-sized raise per street, and all-in. Every solve is within "
      f"{expl:.2f}% of the pot of equilibrium."),
    table([["Board", "Cards", "Type"]] + [[k, R[k]["board"], R[k]["name"]] for k in KEYS],
          [W * 0.18, W * 0.22, W * 0.6]),
    P("Hands are grouped into classes. Flushes, straights, sets and trips count as <i>two pair or better</i>. "
      "On a paired board a king on KK5 is trips, so <i>top pair</i> doesn't exist there; on 552, pocket pairs "
      "from 66 to 99 count as overpairs. <i>Draw</i> means a flush draw or at least 8 straight outs."),

    P("2. Who the flop favours", "h1"),
    figure(os.path.join(IMG, "fig1_ev.png"),
           "Figure 1. OOP's raw equity (its chance of winning if every hand were checked down) against the share of the "
           "pot it actually expects to win. The gap is equity that IP's position and betting deny."),
    table([["Board", "OOP equity", "EV OOP / IP", "OOP keeps of its equity", "IP gets of its equity"]] +
          [[k, pc(R[k]["oop_root"]["range_equity"]), f"{pc(R[k]['ev'][0] / 10)} / {pc(R[k]['ev'][1] / 10)}",
            f"{R[k]['ev'][0] / 10 / R[k]['oop_root']['range_equity']:.2f}",
            f"{R[k]['ev'][1] / 10 / (1 - R[k]['oop_root']['range_equity']):.2f}"] for k in KEYS],
          [W * 0.16, W * 0.16, W * 0.2, W * 0.24, W * 0.24]),
    *bullets([
        "<b>High boards stay IP's, whatever their shape.</b> KK5r and JT9r give OOP 23 to 24% of the pot, as on "
        "the dry K83r (25%). OOP keeps only 54 to 60% of its equity.",
        "<b>Middle and low boards swing to OOP.</b> On 987r and 654r OOP's range is as strong as IP's, and it keeps "
        "almost all of its equity (0.98 to 0.99). On TT4r and 552r OOP gets back to 37%.",
        "<b>Monotone boards narrow the gap mainly through realization.</b> K83m gives OOP only 3 points more equity "
        "than K83r, but OOP keeps 0.87 of it instead of 0.60, because flush draws and one-card flush hands are hard "
        "to bet off a hand.",
    ]),

    P("3. First actions", "h1"),
    figure(os.path.join(IMG, "fig2_first_actions.png"),
           "Figure 2. Left: OOP's first action. Right: IP's action after OOP checks."),
    *bullets([
        "<b>IP's c-bet reflects how much the board favours it.</b> It bets nearly 100% on K83r, KK5r, TT4r and JT9r, "
        "but checks back 22 to 33% on 552r, K83m, 987r and 654r.",
        "<b>The big size appears only where IP's advantage is strongest:</b> 21% at 75% on KK5r and 13% on JT9r. "
        "On monotone and connected low boards it nearly disappears.",
        "<b>OOP leads when the board is its own.</b> It leads 66% on 987r and 52% on 654r, almost always small, "
        "and 36% on TT4r. On JT9r it leads only 3%.",
    ]),

    P("4. Facing a bet", "h1"),
    figure(os.path.join(IMG, "fig3_vs_cbet.png"),
           "Figure 3. OOP's response to a 33% c-bet."),
    *bullets([
        "<b>Dry and high paired boards:</b> OOP folds about 60% and almost never check-raises (3 to 7%).",
        "<b>Middle and low paired and connected boards:</b> check-raising jumps to 20 to 23%, and folding falls to "
        "37 to 47%.",
        "<b>Monotone boards:</b> OOP folds less than anywhere else (36 to 44%) but check-raises little (5 to 8%). "
        "It calls with its flush draws and one-card flush hands instead of raising.",
    ]),
    P("When OOP leads small, IP rarely folds:"),
    table([["Board", "OOP leads 33%", "IP folds", "IP calls", "IP raises"]] +
          [[k, pc(R[k]["oop_root"]["freqs"][l]), pc(g(v["freqs"], "Fold")), pc(g(v["freqs"], "Call")),
            pc(g(v["freqs"], "Raise") + g(v["freqs"], "All"))]
           for k in KEYS for l, v in R[k]["ip_vs_lead"].items() if "(33%)" in l],
          [W * 0.2] * 5),
    P("On 987r and 654r the lead costs OOP little: IP folds only 8 to 14% and raises 7 to 9%. On the boards that "
      "favour IP, such as K83r, KK5r and JT9r, IP raises a lead 25 to 33% of the time, so OOP rarely leads."),

    P("5. Paired flops", "h1"),
    P("KK5r: high paired", "h2"),
    class_table("KK5r"),
    P("The button's range has far more kings, so IP bets 99 to 100% of every class, using the 75% size 21% of "
      "the time. OOP folds 85% of its unpaired hands and raises only 3% overall."),
    P("TT4r: middle paired", "h2"),
    class_table("TT4r"),
    P("The big blind holds KTs, QTs, JTs, T9s and 44 for trips and a full house, so it check-raises 51% of its strong hands "
      "and 37% of its middle pairs (such as 99 and 88) for protection and thin value. It also check-raises 15% "
      "of its air as bluffs."),
    P("552r: low paired", "h2"),
    class_table("552r"),
    P("Both ranges hold many pocket pairs above the 5. OOP check-raises 58% of its 66 to 99, and IP stops betting "
      "everything: it checks back 23% overall, including 36% of its middle pairs."),

    P("6. Monotone flops", "h1"),
    P("K83m against K83r", "h2"),
    class_table("K83m"),
    *bullets([
        "IP bets only 71 to 87% of each class here, against 98 to 100% on K83r. Top pair bets 79% (100% on K83r).",
        "OOP folds all of its no-flush air (100%) but none of its draws, and check-raises with only 15% of its "
        "draws.",
        "On the turn after a called c-bet, IP fires only 31% (50% on K83r). A fourth card of the suit can change "
        "who's ahead.",
    ]),
    P("975m: monotone and connected", "h2"),
    class_table("975m"),
    P("Adding connectedness gives OOP more strong hands, so it leads 26%. IP still c-bets 92%, nearly all small. "
      "OOP folds only 36%, the lowest of any board."),

    P("7. Three to a straight", "h1"),
    P("JT9r: high", "h2"),
    class_table("JT9r"),
    P("The button holds KQ, AK and AQ, more two pair and more overpairs. IP bets 81% small and 13% big, while OOP "
      "checks 97%. When OOP does have two pair or better, it check-raises 54% of it."),
    P("987r: middle", "h2"),
    class_table("987r"),
    *bullets([
        "OOP holds more strong hands (15% two pair or better, against 8% for IP) and leads 66% of the time, "
        "including 55% of its air.",
        "IP's c-bet drops to 67%. It bets only 41% of its middle pairs and 53% of its draws, because OOP check-raises "
        "21%, including 42% of its draws.",
        "The result is a coin flip: 50% of the pot each.",
    ]),
    P("654r: low", "h2"),
    class_table("654r"),
    P("Similar to 987r, but IP's overpairs (77 and above) give it more to bet with. OOP leads 52% and "
      "check-raises 63% of its draws."),

    P("8. Later streets", "h1"),
    figure(os.path.join(IMG, "fig4_flow.png"),
           "Figure 4. Share of all hands that reach the turn, the river and showdown."),
    table([["Board", "IP bets flop", "Bets turn after flop call", "Bets river after turn call", "Showdown"]] +
          [[k, pc(S[k]["barrels"]["flop"]), pc(S[k]["barrels"]["turn"]), pc(S[k]["barrels"]["river"]),
            pc(S[k]["showdown"])] for k in KEYS],
          [W * 0.16, W * 0.18, W * 0.24, W * 0.24, W * 0.18]),
    *bullets([
        "<b>Boards that favour IP end early.</b> On K83r and KK5r only 42 to 43% of hands see the turn and 21% reach "
        "showdown.",
        "<b>Boards that favour OOP go deep.</b> On 987r, 81% of hands see the turn and 38% reach showdown.",
        "<b>Monotone boards keep pots small.</b> Hands reach showdown 32 to 34% of the time, and IP's turn barrel drops "
        "to 31 to 40%.",
        "<b>The river looks similar everywhere:</b> IP's river barrel stays at 51 to 60% on every board.",
    ]),

    P("9. Summary", "h1"),
    table([["If the flop is...", "Then"],
           ["High and paired, or high and connected (KK5, JT9)",
            "It's IP's board. IP bets almost everything small, with some big bets. OOP folds a lot, rarely raises, "
            "and doesn't lead."],
           ["Middle or low and paired (TT4, 552)",
            "OOP check-raises 20%+ with trips and pairs. IP checks back more on low paired boards."],
           ["Monotone (K83m, 975m)",
            "Both players slow down. Bets are small, raises are rare, OOP folds less, and more hands reach showdown."],
           ["Middle or low and connected (987, 654)",
            "OOP leads small with most of its range. IP's c-bet and EV advantage disappear."]],
          [W * 0.36, W * 0.64]),

    P("10. Limits", "h1"),
    *bullets([
        "One preflop scenario: the big blind against the button in a single-raised pot. IP's edge partly comes from "
        "being the preflop raiser. In the earlier swap test, position alone was worth 3 to 5 points of the pot.",
        "The tree is simplified: two flop sizes and one size on the turn and river. Real solves often use more sizes, "
        "especially on monotone boards.",
        "One or two boards per type. Different suits, heights or two-tone versions of these textures will shift the "
        "numbers.",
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
    canvas.drawString(20 * mm, 12 * mm, "Problem flops: notes from the pokersolver project")
    canvas.drawRightString(A4[0] - 20 * mm, 12 * mm, f"Page {d.page}")
    canvas.restoreState()


doc = SimpleDocTemplate(OUT, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm,
                        bottomMargin=20 * mm, title="Problem Flops", author="pokersolver")
doc.build(story, onFirstPage=footer, onLaterPages=footer)
print("wrote", OUT)
