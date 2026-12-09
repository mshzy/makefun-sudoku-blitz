# Sudoku Blitz solver

A fast batch Sudoku solver in Python 3.13, standard library only, for
the make.fun competition
`u-hamsyh-sudoku-blitz-fastest-solver-wins-4dbd8af7`.

## I/O

The harness runs `main.py` once per test case: it reads the batch from
the single file in `/input` (`<id>.in`) and writes the answer to
`/output/<id>.out`. Standard input is closed and standard output is
not read. For local testing, when `/input` holds no `.in` file, the
program reads stdin and writes stdout instead.

Input: a first line holding the number of puzzles `T`, then `T` lines,
each an 81-character puzzle in row-major order: digits `1`-`9` for
clues and `.` for empty cells.

Output: `T` lines, each the solved 81-digit grid for the matching
puzzle.

## Algorithm

- 9-bit candidate masks per cell; initial candidates come from
  row/column/box clue masks.
- Naked singles propagate through a queue over precomputed peers.
- Hidden singles are detected by scanning only the units whose
  candidates changed (tracked as a 27-bit dirty mask), using
  once/twice bitmask accumulation per unit.
- When propagation stalls, search branches on the cell with the
  fewest candidates (MRV), breaking ties toward the cell with the
  most unassigned peers, copying the grid/candidate arrays per node.
- Complete grids pass through unchanged; repeated puzzles in a batch
  are answered from a cache.

## License

MIT, see `LICENSE`.
