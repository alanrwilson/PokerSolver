"""Tkinter GUI: set up a spot, solve it in the background, and browse strategies node by node."""

import csv
import json
import math
import queue
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import numpy as np

from ..cards import GRID_LABELS, RANKS, SUITS, card_str, hand_class, make_combo, parse_board, parse_cards
from ..ranges import format_range, parse_range
from ..solver import Solver
from ..spot import DEFAULT_SPOT, action_frequencies, build_spot, class_summary, range_equity, range_ev_equity
from ..tree import STREET_NAMES
from .range_editor import RangeEditor

CELL = 44
PLAYER = ["OOP", "IP"]
STREETS = ["flop", "turn", "river"]
BOARD_H = 98



def _one_size(f):
    return {"bets": {st: [f] for st in STREETS}, "raises": {}, "allin": False, "max_raises": 0}


# Sizing presets: fewer sizes make a much smaller tree. On a wide flop spot one size per street with no raises
# solved about 10x faster per iteration than 33/75, 66, 75 with a flop raise and all-in.
SIZE_PRESETS = {
    "One size: 25% every street": _one_size(0.25),
    "One size: 33% every street": _one_size(0.33),
    "One size: 50% every street": _one_size(0.5),
    "One size: 75% every street": _one_size(0.75),
    "Two flop sizes: 33/75, then 75": {"bets": {"flop": [0.33, 0.75], "turn": [0.75], "river": [0.75]},
                                       "raises": {}, "allin": False, "max_raises": 0},
    "Full: 33/75, 66, 75, flop raise, all-in": {"bets": {"flop": [0.33, 0.75], "turn": [0.66], "river": [0.75]},
                                                "raises": {"flop": [1.0]}, "allin": True, "max_raises": 1},
}
TREE_NOTE = ("Every betting line. Open a line to see the replies; click one to show it. Frequencies are averaged "
             "over every card that can come; lines after a new card use the card you picked there, or the "
             "highest card if you haven't.")
TREE_PREVIEW_NOTE = ("Not solved yet: the betting tree that Solve will build from the settings on the left. Open "
                     "lines to check the sizes and raises; press Solve to get frequencies.")
LOG_DETAIL = ["Iterations and checks", "Each pass: first street", "Each pass: every node (long)"]
# The GUI opens on a flop spot small enough to solve in well under a minute with numba (examples/flop.json).
START_SPOT = {**DEFAULT_SPOT, "board": "Ks7d2c", "oop_range": "TT-77,A7s,KQ,KJs,QJs,JTs,98s,87s",
              "ip_range": "AA-88,AK,AQs,KQ,KJs,QJs", "pot": 10.0, "stack": 50.0,
              "bet_sizes": {"flop": [0.5], "turn": [0.66], "river": [0.75]},
              "raise_sizes": {"flop": [], "turn": [], "river": []}, "add_allin": False, "max_raises": 0,
              "iterations": 80, "target": 1.0}
CARD_W, CARD_H = 44, 60
SUIT_SYMBOL = {"c": "♣", "d": "♦", "h": "♥", "s": "♠"}
SUIT_COLOR = {"c": "#1a7f37", "d": "#1f5fbf", "h": "#c62828", "s": "#222222"}  # four-colour deck


def card_label(card):
    """'Q♥' style label."""
    text = card_str(card)
    return text[0] + SUIT_SYMBOL[text[1]]


def action_color(label, index, n_actions):
    if label.startswith("Fold"):
        return "#4f8fdf"
    if label.startswith(("Check", "Call")):
        return "#5cb85c"
    if label.startswith("All-in"):
        return "#7a1f1f"
    shades = ["#f0a35e", "#e8774d", "#d9534f", "#b33a3a", "#962d2d"]
    return shades[min(index, len(shades) - 1)]


def blend(value, lo, mid, hi):
    """Red -> white -> green colour for value in [lo, hi] with white at mid."""
    if value is None or math.isnan(value):
        return "#dddddd"
    if value >= mid:
        f = min(1.0, (value - mid) / max(hi - mid, 1e-9))
        r, g, b = int(255 - 155 * f), int(255 - 55 * f), int(255 - 155 * f)
    else:
        f = min(1.0, (mid - value) / max(mid - lo, 1e-9))
        r, g, b = int(255 - 35 * f), int(255 - 155 * f), int(255 - 155 * f)
    return f"#{r:02x}{g:02x}{b:02x}"


def parse_sizes(text, scale=100.0):
    return [float(x) / scale for x in text.replace(",", " ").split()]


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("S")
        self.geometry("1400x860")
        self.minsize(1100, 700)
        self.solver = None
        self.path = []
        self.report = None
        self.selected_class = None
        self.spot_extra = {}
        self.busy = False
        self.stop_event = threading.Event()
        self.events = queue.Queue()
        style = ttk.Style(self)
        if "vista" in style.theme_names():
            style.theme_use("vista")
        self._build_inputs()
        self._build_results()
        self._load_spot_dict(START_SPOT)
        self.after(100, self._poll)

    # ---------------- layout ----------------
    def _build_inputs(self):
        frame = ttk.Frame(self, padding=8)
        frame.pack(side="left", fill="y")
        self.vars = {}

        def entry(label, key, width=28):
            ttk.Label(frame, text=label).pack(anchor="w", pady=(6, 0))
            var = tk.StringVar()
            ttk.Entry(frame, textvariable=var, width=width).pack(anchor="w", fill="x")
            self.vars[key] = var

        entry("Board (e.g. Ks7d2c)", "board")
        # Who is in the spot and their known hole cards, when the spot came from a hand history.
        self.players_label = ttk.Label(frame, text="", wraplength=260, justify="left", foreground="#1f5fbf")
        self.players_label.pack(anchor="w", pady=(4, 0))
        self.range_text = {}
        for key, label in (("oop_range", "OOP range"), ("ip_range", "IP range")):
            row = ttk.Frame(frame)
            row.pack(anchor="w", fill="x", pady=(8, 0))
            ttk.Label(row, text=label).pack(side="left")
            ttk.Button(row, text="Grid…", width=6, command=lambda k=key, l=label: self._edit_range(k, l)).pack(side="right")
            text = tk.Text(frame, height=4, width=36, wrap="word", font=("Consolas", 9))
            text.pack(anchor="w", fill="x")
            self.range_text[key] = text

        grid = ttk.Frame(frame)
        grid.pack(anchor="w", fill="x", pady=(8, 0))
        for i, (label, key) in enumerate((("Pot", "pot"), ("Eff. stack", "stack"))):
            ttk.Label(grid, text=label).grid(row=0, column=2 * i, sticky="w")
            var = tk.StringVar()
            ttk.Entry(grid, textvariable=var, width=8).grid(row=0, column=2 * i + 1, padx=4)
            self.vars[key] = var

        sizes = ttk.LabelFrame(frame, text="Sizes (% of pot; raises % of pot after call)", padding=4)
        sizes.pack(anchor="w", fill="x", pady=(8, 0))
        ttk.Label(sizes, text="Bets").grid(row=0, column=1)
        ttk.Label(sizes, text="Raises").grid(row=0, column=2)
        for r, street in enumerate(STREETS, start=1):
            ttk.Label(sizes, text=street.capitalize()).grid(row=r, column=0, sticky="w")
            for c, kind in enumerate(("bet", "raise"), start=1):
                var = tk.StringVar()
                ttk.Entry(sizes, textvariable=var, width=12).grid(row=r, column=c, padx=2, pady=1)
                self.vars[f"{kind}_{street}"] = var
        ttk.Label(sizes, text="Preset").grid(row=len(STREETS) + 1, column=0, sticky="w", pady=(4, 0))
        self.preset_var = tk.StringVar(value="Choose to fill the sizes…")
        preset = ttk.Combobox(sizes, textvariable=self.preset_var, values=list(SIZE_PRESETS), state="readonly",
                              width=34)
        preset.grid(row=len(STREETS) + 1, column=1, columnspan=2, sticky="w", padx=2, pady=(4, 0))
        preset.bind("<<ComboboxSelected>>", lambda e: self._apply_preset(self.preset_var.get()))

        opts = ttk.Frame(frame)
        opts.pack(anchor="w", fill="x", pady=(8, 0))
        self.allin_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(opts, text="Add all-in", variable=self.allin_var).grid(row=0, column=0, sticky="w")
        ttk.Label(opts, text="All-in threshold %").grid(row=1, column=0, sticky="w")
        self.vars["threshold"] = tk.StringVar()
        ttk.Entry(opts, textvariable=self.vars["threshold"], width=6).grid(row=1, column=1)
        ttk.Label(opts, text="Max raises").grid(row=2, column=0, sticky="w")
        self.vars["max_raises"] = tk.StringVar()
        ttk.Entry(opts, textvariable=self.vars["max_raises"], width=6).grid(row=2, column=1)
        ttk.Label(opts, text="Iterations").grid(row=3, column=0, sticky="w")
        self.vars["iterations"] = tk.StringVar()
        ttk.Entry(opts, textvariable=self.vars["iterations"], width=6).grid(row=3, column=1)
        ttk.Label(opts, text="Target exploitability %").grid(row=4, column=0, sticky="w")
        self.vars["target"] = tk.StringVar()
        ttk.Entry(opts, textvariable=self.vars["target"], width=6).grid(row=4, column=1)

        buttons = ttk.Frame(frame)
        buttons.pack(anchor="w", fill="x", pady=(10, 0))
        self.solve_btn = ttk.Button(buttons, text="Solve", command=self._solve)
        self.solve_btn.grid(row=0, column=0, sticky="ew", padx=2, pady=2)
        self.stop_btn = ttk.Button(buttons, text="Stop", command=self.stop_event.set, state="disabled")
        self.stop_btn.grid(row=0, column=1, sticky="ew", padx=2, pady=2)
        ttk.Button(buttons, text="Equity", command=self._equity).grid(row=0, column=2, sticky="ew", padx=2, pady=2)
        ttk.Button(buttons, text="Save spot…", command=self._save_spot).grid(row=1, column=0, sticky="ew", padx=2, pady=2)
        ttk.Button(buttons, text="Load spot…", command=self._load_spot).grid(row=1, column=1, sticky="ew", padx=2, pady=2)
        ttk.Button(buttons, text="Check tree", command=self._check_tree).grid(row=1, column=2, sticky="ew", padx=2, pady=2)
        ttk.Button(buttons, text="Save solve…", command=self._save_solve).grid(row=2, column=0, sticky="ew", padx=2, pady=2)
        ttk.Button(buttons, text="Load solve…", command=self._load_solve).grid(row=2, column=1, sticky="ew", padx=2, pady=2)
        ttk.Button(buttons, text="Export CSV…", command=self._export_csv).grid(row=2, column=2, sticky="ew", padx=2, pady=2)
        ttk.Button(buttons, text="Preflop…", command=self._open_preflop).grid(row=3, column=0, sticky="ew", padx=2, pady=2)

        self.progress = ttk.Progressbar(frame, mode="determinate")
        self.progress.pack(anchor="w", fill="x", pady=(10, 0))
        self.status = ttk.Label(frame, text="Ready.", wraplength=260, justify="left")
        self.status.pack(anchor="w", pady=(4, 0))

    def _build_results(self):
        frame = ttk.Frame(self, padding=8)
        frame.pack(side="left", fill="both", expand=True)

        nav = ttk.Frame(frame)
        nav.pack(fill="x")
        ttk.Button(nav, text="⟲ Root", command=lambda: self._goto([])).pack(side="left")
        ttk.Button(nav, text="← Back", command=lambda: self._goto(self.path[:-1])).pack(side="left", padx=4)
        self.street_hint = ttk.Label(nav, text="", foreground="#666666")
        self.street_hint.pack(side="left", padx=(12, 0))
        self._hint(None)

        self.board_canvas = tk.Canvas(frame, height=BOARD_H, highlightthickness=0, bg=self.cget("background"))
        self.board_canvas.pack(fill="x", pady=(6, 0))
        self.board_canvas.bind("<Configure>", lambda e: self._draw_board())
        self.report_solver = None
        self.line = []
        self.vars["board"].trace_add("write", lambda *a: self._draw_board())
        self.crumbs = ttk.Label(frame, text="", font=("Segoe UI", 10), wraplength=900, justify="left")
        self.crumbs.pack(anchor="w", pady=(2, 0))

        self.header = ttk.Label(frame, text="Solve a spot to see strategies.", font=("Segoe UI", 12, "bold"))
        self.header.pack(anchor="w", pady=(8, 2))
        self.summary = ttk.Label(frame, text="", font=("Segoe UI", 9))
        self.summary.pack(anchor="w")
        self.actions_frame = ttk.Frame(frame)
        self.actions_frame.pack(fill="x", pady=6)

        view = ttk.Frame(frame)
        view.pack(fill="x")
        ttk.Label(view, text="Show").pack(side="left")
        self.mode_var = tk.StringVar(value="strategy")
        for value, text in (("strategy", "Strategy"), ("ev", "EV"), ("equity", "Equity"), ("range", "Range")):
            ttk.Radiobutton(view, text=text, value=value, variable=self.mode_var, command=self._redraw).pack(side="left", padx=3)
        ttk.Label(view, text="   Player").pack(side="left")
        self.player_var = tk.StringVar(value="acting")
        for value, text in (("acting", "Acting"), ("0", "OOP"), ("1", "IP")):
            ttk.Radiobutton(view, text=text, value=value, variable=self.player_var, command=self._redraw).pack(side="left", padx=3)
        self.view_note = ttk.Label(frame, text="", foreground="#b45309")
        self.view_note.pack(anchor="w")

        body = ttk.Frame(frame)
        body.pack(fill="both", expand=True, pady=6)
        self.canvas = tk.Canvas(body, width=13 * CELL + 1, height=13 * CELL + 1, bg="white", highlightthickness=0)
        self.canvas.pack(side="left", anchor="n")
        self.canvas.bind("<Button-1>", self._grid_click)
        self.canvas.bind("<Motion>", self._grid_hover)

        tabs = self.tabs = ttk.Notebook(body)
        tabs.pack(side="left", fill="both", expand=True, padx=(10, 0))
        side = ttk.Frame(tabs, padding=4)
        tabs.add(side, text="Combos")
        tree_tab = self.tree_tab = ttk.Frame(tabs, padding=4)
        tabs.add(tree_tab, text="Tree")
        self.tree_note = ttk.Label(tree_tab, wraplength=520, justify="left", text=TREE_NOTE)
        self.tree_note.pack(anchor="w", pady=(0, 4))
        self.tree = ttk.Treeview(tree_tab, columns=("freq",), show="tree headings", selectmode="browse")
        self.tree.heading("#0", text="Line")
        self.tree.heading("freq", text="How often")
        self.tree.column("#0", width=380)
        self.tree.column("freq", width=90, anchor="e", stretch=False)
        tree_scroll = ttk.Scrollbar(tree_tab, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=tree_scroll.set)
        tree_scroll.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewOpen>>", lambda e: self._tree_expand(self.tree.focus()))
        # Navigate only on the user's own clicks and keys: <<TreeviewSelect>> is queued and also fires for
        # selections made in code or left over from a click during a solve, which jumped past the root.
        self.tree.bind("<ButtonRelease-1>", self._tree_select)
        for key in ("Up", "Down", "Home", "End", "Prior", "Next", "Return"):
            self.tree.bind(f"<KeyRelease-{key}>", self._tree_select)
        self.tree_solver = None
        self.tree_items = {}

        log_tab = ttk.Frame(tabs, padding=4)
        tabs.add(log_tab, text="Log")
        log_bar = ttk.Frame(log_tab)
        log_bar.pack(fill="x", pady=(0, 4))
        ttk.Label(log_bar, text="Detail").pack(side="left")
        self.log_detail = tk.StringVar(value=LOG_DETAIL[0])
        ttk.Combobox(log_bar, textvariable=self.log_detail, values=LOG_DETAIL, state="readonly",
                     width=26).pack(side="left", padx=4)
        ttk.Button(log_bar, text="Save...", command=self._save_log).pack(side="right")
        ttk.Button(log_bar, text="Clear", command=lambda: self._log_clear()).pack(side="right", padx=4)
        self.log_text = tk.Text(log_tab, wrap="none", font=("Consolas", 9), state="disabled", height=10)
        log_y = ttk.Scrollbar(log_tab, orient="vertical", command=self.log_text.yview)
        log_x = ttk.Scrollbar(log_tab, orient="horizontal", command=self.log_text.xview)
        self.log_text.configure(yscrollcommand=log_y.set, xscrollcommand=log_x.set)
        log_y.pack(side="right", fill="y")
        log_x.pack(side="bottom", fill="x")
        self.log_text.pack(fill="both", expand=True)
        self.log_text.tag_configure("check", foreground="#1d4ed8")
        self.log_text.tag_configure("head", foreground="#15803d")
        self.log_text.tag_configure("pass", foreground="#7c2d12", font=("Consolas", 9, "bold"))
        self.log_text.tag_configure("trace", foreground="#374151")

        self.table_title = ttk.Label(side, text="Combos")
        self.table_title.pack(anchor="w")
        self.table = ttk.Treeview(side, show="headings", height=28)
        scroll = ttk.Scrollbar(side, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.table.pack(fill="both", expand=True)
        self.hover = ttk.Label(frame, text="", font=("Consolas", 9))
        self.hover.pack(anchor="w")

    # ---------------- spot fields ----------------
    def _load_spot_dict(self, spot):
        self.spot_extra = {k: spot[k] for k in ("players", "source", "units", "streets") if k in spot}
        self._show_players()
        spot = {**DEFAULT_SPOT, **spot}
        self.vars["board"].set(spot["board"])
        for key in ("oop_range", "ip_range"):
            self.range_text[key].delete("1.0", "end")
            self.range_text[key].insert("1.0", spot[key])
        self.vars["pot"].set(f"{spot['pot']:g}")
        self.vars["stack"].set(f"{spot['stack']:g}")
        for street in STREETS:
            self.vars[f"bet_{street}"].set(" ".join(f"{x * 100:g}" for x in spot["bet_sizes"].get(street, [])))
            self.vars[f"raise_{street}"].set(" ".join(f"{x * 100:g}" for x in spot["raise_sizes"].get(street, [])))
        self.allin_var.set(bool(spot["add_allin"]))
        self.vars["threshold"].set(f"{spot['allin_threshold'] * 100:g}")
        self.vars["max_raises"].set(str(spot["max_raises"]))
        self.vars["iterations"].set(str(spot["iterations"]))
        self.vars["target"].set(f"{spot['target']:g}")

    def _spot_dict(self):
        return {
            "board": self.vars["board"].get(),
            "oop_range": self.range_text["oop_range"].get("1.0", "end").strip(),
            "ip_range": self.range_text["ip_range"].get("1.0", "end").strip(),
            "pot": float(self.vars["pot"].get()),
            "stack": float(self.vars["stack"].get()),
            "bet_sizes": {s: parse_sizes(self.vars[f"bet_{s}"].get()) for s in STREETS},
            "raise_sizes": {s: parse_sizes(self.vars[f"raise_{s}"].get()) for s in STREETS},
            "allin_threshold": float(self.vars["threshold"].get()) / 100,
            "add_allin": self.allin_var.get(),
            "max_raises": int(self.vars["max_raises"].get()),
            "iterations": int(self.vars["iterations"].get()),
            "target": float(self.vars["target"].get()),
            **self.spot_extra,
        }

    def _known_combo(self, player):
        """The hole cards given for OOP (0) or IP (1) in the spot, as a combo, or None."""
        side = (self.spot_extra.get("players") or {}).get(("oop", "ip")[player]) or {}
        try:
            cards = parse_cards(side.get("cards") or "")
        except ValueError:
            return None
        return make_combo(*cards) if len(cards) == 2 else None

    def _show_players(self):
        players = self.spot_extra.get("players") or {}
        if not players:
            self.players_label.config(text="")
            return
        parts = []
        for p, key in enumerate(("oop", "ip")):
            side = players.get(key) or {}
            combo = self._known_combo(p)
            cards = " ".join(card_label(c) for c in combo) if combo else "cards unknown"
            parts.append(f"{PLAYER[p]}: {side.get('name', '?')}  {cards}")
        extra = [self.spot_extra[k] for k in ("source",) if self.spot_extra.get(k)]
        if self.spot_extra.get("units"):
            extra.append(f"amounts in {self.spot_extra['units']}")
        self.players_label.config(text="\n".join(parts + ([" · ".join(extra)] if extra else [])))

    def _spot_check(self, spot):
        """Say where a loaded spot came from and how big its tree is."""
        source = spot.get("source", "file")
        try:
            solver, _ = self._make_solver()
        except ValueError as exc:
            return self.status.config(text=f"Loaded spot from {source}, but it is not valid yet: {exc}")
        self.status.config(text=f"Loaded spot from {source}. Press Solve.\n" + self._size_text(solver))

    def _focus_known_hand(self):
        """After a solve, show the player whose hand is known (Hero first) with their hand class selected."""
        players = self.spot_extra.get("players") or {}
        known = [p for p in (0, 1) if self._known_combo(p)]
        if not known:
            return
        known.sort(key=lambda p: (players.get(("oop", "ip")[p]) or {}).get("name") != "Hero")
        p = known[0]
        self.player_var.set(str(p))
        self.selected_class = hand_class(self._known_combo(p))

    def _edit_range(self, key, label):
        def apply(text):
            self.range_text[key].delete("1.0", "end")
            self.range_text[key].insert("1.0", text)
        RangeEditor(self, f"{label} editor", self.range_text[key].get("1.0", "end"), apply)

    def _save_spot(self):
        try:
            spot = self._spot_dict()
        except ValueError as exc:
            return messagebox.showerror("Invalid spot", str(exc))
        path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("Spot", "*.json")])
        if path:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(spot, f, indent=2)

    def _load_spot(self):
        path = filedialog.askopenfilename(filetypes=[("Spot", "*.json")])
        if path:
            try:
                with open(path, encoding="utf-8") as f:
                    self._load_spot_dict(json.load(f))
            except (OSError, ValueError, KeyError) as exc:
                messagebox.showerror("Could not load spot", str(exc))

    def _make_solver(self):
        spot = self._spot_dict()
        board, ranges, cfg = build_spot(spot)
        return Solver(board, ranges, cfg), spot

    def _check_tree(self):
        try:
            solver, _ = self._make_solver()
        except ValueError as exc:
            return messagebox.showerror("Invalid spot", str(exc))
        self.status.config(text=self._size_text(solver))
        if not self.busy:  # mid-solve the tree tab keeps following the solve being browsed
            self._tree_rebuild(solver)
            self.tabs.select(self.tree_tab)

    @staticmethod
    def _size_text(solver):
        mb = solver.memory_estimate() / 2 ** 20
        street = STREET_NAMES[len(solver.board)]
        if street != "flop":
            note = ""
        elif solver.use_numba:
            note = "  Flop solves take from about a minute to tens of minutes; more sizes and raises take longer."
        else:
            note = "  Flop solves are slow without numba: run 'pip install numba' for about 8x faster solves."
        return (f"{street.capitalize()} spot: OOP {len(solver.hands[0])} combos, IP {len(solver.hands[1])} combos, "
                f"{solver.node_count} tree nodes, ~{mb:.0f} MB.{note}")

    # ---------------- solve log ----------------
    def _log(self, text):
        """Append a line to the Log tab (Tk thread only; solver threads go through self.events)."""
        stamp = time.strftime("%H:%M:%S")
        if text.startswith("    "):
            tag = "trace"
        elif text.startswith("  "):
            tag = "check"
        elif text.startswith(("===", "Finished")):
            tag = "head"
        else:
            tag = "pass" if " pass " in text and text.startswith("iter") else ""
        at_end = self.log_text.yview()[1] >= 0.999
        self.log_text.config(state="normal")
        self.log_text.insert("end", f"{stamp}  {text}\n", tag)
        lines = int(self.log_text.index("end-1c").split(".")[0])
        if lines > 30000:  # keep long sessions light
            self.log_text.delete("1.0", f"{lines - 30000}.0")
        self.log_text.config(state="disabled")
        if at_end:
            self.log_text.see("end")

    def _log_clear(self):
        self.log_text.config(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.config(state="disabled")

    def _save_log(self):
        path = filedialog.asksaveasfilename(defaultextension=".txt", filetypes=[("Text", "*.txt")])
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.log_text.get("1.0", "end-1c"))

    # ---------------- background work ----------------
    def _run(self, label, work, done, fail=None):
        """Run work() on a thread, then done(result) or fail() on the Tk thread."""
        if self.busy:
            return
        self.busy = True
        self.idle_status = self.status.cget("text")
        self.status.config(text=label)
        self.config(cursor="watch")

        def target():
            try:
                self.events.put(("done", done, fail, work(), None))
            except Exception as exc:  # report any failure in the GUI rather than losing it on the thread
                self.events.put(("done", done, fail, None, exc))
        threading.Thread(target=target, daemon=True).start()

    def _poll(self):
        try:
            while True:
                event = self.events.get_nowait()
                if event[0] == "progress":
                    _, t, total, expl, elapsed = event
                    self.progress["value"] = 100 * t / total
                    text = f"Iteration {t}/{total}  ({elapsed:.0f}s)"
                    if expl is not None:
                        self.last_expl = expl
                    if getattr(self, "last_expl", None) is not None:
                        text += f"\nExploitability {self.last_expl:.3f}% of pot"
                    self.status.config(text=text)
                elif event[0] == "log":
                    self._log(event[1])
                elif event[0] == "done":
                    _, done, fail, result, exc = event
                    self.busy = False
                    self.config(cursor="")
                    self.status.config(text=self.idle_status)  # done() may replace it
                    if exc is not None:
                        if fail:
                            fail()
                        self.status.config(text=f"Error: {exc}")
                        messagebox.showerror("Error", str(exc))
                    else:
                        done(result)
        except queue.Empty:
            pass
        self.after(100, self._poll)

    def _apply_preset(self, name):
        """Fill bet and raise sizes, all-in and max raises from a preset, then show the tree size."""
        p = SIZE_PRESETS[name]
        for street in STREETS:
            self.vars[f"bet_{street}"].set(" ".join(f"{x * 100:g}" for x in p["bets"].get(street, [])))
            self.vars[f"raise_{street}"].set(" ".join(f"{x * 100:g}" for x in p["raises"].get(street, [])))
        self.allin_var.set(p["allin"])
        self.vars["max_raises"].set(str(p["max_raises"]))
        self._check_tree()

    def _open_preflop(self):
        from .preflop_window import open_window
        window = getattr(self, "preflop_window", None)
        if window is not None and window.winfo_exists():
            return window.lift()
        self.preflop_window = open_window(self)

    def apply_preflop_spot(self, spot, line):
        """Ranges, pot and stack after a called preflop pot, from the preflop window. The board is kept."""
        for key in ("oop_range", "ip_range"):
            self.range_text[key].delete("1.0", "end")
            self.range_text[key].insert("1.0", spot[key])
        self.vars["pot"].set(f"{spot['pot']:g}")
        self.vars["stack"].set(f"{spot['stack']:g}")
        self.spot_extra = {"players": {"oop": {"name": spot["oop_name"], "cards": ""},
                                       "ip": {"name": spot["ip_name"], "cards": ""}},
                           "source": f"preflop solve: {line}", "units": "big blinds"}
        self._show_players()
        self.status.config(text=f"Ranges from the preflop solve ({line}). Enter the flop and press Solve; "
                                "wide ranges solve faster with a one-size preset.")

    def _confirm_ranges(self, solver):
        """Warn before solving with a range of one or two hands: the other player would play as if they
        knew those cards, so the result says little about playing them against a real opponent."""
        narrow = []
        for p in (0, 1):
            classes = sorted({hand_class(c) for c in solver.hands[p].combos})
            if len(classes) <= 2:
                narrow.append(f"{PLAYER[p]}: {', '.join(classes)}")
        if not narrow:
            return True
        return messagebox.askokcancel(
            "Very narrow range",
            "These ranges hold only one or two hands:\n\n" + "\n".join(narrow) + "\n\n"
            "Ranges are known to both players, so the opponent will play as if it can see these cards. "
            "To study one hand, give that player every hand they could plausibly hold here, then click "
            "the hand in the grid after solving.\n\nSolve anyway?", icon="warning")

    def _solve(self):
        if self.busy:
            return
        try:
            solver, spot = self._make_solver()
        except ValueError as exc:
            return messagebox.showerror("Invalid spot", str(exc))
        if not self._confirm_ranges(solver):
            return
        total, target = spot["iterations"], spot["target"]
        self.stop_event.clear()
        self.last_expl = None
        self.solve_btn.config(state="disabled")
        self.stop_btn.config(state="normal")
        self.progress["value"] = 0
        start = time.perf_counter()
        check_every = 10 if len(solver.board) < 5 else 25

        detail = self.log_detail.get()

        def work():
            log = lambda text: self.events.put(("log", text))
            log(f"=== Solve {spot['board']}: pot {spot['pot']:g}, stack {spot['stack']:g} ===")
            for line in solver.describe():
                log(line)
            trace = {LOG_DETAIL[1]: "first", LOG_DETAIL[2]: "all"}.get(detail)
            solver.solve(total, target=target, check_every=check_every, stop=self.stop_event, log=log, trace=trace,
                         callback=lambda t, e: self.events.put(("progress", t, total, e, time.perf_counter() - start)))
            return solver

        def reset_buttons():
            self.solve_btn.config(state="normal")
            self.stop_btn.config(state="disabled")

        def done(result):
            reset_buttons()
            self._hint(None)
            self.solver = result
            self.progress["value"] = 100
            expl = result.history[-1][1] if result.history else float("nan")
            self.status.config(text=f"Solved: {result.iterations} iterations, exploitability {expl:.3f}% of pot "
                                    f"in {time.perf_counter() - start:.0f}s.")
            self._focus_known_hand()
            self._goto([])

        self._run(self._size_text(solver) + "\nPreparing…", work, done, fail=reset_buttons)

    def _save_solve(self):
        if not self.solver:
            return messagebox.showinfo("Save solve", "Nothing solved yet.")
        path = filedialog.asksaveasfilename(defaultextension=".solve", filetypes=[("Solve", "*.solve")])
        if path:
            self.solver.save(path)

    def _load_solve(self):
        path = filedialog.askopenfilename(filetypes=[("Solve", "*.solve")])
        if not path:
            return
        if not messagebox.askokcancel("Load solve", "Only load .solve files you created yourself: "
                                                     "the format can run code when opened. Continue?"):
            return

        def done(solver):
            self.solver = solver
            spot = {"board": "".join(card_str(c) for c in solver.board), **solver.cfg.to_dict()}
            spot["oop_range"], spot["ip_range"] = format_range(solver.ranges[0]), format_range(solver.ranges[1])
            self._load_spot_dict(spot)
            self.status.config(text=f"Loaded solve: {solver.iterations} iterations.")
            self._goto([])
        self._run("Loading…", lambda: Solver.load(path), done)

    def _equity(self):
        try:
            spot = self._spot_dict()
            args = (parse_board(spot["board"]), parse_range(spot["oop_range"]), parse_range(spot["ip_range"]))
        except ValueError as exc:
            return messagebox.showerror("Invalid spot", str(exc))

        def work():
            return range_equity(*args)[0]

        self._run("Computing equity…", work,
                  lambda e: (self.status.config(text=f"Equity on {spot['board']}: OOP {e:.2%}, IP {1 - e:.2%}"),
                             messagebox.showinfo("Equity", f"OOP {e:.2%}\nIP {1 - e:.2%}")))

    # ---------------- navigation ----------------
    def _goto(self, path):
        if not self.solver or self.busy:
            return
        solver = self.solver
        self._run("Computing node…", lambda: solver.node_report(path), lambda rep: self._show(path, rep))

    def _show(self, path, report):
        if self.report_solver is not self.solver or self.line[:len(path)] != path:
            self.line = path  # the deepest line visited; jumping back to an earlier street keeps it
        self.path, self.report, self.selected_class = path, report, None
        self.report_solver = self.solver
        node = report["node"]
        self.crumbs.config(text=self._describe_path(path))
        self._tree_sync(path)
        self._draw_board()
        board = " ".join(card_label(c) for c in report["board"])
        for child in self.actions_frame.winfo_children():
            child.destroy()
        if node.kind == "chance":
            self.header.config(text=f"Deal the {STREET_NAMES[node.street]} — board {board}")
            self.summary.config(text=f"Click the {STREET_NAMES[node.street]} card to deal. Cards already on the board are greyed out.")
            self._card_picker(self.actions_frame, set(report["board"]), lambda c: self._goto(path + [c]))
            self.canvas.delete("all")
            self.table.delete(*self.table.get_children())
            return
        ev = [range_ev_equity(report, p) for p in (0, 1)]
        self.summary.config(text=f"Pot {node.pot:g}   |   OOP EV {ev[0][0]:.2f}, equity {ev[0][1]:.1%}   |   "
                                 f"IP EV {ev[1][0]:.2f}, equity {ev[1][1]:.1%}   (EV = net chips vs. start of solve)")
        if node.kind == "terminal":
            what = f"{PLAYER[node.folder]} folds" if node.is_fold else "Showdown"
            self.header.config(text=f"{what} — board {board}")
        else:
            self.header.config(text=f"{PLAYER[node.player]} to act — {STREET_NAMES[node.street]} — board {board}")
            for i, (label, freq) in enumerate(zip(node.actions, action_frequencies(report))):
                tk.Button(self.actions_frame, text=f"{label}\n{freq:.1%}", bg=action_color(label, i, len(node.actions)),
                          fg="white", activebackground="#333333", relief="flat", padx=10, pady=4,
                          command=lambda i=i: self._goto(path + [i])).pack(side="left", padx=3)
        self._redraw()

    def _describe_path(self, path):
        """Action history grouped by street, e.g. 'Flop: OOP Check, IP Bet 3.3, OOP Call   ▸   Turn Q♥: OOP Check'."""
        node = self.solver.root
        streets = [[STREET_NAMES[node.street].capitalize(), []]]
        for step in path:
            if node.kind == "action":
                streets[-1][1].append(f"{PLAYER[node.player]} {node.actions[step].split(' (')[0]}")
                node = node.children[step]
            elif node.kind == "chance":
                streets.append([f"{STREET_NAMES[node.street].capitalize()} {card_label(step)}", []])
                node = node.child
        text = "   ▸   ".join(f"{name}: {', '.join(acts) if acts else '—'}" for name, acts in streets)
        return text if path else f"{streets[0][0]}: start of the solve"

    # ---------------- streets and board ----------------
    def _card_picker(self, parent, used, on_pick):
        """4 x 13 grid of clickable cards; cards in `used` are disabled."""
        grid = ttk.Frame(parent)
        grid.pack(side="left")
        for row, suit in enumerate("shdc"):
            for col, rank in enumerate(reversed(RANKS)):
                card = RANKS.index(rank) * 4 + SUITS.index(suit)
                free = card not in used
                cell = tk.Label(grid, text=rank + SUIT_SYMBOL[suit], width=3, font=("Segoe UI", 10, "bold"),
                                bg="white" if free else "#e4e4e4", fg=SUIT_COLOR[suit] if free else "#b0b0b0",
                                relief="raised" if free else "flat", bd=1, cursor="hand2" if free else "")
                cell.grid(row=row, column=col, padx=1, pady=1)
                if free:
                    cell.bind("<Button-1>", lambda e, c=card: on_pick(c))

    def _path_streets(self, path):
        """Where each street starts along `path`: ({street: path index of its first decision},
        {street: path index of the card that dealt it}, node at the end, cards on the board at the end)."""
        first, dealt = {}, {}
        node, board = self.solver.root, list(self.solver.board)
        for i in range(len(path) + 1):
            if node.kind == "action":
                first.setdefault(node.street, i)
            if i == len(path):
                break
            if node.kind == "action":
                node = node.children[path[i]]
            elif node.kind == "chance":
                dealt[node.street] = i
                board.append(path[i])
                node = node.child
        return first, dealt, node, board

    def _goto_street(self, street):
        """Jump to the first decision of a street: along the current line if it got there, otherwise by
        checking or calling through from where the line ends (dealing the highest free card)."""
        if self.busy:
            return self._hint("Wait for the solve to finish, then click a street.", warn=True)
        try:
            spot_board = parse_board(self.vars["board"].get())
        except ValueError:
            spot_board = []
        if street < len(spot_board):
            return self._offer_earlier_street(street, spot_board)
        if not self.solver or self.report_solver is not self.solver:
            return self._hint("Press Solve first, then click a street to see its strategy.", warn=True)
        self._hint(None)
        first, _, node, board = self._path_streets(self.path)
        if street in first:
            return self._goto(self.path[:first[street]])
        # Going forward again after jumping back: follow the line you came back from, like a browser's Forward,
        # and carry on from its end if it stops short of the street.
        if self.line[:len(self.path)] == self.path:
            first, _, node, board = self._path_streets(self.line)
            if street in first:
                return self._goto(self.line[:first[street]])
            path = list(self.line)
        else:
            path = list(self.path)
        if node.kind == "terminal" and node.is_fold:  # this line ended in a fold: start again from the root
            path, node, board = [], self.solver.root, list(self.solver.board)
        while not (node.kind == "action" and node.street == street):
            if node.kind == "action":
                passive = next((i for i, a in enumerate(node.actions) if a.startswith(("Check", "Call"))), 0)
                path.append(passive)
                node = node.children[passive]
            elif node.kind == "chance":
                card = max(c for c in range(52) if c not in board)
                path.append(card)
                board.append(card)
                node = node.child
            else:  # showdown before reaching the street (e.g. all-in): show the runout as far as it goes
                break
        self._goto(path)

    def _hint(self, text, warn=False):
        """Message beside the board strip; None restores the usage tip."""
        if text is None:
            text, warn = "Click a street to jump to it; click a turn or river card to change it.", False
        self.street_hint.config(text=text, foreground="#b45309" if warn else "#666666")

    def _offer_earlier_street(self, street, board):
        """The spot's board already includes this street: offer to solve again from it. A spot from a hand
        history carries the pot, stack and ranges at the start of each street; other spots keep their own."""
        start = STREET_NAMES[len(board)]
        target = STREET_NAMES[street]
        shown = " ".join(card_label(c) for c in board[:street])
        known = (self.spot_extra.get("streets") or {}).get(target)
        units = f" {self.spot_extra['units']}" if self.spot_extra.get("units") else ""
        if known:
            source = (f"The pot ({known['pot']:g}{units}), effective stack ({known['stack']:g}{units}) and both "
                      f"ranges are taken from this hand at the start of the {target}. Bet sizes you have set "
                      f"are kept.")
        else:
            source = (f"Your ranges, pot and stack stay as they are, so they should describe the start of the "
                      f"{target}: this spot has no {target} figures of its own.")
        if not messagebox.askyesno(
                f"Solve from the {target}?",
                f"This spot starts on the {start}, so the {target} is part of the starting board and has no "
                f"strategy to show.\n\nSolve from the {target} instead? The board becomes {shown}.\n\n{source}"
                f"\n\n{target.capitalize()} solves take longer: about 30 seconds for small ranges with one "
                f"size, several minutes or more for wide ranges with raises."):
            return self._hint(f"This spot starts on the {start}; change the board to start earlier.", warn=True)
        self.vars["board"].set("".join(card_str(c) for c in board[:street]))
        if known:
            for key in ("oop_range", "ip_range"):
                self.range_text[key].delete("1.0", "end")
                self.range_text[key].insert("1.0", known[key])
            self.vars["pot"].set(f"{known['pot']:g}")
            self.vars["stack"].set(f"{known['stack']:g}")
        sent = (known or {}).get("bet_sizes", {}), (known or {}).get("raise_sizes", {})
        for name, default in (("flop", "50"), ("turn", "66"), ("river", "75")):
            if not self.vars[f"bet_{name}"].get().strip():  # a street with no bet sizes would only allow checks
                sizes = sent[0].get(name)
                self.vars[f"bet_{name}"].set(" ".join(f"{x * 100:g}" for x in sizes) if sizes else default)
                if not self.vars[f"raise_{name}"].get().strip() and sent[1].get(name):
                    self.vars[f"raise_{name}"].set(" ".join(f"{x * 100:g}" for x in sent[1][name]))
        self._hint(f"Solving from the {target}…")
        self._solve()

    def _change_card(self, street):
        """Go back to the chance node that dealt `street`, to pick a different card."""
        if self.busy or self.report_solver is not self.solver:
            return
        _, dealt, _, _ = self._path_streets(self.path)
        if street in dealt:
            self._goto(self.path[:dealt[street]])

    def _draw_board(self):
        """Flop / turn / river groups with the cards dealt so far; the current street is highlighted."""
        c = self.board_canvas
        c.delete("all")
        stale = "The cards below are from the last solve; press Solve to solve the board you entered."
        try:
            entered = parse_board(self.vars["board"].get())
        except ValueError:
            entered = None
        if self.solver is not None and entered is not None and entered != list(self.solver.board):
            self._hint(stale, warn=True)
        elif self.street_hint.cget("text") == stale:
            self._hint(None)
        if self.report is not None and self.solver is not None and self.report_solver is self.solver:
            board, node = list(self.report["board"]), self.report["node"]
            current = node.street
            base = len(self.solver.board)
            _, dealt, _, _ = self._path_streets(self.path)
        else:
            try:
                board = parse_board(self.vars["board"].get())
            except ValueError:
                board = []
            current, base, dealt = len(board) or 3, len(board) or 3, {}
        x = 4
        for name, size, first_card in (("FLOP", 3, 0), ("TURN", 1, 3), ("RIVER", 1, 4)):
            street = first_card + size
            width = max(size * (CARD_W + 6) + 14, 112)  # room for the 'TURN  ◀ now' label
            active = street == current
            given = self.solver is not None and street < base
            tag = f"street{street}"
            c.create_rectangle(x, 2, x + width, BOARD_H - 2, outline="#2a78d6" if active else "#c8c8c8",
                               width=2 if active else 1, fill="#e8f1fc" if active else "", tags=tag)
            label = name + ("  (given)" if given else "  ◀ now" if active else "")
            c.create_text(x + 8, 12, text=label, anchor="w", font=("Segoe UI", 8, "bold"),
                          fill="#2a78d6" if active else "#666666", tags=tag)
            for k in range(size):
                cx, cy = x + 8 + k * (CARD_W + 6), 26
                idx = first_card + k
                if idx < len(board):
                    text = card_str(board[idx])
                    card_tag = f"card{street}" if street in dealt else tag
                    c.create_rectangle(cx, cy, cx + CARD_W, cy + CARD_H, fill="white", outline="#888888", tags=card_tag)
                    c.create_text(cx + CARD_W / 2, cy + 20, text=text[0], font=("Segoe UI", 15, "bold"),
                                  fill=SUIT_COLOR[text[1]], tags=card_tag)
                    c.create_text(cx + CARD_W / 2, cy + 44, text=SUIT_SYMBOL[text[1]], font=("Segoe UI", 14),
                                  fill=SUIT_COLOR[text[1]], tags=card_tag)
                else:
                    c.create_rectangle(cx, cy, cx + CARD_W, cy + CARD_H, outline="#aaaaaa", dash=(3, 3), tags=tag)
                    c.create_text(cx + CARD_W / 2, cy + CARD_H / 2, text="?", font=("Segoe UI", 14), fill="#aaaaaa", tags=tag)
            c.tag_bind(tag, "<Button-1>", lambda e, s=street: self._goto_street(s))
            c.tag_bind(tag, "<Enter>", lambda e: c.config(cursor="hand2"))
            c.tag_bind(tag, "<Leave>", lambda e: c.config(cursor=""))
            if self.solver is not None:
                if street in dealt:  # a card dealt during the solve: click it to choose another
                    c.tag_bind(f"card{street}", "<Button-1>", lambda e, s=street: self._change_card(s))
                    c.tag_bind(f"card{street}", "<Enter>", lambda e: c.config(cursor="hand2"))
                    c.tag_bind(f"card{street}", "<Leave>", lambda e: c.config(cursor=""))
            x += width + 10
        if self.solver is None:
            c.create_text(x + 6, BOARD_H / 2, anchor="w", fill="#666666", font=("Segoe UI", 9),
                          text="Solve the spot, then click a street to see its strategy.")

    # ---------------- tree tab ----------------
    # Items are keyed by the action indexes of their line; chance nodes are skipped, so each line appears once
    # instead of once per dealt card.
    @staticmethod
    def _tree_iid(actions):
        return "a" + ",".join(map(str, actions))

    def _tree_node(self, actions):
        node = self.tree_solver.root
        for a in actions:
            node = node.children[a]
            while node.kind == "chance":
                node = node.child
        return node

    def _tree_fill(self, parent, actions):
        """Insert the actions of the decision reached by `actions` under `parent`."""
        node = self._tree_node(actions)
        preview = self.tree_solver is not self.solver
        freqs = None if preview else self.solver.line_frequencies(actions)
        for i, label in enumerate(node.actions):
            line = actions + [i]
            child, dealt = node.children[i], []
            while child.kind == "chance":
                dealt.append(STREET_NAMES[child.street])
                child = child.child
            text = f"{PLAYER[node.player]} {label}"
            if dealt:
                text += "  → " + " + ".join(dealt)
            if child.kind == "terminal" and not child.is_fold:
                text += "  → showdown"
            iid = self._tree_iid(line)
            self.tree.insert(parent, "end", iid=iid, text=text, values=("" if preview else f"{freqs[i]:.1%}",))
            self.tree_items[iid] = line
            if child.kind == "action":
                self.tree.insert(iid, "end", iid=iid + "~", text="…")  # placeholder until opened

    def _tree_expand(self, iid):
        if iid and self.tree.exists(iid + "~"):
            self.tree.delete(iid + "~")
            self._tree_fill(iid, self.tree_items[iid])

    def _tree_path(self, actions):
        """Solver path for a line: cards come from the current path where it follows the same line,
        otherwise the highest card left. A trailing chance node is left for the user to deal."""
        path, node, used = [], self.solver.root, set(self.solver.board)
        for a in actions:
            while node.kind == "chance":
                n = len(path)
                card = self.path[n] if len(self.path) > n and self.path[:n] == path else None
                if card is None or card in used:
                    card = max(c for c in range(52) if c not in used)
                path.append(card)
                used.add(card)
                node = node.child
            path.append(a)
            node = node.children[a]
        return path

    def _tree_select(self, _event):
        if self.busy:  # the click was ignored: put the highlight back on the line being shown
            return self._tree_sync(self.path) if self.solver and self.tree_solver is self.solver else None
        if self.tree_solver is not self.solver:  # an unsolved preview: there is no strategy to show
            return
        selected = self.tree.selection()
        if not selected or selected[0] not in self.tree_items:
            return
        actions = self.tree_items[selected[0]]
        if actions != self._path_actions(self.path):
            self._goto(self._tree_path(actions))

    def _path_actions(self, path):
        actions, node = [], self.solver.root
        for step in path:
            if node.kind == "action":
                actions.append(step)
                node = node.children[step]
            else:
                node = node.child
        return actions

    def _tree_rebuild(self, solver):
        """Show `solver`'s betting tree: the current solve, or an unsolved one built by Check tree."""
        self.tree.delete(*self.tree.get_children())
        self.tree_items = {}
        self.tree_solver = solver
        self.tree_note.config(text=TREE_NOTE if solver is self.solver else TREE_PREVIEW_NOTE)
        self.tree.heading("freq", text="How often" if solver is self.solver else "")
        self._tree_fill("", [])

    def _tree_sync(self, path):
        """Rebuild the tree for a new solve and highlight the line shown in the main view."""
        if self.tree_solver is not self.solver:
            self._tree_rebuild(self.solver)
        actions = self._path_actions(path)
        for k in range(1, len(actions)):
            iid = self._tree_iid(actions[:k])
            self._tree_expand(iid)
            self.tree.item(iid, open=True)
        if actions:
            iid = self._tree_iid(actions)
            self.tree.selection_set(iid)
            self.tree.see(iid)
        else:
            self.tree.selection_set(())

    def _view_player(self):
        node = self.report["node"]
        choice = self.player_var.get()
        if choice == "acting":
            return node.player if node.kind == "action" else 0
        return int(choice)

    # ---------------- grid + table ----------------
    def _redraw(self):
        if not self.report or self.report["node"].kind == "chance":
            return
        report, player, mode = self.report, self._view_player(), self.mode_var.get()
        node = report["node"]
        summary = class_summary(self.solver, report, player)
        self.summary_cache = summary
        acting = node.kind == "action" and node.player == player
        note = ""
        if mode == "strategy" and not acting:
            note = (f"{PLAYER[player]} is not acting here, so it has no strategy at this node: the bars show "
                    f"{PLAYER[player]}'s range (height = how much of each hand reaches here). ")
            if node.kind == "action":
                note += f"Pick one of {PLAYER[node.player]}'s actions to see {PLAYER[player]}'s strategy."
        self.view_note.config(text=note)
        c = self.canvas
        c.delete("all")
        for r in range(13):
            for col in range(13):
                label = GRID_LABELS[r][col]
                x0, y0 = col * CELL, r * CELL
                c.create_rectangle(x0, y0, x0 + CELL, y0 + CELL, fill="#f2f2f2", outline="#d0d0d0")
                share, strat, mean_ev, mean_eq = summary.get(label, (0.0, None, float("nan"), float("nan")))
                if share <= 0:
                    c.create_text(x0 + 4, y0 + 3, text=label, anchor="nw", font=("Segoe UI", 8), fill="#aaaaaa")
                    continue
                height = max(2.0, share * (CELL - 1))
                top = y0 + CELL - height
                if mode == "strategy" and acting and strat is not None:
                    x = x0 + 1
                    for i, f in enumerate(strat):
                        w = f * (CELL - 1)
                        if w > 0.3:
                            c.create_rectangle(x, top, x + w, y0 + CELL, fill=action_color(node.actions[i], i, len(strat)), width=0)
                        x += w
                elif mode == "ev":
                    c.create_rectangle(x0 + 1, top, x0 + CELL, y0 + CELL, fill=blend(mean_ev, -node.pot, 0, node.pot), width=0)
                elif mode == "equity":
                    c.create_rectangle(x0 + 1, top, x0 + CELL, y0 + CELL, fill=blend(mean_eq, 0, 0.5, 1), width=0)
                else:
                    c.create_rectangle(x0 + 1, top, x0 + CELL, y0 + CELL, fill="#f0b429", width=0)
                c.create_text(x0 + 4, y0 + 3, text=label, anchor="nw", font=("Segoe UI", 8, "bold"))
                if mode in ("ev", "equity"):
                    value = mean_ev if mode == "ev" else mean_eq
                    if not math.isnan(value):
                        c.create_text(x0 + CELL / 2, y0 + CELL - 9, font=("Segoe UI", 7),
                                      text=f"{value:.1f}" if mode == "ev" else f"{value:.0%}")
        if self.selected_class:
            row, col = next((r, k) for r in range(13) for k in range(13) if GRID_LABELS[r][k] == self.selected_class)
            c.create_rectangle(col * CELL, row * CELL, col * CELL + CELL, row * CELL + CELL, outline="black", width=2)
        self._fill_table(player)

    def _fill_table(self, player):
        report, solver = self.report, self.solver
        node = report["node"]
        acting = node.kind == "action" and node.player == player
        cols = ["combo", "weight", "equity", "ev"] + ([f"a{i}" for i in range(len(node.actions))] if acting else [])
        self.table.configure(columns=cols)
        heads = ["Combo", "Weight", "Equity", "EV"] + ([a.split(" (")[0] for a in node.actions] if acting else [])
        for col, head in zip(cols, heads):
            self.table.heading(col, text=head)
            self.table.column(col, width=78 if col != "combo" else 64, anchor="e")
        self.table.delete(*self.table.get_children())
        reach, ev, eq = report["reach"][player], report["ev"][player], report["equity"][player]
        rows = []
        known = self._known_combo(player)
        for i, combo in enumerate(solver.hands[player].combos):
            if reach[i] <= 1e-6 or report["compat"][player][i] <= 0:
                continue
            if self.selected_class and hand_class(combo) != self.selected_class:
                continue
            rows.append((ev[i], i))
        rows.sort(key=lambda x: -np.nan_to_num(x[0], nan=-1e9))
        for _, i in rows:
            values = [solver.hands[player].labels[i], f"{reach[i]:.3f}",
                      "" if eq is None or np.isnan(eq[i]) else f"{eq[i]:.1%}",
                      "" if np.isnan(ev[i]) else f"{ev[i]:.2f}"]
            if acting:
                values += [f"{f:.1%}" for f in report["strategy"][:, i]]
            item = self.table.insert("", "end", values=values)
            if known is not None and solver.hands[player].combos[i] == known:
                self.table.selection_set(item)
                self.table.see(item)
        scope = self.selected_class or "all hands"
        self.table_title.config(text=f"{PLAYER[player]} combos — {scope} ({len(rows)})   click a cell to filter, again to clear")

    def _cell_at(self, event):
        col, row = event.x // CELL, event.y // CELL
        return GRID_LABELS[row][col] if 0 <= row < 13 and 0 <= col < 13 else None

    def _grid_click(self, event):
        label = self._cell_at(event)
        if label and self.report:
            self.selected_class = None if self.selected_class == label else label
            self._redraw()

    def _grid_hover(self, event):
        label = self._cell_at(event)
        summary = getattr(self, "summary_cache", None)
        if not label or not summary or label not in summary:
            self.hover.config(text="")
            return
        share, strat, ev, eq = summary[label]
        text = f"{label}: weight {share:.0%}"
        if not math.isnan(eq):
            text += f", equity {eq:.1%}"
        if not math.isnan(ev):
            text += f", EV {ev:.2f}"
        node = self.report["node"]
        if strat is not None:
            text += "   " + "  ".join(f"{a.split(' (')[0]} {f:.0%}" for a, f in zip(node.actions, strat))
        self.hover.config(text=text)

    def _export_csv(self):
        if not self.report or self.report["node"].kind == "chance":
            return messagebox.showinfo("Export", "Open a decision node first.")
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([self.table.heading(c)["text"] for c in self.table["columns"]])
            for item in self.table.get_children():
                writer.writerow(self.table.item(item)["values"])


def main(argv=None):
    """Open the GUI. `--spot FILE` (or a .json path) loads that spot, e.g. one sent from holdemdatabase."""
    import argparse
    import sys
    parser = argparse.ArgumentParser(prog="pokersolver-gui")
    parser.add_argument("spot_file", nargs="?", help="spot .json to load")
    parser.add_argument("--spot", dest="spot_opt", help="spot .json to load")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    app = App()
    path = args.spot_opt or args.spot_file
    if path:
        try:
            with open(path, encoding="utf-8") as f:
                spot = json.load(f)
            app._load_spot_dict(spot)
            app._spot_check(spot)
        except (OSError, ValueError, KeyError) as exc:
            messagebox.showerror("Could not load spot", f"{path}\n{exc}")
    app.mainloop()


if __name__ == "__main__":
    main()
