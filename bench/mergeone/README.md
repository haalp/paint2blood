# mergeone in Blood: a first benchmark

[mergeone](https://github.com/haalp/mergeone) is a merge gateway written in Go. This
compares three of its pure CPU parts with Rust and Blood ports. It is not a port of the gateway.

| Part | Go, as shipped | Go, tuned | Rust | Blood |
|---|---|---|---|---|
| `patchid`: stable id of a diff | 82.79 µs | 51.44 µs | **38.20 µs** | 44.58 µs |
| `isotonic`: fit 500 points, read a 101-point grid | 85.47 µs | 79.21 µs | **42.01 µs** | 46.69 µs |
| `glob`: one path against 9 patterns | 3.44 µs | **0.48 µs** | 0.54 µs | 0.51 µs |

Time per item, lower is better.

## Reading it

- Tuned Go, Rust and Blood use the same algorithms, so those three columns compare the languages. All the Rust is safe code.
- Rust beats Blood by about 17% on `patchid` and 11% on `isotonic`. The three are within about 12% on `glob`, too close to call here.
- The gap between shipped and tuned Go on `glob` comes from dropping regular expressions, not from a language.
- **This won't make mergeone decide faster.** Its README puts one model call at about 300 ms.
  Saving 38 µs on `patchid` is about 0.01% of that.
- `patchid` depends on Blood's SHA-256, which its authors call unaudited.

## Method

- mergeone at commit `2bdb26b`. `prepare.py` extracts its code unchanged, so the shipped column is the real thing.
- 274 diffs from mergeone's own history (6.7 MB), its 852 file paths and 200 generated point sets.
- All four programs must print the same 1,326 results, floats to the last bit, before anything is timed.
- Median of 5 interleaved runs, each the median of 15 rounds. Reading and parsing files isn't timed.
- Go 1.27.5, Rust 1.97.0 (fat LTO, `sha2` 0.10) and Blood 0.0.22 (`--release`). Rust and Blood target x86-64-v3; Go keeps its
  default target. Linux x86-64, 2 vCPUs at 2.3 GHz on a shared cloud machine.
  Expect other numbers elsewhere.

Run it with `./run.sh`.

## Found along the way

- An early port gave different ids for 53 diffs. `std.text.char_width` is the width on screen, 0 for a tab, not the length in bytes.
- mergeone's `compileGlob` reads patterns byte by byte, so a pattern with non-ASCII letters, such as `çalışma/**`, never
  matches. The tuned Go, Rust and Blood versions do match it. The corpus has no such pattern.
