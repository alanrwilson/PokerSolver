"""Assemble the flop-texture report PDF from results.json, leads.json and the rendered charts."""
import json
import os
import sys

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, SimpleDocTemplate

from layout import P, W, bullets, callout, figure, footer, table

R = json.load(open("results.json"))
L = json.load(open("leads.json")) if os.path.exists("leads.json") else {}
IMG = "img"
OUT = sys.argv[1]
B = list(R.values())


def pc(x):
    return f"{x:.0%}"


def g(f, p, s=None):
    return sum(v for k, v in f.items() if k.startswith(p) and (s is None or f"({s}%)" in k))


def v33(b):
    return b["oop_vs_bet"][next(k for k in b["oop_vs_bet"] if "(33%)" in k)]


def cards(b):
    return " ".join(b["board"][i:i + 2] for i in range(0, 6, 2))


ipbet = {b["key"]: 1 - b["ip_vs_check"]["freqs"]["Check"] for b in B}
lead = {b["key"]: 1 - b["oop_root"]["freqs"]["Check"] for b in B}

story = [
    P("Flop textures", "title"),
    P("How a game-theory solver plays nine common flops in a single-raised pot, button against big blind. "
      "Produced with the pokersolver project, December 2026.", "subtitle"),
    callout([
        "<b>The short version.</b> On dry, high-card flops the preflop raiser bets almost every hand for a third of the pot "
        "and the big blind has to fold a lot. On low, connected or two-tone flops the big blind's range catches up: "
        "the raiser bets less often and splits its hands between bets and checks, and the big blind "
        "check-raises more. The board decides who has the advantage, and the advantage decides how often to bet.",
    ]),
    P("Key findings", "h1"),
]
story += bullets([
    f"<b>The raiser bets most flops, and almost always small.</b> After the big blind checked, the button bet "
    f"{pc(min(ipbet.values()))} to {pc(max(ipbet.values()))} of the time. The third-pot bet was the main size on every "
    "board; the 75% bet never made up more than about a quarter of the range.",
    "<b>Dry high-card boards are range bets.</b> On K-8-3 and Q-6-3 rainbow the button bet 99 to 100% of its hands, "
    "from sets down to complete air, nearly all for a third of the pot. The big blind's range misses these boards, so "
    "a small bet with everything wins the most.",
    "<b>Wet middle boards are where the raiser slows down.</b> On T-9-6 two-tone the button checked 39% of the time. "
    "It kept betting its strongest hands and its draws, but checked back many one-pair hands (top pair bet only 36% "
    "of the time).",
    "<b>Who wins the pot depends heavily on the board.</b> With best play the big blind won 48% of the pot on 6-5-4, "
    "but only 23 to 24% on K-8-3 and Q-6-3. The button's share of the equity predicted how often it bets "
    "(correlation +0.74 across the nine boards).",
    f"<b>The big blind's leads are worth nothing.</b> It led {pc(lead['654r'])} of the time on 6-5-4 and 13 to 39% "
    "elsewhere, but on the three boards tested, checking every hand did just as well (within 0.3% of the pot). "
    "Leading and checking are tied, so the big blind can simply check.",
    "<b>Facing a small bet, the big blind gives up its air and keeps its pairs.</b> It folded 34 to 68% of its range "
    "against a third-pot bet, far more than the 25% a \"minimum defence\" rule allows, because so much of its "
    "range has nothing. Top pairs, two pairs and draws never folded.",
    "<b>Check-raises go with paired and low boards.</b> The big blind check-raised a third-pot bet 25% of the time on "
    "T-T-4 and 21% on 6-5-4, but only 3% on the monotone K-8-3.",
    "<b>The monotone board is played passively.</b> On K-8-3 all spades the button still bet 74% (small), but the big "
    "blind almost never raised (3%) and folded nearly all of its hands with no pair and no flush draw (99%).",
])

story += [
    P("1. How the simulations worked", "h1"),
    P("Each flop was solved with the project's Discounted CFR solver until a perfect counter-strategy could gain less "
      "than 0.75% of the pot (results ranged from 0.46% to 0.70%). Each flop took 3 to 6 minutes."),
    P("<b>The spot.</b> The button (IP, in position) opened and the big blind (OOP, out of position) called. Pot 10, "
      "stacks 50 behind (stack-to-pot ratio 5). The ranges are simplified versions of real ones, the same on every board:"),
]
story += bullets([
    "<b>Big blind (OOP), about 155 combinations:</b> 99-22, A9s-A2s, KTs-K9s, QTs, J9s+, T9s, 98s, 87s, 76s, 65s, 54s, "
    "AJo-ATo, KJo, QJo. Its best hands (TT+, AK, AQs) would have 3-bet preflop, so its range is <i>capped</i>.",
    "<b>Button (IP), about 230 combinations:</b> AA-22, A2s+, K9s+, QTs+, JTs, T9s, 98s, 87s, 76s, ATo+, KJo+, QJo.",
])
story += [
    P("<b>The betting options.</b> Flop: bet 33% or 75% of the pot, with one raise to the size of the pot. "
      "Turn and river: a single 75% bet with no raise. Leaving out turn and river raises kept each solve to a few "
      "minutes; it makes thin bets on later streets safer than they really are, which is worth remembering when "
      "reading the lead results."),
    P("<b>Hand groups.</b> Hands are sorted into: two pair or better (sets, trips, straights, flushes), overpair "
      "(a pocket pair above the board), top pair, middle or low pair, draw (a flush draw or an open-ended straight draw "
      "with no pair), and nothing (including gutshots and overcards)."),
    P("<b>The nine flops.</b>"),
]
rows = [["Code", "Cards", "Type", "OOP equity", "IP equity"]]
for b in B:
    rows.append([b["key"], cards(b), b["name"], pc(b["oop_root"]["range_equity"]),
                 pc(b["ip_vs_check"]["range_equity"])])
story.append(table(rows, [18 * mm, 24 * mm, 60 * mm, 25 * mm, 25 * mm]))
story.append(P("Equity is each range's chance of winning if both players checked to showdown. The two figures need "
               "not add to exactly 100% because each is averaged over that player's own hands, and the hands block "
               "each other differently.", "caption"))

story += [P("2. The raiser after a check", "h1"),
          P("When the big blind checks, the button decides whether to continuation-bet (c-bet) and how big. "
            "Figure 1 shows the answer on each board.")]
story.append(figure(f"{IMG}/fig1_ip_cbet.png",
                    "Figure 1. What the button does after the big blind checks. Boards sorted by how often it bets."))
story += [P("Three groups stand out:")]
story += bullets([
    "<b>Bet everything small:</b> K-8-3, Q-6-3 and T-T-4 (94 to 100%). These boards favour the button's range: it "
    "holds the overpairs and the strong top pairs, and the big blind's range is mostly unpaired.",
    "<b>Bet often, mostly small:</b> A-7-2, K-Q-J, 8-4-2, 6-5-4 and monotone K-8-3 (73 to 82%).",
    "<b>Bet selectively:</b> T-9-6 two-tone (61%). This board hits the big blind's suited connectors and small pairs, "
    "and many turn cards change who is ahead.",
])
story.append(figure(f"{IMG}/fig5_ip_class.png",
                    "Figure 2. How often the button bets each type of hand after a check (either size). A dash means "
                    "the button holds almost none of that type on that board.", width=W * 0.92))
story += [
    P("Figure 2 shows the difference between range betting and selective betting. On K-8-3 and Q-6-3 every column is "
      "about 100%: the button bets its sets and its air alike. On T-9-6 the strongest hands still bet 100% of the time "
      "and draws 67%, but top pairs and middle pairs bet only 36 to 43% of the time. Those hands are strong enough to "
      "win at showdown but are vulnerable to many turn cards and to check-raises, so checking protects them."),
]
story.append(figure(f"{IMG}/fig7_deciles.png",
                    "Figure 3. How often the button bets, by hand strength within its own range. A flat line is a "
                    "range bet; a dip in the middle means medium hands are being checked back."))

story += [P("3. Who has the advantage", "h1"),
          P("The best single predictor of how often the button bets is how much of the equity its range holds on "
            "that board.")]
story.append(figure(f"{IMG}/fig3_advantage.png",
                    "Figure 4. The button's equity share against how often it bets after a check. Correlation +0.74."))
story.append(figure(f"{IMG}/fig3b_oop_ev.png",
                    "Figure 5. The share of the pot the big blind wins on average, with best play from both sides. "
                    "It is out of position on every board, so even on its best board it wins slightly less than half."))
story += [P("The big blind does best on low and connected boards (6-5-4, T-9-6), where its small pairs and suited "
            "connectors make two pairs, sets and straight draws. It does worst on K-8-3 and Q-6-3, where the button has "
            "the overpairs and the best top pairs, and the big blind is left with weak pairs and air.")]

story += [P("4. When the big blind leads", "h1"),
          P("The big blind acts first, so it can bet into the raiser (a <i>lead</i> or <i>donk bet</i>) instead of "
            "checking.")]
story.append(figure(f"{IMG}/fig2_oop_lead.png", "Figure 6. The big blind's first action on each board."))
story += bullets([
    "Leads were most common on 6-5-4 (60%), T-T-4 (39%) and 8-4-2 (32%), boards where the big blind holds more of "
    "the sets, two pairs and straights than usual. 6-5-4 was not part of the value test below.",
    "The lead was nearly always the small size. The 75% lead was under 10% on every board.",
])
if L:
    rows = [["Board", "Leads", "OOP EV as solved", "OOP EV if it always checks", "Leading gains"]]
    for k, v in L.items():
        rows.append([k, pc(v["lead"]), f"{v['ev_solved']:.2f}", f"{v['ev_by_action']['Check']:.2f}",
                     f"{v['gain_pct_pot']:.2f}% of pot"])
    story += [P("<b>Are the leads worth anything?</b> Leads showed up on every board, more often than published solver "
                "work reports for high-card boards. To test whether they matter, three boards were solved again and "
                "the big blind's average result was compared with what it would get by checking every hand, with "
                "the button's replies held fixed. The pot is 10."),
              table(rows, [18 * mm, 18 * mm, 32 * mm, 48 * mm, 34 * mm])]
    story += [P(open("leads.txt").read() if os.path.exists("leads.txt") else "")]

story += [P("5. Facing a bet", "h1"),
          P("Against the button's third-pot bet the big blind can fold, call or check-raise.")]
story.append(figure(f"{IMG}/fig4_oop_defend33.png",
                    "Figure 7. The big blind's response to a 33% bet after checking. Boards sorted by how often it "
                    "folds."))
story.append(figure(f"{IMG}/fig6_oop_class33.png",
                    "Figure 8. How often each type of big-blind hand continues (calls or raises) against the 33% bet.",
                    width=W * 0.92))
story += bullets([
    "<b>Folding is concentrated in \"nothing\".</b> Hands without a pair or draw continued only 1 to 39% of the time. "
    "Every top pair, two pair and draw continued on every board.",
    "<b>Middle and low pairs are the marginal hands.</b> They continued 100% on 8-4-2 and 6-5-4 but only 26% on "
    "K-Q-J and 51% on K-8-3.",
    "<b>The big blind folds more than \"minimum defence\".</b> The textbook rule says to continue with 75% of your "
    "range against a third-pot bet. The big blind continued only 32% on K-8-3 and 66% at most. Against a range this "
    "strong, a capped range would lose more on its extra calls than it saves.",
    "<b>Check-raises:</b> 25% on T-T-4, 21% on 6-5-4, 18% on 8-4-2, and 3% on monotone K-8-3. The strongest hands "
    "raise most, mixed with some draws and air as bluffs.",
])

story += [P("6. Practical rules of thumb", "h1"),
          P("These summarise the solver's play in this spot. They are starting points, not fixed rules.")]
rows = [["Board type", "As the raiser (IP)", "As the big blind (OOP)"],
        ["Dry, king or queen high (K83, Q63)", "Bet almost everything, 33% pot.",
         "Check. Fold most unpaired hands to a bet; check-raise two pairs and sets, and some top pairs."],
        ["Ace high, dry (A72)", "Bet about three quarters of hands, mainly small.",
         "Check mostly; defend more than on king-high boards, since many hands hold a pair."],
        ["Broadway, connected (KQJ)", "Bet often, small; the button holds most of the straights and two pairs.",
         "Check; small pairs are close to folds."],
        ["Low and dry (842)", "Bet often, with more big bets (75%) from overpairs.", "Check (leads gain nothing); defend every pair."],
        ["Low and connected (654)", "Bet less, small.",
         "The solver leads 60% here (not value-tested); check-raise sets, two pairs and straight draws."],
        ["Middle, two-tone (T96)", "Bet strong hands and draws; check many one-pair hands.",
         "Check; call widely, check-raise strong hands and draws."],
        ["Paired (TT4)", "Bet everything small.", "The solver leads 39% here (not value-tested); check-raise trips and some air."],
        ["Monotone (K83, one suit)", "Bet small about three quarters of the time.",
         "Call with any pair or flush draw; fold the rest; rarely raise."]]
story.append(table(rows, [42 * mm, 62 * mm, 66 * mm]))
story += [P("7. Limits", "h1")]
story += bullets([
    "One pair of ranges and one stack depth. Other preflop ranges, 3-bet pots or deeper stacks would change the numbers.",
    "Two flop bet sizes, one raise size, and a single turn and river size with no raises. Real play has more options.",
    "Exploitability under 0.75% of the pot. Hands that are close to indifferent between two actions can show mixed or "
    "noisy frequencies; the overall patterns are stable.",
    "Nine boards cannot cover every texture; they were chosen to represent the common families.",
])

story += [P("Appendix: results for every board", "h1")]
rows = [["Board", "OOP pot share", "OOP leads", "IP bets 33% / 75% / checks", "OOP vs 33%: fold / call / raise",
         "Expl."]]
for b in B:
    i, o, d = b["ip_vs_check"]["freqs"], b["oop_root"]["freqs"], v33(b)["freqs"]
    rows.append([f"{b['key']} ({cards(b)})", pc(b["ev"][0] / 10), pc(1 - o["Check"]),
                 f"{pc(g(i, 'Bet', 33))} / {pc(g(i, 'Bet', 75))} / {pc(i['Check'])}",
                 f"{pc(g(d, 'Fold'))} / {pc(g(d, 'Call'))} / {pc(g(d, 'Raise'))}", f"{b['exploitability']:.2f}%"])
story.append(table(rows, [32 * mm, 20 * mm, 18 * mm, 40 * mm, 44 * mm, 16 * mm]))
story.append(P("Expl. = exploitability, the most a perfect counter-strategy could gain, as a % of the pot. "
               "Scripts and raw results: reports/flop-study.", "caption"))

doc = SimpleDocTemplate(OUT, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm,
                        bottomMargin=20 * mm, title="Flop textures", author="pokersolver")
doc.build(story, onFirstPage=footer, onLaterPages=footer)
print("built", OUT)
