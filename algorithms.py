import random
from itertools import combinations
from math import factorial


# =====================================================================================
# SECTION 1 - ITEM 2: Representation of the states, actions and the state space
# =====================================================================================

# --- Person 1: Board helpers, validity/conflict checks & state space size ---

# which subgrid a cell belongs to
def box_of(r, c, N, bh, bw):
    """Index of the subgrid that contains cell (r, c). bh x bw is the subgrid size."""
    return (r // bh) * (N // bw) + c // bw


# can this digit go in this cell? (checks row, column, subgrid)
def is_valid(grid, r, c, v, N, bh, bw):
    """Can digit v be placed at (r, c) without breaking a row, column or subgrid?"""
    if v in grid[r]:
        return False
    if any(grid[i][c] == v for i in range(N)):
        return False
    top, left = r - r % bh, c - c % bw
    return all(grid[i][j] != v for i in range(top, top + bh) for j in range(left, left + bw))


# finds cells whose digit is repeated in a row, column or subgrid
def conflict_cells(grid, N, bh, bw):
    """Set of filled cells whose digit also appears elsewhere in its row/column/subgrid."""
    g = [row[:] for row in grid]
    bad = set()
    for r in range(N):
        for c in range(N):
            v = g[r][c]
            if v:
                g[r][c] = 0                      # hide the cell, then ask "could it go here?"
                if not is_valid(g, r, c, v, N, bh, bw):
                    bad.add((r, c))
                g[r][c] = v
    return bad


# goal test: the board is full and has no conflicts
def is_solved(grid, N, bh, bw):
    """Goal test."""
    return all(v for row in grid for v in row) and not conflict_cells(grid, N, bh, bw)


# how big the search space is (used in the report)
def state_space_sizes(puzzle, N):
    """Returns (backtracking search space, GA/MA search space) for the report."""
    empty = sum(row.count(0) for row in puzzle)
    ga = 1
    for row in puzzle:
        ga *= factorial(row.count(0))
    return N ** empty, ga


# =====================================================================================
# SECTION 2 - ITEM 3: Backtracking algorithm
# =====================================================================================

# --- Person 2: Exact backtracking solver & step snapshots ---

# solver 1: depth-first search, goes back when it gets stuck
def backtracking(puzzle, N, bh, bw):
    """Depth-first search: fill empty cells one by one with the smallest valid digit.
    When a cell has no valid digit left, go back to the previous cell and try its next digit."""
    grid = [row[:] for row in puzzle]
    empties = [(r, c) for r in range(N) for c in range(N) if grid[r][c] == 0]
    i = 0                       # index of the empty cell we are working on
    placements = backtracks = 0

    # packs the current step into a dict for the GUI
    def snapshot(event, cell=None, final=False, solved=False):
        return dict(kind="bt", grid=grid, event=event, cell=cell, iterations=placements,
                    backtracks=backtracks, fitness=len(empties) - i, final=final, solved=solved)

    while 0 <= i < len(empties):
        r, c = empties[i]
        v = grid[r][c] + 1                      # next digit to try (1 on the first visit)
        grid[r][c] = 0
        while v <= N and not is_valid(grid, r, c, v, N, bh, bw):
            v += 1
        if v <= N:                              # a valid digit exists -> go deeper
            grid[r][c] = v
            i += 1
            placements += 1
            yield snapshot("place", (r, c))
        else:                                   # dead end -> go back one cell
            i -= 1
            backtracks += 1
            if i >= 0:
                yield snapshot("backtrack", empties[i])

    yield snapshot("done" if i == len(empties) else "fail", final=True, solved=(i == len(empties)))


# =====================================================================================
# SECTION 3 - ITEM 4: Encoding and fitness function (used by GA and MA)
# =====================================================================================

# --- Person 3: Problem setup, row-permutation encoding & conflict fitness ---

# holds the puzzle info + the encoding and fitness of a chromosome
class Problem:

    # remembers the free cells and missing digits of every row
    def __init__(self, puzzle, N, bh, bw):
        self.puzzle, self.N, self.bh, self.bw = puzzle, N, bh, bw
        # free[r]    = columns of row r that are empty (the only cells we may change)
        self.free = [[c for c in range(N) if puzzle[r][c] == 0] for r in range(N)]
        # missing[r] = digits that row r still needs
        self.missing = [[d for d in range(1, N + 1) if d not in puzzle[r]] for r in range(N)]
        self.box_cells = [[] for _ in range(N)]
        for r in range(N):
            for c in range(N):
                self.box_cells[box_of(r, c, N, bh, bw)].append((r, c))

    # makes one random chromosome (every row stays a permutation)
    def random_individual(self):
        """Fill each row's empty cells with a random shuffle of that row's missing digits."""
        ind = [row[:] for row in self.puzzle]
        for r in range(self.N):
            digits = self.missing[r][:]
            random.shuffle(digits)
            for c, d in zip(self.free[r], digits):
                ind[r][c] = d
        return ind

    # Fitness = number of duplicates (digits "missing") in all columns and subgrids.
    # 0 means no conflicts at all -> the grid is a valid solution. Lower is better.
    # number of duplicates in one column
    def column_cost(self, ind, c):
        return self.N - len({ind[r][c] for r in range(self.N)})

    # number of duplicates in one subgrid
    def box_cost(self, ind, b):
        return self.N - len({ind[r][c] for r, c in self.box_cells[b]})

    # total conflicts of a chromosome (0 = solved)
    def fitness(self, ind):
        return (sum(self.column_cost(ind, c) for c in range(self.N)) +
                sum(self.box_cost(ind, b) for b in range(self.N)))


# =====================================================================================
# SECTION 4 - ITEM 5: Design of the local search (the "memetic" part)
# =====================================================================================

# --- Person 4: Swap cost & steepest-ascent local search inside rows ---

# cost of only the columns/subgrids touched by a swap (fast check)
def swap_cost(prob, ind, r, c1, c2):
    """Cost of only the columns and subgrids touched by cells (r,c1) and (r,c2).
    A swap inside row r changes nothing else, so this is enough to judge the swap (fast)."""
    boxes = {box_of(r, c1, prob.N, prob.bh, prob.bw), box_of(r, c2, prob.N, prob.bh, prob.bw)}
    return (sum(prob.column_cost(ind, c) for c in {c1, c2}) +
            sum(prob.box_cost(ind, b) for b in boxes))


# hill climbing: apply the best swap again and again until none helps
def local_search(prob, ind, max_steps):
    """Steepest-ascent hill climbing.
    Neighbourhood : every swap of two non-fixed cells inside one row.
    Each step     : look at ALL neighbours, apply the single best one (largest drop in conflicts).
    Stop when no swap improves the grid (local optimum) or after max_steps steps."""
    for _ in range(max_steps):
        best_gain, best_move = 0, None
        for r in range(prob.N):
            for c1, c2 in combinations(prob.free[r], 2):
                before = swap_cost(prob, ind, r, c1, c2)
                ind[r][c1], ind[r][c2] = ind[r][c2], ind[r][c1]          # try the swap
                after = swap_cost(prob, ind, r, c1, c2)
                ind[r][c1], ind[r][c2] = ind[r][c2], ind[r][c1]          # undo it
                if before - after > best_gain:
                    best_gain, best_move = before - after, (r, c1, c2)
        if best_move is None:
            return                                                       # local optimum
        r, c1, c2 = best_move
        ind[r][c1], ind[r][c2] = ind[r][c2], ind[r][c1]


# =====================================================================================
# SECTION 5 - ITEMS 6 and 7: Genetic Algorithm and Memetic Algorithm
# =====================================================================================


# --- Person 4: Default hyperparameters & solver presets ---


GA_POP = {4: 30, 6: 60, 9: 100}      # the MA works with smaller populations
MA_POP = {4: 10, 6: 30, 9: 30}       # because local search does a lot of the work
MAX_GENERATIONS = {4: 200, 6: 1000, 9: 2000}


# default settings for GA and MA
def default_params(N, memetic):
    return dict(
        pop_size=MA_POP[N] if memetic else GA_POP[N],
        generations=MAX_GENERATIONS[N],
        selection="tournament", tournament_size=3,
        crossover="row_uniform", crossover_rate=0.9,
        mutation_rate=0.1,
        elitism=2, survivor="generational",
        local_search=memetic, ls_prob=1.0, ls_steps=20,
    )


# --- Person 5: Parent selection, selection weights, row crossover & swap mutation ---


# chooses one parent with the selected method
def pick_parent(pop, weights, p):
    """Parents' selection. pop is a list of (fitness, individual); lower fitness is better."""
    if p["selection"] == "tournament":
        group = random.sample(pop, p["tournament_size"])
        return min(group, key=lambda x: x[0])[1]
    return random.choices(pop, weights=weights)[0][1]     # roulette / rank


# probabilities used by roulette and rank selection
def selection_weights(pop, method):
    """Probability weights for roulette and rank selection (pop is sorted best-first)."""
    if method == "roulette":                               # proportional to (worst - fitness + 1)
        worst = pop[-1][0]
        return [worst - f + 1 for f, _ in pop]
    if method == "rank":                                   # best gets the largest rank number
        return list(range(len(pop), 0, -1))
    return None


# mixes two parents by taking whole rows
def crossover(a, b, kind):
    """Row-preserving crossover: children get WHOLE rows, so rows stay permutations."""
    if kind == "one_point":
        cut = random.randint(1, len(a) - 1)
        rows = a[:cut] + b[cut:]
    else:                                                  # row_uniform
        rows = [random.choice((ra, rb)) for ra, rb in zip(a, b)]
    return [row[:] for row in rows]


# randomly swaps two free cells inside a row
def mutate(prob, ind, rate):
    """Swap mutation: with chance `rate` per row, swap two non-fixed cells of that row."""
    for r in range(prob.N):
        if len(prob.free[r]) >= 2 and random.random() < rate:
            c1, c2 = random.sample(prob.free[r], 2)
            ind[r][c1], ind[r][c2] = ind[r][c2], ind[r][c1]


# --- Person 6: Main generation loop, elitism/survivors & solver entry points ---


# the main GA/MA loop (MA = GA + local search)
def evolve(puzzle, N, bh, bw, params):
    """Main GA / MA loop. Yields one state per generation."""
    p = params
    prob = Problem(puzzle, N, bh, bw)
    by_fitness = lambda x: x[0]

    pop = []
    for _ in range(p["pop_size"]):
        ind = prob.random_individual()
        pop.append((prob.fitness(ind), ind))
    generation = 0

    while True:
        pop.sort(key=by_fitness)
        best_fit, best = pop[0]
        avg_fit = sum(f for f, _ in pop) / len(pop)
        final = best_fit == 0 or generation >= p["generations"]
        yield dict(kind="ga", grid=best, event="done" if best_fit == 0 else "gen",
                   iterations=generation, fitness=best_fit, avg=avg_fit,
                   final=final, solved=best_fit == 0)
        if final:
            return

        # --- make children: select parents -> crossover -> mutation -> (local search)
        weights = selection_weights(pop, p["selection"])
        n_children = p["pop_size"] if p["survivor"] == "plus" else p["pop_size"] - p["elitism"]
        children = []
        while len(children) < n_children:
            a = pick_parent(pop, weights, p)
            b = pick_parent(pop, weights, p)
            if random.random() < p["crossover_rate"]:
                child = crossover(a, b, p["crossover"])
            else:
                child = [row[:] for row in a]
            mutate(prob, child, p["mutation_rate"])
            if p["local_search"] and random.random() < p["ls_prob"]:
                local_search(prob, child, p["ls_steps"])          # <- the memetic step
            children.append((prob.fitness(child), child))

        # --- survivors' selection
        if p["survivor"] == "plus":
            pop = sorted(pop + children, key=by_fitness)[:p["pop_size"]]
        else:
            pop = pop[:p["elitism"]] + children                    # elitism keeps the best parents
        generation += 1


# solver 2: Genetic Algorithm
def genetic(puzzle, N, bh, bw, params=None):
    return evolve(puzzle, N, bh, bw, params or default_params(N, memetic=False))


# solver 3: Memetic Algorithm
def memetic(puzzle, N, bh, bw, params=None):
    return evolve(puzzle, N, bh, bw, params or default_params(N, memetic=True))


# names shown in the GUI drop-down
ALGORITHMS = {
    "Backtracking": backtracking,
    "Genetic Algorithm": genetic,
    "Memetic Algorithm": memetic,
}