"""Tkinter GUI: board, controls, live metrics and embedded matplotlib charts."""
import time
import tkinter as tk
from tkinter import ttk, messagebox

from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

import algorithms as alg
from presets import SUBGRIDS, PRESETS, parse_preset

COL_FIXED, COL_ACTIVE, COL_BAD, COL_DONE = "#000000", "#1565c0", "#d32f2f", "#2e7d32"
BG_A, BG_B, BG_BAD = "#ffffff", "#e9eef5", "#ffcdd2"
COMPARE_LIMIT = 10.0          # seconds per algorithm in "Compare All"
SHORT = {"Backtracking": "Backtracking", "Genetic Algorithm": "Genetic", "Memetic Algorithm": "Memetic"}


class SudokuApp:
    def __init__(self, root):
        self.root = root
        root.title("Intelligent Sudoku Solver - Backtracking / GA / Memetic")
        self.N, self.bh, self.bw = 9, 3, 3
        self.state = "idle"            # idle | running | paused | finished | comparing
        self.gen = None
        self.after_id = None
        self.start_puzzle = None       # clues captured at Start (for Reset / re-run)
        self.fixed = None
        self.run_algo = None
        self.elapsed = 0.0
        self.cells, self._cache = [], []
        self.editable = True
        self._last_plot = 0.0
        self._clear_history()
        self._build_ui()
        self._on_size_change()
        root.protocol("WM_DELETE_WINDOW", self._close)

    # ------------------------------------------------------------ UI construction
    def _build_ui(self):
        main = ttk.Frame(self.root, padding=8)
        main.pack(fill="both", expand=True)
        left, right = ttk.Frame(main), ttk.Frame(main)
        left.grid(row=0, column=0, sticky="n")
        right.grid(row=0, column=1, sticky="nsew", padx=(12, 0))
        main.columnconfigure(1, weight=1)
        main.rowconfigure(0, weight=1)

        # --- selectors
        sel = ttk.LabelFrame(left, text="Setup", padding=6)
        sel.pack(fill="x")
        self.algo_var = tk.StringVar(value="Backtracking")
        self.size_var = tk.StringVar(value="9x9")
        self.preset_var = tk.StringVar(value="Easy")
        self.combos = []
        for i, (label, var, vals, cb) in enumerate([
                ("Algorithm", self.algo_var, list(alg.ALGORITHMS), self._on_algo_change),
                ("Grid size", self.size_var, ["4x4", "6x6", "9x9"], self._on_size_change),
                ("Preset", self.preset_var, ["Easy", "Medium", "Hard", "Custom"], self._load_preset)]):
            ttk.Label(sel, text=label).grid(row=0, column=i, padx=4, sticky="w")
            cb_ = ttk.Combobox(sel, textvariable=var, values=vals, state="readonly", width=18 if i == 0 else 8)
            cb_.grid(row=1, column=i, padx=4)
            cb_.bind("<<ComboboxSelected>>", lambda e, f=cb: f())
            self.combos.append(cb_)

        # --- buttons + speed
        bar = ttk.Frame(left, padding=(0, 6))
        bar.pack(fill="x")
        self.btn_start = ttk.Button(bar, text="Start", command=self._start)
        self.btn_pause = ttk.Button(bar, text="Pause", command=self._toggle_pause)
        self.btn_reset = ttk.Button(bar, text="Reset", command=self._reset)
        self.btn_clear = ttk.Button(bar, text="Clear", command=self._clear)
        self.btn_cmp = ttk.Button(bar, text="Compare All", command=self._compare)
        for b in (self.btn_start, self.btn_pause, self.btn_reset, self.btn_clear, self.btn_cmp):
            b.pack(side="left", padx=2)
        self.speed = tk.Scale(left, from_=1, to=100, orient="horizontal", label="Speed (slow → fast)",
                              length=360)
        self.speed.set(50)
        self.speed.pack(fill="x")

        # --- board
        self.board = tk.Frame(left, bg="#222222", padx=2, pady=2)
        self.board.pack(pady=8)
        self.status = tk.StringVar(value="")
        ttk.Label(left, textvariable=self.status, wraplength=380, justify="left").pack(fill="x")
        ttk.Label(left, foreground="#555", wraplength=380,
                  text="Legend: black bold = clue, blue = tentative, red = backtrack/conflict, green = solved").pack(
            fill="x", pady=(4, 0))

        # --- metrics
        met = ttk.LabelFrame(right, text="Performance metrics", padding=6)
        met.pack(fill="x")
        self.m_names = [tk.StringVar() for _ in range(4)]
        self.m_vals = [tk.StringVar(value="-") for _ in range(4)]
        for i in range(4):
            ttk.Label(met, textvariable=self.m_names[i]).grid(row=i, column=0, sticky="w", padx=4)
            ttk.Label(met, textvariable=self.m_vals[i], font=("Helvetica", 11, "bold")).grid(
                row=i, column=1, sticky="w", padx=12)

        # --- matplotlib chart
        self.fig = Figure(figsize=(5.4, 3.6), dpi=100)
        self.canvas = FigureCanvasTkAgg(self.fig, master=right)
        self.canvas.get_tk_widget().pack(fill="both", expand=True, pady=(8, 0))

    def _build_board(self):
        for w in self.board.winfo_children():
            w.destroy()
        N, bh, bw = self.N, self.bh, self.bw
        font = ("Helvetica", {4: 26, 6: 22, 9: 18}[N])
        vcmd = (self.root.register(self._valid), "%P")
        self.cells = [[None] * N for _ in range(N)]
        self._cache = [[None] * N for _ in range(N)]
        for r in range(N):
            for c in range(N):
                e = tk.Entry(self.board, width=2, justify="center", font=font, relief="flat",
                             highlightthickness=0, validate="key", validatecommand=vcmd,
                             disabledforeground=COL_FIXED)
                # thick padding on subgrid edges -> dynamically drawn subgrid borders
                padx = (3 if c % bw == 0 else 1, 3 if c % bw == bw - 1 else 1)
                pady = (3 if r % bh == 0 else 1, 3 if r % bh == bh - 1 else 1)
                e.grid(row=r, column=c, padx=padx, pady=pady, ipady=4)
                e.bind("<Key>", lambda ev, r=r, c=c: self._on_key(ev, r, c))
                self.cells[r][c] = e

    # ------------------------------------------------------------ cell helpers
    def _valid(self, p):
        return p == "" or (len(p) == 1 and p.isdigit() and 1 <= int(p) <= self.N)

    def _on_key(self, ev, r, c):
        if not self.editable:
            return "break"
        arrows = {"Up": (-1, 0), "Down": (1, 0), "Left": (0, -1), "Right": (0, 1)}
        if ev.keysym in arrows:
            dr, dc = arrows[ev.keysym]
            self.cells[(r + dr) % self.N][(c + dc) % self.N].focus_set()
            return "break"
        if ev.keysym in ("BackSpace", "Delete") or ev.char in ("0", " "):
            self._put(r, c, "", COL_FIXED, True)
            return "break"
        if ev.char and ev.char.isprintable():                   # input validation
            if ev.char.isdigit() and 1 <= int(ev.char) <= self.N:
                self._put(r, c, ev.char, COL_FIXED, True)
            else:
                self.status.set(f"Only digits 1-{self.N} are allowed.")
            return "break"

    def _base_bg(self, r, c):
        return BG_A if ((r // self.bh) + (c // self.bw)) % 2 == 0 else BG_B

    def _put(self, r, c, text, fg, bold, bg=None):
        bg = bg or self._base_bg(r, c)
        key = (text, fg, bold, bg)
        if self._cache[r][c] == key:
            return
        self._cache[r][c] = key
        e = self.cells[r][c]
        font = ("Helvetica", {4: 26, 6: 22, 9: 18}[self.N], "bold" if bold else "normal")
        e.config(state="normal")
        e.delete(0, "end")
        e.insert(0, text)
        e.config(fg=fg, bg=bg, readonlybackground=bg, font=font,
                 state="normal" if self.editable else "readonly")

    def _set_editable(self, flag):
        self.editable = flag
        for row in self.cells:
            for e in row:
                e.config(state="normal" if flag else "readonly")

    def _read_board(self):
        return [[int(self.cells[r][c].get() or 0) for c in range(self.N)] for r in range(self.N)]

    def _draw_clues(self, puzzle):
        for r in range(self.N):
            for c in range(self.N):
                v = puzzle[r][c]
                self._put(r, c, str(v) if v else "", COL_FIXED, True)

    # ------------------------------------------------------------ selectors
    def _on_size_change(self):
        self._stop()
        self.N = int(self.size_var.get()[0])
        self.bh, self.bw = SUBGRIDS[self.N]
        self.editable = True
        self._build_board()
        if self.preset_var.get() == "Custom":
            self.preset_var.set("Easy")
        self._load_preset()

    def _on_algo_change(self):
        if self.state in ("idle", "finished"):
            self._reset_metrics()
            self._plot(force=True)

    def _load_preset(self):
        self._stop()
        self.start_puzzle = None
        name = self.preset_var.get()
        if name == "Custom":
            self._draw_clues([[0] * self.N for _ in range(self.N)])
            self.status.set("Custom mode: type digits into the cells, then press Start.")
        else:
            self._draw_clues(parse_preset(self.N, name))
            self.status.set(f"Loaded {self.size_var.get()} {name} preset.")
        self._reset_metrics()
        self._plot(force=True)
        self._update_buttons()

    # ------------------------------------------------------------ run control
    def _stop(self):
        if self.after_id:
            self.root.after_cancel(self.after_id)
            self.after_id = None
        self.gen = None
        self.state = "idle"
        self._set_editable(True)
        self.btn_pause.config(text="Pause")

    def _check_givens(self, puzzle):
        bad = alg.given_conflicts(puzzle, self.N, self.bh, self.bw)
        if bad:
            for r, c in bad:
                self._put(r, c, str(puzzle[r][c]), COL_BAD, True, BG_BAD)
            messagebox.showwarning("Invalid puzzle", "Highlighted clues conflict with each other.")
            self.status.set("Invalid puzzle: conflicting clues are highlighted.")
            return False
        return True

    def _start(self):
        if self.state not in ("idle", "finished"):
            return
        if self.state == "finished" and self.start_puzzle:
            self._draw_clues(self.start_puzzle)
        puzzle = self._read_board()
        if not self._check_givens(puzzle):
            return
        self.start_puzzle = [row[:] for row in puzzle]
        self.fixed = [[v != 0 for v in row] for row in puzzle]
        self._draw_clues(puzzle)
        self.run_algo = self.algo_var.get()
        self._reset_metrics()
        self._clear_history()
        self.gen = alg.ALGORITHMS[self.run_algo](puzzle, self.N, self.bh, self.bw)
        self.elapsed = 0.0
        self.state = "running"
        self._set_editable(False)
        self.status.set(f"Running {self.run_algo}...")
        self._update_buttons()
        self._tick()

    def _toggle_pause(self):
        if self.state == "running":
            self.state = "paused"
            if self.after_id:
                self.root.after_cancel(self.after_id)
                self.after_id = None
            self.btn_pause.config(text="Resume")
            self.status.set("Paused.")
        elif self.state == "paused":
            self.state = "running"
            self.btn_pause.config(text="Pause")
            self.status.set(f"Running {self.run_algo}...")
            self._tick()

    def _reset(self):
        self._stop()
        if self.start_puzzle:
            self._draw_clues(self.start_puzzle)
            self.start_puzzle = None
        self._reset_metrics()
        self._clear_history()
        self._plot(force=True)
        self.status.set("Board reset to the original clues.")
        self._update_buttons()

    def _clear(self):
        self._stop()
        self.start_puzzle = None
        self.preset_var.set("Custom")
        self._draw_clues([[0] * self.N for _ in range(self.N)])
        self._reset_metrics()
        self._clear_history()
        self._plot(force=True)
        self.status.set("Board cleared. Type your own clues, then press Start.")
        self._update_buttons()

    def _update_buttons(self):
        idle = self.state in ("idle", "finished")
        self.btn_start.config(state="normal" if idle else "disabled")
        self.btn_pause.config(state="normal" if self.state in ("running", "paused") else "disabled")
        self.btn_clear.config(state="normal" if idle else "disabled")
        self.btn_cmp.config(state="normal" if idle else "disabled")
        for cb in self.combos:
            cb.config(state="readonly" if idle else "disabled")

    def _speed_params(self):
        s = self.speed.get()
        delay = int(400 * ((100 - s) / 99) ** 2) + 1
        steps = 1 if s <= 40 else int(1 + ((s - 40) / 60) ** 3 * 5000)
        return delay, steps

    def _close(self):
        if self.after_id:
            self.root.after_cancel(self.after_id)
        self.root.destroy()

    # ------------------------------------------------------------ main solving loop (non-blocking)
    def _tick(self):
        if self.state != "running":
            return
        delay, steps = self._speed_params()
        t_end = time.perf_counter() + 0.03
        last = None
        try:
            for _ in range(steps):
                t0 = time.perf_counter()
                st = next(self.gen)
                self.elapsed += time.perf_counter() - t0
                last = st
                if st["kind"] == "ga":
                    self._record(st)
                if st["final"] or (steps > 1 and time.perf_counter() > t_end):
                    break
        except StopIteration:
            return
        if last["kind"] == "bt":
            self._record(last)
        self._render(last)
        self._update_metrics(last)
        self._plot(force=last["final"])
        if last["final"]:
            self._finish(last)
        else:
            self.after_id = self.root.after(delay, self._tick)

    def _render(self, st):
        grid, solved = st["grid"], st["solved"]
        bad = set()
        if st["kind"] == "ga" and not solved:
            bad = alg.conflict_cells(grid, self.N, self.bh, self.bw)
        ev_cell = st.get("cell") if st["event"] == "backtrack" else None
        for r in range(self.N):
            for c in range(self.N):
                v = grid[r][c]
                text = str(v) if v else ""
                if self.fixed[r][c]:
                    self._put(r, c, text, COL_FIXED, True)
                elif solved:
                    self._put(r, c, text, COL_DONE, False)
                elif (r, c) == ev_cell:
                    self._put(r, c, str(st["val"]) if st["val"] else "", COL_BAD, False, BG_BAD)
                elif (r, c) in bad:
                    self._put(r, c, text, COL_BAD, False)
                else:
                    self._put(r, c, text, COL_ACTIVE, False)

    def _finish(self, st):
        self.state = "finished"
        self.after_id = None
        self.btn_pause.config(text="Pause")
        if st["solved"]:
            ok = alg.is_solved(st["grid"], self.N, self.bh, self.bw)
            self.status.set(f"Solved{' and verified' if ok else ''} in {self.elapsed:.3f}s "
                            f"({st['iterations']} {'generations' if st['kind'] == 'ga' else 'placements'}).")
        elif st["kind"] == "bt":
            self.status.set("No solution exists for this puzzle (backtracking exhausted all options).")
            self._draw_clues(self.start_puzzle)
        else:
            self.status.set(f"No exact solution found within {st['iterations']} generations "
                            f"(best = {st['fitness']} conflicts). Try again or use Backtracking.")
        self._update_buttons()

    # ------------------------------------------------------------ metrics & plots
    def _clear_history(self):
        self.hx, self.hy1, self.hy2 = [], [], []

    def _record(self, st):
        self.hx.append(st["iterations"])
        if st["kind"] == "ga":
            self.hy1.append(st["fitness"])
            self.hy2.append(st["avg"])
        else:
            self.hy1.append(st["backtracks"])

    def _reset_metrics(self):
        names = (["Execution time", "Iterations (placements)", "Backtracks", "Empty cells left"]
                 if self.algo_var.get() == "Backtracking" else
                 ["Execution time", "Generations", "Average fitness", "Best fitness (conflicts)"])
        for v, n in zip(self.m_names, names):
            v.set(n)
        for v in self.m_vals:
            v.set("-")

    def _update_metrics(self, st):
        vals = [f"{self.elapsed:.3f} s", str(st["iterations"])]
        if st["kind"] == "bt":
            vals += [str(st["backtracks"]), str(st["fitness"])]
        else:
            vals += [f"{st['avg']:.2f}", str(st["fitness"])]
        for v, s in zip(self.m_vals, vals):
            v.set(s)

    def _plot(self, force=False):
        now = time.perf_counter()
        if not force and now - self._last_plot < 0.2:
            return
        self._last_plot = now
        self.fig.clear()
        ax = self.fig.add_subplot(111)
        algo = self.run_algo if self.state != "idle" and self.run_algo else self.algo_var.get()
        if algo == "Backtracking":
            ax.plot(self.hx, self.hy1, color=COL_ACTIVE)
            ax.set_title("Backtracks vs. iterations")
            ax.set_xlabel("Iterations (placements)")
            ax.set_ylabel("Cumulative backtracks")
        else:
            ax.plot(self.hx, self.hy1, color=COL_BAD, label="Best")
            ax.plot(self.hx, self.hy2, "--", color=COL_ACTIVE, alpha=0.7, label="Average")
            if self.hx:
                ax.legend()
            ax.set_title(f"Fitness (conflicts) vs. generations - {SHORT.get(algo, algo)}")
            ax.set_xlabel("Generation")
            ax.set_ylabel("Conflicts")
            ax.set_ylim(bottom=0)
        ax.grid(alpha=0.3)
        self.fig.tight_layout()
        self.canvas.draw_idle()

    # ------------------------------------------------------------ compare all algorithms
    def _compare(self):
        if self.state not in ("idle", "finished"):
            return
        puzzle = self.start_puzzle if (self.state == "finished" and self.start_puzzle) else self._read_board()
        if self.state == "finished":
            self._draw_clues(puzzle)
        if not self._check_givens(puzzle):
            return
        self.cmp_puzzle, self.cmp_queue, self.cmp_results = puzzle, list(alg.ALGORITHMS), {}
        self.state = "comparing"
        self._set_editable(False)
        self._update_buttons()
        self._cmp_next()

    def _cmp_next(self):
        if not self.cmp_queue:
            self._cmp_finish()
            return
        self.cmp_name = self.cmp_queue.pop(0)
        self.gen = alg.ALGORITHMS[self.cmp_name](self.cmp_puzzle, self.N, self.bh, self.bw)
        self.cmp_elapsed = 0.0
        self.status.set(f"Comparing... running {self.cmp_name}")
        self.after_id = self.root.after(5, self._cmp_tick)

    def _cmp_tick(self):
        t_end = time.perf_counter() + 0.04
        timeout = False
        while True:
            t0 = time.perf_counter()
            st = next(self.gen)
            self.cmp_elapsed += time.perf_counter() - t0
            if st["final"]:
                break
            if self.cmp_elapsed > COMPARE_LIMIT:
                timeout = True
                break
            if time.perf_counter() > t_end:
                break
        self.status.set(f"Comparing... {self.cmp_name}: {self.cmp_elapsed:.1f}s, {st['iterations']} steps")
        if st["final"] or timeout:
            self.cmp_results[self.cmp_name] = dict(time=self.cmp_elapsed, steps=st["iterations"],
                                                   solved=st["solved"], left=st["fitness"], timeout=timeout)
            self.after_id = self.root.after(5, self._cmp_next)
        else:
            self.after_id = self.root.after(1, self._cmp_tick)

    def _cmp_finish(self):
        self.after_id = None
        self.gen = None
        self.state = "idle"
        self._set_editable(True)
        self._update_buttons()
        res = self.cmp_results
        names = [SHORT[n] for n in res]
        colors = [COL_DONE if r["solved"] else "#ef6c00" for r in res.values()]
        self.fig.clear()
        ax1, ax2 = self.fig.add_subplot(121), self.fig.add_subplot(122)
        times = [r["time"] for r in res.values()]
        steps = [max(r["steps"], 1) for r in res.values()]
        ax1.bar(names, times, color=colors)
        ax1.set_title("Execution time (s)", fontsize=10)
        ax2.bar(names, steps, color=colors)
        ax2.set_yscale("log")
        ax2.set_title("Iterations / generations (log)", fontsize=10)
        for ax, vals in ((ax1, times), (ax2, steps)):
            ax.tick_params(axis="x", labelrotation=20, labelsize=8)
            ax.grid(axis="y", alpha=0.3)
            for i, (r, v) in enumerate(zip(res.values(), vals)):
                ax.annotate("solved" if r["solved"] else f"unsolved ({r['left']})", (i, v),
                            ha="center", va="bottom", fontsize=7)
        self.fig.suptitle("Algorithm comparison (green = solved, orange = not solved)", fontsize=9)
        self.fig.tight_layout()
        self.canvas.draw_idle()
        self.status.set("Comparison finished: " + "; ".join(
            f"{SHORT[n]} {r['time']:.2f}s {'OK' if r['solved'] else 'unsolved'}" for n, r in res.items()))
