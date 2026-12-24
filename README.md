<h1><img src="assets/logo.png" alt="paint2blood" width="100%"></h1>

**Paint your code in Blood. Check every function. Benchmark it.**

Point it at a Python, Go, TypeScript or Rust project. It finds the pure functions, writes the
[Blood](https://github.com/anomalyco/blood) package around them, and leaves only the function bodies to
you or your coding agent. Then it runs both versions on the same inputs, shows where they differ, and
times them. The tool itself is written in Blood.

![Map of an example: each block is a function, red once it matches the original](examples/python/port/map.svg)

Each block is one function, and longer functions get wider blocks. Red means the
Blood version gave the same answers as the original.

## Try it

You need [Blood 0.0.22](https://github.com/anomalyco/blood/releases/tag/v0.0.22) and the tools of the language you port from.
The script builds the tool the first time you run it.

```sh
git clone https://github.com/haalp/paint2blood && cd paint2blood
./paint2blood bench examples/python/port
```

```text
█ textkit.gcd                      painted           300 inputs, 24 distinct results
█ textkit.slug                     painted           300 inputs, 222 distinct results
...
time per call                    python       blood        blood is
textkit.gcd                      169.8 ns     9.2 ns       18.4x
textkit.slug                     802.3 ns     61.9 ns      13.0x
```

Now break something in `examples/python/port/src/textkit.blood` and run `check`:

```text
✗ textkit.floor_mod                differs           floor_mod(1, -20): original {"ok":-19}, Blood {"ok":1}
```

## Paint your own project

Paste this into your coding agent:

```text
Set up paint2blood from https://github.com/haalp/paint2blood, read its skill, and paint src/mylib.
```

By hand, it's five commands. `draft` reads Python and Go; for TypeScript and Rust, skip it:

```sh
paint2blood scan  src/mylib          # what can be painted, and why the rest can't
paint2blood prime src/mylib blood/   # typed stubs and all the JSON glue
paint2blood draft blood/             # write the simple bodies, keep what matches
paint2blood check blood/             # build, compare, redraw blood/map.svg
paint2blood bench blood/             # check, then time both versions
```

`prime` turns `func ParsePort(s string) (int, error)` into this, and you fill it in:

```blood
pub fn parse_port(s: str) -> i64 fails { paint.Raise } {
    fail paint.Raise { kind: "Unpainted" }
}
```

Your bodies are never overwritten. New functions get new stubs on the next run.

`draft` translates the Python and Go functions it knows how to, builds them, and compares each with the original. One that doesn't
compile or gives another answer goes back to a stub, with the reason, and so does whatever calls it. The rest is yours to write.
On folders of [TheAlgorithms/Python](https://github.com/TheAlgorithms/Python) at commit
[`9059f70`](https://github.com/TheAlgorithms/Python/tree/9059f70e80e3be3c987b9e7c20d63f5053b0d440), with Python 3.13 and
`draft PORT --seed 5 --cases 100 --timeout 2`:

| Folder | Stubs | Drafted and matching | Drafted, not checked |
|---|---:|---:|---:|
| `maths` | 216 | 114 | 11 |
| `conversions` | 66 | 42 | 4 |
| `strings` | 63 | 34 | 6 |
| `bit_manipulation` | 49 | 39 | 1 |
| `dynamic_programming` | 32 | 14 | 3 |
| `boolean_algebra` | 15 | 8 | 5 |
| `searches` | 14 | 7 | 0 |

"Not checked" means too few usable inputs to tell; give those a domain in `paint.json` and run `check`. Checking all of it again
with 300 inputs and two other seeds found three functions, all in `maths`, that overflow 64 bits on an input the first run missed.

Powers, sines and sums of floats can differ from Python in the last digit, so `draft` leaves them out unless `paint.json` sets a
`tolerance`. With `1e-9`, `maths` goes from 114 to 160. Dicts, sets, classes, `try` and nested functions aren't translated.

On folders of [TheAlgorithms/Go](https://github.com/TheAlgorithms/Go) at commit
[`5ba447e`](https://github.com/TheAlgorithms/Go/tree/5ba447ec5ff3d1213de65b92e726ee74c5d5cc19), with `draft PORT --seed 11`:

| Folder | Stubs | Drafted and matching | Drafted, not checked |
|---|---:|---:|---:|
| `math` | 44 | 37 | 3 |
| `strings` | 26 | 13 | 1 |
| `conversion` | 5 | 5 | 0 |

`math.Pow` and logarithms, regular expressions, function values and slices shared under two names are left out.

## A real library

[es-toolkit in Blood](ports/es-toolkit/): all 79 functions of the TypeScript library that `scan` can handle, out of 834. None
of them differed from the original in six runs with up to 600 inputs each. Blood was faster on 48, slower on 28 and about even
on 3, with a median of 1.3x. Run it yourself with `ports/es-toolkit/run.sh`.

## Languages

| From | Types | A failure is | Needs |
|---|---|---|---|
| Python 3.10+ | `int`, `float`, `str`, `bool`, `list`, optional | the exception's class | `python3` |
| Go | all integers, floats, `string`, `bool`, slices | `error`, or a panic | `go` |
| TypeScript | `number`, `string`, `boolean`, arrays, `null` and `undefined` | the error's class | `node` 20+ |
| Rust | all integers but 128-bit, floats, `&str`, `String`, `bool`, `Vec`, slices, `Option`, `Result` | `Err`, or a panic | `cargo` |

How much of a real project that covers, from `scan`:

| Project | Language | Can be painted |
|---|---|---:|
| [es-toolkit](https://github.com/toss/es-toolkit) | TypeScript | 79 of 834 |
| [mergeone](https://github.com/haalp/mergeone) gateway | Go | 42 of 276 |
| [rust-anything](https://github.com/erkamyaman/rust-anything) | Rust | 1,205 of 8,137 |

Generics, classes, maps and functions with side effects are left out, and `scan` says so for each one.

## Is it faster?

Coming from Python, usually a lot. Coming from Rust, usually not. From `bench` on the [examples](examples/):

| From | Functions | Blood is faster on | Range |
|---|---:|---:|---|
| Python | 11 | 11 | 4.0x to 53.5x |
| TypeScript | 7 | 5 | 0.4x to 20.3x |
| Go | 6 | 4 | 0.5x to 2.6x |
| Rust | 6 | 1 | 0.4x to 1.9x |

These are small functions, timed inside each language's own process, on a shared 2 vCPU cloud machine. Calling
Blood from another language costs extra and isn't included. For larger pieces of a real program, see
[mergeone in Go, Rust and Blood](bench/mergeone/).

## How it checks

- `check` runs the current original each time, so a change there shows up as a difference.
- Inputs come from the types: edge cases first, then random values with a new seed every run. `--seed` repeats a run.
- Failures count: if Python raises `ValueError`, the port must fail with `ValueError`. Messages aren't compared. A panic in Go or Rust matches a trap in Blood.
- A crash or a hang is reported with the input that caused it.
- Fewer than 16 usable inputs, or the same answer for all of them, isn't called painted.
- `check --all` also fails on functions that aren't written yet, for CI.

Narrow an argument in the port's `paint.json`, for example where results would outgrow 64 bits:

```json
{"source": "../textkit.py", "language": "python", "tolerance": 0,
 "domains": {"textkit.fibonacci": {"n": {"range": [-20, 92]}}}}
```

Use `values` for exact choices, `length` for list sizes, `"whole": true` for a TypeScript `number` that must be an
integer, and `tolerance` for floats.

## How it's built

The rules, code generation, test inputs, comparison and map are Blood, in [`src/`](src/). Reading a language and calling its
functions needs that language, so each one has a small [adapter](adapters/). Supporting another language means writing another adapter.

## Limits

- **It builds and runs your project.** Use it only on code you trust.
- "Pure" is a guess from the source. `scan` misses side effects hidden behind other objects.
- Matching on sampled inputs isn't a proof.
- Rust functions are copied out with their module's constants and `std` imports. One that needs more of its crate is set aside, with the compiler's reason.
- `draft` writes only simple functions, and only from Python and Go. A Go string that isn't UTF-8 can't be a Blood `str`, so a port traps there. Nothing switches your project over to the port.
- Blood is pre-alpha and changes often. This was tested with 0.0.22 on Linux x86-64.

## Tests

`blood test` runs the unit tests. `python3 -m unittest discover tests` runs the command end to end in every language,
including ports that are deliberately wrong, crash or hang and must be caught.

## Thanks

The idea of porting piece by piece against the original comes from
[rust-anything](https://github.com/erkamyaman/rust-anything) and
[blood-everything](https://github.com/BenPfeffer-bot/blood-everything).
This is an independent project, not affiliated with Anomaly.

MIT licensed.
