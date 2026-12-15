"""Preflop window: set up an opener vs defender (6-max), heads-up or push/fold game, solve it, browse the
ranges action by action, copy them as range text, and send a called pot to the postflop solver."""

import math
import queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk

import numpy as np

from ..cards import GRID_LABELS
from ..preflop import POSITIONS_6MAX, PreflopConfig, PreflopSolver, range_share, range_text
from ..preflop_equity import CLASS_INDEX, CLASSES, COMBO_COUNTS
from ..ranges import class_weights, parse_range
from .app import CELL, action_color, blend

FIELDS = [  # (key, label, default)
    ("stack", "Stack (bb)", "100"),
    ("ante", "Ante per player (bb)", "0"),
    ("open_size", "Open raise to (bb)", "2.5"),
    ("threebet_ip", "3-bet in position (x)", "3"),
    ("threebet_oop", "3-bet out of position (x)", "4"),
    ("fourbet", "4-bet and up (x)", "2.3"),
    ("max_raises", "Max sized raises", "3"),
    ("realize_ip", "Equity realized IP (%)", "100"),
    ("realize_oop", "Equity realized OOP (%)", "85"),
    ("realize_slope", "Strong hands realize more", "0.8"),
    ("iterations", "Iterations", "2000"),
    ("target", "Target (mbb/hand)", "1"),
]


class PreflopWindow(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("Preflop")
        self.geometry("1250x820")
        self.solver = None
        self.path = []
        self.report = None
        self.busy = False
        self.events = queue.Queue()
        self.stop_event = threading.Event()
        self.locks = {}       # tuple(path) -> (action labels, (actions, 169) strategy) kept across re-solves
        self.unlocked = None  # (config, [opener EV, defender EV]) from the last solve without locks
        self._build_inputs()
        self._build_results()
        self._sync_positions()
        self.after(100, self._poll)

    # ---------------- layout ----------------
    def _build_inputs(self):
        frame = ttk.Frame(self, padding=8)
        frame.pack(side="left", fill="y")
        self.format_var = tk.StringVar(value="6max")
        fmt = ttk.LabelFrame(frame, text="Game", padding=4)
        fmt.pack(fill="x")
        ttk.Radiobutton(fmt, text="6-max: opener vs one defender", value="6max", variable=self.format_var,
                        command=self._sync_positions).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Radiobutton(fmt, text="Heads-up: SB (button) vs BB", value="hu", variable=self.format_var,
                        command=self._sync_positions).grid(row=1, column=0, columnspan=2, sticky="w")
        ttk.Label(fmt, text="Opener").grid(row=2, column=0, sticky="w")
        self.opener_var = tk.StringVar(value="BTN")
        self.opener_box = ttk.Combobox(fmt, textvariable=self.opener_var, values=POSITIONS_6MAX[:-1],
                                       state="readonly", width=6)
        self.opener_box.grid(row=2, column=1, sticky="w", pady=1)
        self.opener_box.bind("<<ComboboxSelected>>", lambda e: self._sync_positions())
        ttk.Label(fmt, text="Defender").grid(row=3, column=0, sticky="w")
        self.defender_var = tk.StringVar(value="BB")
        self.defender_box = ttk.Combobox(fmt, textvariable=self.defender_var, state="readonly", width=6)
        self.defender_box.grid(row=3, column=1, sticky="w", pady=1)
        ttk.Label(fmt, text="Everyone else folds. The defender's ranges are realistic; the opener's are how to "
                            "play against this defender alone, so they are much wider than real first-in opens "
                            "from early seats (UTG, HJ), which must get past the players behind. Squeezes and "
                            "multiway pots are not modelled.",
                  wraplength=230, foreground="#666666").grid(row=4, column=0, columnspan=2, sticky="w")

        sizes = ttk.LabelFrame(frame, text="Stacks and sizes", padding=4)
        sizes.pack(fill="x", pady=(8, 0))
        self.vars = {}
        for r, (key, label, default) in enumerate(FIELDS):
            ttk.Label(sizes, text=label).grid(row=r, column=0, sticky="w")
            self.vars[key] = tk.StringVar(value=default)
            ttk.Entry(sizes, textvariable=self.vars[key], width=8).grid(row=r, column=1, padx=2, pady=1)
        self.allin_var = tk.BooleanVar(value=True)
        self.limp_var = tk.BooleanVar(value=False)
        self.pushfold_var = tk.BooleanVar(value=False)
        opts = ttk.Frame(frame)
        opts.pack(fill="x", pady=(6, 0))
        ttk.Checkbutton(opts, text="All-in allowed at every raise", variable=self.allin_var).pack(anchor="w")
        ttk.Checkbutton(opts, text="Opener may limp (SB: complete)", variable=self.limp_var).pack(anchor="w")
        ttk.Checkbutton(opts, text="Push/fold only (all-in or fold)", variable=self.pushfold_var).pack(anchor="w")

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(10, 0))
        self.solve_btn = ttk.Button(buttons, text="Solve", command=self._solve)
        self.solve_btn.pack(side="left", padx=2)
        self.stop_btn = ttk.Button(buttons, text="Stop", command=self.stop_event.set, state="disabled")
        self.stop_btn.pack(side="left", padx=2)
        self.status = ttk.Label(frame, text="Set up the game and press Solve.", wraplength=240, justify="left")
        self.status.pack(anchor="w", pady=(8, 0))
        ttk.Label(frame, wraplength=240, justify="left", foreground="#666666",
                  text="Play after the flop is not solved: a called pot is shared by equity, with the player out "
                       "of position realizing less of it and weak hands less than strong ones (realized share = "
                       "base + slope x (equity - 50%)). An all-in that is called goes to showdown.").pack(
            anchor="w", pady=(8, 0))

    def _build_results(self):
        frame = ttk.Frame(self, padding=8)
        frame.pack(side="left", fill="both", expand=True)
        nav = ttk.Frame(frame)
        nav.pack(fill="x")
        ttk.Button(nav, text="⟲ Root", command=lambda: self._goto([])).pack(side="left")
        ttk.Button(nav, text="← Back", command=lambda: self._goto(self.path[:-1])).pack(side="left", padx=4)
        self.lock_btn = ttk.Button(nav, text="Lock this decision…", command=self._lock_dialog, state="disabled")
        self.lock_btn.pack(side="left", padx=(12, 0))
        self.clear_btn = ttk.Button(nav, text="Clear locks", command=self._clear_locks, state="disabled")
        self.clear_btn.pack(side="left", padx=4)
        self.crumbs = ttk.Label(nav, text="")
        self.crumbs.pack(side="left", padx=8)
        self.header = ttk.Label(frame, text="", font=("Segoe UI", 13, "bold"))
        self.header.pack(anchor="w", pady=(8, 0))
        self.summary = ttk.Label(frame, text="", font=("Segoe UI", 9))
        self.summary.pack(anchor="w")
        self.actions_frame = ttk.Frame(frame)
        self.actions_frame.pack(fill="x", pady=6)

        view = ttk.Frame(frame)
        view.pack(fill="x")
        ttk.Label(view, text="Show").pack(side="left")
        self.mode_var = tk.StringVar(value="strategy")
        for value, text in (("strategy", "Strategy"), ("range", "Range"), ("ev", "EV")):
            ttk.Radiobutton(view, text=text, value=value, variable=self.mode_var, command=self._redraw).pack(
                side="left", padx=3)
        ttk.Label(view, text="   Player").pack(side="left")
        self.player_var = tk.StringVar(value="acting")
        self.player_buttons = []
        for value in ("acting", "0", "1"):
            b = ttk.Radiobutton(view, text="Acting", value=value, variable=self.player_var, command=self._redraw)
            b.pack(side="left", padx=3)
            self.player_buttons.append(b)
        self.view_note = ttk.Label(frame, text="", foreground="#b45309")
        self.view_note.pack(anchor="w")

        body = ttk.Frame(frame)
        body.pack(fill="both", expand=True, pady=6)
        self.canvas = tk.Canvas(body, width=13 * CELL + 1, height=13 * CELL + 1, bg="white", highlightthickness=0)
        self.canvas.pack(side="left", anchor="n")
        self.canvas.bind("<Motion>", self._hover)

        tabs = ttk.Notebook(body)
        tabs.pack(side="left", fill="both", expand=True, padx=(10, 0))
        side = ttk.Frame(tabs, padding=4)
        tabs.add(side, text="Ranges")
        tree_tab = ttk.Frame(tabs, padding=4)
        tabs.add(tree_tab, text="Tree")
        self._build_tree(tree_tab)
        self.export_title = ttk.Label(side, text="Ranges at this point", font=("Segoe UI", 10, "bold"))
        self.export_title.pack(anchor="w")
        self.range_boxes = []
        self.range_labels = []
        for p in (0, 1):
            row = ttk.Frame(side)
            row.pack(fill="x", pady=(6, 0))
            label = ttk.Label(row, text="")
            label.pack(side="left")
            ttk.Button(row, text="Copy", command=lambda p=p: self._copy_range(p)).pack(side="right")
            box = tk.Text(side, height=6, wrap="word", font=("Consolas", 9))
            box.pack(fill="x")
            self.range_labels.append(label)
            self.range_boxes.append(box)
        self.flop_btn = ttk.Button(side, text="Use as flop ranges in the main window", command=self._send_flop,
                                   state="disabled")
        self.flop_btn.pack(anchor="w", pady=(10, 0))
        self.flop_note = ttk.Label(side, text="Go to a line that ends with a call to send its ranges, pot and stack "
                                              "to the postflop solver.", wraplength=420, foreground="#666666")
        self.flop_note.pack(anchor="w", pady=(2, 0))
        self.hover_label = ttk.Label(frame, text="", font=("Consolas", 9))
        self.hover_label.pack(anchor="w")

    def _build_tree(self, parent):
        ttk.Label(parent, wraplength=480, justify="left",
                  text="Every betting line. Open a line to see the replies; click one to show it. 'How often' is "
                       "the share of the hands reaching that decision that take the action; 'Of all hands' is "
                       "the share of the player's whole deck that ends up on that line.").pack(anchor="w",
                                                                                            pady=(0, 4))
        self.tree = ttk.Treeview(parent, columns=("freq", "share"), show="tree headings", selectmode="browse")
        self.tree.heading("#0", text="Line")
        self.tree.heading("freq", text="How often")
        self.tree.heading("share", text="Of all hands")
        self.tree.column("#0", width=300)
        self.tree.column("freq", width=80, anchor="e", stretch=False)
        self.tree.column("share", width=90, anchor="e", stretch=False)
        scroll = ttk.Scrollbar(parent, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewOpen>>", lambda e: self._tree_expand(self.tree.focus()))
        # Navigate on the user's own clicks and keys only (see the main window's tree)
        self.tree.bind("<ButtonRelease-1>", self._tree_select)
        for key in ("Up", "Down", "Home", "End", "Prior", "Next", "Return"):
            self.tree.bind(f"<KeyRelease-{key}>", self._tree_select)
        self.tree_items = {}
        self.tree_solver = None

    @staticmethod
    def _tree_iid(path):
        return "p" + ",".join(map(str, path))

    def _tree_fill(self, parent, path):
        node, _ = self.solver.walk(path)
        names = self.solver.names()
        freqs, shares = self.solver.line_stats(path)
        for i, (label, child) in enumerate(zip(node.actions, node.children)):
            line = path + [i]
            text = f"{names[node.player]} {label}" + ("  [locked]" if node.id in self.solver.locks else "")
            if child.kind == "flop":
                text += "  → flop"
            elif child.kind == "showdown":
                text += "  → showdown"
            iid = self._tree_iid(line)
            self.tree.insert(parent, "end", iid=iid, text=text, values=(f"{freqs[i]:.1%}", f"{shares[i]:.1%}"))
            self.tree_items[iid] = line
            if child.kind == "action":
                self.tree.insert(iid, "end", iid=iid + "~", text="…")  # placeholder until opened

    def _tree_expand(self, iid):
        if iid and self.tree.exists(iid + "~"):
            self.tree.delete(iid + "~")
            self._tree_fill(iid, self.tree_items[iid])

    def _tree_select(self, _event):
        selected = self.tree.selection()
        if self.busy or not selected or selected[0] not in self.tree_items:
            return
        if self.tree_items[selected[0]] != self.path:
            self._goto(self.tree_items[selected[0]])

    def _tree_sync(self):
        """Rebuild the tree for a new solve and highlight the line on show."""
        if self.tree_solver is not self.solver:
            self.tree.delete(*self.tree.get_children())
            self.tree_items = {}
            self.tree_solver = self.solver
            self._tree_fill("", [])
        for k in range(1, len(self.path)):
            iid = self._tree_iid(self.path[:k])
            self._tree_expand(iid)
            self.tree.item(iid, open=True)
        if self.path:
            iid = self._tree_iid(self.path)
            self.tree.selection_set(iid)
            self.tree.see(iid)
        else:
            self.tree.selection_set(())

    def _sync_positions(self):
        hu = self.format_var.get() == "hu"
        state = "disabled" if hu else "readonly"
        self.opener_box.config(state=state)
        self.defender_box.config(state=state)
        # The small blind completing is a standard option; other seats rarely open-limp. Untick it to compare.
        self.limp_var.set(hu or self.opener_var.get() == "SB")
        if hu:
            return
        opener = self.opener_var.get()
        later = POSITIONS_6MAX[POSITIONS_6MAX.index(opener) + 1:]
        self.defender_box.config(values=later)
        if self.defender_var.get() not in later:
            self.defender_var.set("BB")

    # ---------------- solving ----------------
    def _config(self):
        try:
            v = {k: float(self.vars[k].get()) for k, _, _ in FIELDS}
        except ValueError as exc:
            raise ValueError(f"not a number: {exc}") from None
        cfg = PreflopConfig(format=self.format_var.get(), opener=self.opener_var.get(),
                            defender=self.defender_var.get(), stack=v["stack"], ante=v["ante"],
                            open_size=v["open_size"], threebet_ip=v["threebet_ip"], threebet_oop=v["threebet_oop"],
                            fourbet=v["fourbet"], max_raises=int(v["max_raises"]), add_allin=self.allin_var.get(),
                            limp=self.limp_var.get(), push_fold=self.pushfold_var.get(),
                            realize_ip=v["realize_ip"] / 100, realize_oop=v["realize_oop"] / 100,
                            realize_slope=v["realize_slope"])
        cfg.seats()  # validates the positions
        if cfg.stack <= 1 or cfg.open_size <= 1 or cfg.open_size > cfg.stack:
            raise ValueError("the stack must exceed 1 bb and the open size must be between 1 bb and the stack")
        return cfg, int(v["iterations"]), v["target"] / 1000

    def _solve(self):
        if self.busy:
            return
        try:
            cfg, iterations, target = self._config()
            solver = PreflopSolver(cfg)
        except (ValueError, FileNotFoundError) as exc:
            return messagebox.showerror("Preflop", str(exc), parent=self)
        dropped = []
        for path, (labels, strategy) in list(self.locks.items()):
            try:
                node = solver.node_at(list(path))
            except (ValueError, IndexError):
                node = None
            if node is None or node.kind != "action" or tuple(node.actions) != labels:
                dropped.append(path)  # the settings changed the tree: this decision no longer exists
                del self.locks[path]
            else:
                solver.lock(list(path), strategy)
        if dropped:
            messagebox.showinfo("Preflop", f"{len(dropped)} locked decision(s) no longer exist with these "
                                           "settings and were cleared.", parent=self)
        self.busy = True
        self.stop_event.clear()
        self.solve_btn.config(state="disabled")
        self.stop_btn.config(state="normal")
        self.status.config(text=f"Solving: {solver.node_count} tree nodes…")

        def work():
            try:
                solver.solve(iterations, target=target, check_every=100, stop=self.stop_event,
                             callback=lambda t, e: e is not None and self.events.put(("progress", t, e)))
                self.events.put(("done", solver, None))
            except Exception as exc:  # report on the Tk thread
                self.events.put(("done", None, exc))
        threading.Thread(target=work, daemon=True).start()

    def _poll(self):
        try:
            while True:
                event = self.events.get_nowait()
                if event[0] == "progress":
                    self.status.config(text=f"Iteration {event[1]}: exploitability {event[2] * 1000:.2f} mbb/hand")
                else:
                    _, solver, exc = event
                    self.busy = False
                    self.solve_btn.config(state="normal")
                    self.stop_btn.config(state="disabled")
                    if exc is not None:
                        self.status.config(text=f"Error: {exc}")
                        messagebox.showerror("Preflop", str(exc), parent=self)
                        continue
                    self.solver = solver
                    expl = solver.history[-1][1] if solver.history else float("nan")
                    text = (f"Solved: {solver.iterations} iterations, exploitability {expl * 1000:.2f} mbb/hand "
                            f"(thousandths of a big blind).")
                    names = solver.names()
                    ev = solver._root_values("ev")
                    cfg = solver.cfg.to_dict()
                    if not solver.locks:
                        self.unlocked = (cfg, ev)
                    elif self.unlocked and self.unlocked[0] == cfg:
                        base = self.unlocked[1]
                        text += ("\n\nWith the locks, per hand: " + ", ".join(
                            f"{names[p]} {ev[p]:+.3f} bb (unlocked {base[p]:+.3f}, {ev[p] - base[p]:+.3f})"
                            for p in (0, 1)))
                    else:
                        text += "\n\nSolve once without locks to compare EVs."
                    self.status.config(text=text)
                    for b, text in zip(self.player_buttons, ("Acting", names[0], names[1])):
                        b.config(text=text)
                    self._goto([])
        except queue.Empty:
            pass
        if self.winfo_exists():
            self.after(100, self._poll)

    # ---------------- navigation ----------------
    def _goto(self, path):
        if not self.solver or self.busy:
            return
        self.path = list(path)
        self.report = self.solver.node_report(self.path)
        node, names = self.report["node"], self.solver.names()
        self.crumbs.config(text=self.solver.describe_path(self.path))
        pot = node.commits[0] + node.commits[1] + self.solver.dead
        for child in self.actions_frame.winfo_children():
            child.destroy()
        if node.kind == "action":
            locked = " (locked)" if node.id in self.solver.locks else ""
            self.header.config(text=f"{names[node.player]} to act — pot {pot:g} bb{locked}")
            for i, (label, freq) in enumerate(zip(node.actions, self.report["frequencies"])):
                tk.Button(self.actions_frame, text=f"{label}\n{freq:.1%}",
                          bg=action_color(label, i, len(node.actions)), fg="white", activebackground="#333333",
                          relief="flat", padx=10, pady=4,
                          command=lambda i=i: self._goto(self.path + [i])).pack(side="left", padx=3)
        elif node.kind == "fold":
            self.header.config(text=f"{names[node.folder]} folds — {names[1 - node.folder]} wins {pot:g} bb")
        elif node.kind == "showdown":
            self.header.config(text=f"All-in and called — showdown for {pot:g} bb")
        else:
            self.header.config(text=f"Preflop is over — the flop is dealt with {pot:g} bb in the pot, "
                                    f"{self.solver.cfg.stack - node.commits[0]:g} bb behind")
        ev = [self._mean_ev(p) for p in (0, 1)]
        share = [range_share(self.report["reach"][p]) for p in (0, 1)]
        self.summary.config(text="   |   ".join(
            f"{names[p]}: {share[p]:.1%} of hands, EV {ev[p]:+.2f} bb" for p in (0, 1)))
        self._fill_ranges()
        self._tree_sync()
        self.lock_btn.config(state="normal" if node.kind == "action" else "disabled")
        self.clear_btn.config(state="normal" if self.locks else "disabled")
        flop = node.kind == "flop"
        self.flop_btn.config(state="normal" if flop else "disabled")
        self._redraw()

    def _lock_dialog(self):
        if self.busy or not self.report or self.report["node"].kind != "action":
            return
        LockDialog(self, self.path, self.report, self.solver.names()[self.report["node"].player])

    def apply_lock(self, path, labels, strategy):
        self.locks[tuple(path)] = (tuple(labels), strategy)
        self._solve()

    def _clear_locks(self):
        if self.busy:
            return
        self.locks.clear()
        self._solve()

    def _mean_ev(self, p):
        w, ev = self.report["weight"][p], self.report["ev"][p]
        ok = w > 0
        return float((w[ok] * ev[ok]).sum() / w[ok].sum()) if ok.any() else float("nan")

    def _fill_ranges(self):
        names = self.solver.names()
        for p in (0, 1):
            reach = self.report["reach"][p]
            self.range_labels[p].config(text=f"{names[p]} ({range_share(reach):.1%} of hands)")
            box = self.range_boxes[p]
            box.config(state="normal")
            box.delete("1.0", "end")
            box.insert("1.0", range_text(reach) or "(no hands)")
            box.config(state="disabled")

    def _copy_range(self, p):
        if not self.report:
            return
        self.clipboard_clear()
        self.clipboard_append(range_text(self.report["reach"][p]))
        self.status.config(text=f"Copied the {self.solver.names()[p]} range to the clipboard.")

    def _send_flop(self):
        spot = self.solver.flop_spot(self.path)
        self.app.apply_preflop_spot(spot, self.solver.describe_path(self.path))
        self.status.config(text=f"Sent to the main window: OOP {spot['oop_name']}, IP {spot['ip_name']}, "
                                f"pot {spot['pot']:g}, stack {spot['stack']:g}. Enter a flop there and solve.")
        self.app.lift()

    # ---------------- grid ----------------
    def _view_player(self):
        node = self.report["node"]
        choice = self.player_var.get()
        if choice == "acting":
            return node.player if node.kind == "action" else 0
        return int(choice)

    def _redraw(self):
        if not self.report:
            return
        node, player, mode = self.report["node"], self._view_player(), self.mode_var.get()
        acting = node.kind == "action" and node.player == player
        names = self.solver.names()
        note = ""
        if mode == "strategy" and not acting:
            note = (f"{names[player]} is not acting here: the bars show the hands still in "
                    f"{names[player]}'s range (height = share of the hand that reaches this point).")
        self.view_note.config(text=note)
        reach, ev = self.report["reach"][player], self.report["ev"][player]
        strat = self.report.get("strategy") if acting else None
        c = self.canvas
        c.delete("all")
        pot = node.commits[0] + node.commits[1] + self.solver.dead
        for r in range(13):
            for col in range(13):
                label = GRID_LABELS[r][col]
                k = CLASS_INDEX[label]
                x0, y0 = col * CELL, r * CELL
                c.create_rectangle(x0, y0, x0 + CELL, y0 + CELL, fill="#f2f2f2", outline="#d0d0d0")
                share = reach[k]
                if share <= 0.001:
                    c.create_text(x0 + 4, y0 + 3, text=label, anchor="nw", font=("Segoe UI", 8), fill="#aaaaaa")
                    continue
                height = max(2.0, share * (CELL - 1))
                top = y0 + CELL - height
                if mode == "strategy" and strat is not None:
                    x = x0 + 1
                    for i, f in enumerate(strat[:, k]):
                        w = f * (CELL - 1)
                        if w > 0.3:
                            c.create_rectangle(x, top, x + w, y0 + CELL, width=0,
                                               fill=action_color(node.actions[i], i, len(node.actions)))
                        x += w
                elif mode == "ev":
                    c.create_rectangle(x0 + 1, top, x0 + CELL, y0 + CELL, width=0,
                                       fill=blend(ev[k], -pot, 0, pot))
                else:
                    c.create_rectangle(x0 + 1, top, x0 + CELL, y0 + CELL, fill="#f0b429", width=0)
                c.create_text(x0 + 4, y0 + 3, text=label, anchor="nw", font=("Segoe UI", 8, "bold"))
                if mode == "ev" and not math.isnan(ev[k]):
                    c.create_text(x0 + CELL / 2, y0 + CELL - 9, text=f"{ev[k]:.1f}", font=("Segoe UI", 7))

    def _hover(self, event):
        if not self.report:
            return
        row, col = event.y // CELL, event.x // CELL
        if not (0 <= row < 13 and 0 <= col < 13):
            return
        label = GRID_LABELS[row][col]
        k = CLASS_INDEX[label]
        node, player = self.report["node"], self._view_player()
        text = f"{label}: {self.report['reach'][player][k]:.0%} of the hand in {self.solver.names()[player]}'s range"
        ev = self.report["ev"][player][k]
        if not math.isnan(ev):
            text += f", EV {ev:+.2f} bb"
        if node.kind == "action" and node.player == player:
            strat, values = self.report["strategy"][:, k], self.report["action_ev"][:, k]
            text += "\nValue of each action (how often taken):  " + ",   ".join(
                f"{a.split(' to')[0]} {v:+.2f} bb ({f:.0%})" for a, f, v in zip(node.actions, strat, values))
        self.hover_label.config(text=text)


def open_window(app):
    try:
        from .. import preflop_equity
        preflop_equity.load()
    except FileNotFoundError as exc:
        return messagebox.showerror("Preflop", str(exc), parent=app)
    return PreflopWindow(app)


__all__ = ["PreflopWindow", "open_window"]


class LockDialog(tk.Toplevel):
    """Fix one decision's strategy, e.g. an opponent who opens tighter than the solve, then re-solve."""

    def __init__(self, window, path, report, who):
        super().__init__(window)
        self.window, self.path, self.report = window, list(path), report
        node = report["node"]
        self.actions = list(node.actions)
        self.title(f"Lock {who}'s decision")
        self.transient(window)
        # Hands left out of every box take the rest action: Fold if there is one, else Check / Call
        self.rest = next((i for i, a in enumerate(self.actions) if a == "Fold"),
                         next((i for i, a in enumerate(self.actions) if a.startswith(("Check", "Call"))), 0))
        frame = ttk.Frame(self, padding=10)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, wraplength=560, justify="left",
                  text=f"Enter the range {who} takes each action with, as you have seen them play. Weights are "
                       f"allowed (e.g. 'A5s:0.5'). Hands in no box go to '{self.actions[self.rest]}'; a hand in "
                       f"more than one box is split in proportion. The boxes start with the solved strategy. "
                       f"'Top %' fills a box with the hands that gain most from that action compared with "
                       f"'{self.actions[self.rest]}', as a share of all hands.").pack(anchor="w")
        reach = report["reach"][node.player]
        strat = report["strategy"]
        # Best suited to an action: how much more it is worth than the rest action (usually folding)
        values = np.nan_to_num(report["action_ev"], nan=-1e9)
        self.boxes, self.tops = {}, {}
        for i, action in enumerate(self.actions):
            if i == self.rest:
                continue
            row = ttk.Frame(frame)
            row.pack(fill="x", pady=(8, 0))
            ttk.Label(row, text=action, font=("Segoe UI", 9, "bold")).pack(side="left")
            ttk.Button(row, text="Fill", command=lambda i=i: self._fill_top(i)).pack(side="right")
            top = tk.StringVar()
            ttk.Entry(row, textvariable=top, width=6).pack(side="right", padx=4)
            ttk.Label(row, text="Top %").pack(side="right")
            box = tk.Text(frame, height=4, wrap="word", font=("Consolas", 9))
            box.insert("1.0", range_text(strat[i] * (reach > 0)))
            box.pack(fill="x")
            self.boxes[i], self.tops[i] = box, top
        self.edge = [values[i] - values[self.rest] for i in range(len(self.actions))]
        self.reach = reach
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(10, 0))
        ttk.Button(buttons, text="Lock and re-solve", command=self._apply).pack(side="right")
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right", padx=6)

    def _fill_top(self, i):
        try:
            percent = float(self.tops[i].get())
        except ValueError:
            return messagebox.showerror("Lock", "Enter a percentage, e.g. 35.", parent=self)
        target, total, chosen = 1326 * percent / 100, 0.0, []
        for k in np.argsort(-self.edge[i]):
            if total >= target - 1e-9:
                break
            if self.reach[k] <= 0:
                continue  # not in the range at this point
            chosen.append(CLASSES[k])
            total += COMBO_COUNTS[k] * self.reach[k]
        self.boxes[i].delete("1.0", "end")
        self.boxes[i].insert("1.0", ",".join(chosen))

    def _apply(self):
        strategy = np.zeros((len(self.actions), 169))
        try:
            for i, box in self.boxes.items():
                weights = class_weights(parse_range(box.get("1.0", "end")))
                strategy[i] = [weights[label] for label in CLASSES]
        except ValueError as exc:
            return messagebox.showerror("Lock", str(exc), parent=self)
        taken = strategy.sum(0)
        strategy[self.rest] = np.maximum(0.0, 1.0 - taken)  # hands in no box take the rest action
        self.destroy()
        self.window.apply_lock(self.path, self.actions, strategy)
