import time
import tkinter as tk
from tkinter import ttk, messagebox
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import algorithms as alg
from presets import SUBGRIDS, parse_preset

# colours: clue = black, tentative = blue, conflict/backtrack = red, solution = green
BLACK, BLUE, RED, GREEN = "#000000", "#1565c0", "#d32f2f", "#2e7d32"
LIGHT, DARK, PINK = "#ffffff", "#e9eef5", "#ffcdd2"
COMPARE_SECONDS = 15           # time limit per algorithm in "Compare All"


class SudokuApp:
    # sets up the variables and builds the window
    def __init__(self, root):
        self.root = root
        root.title("Intelligent Sudoku Solver - Backtracking / GA / Memetic")
        self.N, self.bh, self.bw = 9, 3, 3
        self.mode = "idle"             # idle | running | paused | finished | comparing
        self.solver = None             # the generator that is currently running
        self.timer = None              # id of the pending root.after() call
        self.start_grid = None         # board as it was when Start was pressed
        self.fixed = None              # True where the cell is an original clue
        self.algo_name = None
        self.elapsed = 0.0
        self.locked = False            # True while a solver is running (cells read-only)
        self.cells = []                # entry widgets, filled in by build_board()
        self.last_chart_time = 0.0
        self.clear_history()
        self.build_window()
        self.change_size()
        root.protocol("WM_DELETE_WINDOW", self.close)

    # =================================================================================
    # 1. BUILDING THE WINDOW  (ITEM 9 - GUI inputs)
    # =================================================================================
    # creates the buttons, drop-downs, metrics and chart
    def build_window(self):
        main = ttk.Frame(self.root, padding=8)
        main.pack(fill="both", expand=True)
        left = ttk.Frame(main)
        left.grid(row=0, column=0, sticky="n")
        right = ttk.Frame(main)
        right.grid(row=0, column=1, sticky="nsew", padx=(12, 0))
        main.columnconfigure(1, weight=1)
        main.rowconfigure(0, weight=1)

        # --- INPUT: algorithm, grid size, preset
        box = ttk.LabelFrame(left, text="Inputs", padding=6)
        box.pack(fill="x")
        self.algo_var = tk.StringVar(value="Backtracking")
        self.size_var = tk.StringVar(value="9x9")
        self.preset_var = tk.StringVar(value="Easy")
        choices = [("Algorithm", self.algo_var, list(alg.ALGORITHMS), self.change_algorithm, 18),
                   ("Grid size", self.size_var, ["4x4", "6x6", "9x9"], self.change_size, 6),
                   ("Preset", self.preset_var, ["Easy", "Medium", "Hard", "Custom"], self.load_preset, 8)]
        self.dropdowns = []
        for col, (label, var, values, action, width) in enumerate(choices):
            ttk.Label(box, text=label).grid(row=0, column=col, padx=4, sticky="w")
            menu = ttk.Combobox(box, textvariable=var, values=values, state="readonly", width=width)
            menu.grid(row=1, column=col, padx=4)
            menu.bind("<<ComboboxSelected>>", lambda event, f=action: f())
            self.dropdowns.append(menu)

        # --- INPUT: buttons and speed slider
        bar = ttk.Frame(left, padding=(0, 6))
        bar.pack(fill="x")
        self.btn_start = ttk.Button(bar, text="Start", command=self.start)
        self.btn_pause = ttk.Button(bar, text="Pause", command=self.toggle_pause)
        self.btn_reset = ttk.Button(bar, text="Reset", command=self.reset)
        self.btn_clear = ttk.Button(bar, text="Clear", command=self.clear)
        self.btn_compare = ttk.Button(bar, text="Compare All", command=self.compare_all)
        for button in (self.btn_start, self.btn_pause, self.btn_reset, self.btn_clear, self.btn_compare):
            button.pack(side="left", padx=2)
        self.speed = tk.Scale(left, from_=1, to=100, orient="horizontal", length=360,
                              label="Speed (slow -> fast)")
        self.speed.set(50)
        self.speed.pack(fill="x")

        # --- INPUT + OUTPUT: the board (type digits into it; colours show the progress)
        self.board_frame = tk.Frame(left, bg="#222222", padx=2, pady=2)
        self.board_frame.pack(pady=8)
        self.status = tk.StringVar()
        ttk.Label(left, textvariable=self.status, wraplength=380, justify="left").pack(fill="x")
        ttk.Label(left, foreground="#555555", wraplength=380,
                  text="Black bold = clue | blue = tentative | red = backtrack / conflict | green = solved"
                  ).pack(fill="x", pady=(4, 0))

        # --- OUTPUT: live metrics
        metrics = ttk.LabelFrame(right, text="Performance metrics", padding=6)
        metrics.pack(fill="x")
        self.metric_names = [tk.StringVar() for _ in range(4)]
        self.metric_values = [tk.StringVar(value="-") for _ in range(4)]
        for row in range(4):
            ttk.Label(metrics, textvariable=self.metric_names[row]).grid(row=row, column=0, sticky="w", padx=4)
            ttk.Label(metrics, textvariable=self.metric_values[row], font=("Helvetica", 11, "bold")
                      ).grid(row=row, column=1, sticky="w", padx=12)

        # --- OUTPUT: embedded matplotlib chart
        self.figure = Figure(figsize=(5.4, 3.6), dpi=100)
        self.canvas = FigureCanvasTkAgg(self.figure, master=right)
        self.canvas.get_tk_widget().pack(fill="both", expand=True, pady=(8, 0))

    # draws the N x N grid with thick subgrid borders
    def build_board(self):
        """Draw an N x N grid of entry boxes. Extra padding on subgrid edges = thick borders."""
        for widget in self.board_frame.winfo_children():
            widget.destroy()
        N, bh, bw = self.N, self.bh, self.bw
        self.font_size = {4: 26, 6: 22, 9: 18}[N]
        self.cells = [[None] * N for _ in range(N)]
        for r in range(N):
            for c in range(N):
                cell = tk.Entry(self.board_frame, width=2, justify="center", relief="flat",
                                highlightthickness=0, font=("Helvetica", self.font_size))
                padx = (3 if c % bw == 0 else 1, 3 if c % bw == bw - 1 else 1)
                pady = (3 if r % bh == 0 else 1, 3 if r % bh == bh - 1 else 1)
                cell.grid(row=r, column=c, padx=padx, pady=pady, ipady=4)
                cell.bind("<KeyPress>", lambda event, r=r, c=c: self.on_key(event, r, c))
                self.cells[r][c] = cell

    # =================================================================================
    # 2. BOARD HELPERS  (ITEM 9 - input validation lives in on_key and check_clues)
    # =================================================================================
    # handles typing in a cell (only digits 1..N are accepted)
    def on_key(self, event, r, c):
        """Only digits 1..N are accepted; Backspace/Delete/0 clear the cell; arrows move."""
        if event.keysym in ("Tab", "ISO_Left_Tab"):
            return None
        if self.locked:
            return "break"
        arrows = {"Up": (-1, 0), "Down": (1, 0), "Left": (0, -1), "Right": (0, 1)}
        if event.keysym in arrows:
            dr, dc = arrows[event.keysym]
            self.cells[(r + dr) % self.N][(c + dc) % self.N].focus_set()
        elif event.keysym in ("BackSpace", "Delete") or event.char in ("0", " "):
            self.set_cell(r, c, "")
        elif event.char.isdigit() and 1 <= int(event.char) <= self.N:
            self.set_cell(r, c, event.char)
        elif event.char and event.char.isprintable():
            self.status.set(f"Invalid input: only the digits 1-{self.N} are allowed.")
        return "break"

    # writes one digit in one cell with its colour
    def set_cell(self, r, c, text, color=BLACK, bold=True, bg=None):
        if bg is None:                                   # checkerboard of subgrids
            bg = LIGHT if (r // self.bh + c // self.bw) % 2 == 0 else DARK
        cell = self.cells[r][c]
        cell.config(state="normal")
        cell.delete(0, "end")
        cell.insert(0, text)
        cell.config(fg=color, bg=bg, readonlybackground=bg,
                    font=("Helvetica", self.font_size, "bold" if bold else "normal"))
        if self.locked:
            cell.config(state="readonly")

    # makes the cells read-only while a solver is running
    def lock(self, flag):
        self.locked = flag
        for row in self.cells:
            for cell in row:
                cell.config(state="readonly" if flag else "normal")

    # reads the digits from the board
    def read_board(self):
        return [[int(cell.get() or 0) for cell in row] for row in self.cells]

    # puts a puzzle on the board
    def show_grid(self, grid):
        """Show a puzzle: every digit is a clue (black, bold)."""
        for r in range(self.N):
            for c in range(self.N):
                self.set_cell(r, c, str(grid[r][c]) if grid[r][c] else "")

    # rejects puzzles whose clues already clash
    def check_clues(self, grid):
        """Input validation: refuse puzzles whose clues already clash with each other."""
        bad = alg.conflict_cells(grid, self.N, self.bh, self.bw)
        for r, c in bad:
            self.set_cell(r, c, str(grid[r][c]), RED, True, PINK)
        if bad:
            messagebox.showwarning("Invalid puzzle", "The highlighted clues conflict with each other.")
            self.status.set("Invalid puzzle: conflicting clues are highlighted in red.")
        return not bad

    # =================================================================================
    # 3. DROP-DOWNS AND BUTTONS
    # =================================================================================
    # new grid size selected -> rebuild the board
    def change_size(self):
        self.stop_solver()
        self.N = int(self.size_var.get()[0])
        self.bh, self.bw = SUBGRIDS[self.N]
        self.build_board()
        if self.preset_var.get() == "Custom":
            self.preset_var.set("Easy")
        self.load_preset()

    # new algorithm selected -> reset metrics and chart
    def change_algorithm(self):
        self.reset_metrics()
        self.draw_chart(force=True)

    # loads Easy / Medium / Hard (or an empty Custom board)
    def load_preset(self):
        self.stop_solver()
        self.start_grid = None
        name = self.preset_var.get()
        if name == "Custom":
            self.show_grid([[0] * self.N for _ in range(self.N)])
            self.status.set("Custom mode: type your clues into the board, then press Start.")
        else:
            self.show_grid(parse_preset(self.N, name))
            self.status.set(f"Loaded the {self.size_var.get()} {name} preset.")
        self.clear_history()
        self.reset_metrics()
        self.draw_chart(force=True)
        self.refresh_buttons()

    # stops whatever is running
    def stop_solver(self):
        if self.timer:
            self.root.after_cancel(self.timer)
            self.timer = None
        self.solver = None
        self.mode = "idle"
        self.btn_pause.config(text="Pause")
        self.lock(False)

    # Start button: checks the clues and starts the solver
    def start(self):
        if self.mode not in ("idle", "finished"):
            return
        if self.mode == "finished" and self.start_grid:        # run again from the original clues
            self.show_grid(self.start_grid)
        grid = self.read_board()
        if not self.check_clues(grid):
            return
        self.start_grid = [row[:] for row in grid]
        self.fixed = [[v != 0 for v in row] for row in grid]
        self.show_grid(grid)
        self.algo_name = self.algo_var.get()
        self.clear_history()
        self.reset_metrics()
        self.solver = alg.ALGORITHMS[self.algo_name](grid, self.N, self.bh, self.bw)
        self.elapsed = 0.0
        self.mode = "running"
        self.lock(True)
        self.status.set(f"Running {self.algo_name}...")
        self.refresh_buttons()
        self.tick()

    # Pause / Resume button
    def toggle_pause(self):
        if self.mode == "running":
            self.mode = "paused"
            self.root.after_cancel(self.timer)
            self.timer = None
            self.btn_pause.config(text="Resume")
            self.status.set("Paused.")
        elif self.mode == "paused":
            self.mode = "running"
            self.btn_pause.config(text="Pause")
            self.status.set(f"Running {self.algo_name}...")
            self.tick()

    # Reset button: back to the original clues
    def reset(self):
        """Back to the original clues (what the board looked like at Start)."""
        self.stop_solver()
        if self.start_grid:
            self.show_grid(self.start_grid)
            self.start_grid = None
        self.clear_history()
        self.reset_metrics()
        self.draw_chart(force=True)
        self.status.set("Board reset to the original clues.")
        self.refresh_buttons()

    # Clear button: empty board for a custom puzzle
    def clear(self):
        """Empty board so the user can type a custom puzzle."""
        self.stop_solver()
        self.start_grid = None
        self.preset_var.set("Custom")
        self.show_grid([[0] * self.N for _ in range(self.N)])
        self.clear_history()
        self.reset_metrics()
        self.draw_chart(force=True)
        self.status.set("Board cleared. Type your own clues, then press Start.")
        self.refresh_buttons()

    # enables / disables buttons depending on the mode
    def refresh_buttons(self):
        idle = self.mode in ("idle", "finished")
        self.btn_start.config(state="normal" if idle else "disabled")
        self.btn_clear.config(state="normal" if idle else "disabled")
        self.btn_compare.config(state="normal" if idle else "disabled")
        self.btn_pause.config(state="normal" if self.mode in ("running", "paused") else "disabled")
        for menu in self.dropdowns:
            menu.config(state="readonly" if idle else "disabled")

    # closes the window safely
    def close(self):
        if self.timer:
            self.root.after_cancel(self.timer)
        self.root.destroy()

    # =================================================================================
    # 4. RUNNING A SOLVER - non-blocking loop (root.after)
    # =================================================================================
    # turns the speed slider into a delay and steps per redraw
    def speed_settings(self):
        """Slider -> (delay in ms between redraws, solver steps per redraw)."""
        s = self.speed.get()
        delay = int(400 * ((100 - s) / 99) ** 2) + 1
        steps = 1 if s <= 40 else int(1 + ((s - 40) / 60) ** 3 * 5000)
        return delay, steps

    # one round of the non-blocking loop: step, draw, schedule next
    def tick(self):
        if self.mode != "running":
            return
        delay, steps = self.speed_settings()
        deadline = time.perf_counter() + 0.03          # never block the window for long
        for _ in range(steps):
            t0 = time.perf_counter()
            state = next(self.solver)
            self.elapsed += time.perf_counter() - t0
            self.remember(state)
            if state["final"] or (steps > 1 and time.perf_counter() > deadline):
                break
        self.draw_board(state)
        self.update_metrics(state)
        self.draw_chart(force=state["final"])
        if state["final"]:
            self.finish(state)
        else:
            self.timer = self.root.after(delay, self.tick)

    # shows the final message when the solver stops
    def finish(self, state):
        self.mode = "finished"
        self.timer = None
        self.btn_pause.config(text="Pause")
        if state["solved"]:
            verified = alg.is_solved(state["grid"], self.N, self.bh, self.bw)
            unit = "generations" if state["kind"] == "ga" else "placements"
            self.status.set(f"Solved{' and verified' if verified else ''} in {self.elapsed:.3f}s "
                            f"({state['iterations']} {unit}).")
        elif state["kind"] == "bt":
            self.status.set("No solution exists for this puzzle.")
            self.show_grid(self.start_grid)
        else:
            self.status.set(f"Stopped after {state['iterations']} generations with "
                            f"{state['fitness']} conflicts left. Run again or try another algorithm.")
        self.refresh_buttons()

    # =================================================================================
    # 5. OUTPUTS: colours, metrics, live chart
    # =================================================================================
    # colours the board (clue / tentative / conflict / solved)
    def draw_board(self, state):
        grid, solved = state["grid"], state["solved"]
        conflicts = set()
        if state["kind"] == "ga" and not solved:
            conflicts = alg.conflict_cells(grid, self.N, self.bh, self.bw)
        backtrack_cell = state["cell"] if state["event"] == "backtrack" else None
        for r in range(self.N):
            for c in range(self.N):
                text = str(grid[r][c]) if grid[r][c] else ""
                if self.fixed[r][c]:
                    self.set_cell(r, c, text, BLACK, True)               # clue
                elif solved:
                    self.set_cell(r, c, text, GREEN, False)              # final solution
                elif (r, c) == backtrack_cell:
                    self.set_cell(r, c, text, RED, False, PINK)          # backtracking
                elif (r, c) in conflicts:
                    self.set_cell(r, c, text, RED, False)                # GA/MA conflict
                else:
                    self.set_cell(r, c, text, BLUE, False)               # tentative

    # sets the metric names for the chosen algorithm
    def reset_metrics(self):
        if self.algo_var.get() == "Backtracking":
            names = ["Execution time", "Iterations (placements)", "Backtracks", "Empty cells left"]
        else:
            names = ["Execution time", "Generations", "Average fitness", "Best fitness (conflicts)"]
        for var, name in zip(self.metric_names, names):
            var.set(name)
        for var in self.metric_values:
            var.set("-")

    # updates the live numbers
    def update_metrics(self, state):
        values = [f"{self.elapsed:.3f} s", str(state["iterations"])]
        if state["kind"] == "bt":
            values += [str(state["backtracks"]), str(state["fitness"])]
        else:
            values += [f"{state['avg']:.2f}", str(state["fitness"])]
        for var, value in zip(self.metric_values, values):
            var.set(value)

    # empties the data used by the live chart
    def clear_history(self):
        self.hist_x, self.hist_best, self.hist_avg = [], [], []

    # saves one point for the live chart
    def remember(self, state):
        """Store one point for the live chart."""
        self.hist_x.append(state["iterations"])
        if state["kind"] == "bt":
            self.hist_best.append(state["backtracks"])
        else:
            self.hist_best.append(state["fitness"])
            self.hist_avg.append(state["avg"])

    # redraws the live matplotlib chart
    def draw_chart(self, force=False):
        if not force and time.perf_counter() - self.last_chart_time < 0.2:
            return                                               # redraw at most 5 times a second
        self.last_chart_time = time.perf_counter()
        algo = self.algo_name if self.mode != "idle" and self.algo_name else self.algo_var.get()
        self.figure.clear()
        ax = self.figure.add_subplot(111)
        if algo == "Backtracking":
            ax.plot(self.hist_x, self.hist_best, color=BLUE)
            ax.set_title("Backtracks vs. iterations")
            ax.set_xlabel("Iterations (placements)")
            ax.set_ylabel("Total backtracks")
        else:
            ax.plot(self.hist_x, self.hist_best, color=RED, label="Best")
            ax.plot(self.hist_x, self.hist_avg, "--", color=BLUE, label="Average")
            if self.hist_x:
                ax.legend()
            ax.set_title(f"Fitness (conflicts) vs. generations - {algo}")
            ax.set_xlabel("Generation")
            ax.set_ylabel("Conflicts")
            ax.set_ylim(bottom=0)
        ax.grid(alpha=0.3)
        self.figure.tight_layout()
        self.canvas.draw_idle()

    # =================================================================================
    # 6. COMPARE ALL  (ITEM 6 - GA vs MA fitness plot + comparison of the 3 algorithms)
    # =================================================================================
    # Compare All button: runs the three algorithms one after another
    def compare_all(self):
        if self.mode not in ("idle", "finished"):
            return
        if self.mode == "finished" and self.start_grid:
            self.show_grid(self.start_grid)
        grid = self.read_board()
        if not self.check_clues(grid):
            return
        self.compare_grid = grid
        self.compare_queue = list(alg.ALGORITHMS)
        self.compare_data = {}
        self.mode = "comparing"
        self.lock(True)
        self.refresh_buttons()
        self.compare_next()

    # starts the next algorithm in the comparison
    def compare_next(self):
        if not self.compare_queue:
            self.compare_finish()
            return
        self.compare_name = self.compare_queue.pop(0)
        self.solver = alg.ALGORITHMS[self.compare_name](self.compare_grid, self.N, self.bh, self.bw)
        self.compare_time = 0.0
        self.compare_curve = []                                   # best fitness per generation
        self.compare_step()

    # runs a small slice of the current algorithm
    def compare_step(self):
        deadline = time.perf_counter() + 0.05
        while True:
            t0 = time.perf_counter()
            state = next(self.solver)
            self.compare_time += time.perf_counter() - t0
            if state["kind"] == "ga":
                self.compare_curve.append(state["fitness"])
            timeout = self.compare_time > COMPARE_SECONDS
            if state["final"] or timeout or time.perf_counter() > deadline:
                break
        self.status.set(f"Comparing... {self.compare_name}: {self.compare_time:.1f}s")
        if state["final"] or timeout:
            self.compare_data[self.compare_name] = dict(
                time=self.compare_time, solved=state["solved"], curve=self.compare_curve,
                steps=state["iterations"], left=state["fitness"])
            self.timer = self.root.after(5, self.compare_next)
        else:
            self.timer = self.root.after(1, self.compare_step)

    # draws the GA-vs-MA plot and the time bars
    def compare_finish(self):
        self.timer = None
        self.solver = None
        self.mode = "idle"
        self.lock(False)
        self.refresh_buttons()
        data = self.compare_data
        self.figure.clear()
        # left plot: fitness vs generations for GA and MA
        ax1 = self.figure.add_subplot(121)
        for name in ("Genetic Algorithm", "Memetic Algorithm"):
            ax1.plot(data[name]["curve"], label=name.split()[0])
        ax1.set_title("Best fitness vs generations", fontsize=10)
        ax1.set_xlabel("Generation")
        ax1.set_ylabel("Conflicts")
        ax1.legend(fontsize=8)
        ax1.grid(alpha=0.3)
        # right plot: execution time of the three algorithms (green = solved, orange = not solved)
        ax2 = self.figure.add_subplot(122)
        names = list(data)
        ax2.bar([n.split()[0] for n in names], [data[n]["time"] for n in names],
                color=[GREEN if data[n]["solved"] else "#ef6c00" for n in names])
        ax2.set_title("Execution time (s)", fontsize=10)
        ax2.tick_params(axis="x", labelsize=8)
        ax2.grid(axis="y", alpha=0.3)
        self.figure.tight_layout()
        self.canvas.draw_idle()
        self.status.set("Comparison done: " + "; ".join(
            f"{n.split()[0]} {data[n]['time']:.2f}s {'solved' if data[n]['solved'] else 'NOT solved'}"
            for n in names))