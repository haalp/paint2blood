# sunfish in Blood

**[Play it in your browser](https://paint2blood.dev/chess).**

[Sunfish](https://github.com/thomasahle/sunfish) is a chess engine in Python, known for being small and easy to read. This is the same
engine in Blood, and the two played each other.

| 20 games, 0.5 s a move, both sides of 10 openings | Python 3.13 | Blood |
|---|---:|---:|
| Won | 0 | **19** |
| Drawn | 1 | 1 |
| Positions visited a move | 13,241 | 683,828 |
| Median depth finished | 5 | 12 |

Blood plays better only because it gets further. Asked for the same depth, both do the same: over 1,019 searches from 60 games, all
21,701 steps gave the same best move, the same score and the same number of positions visited, 4,016,026 in all. With tables of 1,500
entries instead of a million, so that old ones are dropped all the time, another 1,945,370 positions gave no difference either.

- [`src/rules.py`](src/rules.py) has the rules of sunfish as plain functions with types: methods take the position as an argument, and
  the move generator returns a list. `draft` translated all eight with no hand edits, into [`port/`](port/). `check` finds no difference
  in seven, on positions from random games. The eighth, `directions`, has too few possible inputs for it to count.
- [`engine/`](engine/) is the engine that played. A coding agent wrote it: the search, and the rules again on bytes in place of strings.
- Every position is stored whole, not as a hash, since the original can't confuse two positions either.
- Python here is CPython. Sunfish starts with PyPy when it's installed, which is faster. It wasn't tested.
- Measured on a shared 2.1 GHz cloud machine, one core each. Timed games come out a little different every time.

`./run.sh` builds the engine, compares it with the original and plays the match, which takes about 15 minutes. The engine speaks UCI,
so you can also play it in any chess program: build it with `blood build --release -o sunfish` in `engine/`.

[paint2blood.dev/chess](https://paint2blood.dev/chess) runs the same engine as WebAssembly. Build it in `engine/`, with `wasm-ld` on your PATH, whose missing clock
the page brings along:

```sh
printf '#!/bin/sh\nexec wasm-ld --allow-undefined "$@"\n' > ld.sh && chmod +x ld.sh
BLOOD_WASM_LD=$PWD/ld.sh blood build --release --target wasm32-wasip1 -o sunfish.wasm
```

Derived from sunfish, copyright Thomas Dybdahl Ahle and contributors. This folder is under the GNU GPL v3, as sunfish is, and not the
MIT license of the rest of the repository. See [LICENSE.md](LICENSE.md).
