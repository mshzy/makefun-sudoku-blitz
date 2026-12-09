"""Fast Sudoku batch solver (Python 3.13, standard library only).

Reads a batch from the single file in /input (<id>.in) and writes the
solutions to /output/<id>.out, as the competition harness requires.
When /input holds no file (local testing), it reads stdin and writes
stdout instead.

Input:  first line T, then T lines of 81 characters (digits 1-9 for
        clues, '.' for empty cells), row-major.
Output: T lines, each the solved 81-digit grid.

Algorithm: 9-bit candidate masks per cell. Naked singles are propagated
through a queue over precomputed peers; hidden singles are found by
scanning only the units (row/column/box) whose candidates changed,
using once/twice bitmask accumulation. When propagation stalls, search
branches on the cell with the fewest candidates (MRV), breaking ties
toward the cell with the most unassigned peers. Repeated puzzles in a
batch are answered from a cache, and complete grids pass through.
"""

import os
import sys

# --- Precomputed tables -------------------------------------------------
ROW = [i // 9 for i in range(81)]
COL = [i % 9 for i in range(81)]
BOX = [(i // 27) * 3 + (i % 9) // 3 for i in range(81)]

UNITS = []
for _r in range(9):
    UNITS.append(tuple(_r * 9 + _c for _c in range(9)))
for _c in range(9):
    UNITS.append(tuple(_r * 9 + _c for _r in range(9)))
for _br in range(0, 9, 3):
    for _bc in range(0, 9, 3):
        UNITS.append(tuple((_br + _dr) * 9 + _bc + _dc
                           for _dr in range(3) for _dc in range(3)))

PEERS = []
for _i in range(81):
    _r, _c = ROW[_i], COL[_i]
    _s = set()
    for _k in range(9):
        _s.add(_r * 9 + _k)
        _s.add(_k * 9 + _c)
    _br, _bc = _r // 3 * 3, _c // 3 * 3
    for _dr in range(3):
        for _dc in range(3):
            _s.add((_br + _dr) * 9 + _bc + _dc)
    _s.discard(_i)
    PEERS.append(tuple(_s))

# Bitmask of the three unit indices (0..26) a cell belongs to; used to
# mark units dirty for the hidden-single scan.
UNIT_MASK = [(1 << ROW[i]) | (1 << (9 + COL[i])) | (1 << (18 + BOX[i]))
             for i in range(81)]
ALL_DIRTY = (1 << 27) - 1
POP = [i.bit_count() for i in range(512)]
# Digit byte for a candidate bit, indexed by bit_length (bit 1<<d -> d+1).
DIGB = [b"", b"1", b"2", b"3", b"4", b"5", b"6", b"7", b"8", b"9"]


def _propagate(grid, cand, queue, dirty, remaining):
    """Propagate naked + hidden singles.

    grid[i] is the assigned digit bit or 0; cand[i] the candidate mask.
    queue holds newly assigned cells whose digit must be eliminated
    from peers; dirty is a bitmask of units to scan for hidden singles.
    Returns the number of unassigned cells left, or -1 on contradiction.
    """
    while True:
        while queue:
            i = queue.pop()
            bit = grid[i]
            for j in PEERS[i]:
                gj = grid[j]
                if gj:
                    if gj == bit:
                        return -1
                    continue
                if cand[j] & bit:
                    cand[j] ^= bit
                    if cand[j] == 0:
                        return -1
                    dirty |= UNIT_MASK[j]
                    if cand[j] & (cand[j] - 1) == 0:
                        grid[j] = cand[j]
                        queue.append(j)
                        remaining -= 1
        if remaining == 0:
            return 0
        found = False
        d = dirty
        dirty = 0
        while d:
            lsb = d & -d
            unit = UNITS[lsb.bit_length() - 1]
            d ^= lsb
            once = 0
            twice = 0
            assigned = 0
            for i in unit:
                gi = grid[i]
                if gi:
                    assigned |= gi
                else:
                    m = cand[i]
                    twice |= once & m
                    once |= m
            if (~once & ~assigned) & 0x1FF:
                return -1  # a digit has no place left in this unit
            singles = once & ~twice & ~assigned
            if singles:
                for i in unit:
                    if not grid[i]:
                        bit = cand[i] & singles
                        if bit:
                            if bit & (bit - 1):
                                return -1
                            grid[i] = bit
                            cand[i] = bit
                            queue.append(i)
                            remaining -= 1
                            found = True
                            # Assigning i removes its other candidates,
                            # which can create hidden singles in its units.
                            dirty |= UNIT_MASK[i]
        if not found:
            return remaining


def _search(grid, cand, remaining):
    """Branch on the MRV cell; ties go to the most unassigned peers."""
    if remaining == 0:
        return grid
    best = -1
    bestcnt = 10
    bestmask = 0
    bestscore = -1
    for i in range(81):
        if not grid[i]:
            cnt = POP[cand[i]]
            if cnt <= bestcnt:
                if cnt < bestcnt:
                    bestcnt = cnt
                    bestscore = -1
                score = 0
                for j in PEERS[i]:
                    if not grid[j]:
                        score += 1
                if score > bestscore:
                    bestscore = score
                    best = i
                    bestmask = cand[i]
    mask = bestmask
    while mask:
        bit = mask & -mask
        mask ^= bit
        g = grid[:]
        c = cand[:]
        g[best] = bit
        c[best] = bit
        r = _propagate(g, c, [best], UNIT_MASK[best], remaining - 1)
        if r >= 0:
            res = _search(g, c, r)
            if res is not None:
                return res
    return None


def solve(puzzle):
    """Solve one 81-byte puzzle; return the 81-byte solution."""
    if b"." not in puzzle:
        return puzzle
    grid = [0] * 81
    rm = [0] * 9
    cm = [0] * 9
    bm = [0] * 9
    remaining = 81
    for i, ch in enumerate(puzzle):
        if ch != 46:  # '.'
            bit = 1 << (ch - 49)  # '1'..'9' -> bits 0..8
            grid[i] = bit
            remaining -= 1
            rm[ROW[i]] |= bit
            cm[COL[i]] |= bit
            bm[BOX[i]] |= bit
    cand = [0] * 81
    queue = []
    for i in range(81):
        gi = grid[i]
        if gi:
            cand[i] = gi
        else:
            m = ~(rm[ROW[i]] | cm[COL[i]] | bm[BOX[i]]) & 0x1FF
            cand[i] = m
            if m & (m - 1) == 0:
                if m == 0:
                    return puzzle
                grid[i] = m
                queue.append(i)
                remaining -= 1
    r = _propagate(grid, cand, queue, ALL_DIRTY, remaining)
    if r < 0:
        return puzzle
    g = _search(grid, cand, r)
    if g is None:
        return puzzle
    return b"".join(DIGB[b.bit_length()] for b in g)


def run(data):
    tokens = data.split()
    if not tokens:
        return b""
    if len(tokens[0]) == 81:
        puzzles = tokens
    else:
        puzzles = tokens[1:1 + int(tokens[0])]
    cache = {}
    out = []
    for p in puzzles:
        sol = cache.get(p)
        if sol is None:
            sol = solve(p)
            cache[p] = sol
        out.append(sol)
    return b"\n".join(out) + b"\n"


def main():
    in_dir = "/input"
    name = None
    if os.path.isdir(in_dir):
        for entry in os.listdir(in_dir):
            if entry.endswith(".in"):
                name = entry
                break
    if name is not None:
        with open(os.path.join(in_dir, name), "rb") as f:
            data = f.read()
        result = run(data)
        os.makedirs("/output", exist_ok=True)
        out_path = os.path.join("/output", name[:-3] + ".out")
        with open(out_path, "wb") as f:
            f.write(result)
        try:
            os.chmod(out_path, 0o644)
        except OSError:
            pass
    else:
        sys.stdout.buffer.write(run(sys.stdin.buffer.read()))


if __name__ == "__main__":
    main()
