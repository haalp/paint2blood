# mergeone in Blood: a first benchmark

[mergeone](https://github.com/haalp/mergeone) is a merge gateway written in Go. This
compares three of its pure CPU parts with Blood ports. It is not a port of the gateway.

| Part | Go, as shipped | Go, tuned | Blood | Blood vs shipped | Blood vs tuned |
|---|---|---|---|---|---|
| `patchid`: stable id of a diff | 96.28 µs | 60.26 µs | 53.38 µs | 1.8x | 1.1x |
| `isotonic`: fit 500 points, read a 101-point grid | 95.21 µs | 90.82 µs | 54.62 µs | 1.7x | 1.7x |
| `glob`: one path against 9 patterns | 3.96 µs | 0.51 µs | 0.64 µs | 6.2x | 0.8x |

Time per item, lower is better. The last two columns are speedups: below 1x, Blood is slower.

## Reading it

- **Tuned Go** uses the same algorithm as the Blood port. It is the fair language comparison.
- The 6.2x on `glob` comes from dropping regular expressions, not from Blood: tuned Go is faster still.
- **This won't make mergeone decide faster.** Its README puts one model call at about 300 ms.
  Saving 43 µs on `patchid` is about 0.01% of that.
- `patchid` depends on Blood's SHA-256, which its authors call unaudited.

## Method

- mergeone at commit `2bdb26b`. `prepare.py` extracts its code unchanged, so the shipped column is the real thing.
- 274 diffs from mergeone's own history (6.7 MB), its 852 file paths and 200 generated point sets.
- All three programs must print the same 1,326 results, floats to the last bit, before anything is timed.
- Median of 5 interleaved runs, each the median of 15 rounds. Reading and parsing files isn't timed.
- Go 1.27.5 and Blood 0.0.22 (`--release`), Linux x86-64, 2 vCPUs at 2.3 GHz on a shared cloud machine.
  Expect other numbers elsewhere.

Run it with `./run.sh`.

## Found along the way

- An early port gave different ids for 53 diffs. `std.text.char_width` is the width on screen, 0 for a tab, not the length in bytes.
- mergeone's `compileGlob` reads patterns byte by byte, so a pattern with non-ASCII letters, such as `çalışma/**`, never
  matches. The tuned Go and Blood versions do match it. The corpus has no such pattern.
