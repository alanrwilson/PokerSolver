"""Command-line interface: solve a spot from JSON, or compute range-vs-range equity."""

import argparse
import json
import sys
import time

import numpy as np

from .cards import parse_board
from .ranges import parse_range
from .solver import Solver
from .spot import DEFAULT_SPOT, action_frequencies, build_spot, range_equity, range_ev_equity


def _human_bytes(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def cmd_solve(args):
    spot = dict(DEFAULT_SPOT)
    if args.config:
        with open(args.config, encoding="utf-8") as f:
            spot.update(json.load(f))
    if args.iterations:
        spot["iterations"] = args.iterations
    if args.target is not None:
        spot["target"] = args.target
    board, ranges, cfg = build_spot(spot)
    solver = Solver(board, ranges, cfg)
    print(f"Combos: OOP {len(solver.hands[0])}, IP {len(solver.hands[1])}; tree nodes {solver.node_count}; "
          f"memory up to {_human_bytes(solver.memory_estimate())}")
    start = time.perf_counter()

    def progress(t, expl):
        if expl is not None:
            print(f"  iteration {t:5d}  exploitability {expl:.3f}% of pot  ({time.perf_counter() - start:.1f}s)")

    solver.solve(int(spot["iterations"]), target=spot["target"], check_every=args.check_every, callback=progress)
    report = solver.node_report([], with_equity=not args.no_equity)
    ev_oop, eq_oop = range_ev_equity(report, 0)
    ev_ip, eq_ip = range_ev_equity(report, 1)
    print(f"\nEV  OOP {ev_oop:.3f}  IP {ev_ip:.3f}   (pot {cfg.pot:g})")
    if not args.no_equity:
        print(f"Equity  OOP {eq_oop:.1%}  IP {eq_ip:.1%}")
    print("OOP root strategy:")
    for label, freq in zip(solver.root.actions, action_frequencies(report)):
        print(f"  {label:22s} {freq:6.1%}")
    if args.save:
        solver.save(args.save)
        print(f"Saved solve to {args.save}")
    if args.json:
        node = report["node"]
        out = {"iterations": solver.iterations, "history": solver.history, "ev": [ev_oop, ev_ip],
               "actions": node.actions,
               "combos": [{"combo": label, "weight": float(w), "ev": _num(report["ev"][0][i]),
                           "equity": _num(report["equity"][0][i]) if report["equity"][0] is not None else None,
                           "strategy": [float(x) for x in report["strategy"][:, i]]}
                          for i, (label, w) in enumerate(zip(solver.hands[0].labels, report["reach"][0]))]}
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(out, f, indent=1)
        print(f"Wrote root strategy to {args.json}")


def _num(x):
    return None if np.isnan(x) else float(x)


def cmd_equity(args):
    overall, eq, labels = range_equity(parse_board(args.board), parse_range(args.hero), parse_range(args.villain))
    print(f"Hero equity: {overall:.2%}")
    if args.per_combo:
        for label, e in sorted(zip(labels, eq), key=lambda x: -np.nan_to_num(x[1])):
            print(f"  {label}  {e:.2%}")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="pokersolver", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("solve", help="solve a spot described by a JSON config")
    p.add_argument("config", nargs="?", help="spot JSON (missing keys use defaults)")
    p.add_argument("--iterations", type=int)
    p.add_argument("--target", type=float, help="stop at this exploitability, % of pot")
    p.add_argument("--check-every", type=int, default=25)
    p.add_argument("--save", help="write a .solve file for the GUI")
    p.add_argument("--json", help="write the OOP root strategy per combo")
    p.add_argument("--no-equity", action="store_true", help="skip equity (faster on flop spots)")
    p.set_defaults(func=cmd_solve)
    e = sub.add_parser("equity", help="range-vs-range equity on a board")
    e.add_argument("--board", required=True)
    e.add_argument("--hero", required=True)
    e.add_argument("--villain", required=True)
    e.add_argument("--per-combo", action="store_true")
    e.set_defaults(func=cmd_equity)
    args = parser.parse_args(argv)
    try:
        args.func(args)
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
