import json, sys
R = json.load(open(sys.argv[1]))
g = lambda f, p, s=None: sum(v for k, v in f.items() if k.startswith(p) and (s is None or f"({s}%)" in k))
CL = ["Two pair or better", "Overpair", "Top pair", "Middle or low pair", "Draw", "Nothing"]
for b in R.values():
    o, i = b["oop_root"], b["ip_vs_check"]
    print(f"\n{b['key']} {b['board']} expl {b['exploitability']:.2f}% it {b['iterations']} {b['seconds']:.0f}s  combos {b['combos']}")
    print(f"  equity OOP {o['range_equity']:.1%} IP {i['range_equity']:.1%} | EV OOP {b['ev'][0]:.2f} IP {b['ev'][1]:.2f}")
    print(f"  OOP: check {o['freqs']['Check']:.0%} lead33 {g(o['freqs'],'Bet',33):.0%} lead75 {g(o['freqs'],'Bet',75):.0%}")
    print(f"  IP : check {i['freqs']['Check']:.0%} bet33 {g(i['freqs'],'Bet',33):.0%} bet75 {g(i['freqs'],'Bet',75):.0%}")
    for k, v in b["oop_vs_bet"].items():
        print(f"  OOP vs {k}: fold {g(v['freqs'],'Fold'):.0%} call {g(v['freqs'],'Call'):.0%} raise {g(v['freqs'],'Raise'):.0%}")
    for k, v in b["ip_vs_lead"].items():
        print(f"  IP vs lead {k}: fold {g(v['freqs'],'Fold'):.0%} call {g(v['freqs'],'Call'):.0%} raise {g(v['freqs'],'Raise'):.0%}")
    print("  class share OOP/IP and IP bet33/bet75 | OOP vs33 fold/call/raise:")
    v33 = b["oop_vs_bet"][next(k for k in b["oop_vs_bet"] if "(33%)" in k)]
    for c in CL:
        oc, ic, dc = o["by_class"].get(c), i["by_class"].get(c), v33["by_class"].get(c)
        s = f"    {c:20s} OOP {oc['share'] if oc else 0:5.0%} IP {ic['share'] if ic else 0:5.0%}"
        if ic: s += f" | IP b33 {g(ic,'Bet',33):4.0%} b75 {g(ic,'Bet',75):4.0%}"
        if dc: s += f" | OOP f {g(dc,'Fold'):4.0%} c {g(dc,'Call'):4.0%} r {g(dc,'Raise'):4.0%}"
        print(s)
