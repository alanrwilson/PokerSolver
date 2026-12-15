"""Aggregate the walked trees in results.json into per-street betting statistics (summary.json)."""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
R = json.load(open(os.path.join(HERE, os.environ.get("STREET_OUT", "results.json"))))
STREETS = ["flop", "turn", "river"]
AGG = ("Bet", "Raise", "All-in")


def kind(label):
    if label.startswith("Fold"):
        return "fold"
    if label.startswith("Call"):
        return "call"
    if label.startswith("Check"):
        return "check"
    return "aggr" if label.startswith(AGG) else "other"


def mix(recs):
    """Weighted action mix {check, aggr, fold, call} over records, plus their total probability."""
    total = sum(r["prob"] for r in recs)
    out = {"check": 0.0, "aggr": 0.0, "fold": 0.0, "call": 0.0}
    for r in recs:
        for label, f in zip(r["actions"], r["freqs"]):
            k = kind(label)
            if k in out:
                out[k] += r["prob"] * f
    return {k: v / total for k, v in out.items()} if total > 0 else None, total


def initiative(prev):
    """How the previous street went: 'checked through', 'IP bet, OOP called', 'OOP bet, IP called', 'raised'."""
    if prev is None:
        return None
    if any(t.split(" ")[1] in ("Raise", "All-in") for t in prev):
        return "raised"
    if prev == ["OOP Check", "IP Check"]:
        return "checked through"
    if "IP Bet" in prev:
        return "IP bet, OOP called"
    if "OOP Bet" in prev:
        return "OOP bet, IP called"
    return "other"


summary = {}
for key, b in R.items():
    recs, terms = b["records"], b["terminals"]
    out = dict(key=key, name=b["name"], board=b["board"], exploitability=b["exploitability"],
               iterations=b["iterations"], ev=b["ev"], streets={})
    reach = {s: sum(t["prob"] for t in terms if STREETS.index(t["street"]) >= STREETS.index(s)) for s in STREETS}
    out["reach"] = reach
    out["showdown"] = sum(t["prob"] for t in terms if t["folder"] is None)
    out["fold_on"] = {s: sum(t["prob"] for t in terms if t["street"] == s and t["folder"] is not None) for s in STREETS}
    for s in STREETS:
        st = {}
        for p, who in ((0, "OOP"), (1, "IP")):
            first = [r for r in recs if r["street"] == s and r["player"] == p and not r["facing"]]
            facing = [r for r in recs if r["street"] == s and r["player"] == p and r["facing"]]
            m, prob = mix(first)
            f, fprob = mix(facing)
            by_line = {}
            if s != "flop":
                for line in ("checked through", "IP bet, OOP called", "OOP bet, IP called", "raised"):
                    lm, lp = mix([r for r in first if initiative(r["prev_street"]) == line])
                    if lm:
                        by_line[line] = dict(bet=lm["aggr"], prob=lp)
            # Share of all deals in which this player puts in a bet or raise on this street.
            aggr_share = sum(r["prob"] * sum(fr for l, fr in zip(r["actions"], r["freqs"]) if l.startswith(AGG))
                             for r in recs if r["street"] == s and r["player"] == p)
            st[who] = dict(bet_when_unopened=m["aggr"] if m else None, unopened_prob=prob,
                           vs_bet=f, vs_bet_prob=fprob, by_line=by_line, aggr_share=aggr_share)
        out["streets"][s] = st
    # IP barrels: c-bet flop, bet turn after check-call, bet river after check-call twice.
    flop_ip = [r for r in recs if r["street"] == "flop" and r["player"] == 1 and not r["facing"]]
    m, p = mix(flop_ip)
    out["barrels"] = {"flop": m["aggr"] if m else None}
    turn_recs = [r for r in recs if r["street"] == "turn" and r["player"] == 1 and not r["facing"]
                 and initiative(r["prev_street"]) == "IP bet, OOP called"]
    m, p = mix(turn_recs)
    out["barrels"]["turn"] = m["aggr"] if m else None
    river_recs = [r for r in recs if r["street"] == "river" and r["player"] == 1 and not r["facing"]
                  and initiative(r["prev_street"]) == "IP bet, OOP called"
                  and r["history"][:2] == ["OOP Check", "IP Bet"]]
    m, p = mix(river_recs)
    out["barrels"]["river"] = m["aggr"] if m else None
    summary[key] = out

json.dump(summary, open(os.path.join(HERE, os.environ.get("STREET_SUMMARY", "summary.json")), "w"), indent=1)


def pc(x):
    return "  -  " if x is None else f"{x:5.0%}"


for k, o in summary.items():
    print(f"\n{k} {o['board']}  expl {o['exploitability']:.2f}%  reach turn {o['reach']['turn']:.0%} river "
          f"{o['reach']['river']:.0%} showdown {o['showdown']:.0%}")
    for s in STREETS:
        st = o["streets"][s]
        line = f"  {s:5s} OOP leads {pc(st['OOP']['bet_when_unopened'])}  IP bets when checked to {pc(st['IP']['bet_when_unopened'])}"
        for who in ("OOP", "IP"):
            v = st[who]["vs_bet"]
            if v:
                line += f" | {who} vs bet f/c/r {v['fold']:.0%}/{v['call']:.0%}/{v['aggr']:.0%}"
        line += f" | share of deals betting: OOP {st['OOP']['aggr_share']:.0%} IP {st['IP']['aggr_share']:.0%}"
        print(line)
        for who in ("OOP", "IP"):
            for ln, d in st[who]["by_line"].items():
                print(f"      {who} first-in after '{ln}' ({d['prob']:.0%} of deals): bets {d['bet']:.0%}")
    print("  IP barrels:", {k2: pc(v) for k2, v in o["barrels"].items()})
