"""Sudoku solvers (Backtracking, Genetic, Memetic) written as step-wise generators.

Each generator yields a state dict that the GUI renders. The last yield has final=True.
Keys: kind ('bt'|'ga'), grid, event, iterations, fitness, final, solved,
      plus backtracks/cell/val (bt) or avg (ga).
"""
import random


# ---------------------------------------------------------------- helpers
def box_of(r, c, N, bh, bw):
    return (r // bh) * (N // bw) + c // bw


def given_conflicts(puzzle, N, bh, bw):
    """Cells of the initial board that clash with another given digit."""
    cells = [(r, c) for r in range(N) for c in range(N) if puzzle[r][c]]
    bad = set()
    for r, c in cells:
        v, b = puzzle[r][c], box_of(r, c, N, bh, bw)
        for r2, c2 in cells:
            if (r2, c2) != (r, c) and puzzle[r2][c2] == v and (
                    r2 == r or c2 == c or box_of(r2, c2, N, bh, bw) == b):
                bad.add((r, c))
                break
    return bad


def conflict_cells(grid, N, bh, bw):
    """Cells whose digit is duplicated in its column, row or subgrid."""
    rc = [[0] * (N + 1) for _ in range(N)]
    cc = [[0] * (N + 1) for _ in range(N)]
    bc = [[0] * (N + 1) for _ in range(N)]
    for r in range(N):
        for c in range(N):
            v = grid[r][c]
            if v:
                rc[r][v] += 1
                cc[c][v] += 1
                bc[box_of(r, c, N, bh, bw)][v] += 1
    return {(r, c) for r in range(N) for c in range(N) if grid[r][c] and (
        rc[r][grid[r][c]] > 1 or cc[c][grid[r][c]] > 1
        or bc[box_of(r, c, N, bh, bw)][grid[r][c]] > 1)}


def is_solved(grid, N, bh, bw):
    full = set(range(1, N + 1))
    if any(set(row) != full for row in grid):
        return False
    if any(set(col) != full for col in zip(*grid)):
        return False
    for br in range(0, N, bh):
        for bc in range(0, N, bw):
            if {grid[r][c] for r in range(br, br + bh) for c in range(bc, bc + bw)} != full:
                return False
    return True


# ---------------------------------------------------------------- 1. Backtracking
def backtracking(puzzle, N, bh, bw):
    """Iterative DFS: place the smallest valid digit, backtrack on dead ends."""
    grid = [row[:] for row in puzzle]
    rows, cols, boxes = [0] * N, [0] * N, [0] * N      # bitmasks of used digits
    empties = []
    for r in range(N):
        for c in range(N):
            b, v = box_of(r, c, N, bh, bw), grid[r][c]
            if v:
                m = 1 << v
                rows[r] |= m; cols[c] |= m; boxes[b] |= m
            else:
                empties.append((r, c, b))
    n, idx, its, bts = len(empties), 0, 0, 0
    while True:
        if idx == n:
            yield dict(kind='bt', grid=grid, event='done', iterations=its, backtracks=bts,
                       fitness=0, final=True, solved=True)
            return
        r, c, b = empties[idx]
        v = grid[r][c]
        if v:                                           # undo previous attempt
            m = ~(1 << v)
            rows[r] &= m; cols[c] &= m; boxes[b] &= m
        nv = v + 1
        used = rows[r] | cols[c] | boxes[b]
        while nv <= N and (used >> nv) & 1:
            nv += 1
        if nv <= N:                                     # place digit
            grid[r][c] = nv
            m = 1 << nv
            rows[r] |= m; cols[c] |= m; boxes[b] |= m
            idx += 1; its += 1
            yield dict(kind='bt', grid=grid, event='place', cell=(r, c), iterations=its,
                       backtracks=bts, fitness=n - idx, final=False, solved=False)
        else:                                           # dead end -> backtrack
            grid[r][c] = 0
            idx -= 1; bts += 1
            if idx < 0:
                yield dict(kind='bt', grid=grid, event='fail', iterations=its, backtracks=bts,
                           fitness=n, final=True, solved=False)
                return
            yield dict(kind='bt', grid=grid, event='backtrack', cell=(r, c), val=v,
                       iterations=its, backtracks=bts, fitness=n - idx, final=False, solved=False)


# ---------------------------------------------------------------- GA / MA shared parts
class Ctx:
    """Problem context: free cells and missing digits per row (row-permutation encoding)."""

    def __init__(self, puzzle, N, bh, bw):
        self.N, self.bh, self.bw, self.puzzle = N, bh, bw, puzzle
        self.free = [[c for c in range(N) if puzzle[r][c] == 0] for r in range(N)]
        self.missing = [[v for v in range(1, N + 1) if v not in puzzle[r]] for r in range(N)]
        self.box = [[box_of(r, c, N, bh, bw) for c in range(N)] for r in range(N)]
        self.box_cells = [[] for _ in range(N)]
        for r in range(N):
            for c in range(N):
                self.box_cells[self.box[r][c]].append((r, c))

    def random_individual(self):
        """Every row is a permutation of 1..N that keeps the fixed clues."""
        ind = [row[:] for row in self.puzzle]
        for r in range(self.N):
            digits = self.missing[r][:]
            random.shuffle(digits)
            for c, v in zip(self.free[r], digits):
                ind[r][c] = v
        return ind

    def fitness(self, ind):
        """Number of missing digits over all columns and subgrids (0 = solved)."""
        N = self.N
        f = sum(N - len(set(col)) for col in zip(*ind))
        f += sum(N - len({ind[r][c] for r, c in cells}) for cells in self.box_cells)
        return f

    def tournament(self, pop, fits, k):
        return pop[min(random.sample(range(len(pop)), k), key=fits.__getitem__)]

    def crossover(self, a, b):
        """Row-preserving uniform crossover: each child row comes whole from one parent."""
        return [(a[r] if random.random() < 0.5 else b[r])[:] for r in range(self.N)]

    def mutate(self, ind, pm):
        """Swap two non-fixed cells inside a row (keeps the row a permutation)."""
        for r in range(self.N):
            if len(self.free[r]) >= 2 and random.random() < pm:
                c1, c2 = random.sample(self.free[r], 2)
                ind[r][c1], ind[r][c2] = ind[r][c2], ind[r][c1]


def local_search(ind, ctx, max_moves=15):
    """Steepest-ascent hill climbing: apply the best fitness-improving in-row swap
    (O(1) delta evaluation via column/box digit counts) until no swap helps."""
    N, free, box = ctx.N, ctx.free, ctx.box
    cc = [[0] * (N + 1) for _ in range(N)]
    bc = [[0] * (N + 1) for _ in range(N)]
    for r in range(N):
        for c in range(N):
            v = ind[r][c]
            cc[c][v] += 1
            bc[box[r][c]][v] += 1
    for _ in range(max_moves):
        best, mv = 0, None
        for r in range(N):
            fr, row = free[r], ind[r]
            for i in range(len(fr) - 1):
                c1 = fr[i]; a = row[c1]; b1 = box[r][c1]
                for j in range(i + 1, len(fr)):
                    c2 = fr[j]; b = row[c2]; b2 = box[r][c2]
                    d = ((cc[c1][a] == 1) - (cc[c1][b] == 0)
                         + (cc[c2][b] == 1) - (cc[c2][a] == 0))
                    if b1 != b2:
                        d += ((bc[b1][a] == 1) - (bc[b1][b] == 0)
                              + (bc[b2][b] == 1) - (bc[b2][a] == 0))
                    if d < best:
                        best, mv = d, (r, c1, c2)
        if mv is None:
            break
        r, c1, c2 = mv
        a, b = ind[r][c1], ind[r][c2]
        ind[r][c1], ind[r][c2] = b, a
        cc[c1][a] -= 1; cc[c1][b] += 1; cc[c2][b] -= 1; cc[c2][a] += 1
        b1, b2 = box[r][c1], box[r][c2]
        bc[b1][a] -= 1; bc[b1][b] += 1; bc[b2][b] -= 1; bc[b2][a] += 1


# per-size parameters: population, max generations, mutation prob (per row), stagnation limit
GA_PARAMS = {4: (30, 300, 0.2, 40), 6: (100, 3000, 0.15, 60), 9: (200, 4000, 0.12, 80)}
MA_PARAMS = {4: (10, 100, 0.2, 20), 6: (30, 1500, 0.2, 30), 9: (50, 2000, 0.2, 40)}


def _evolve(puzzle, N, bh, bw, memetic):
    ctx = Ctx(puzzle, N, bh, bw)
    P, max_gen, pm, stag_limit = (MA_PARAMS if memetic else GA_PARAMS)[N]
    pc, elite, k, ls_prob = 0.9, 2, 3, 0.7

    def new_individual():
        ind = ctx.random_individual()
        if memetic:
            local_search(ind, ctx)
        return ind

    pop = [new_individual() for _ in range(P)]
    fits = [ctx.fitness(i) for i in pop]
    best_ever, stagn, gen = min(fits), 0, 0
    while True:
        order = sorted(range(P), key=fits.__getitem__)
        bf = fits[order[0]]
        final = bf == 0 or gen >= max_gen
        yield dict(kind='ga', grid=pop[order[0]], event='done' if bf == 0 else ('fail' if final else 'gen'),
                   iterations=gen, fitness=bf, avg=sum(fits) / P, final=final, solved=bf == 0)
        if final:
            return
        if bf < best_ever:
            best_ever, stagn = bf, 0
        else:
            stagn += 1
        new = [pop[i] for i in order[:elite]]               # elitism
        nf = [fits[i] for i in order[:elite]]
        while len(new) < P:
            a = ctx.tournament(pop, fits, k)                 # tournament selection
            b = ctx.tournament(pop, fits, k)
            child = ctx.crossover(a, b) if random.random() < pc else [row[:] for row in a]
            ctx.mutate(child, pm)                            # swap mutation
            if memetic and random.random() < ls_prob:        # individual learning
                local_search(child, ctx)
            new.append(child)
            nf.append(ctx.fitness(child))
        if stagn >= stag_limit:                              # restore diversity
            for i in range(elite, P, 2):
                new[i] = new_individual()
                nf[i] = ctx.fitness(new[i])
            stagn = 0
        pop, fits = new, nf
        gen += 1


def genetic(puzzle, N, bh, bw):
    return _evolve(puzzle, N, bh, bw, memetic=False)


def memetic(puzzle, N, bh, bw):
    return _evolve(puzzle, N, bh, bw, memetic=True)


ALGORITHMS = {
    "Backtracking": backtracking,
    "Genetic Algorithm": genetic,
    "Memetic Algorithm": memetic,
}
