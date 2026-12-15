"""13x13 range editor dialog: paint hand classes with a weight, or pick the top X% of hands."""

import tkinter as tk
from tkinter import ttk

from ..cards import GRID_LABELS, class_combos
from ..ranges import format_range, parse_range, top_percent

CELL = 38


class RangeEditor(tk.Toplevel):
    def __init__(self, master, title, text, on_apply):
        super().__init__(master)
        self.title(title)
        self.resizable(False, False)
        self.transient(master)
        self.on_apply = on_apply
        try:
            self.weights = parse_range(text)
        except ValueError:
            self.weights = {}
        self.paint_weight = None

        top = ttk.Frame(self, padding=8)
        top.pack(fill="x")
        ttk.Label(top, text="Paint weight %").pack(side="left")
        self.weight_var = tk.IntVar(value=100)
        ttk.Spinbox(top, from_=0, to=100, increment=5, width=5, textvariable=self.weight_var).pack(side="left", padx=4)
        ttk.Label(top, text="  Top").pack(side="left")
        self.top_var = tk.DoubleVar(value=15)
        ttk.Spinbox(top, from_=0, to=100, increment=1, width=5, textvariable=self.top_var).pack(side="left", padx=4)
        ttk.Label(top, text="%").pack(side="left")
        ttk.Button(top, text="Set", command=self._top).pack(side="left", padx=4)
        ttk.Button(top, text="Clear", command=self._clear).pack(side="left", padx=4)

        self.canvas = tk.Canvas(self, width=13 * CELL + 1, height=13 * CELL + 1, highlightthickness=0, bg="white")
        self.canvas.pack(padx=8)
        self.canvas.bind("<ButtonPress-1>", lambda e: self._paint(e, None))
        self.canvas.bind("<B1-Motion>", lambda e: self._paint(e, None))
        self.canvas.bind("<ButtonPress-3>", lambda e: self._paint(e, 0.0))
        self.canvas.bind("<B3-Motion>", lambda e: self._paint(e, 0.0))

        bottom = ttk.Frame(self, padding=8)
        bottom.pack(fill="x")
        self.info = ttk.Label(bottom, text="")
        self.info.pack(side="left")
        ttk.Button(bottom, text="Cancel", command=self.destroy).pack(side="right")
        ttk.Button(bottom, text="Apply", command=self._apply).pack(side="right", padx=4)
        ttk.Label(self, text="Left-click or drag to paint, right-click to erase.", padding=(8, 0, 8, 8)).pack(anchor="w")
        self._draw()
        self.grab_set()

    def _cell(self, event):
        col, row = event.x // CELL, event.y // CELL
        if 0 <= row < 13 and 0 <= col < 13:
            return row, col
        return None

    def _paint(self, event, weight):
        cell = self._cell(event)
        if cell is None:
            return
        if weight is None:
            weight = max(0, min(100, self.weight_var.get())) / 100.0
        for combo in class_combos(GRID_LABELS[cell[0]][cell[1]]):
            if weight > 0:
                self.weights[combo] = weight
            else:
                self.weights.pop(combo, None)
        self._draw()

    def _top(self):
        self.weights = parse_range(top_percent(max(0.0, min(100.0, self.top_var.get()))))
        self._draw()

    def _clear(self):
        self.weights = {}
        self._draw()

    def _apply(self):
        self.on_apply(format_range(self.weights))
        self.destroy()

    def _draw(self):
        c = self.canvas
        c.delete("all")
        total = 0.0
        for r in range(13):
            for col in range(13):
                label = GRID_LABELS[r][col]
                combos = class_combos(label)
                w = sum(self.weights.get(x, 0.0) for x in combos) / len(combos)
                total += w * len(combos)
                x0, y0 = col * CELL, r * CELL
                base = "#f4f4f4" if r != col else "#e8e8e8"
                c.create_rectangle(x0, y0, x0 + CELL, y0 + CELL, fill=base, outline="#cccccc")
                if w > 0:
                    c.create_rectangle(x0 + 1, y0 + CELL - w * (CELL - 1), x0 + CELL, y0 + CELL, fill="#f0b429", width=0)
                c.create_text(x0 + CELL / 2, y0 + CELL / 2, text=label, font=("Segoe UI", 8))
        self.info.config(text=f"{total:.0f} combos ({total / 1326:.1%})")
