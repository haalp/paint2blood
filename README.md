<h1><img src="assets/logo.png" alt="paint2blood" width="100%"></h1>

**Paint your code in Blood. Check every function. Benchmark it.**

Point it at a Python, Go, TypeScript or Rust project. It finds the pure functions, writes the
[Blood](https://github.com/anomalyco/blood) package around them, and leaves only the function bodies to
you or your coding agent. Then it runs both versions on the same inputs, shows where they differ, and
times them. The tool itself is written in Blood.

![Map of an example: each block is a function, red once it matches the original](examples/python/port/map.svg)

Each block is one function, and longer functions get wider blocks. Red means the
Blood version gave the same answers as the original.

**[paint2blood.dev](https://paint2blood.dev)** shows 1,044 functions from open source projects, the 763 it ported by itself, and both versions of each.

## Install

```sh
curl -fsSLO https://raw.githubusercontent.com/haalp/paint2blood/main/install.sh && sh install.sh
```

It puts the latest release in `~/.local/share/paint2blood` and a link in `~/.local/bin`. Run it again to update. You also need
[Blood 0.0.23](https://github.com/anomalyco/blood/releases/tag/v0.0.23) and the tools of the language you port from. paint2blood
builds itself the first time you run it.

## Try it

From a clone, with an example that is already ported:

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

By hand:

```sh
paint2blood scan  src/mylib          # what can be painted, and why the rest can't
paint2blood prime src/mylib blood/   # typed stubs and all the JSON glue
paint2blood draft blood/             # write the simple bodies, keep what matches
paint2blood check blood/             # build, compare, redraw blood/map.svg
paint2blood bench blood/             # check, then time both versions
paint2blood wire  blood/             # make a Python project call the painted functions
```

`prime` turns `func ParsePort(s string) (int, error)` into this, and you fill it in:

```blood
pub fn parse_port(s: str) -> i64 fails { paint.Raise } {
    fail paint.Raise { kind: "Unpainted" }
}
```

Your bodies are never overwritten. New functions get new stubs on the next run.

`draft` translates the functions it knows how to, builds them, and compares each with the original. One that doesn't
compile or gives another answer goes back to a stub, with the reason, and so does whatever calls it. The rest is yours to write.
On folders of [TheAlgorithms/Python](https://github.com/TheAlgorithms/Python) at commit
[`9059f70`](https://github.com/TheAlgorithms/Python/tree/9059f70e80e3be3c987b9e7c20d63f5053b0d440), with Python 3.13 and
`draft PORT --seed 5 --cases 100 --timeout 2`:

| Folder | Stubs | Drafted and matching | Drafted, not checked |
|---|---:|---:|---:|
| `maths` | 233 | 181 | 16 |
| `conversions` | 69 | 48 | 5 |
| `strings` | 69 | 48 | 8 |
| `bit_manipulation` | 50 | 40 | 1 |
| `dynamic_programming` | 36 | 21 | 3 |
| `boolean_algebra` | 15 | 9 | 6 |
| `searches` | 14 | 12 | 0 |

"Not checked" means too few usable inputs to tell; give those a domain in `paint.json` and run `check`. Checking all of it again
with 300 inputs and two other seeds found four functions, all in `maths`, that overflow 64 bits on an input the first run missed.

Floats have to match to the last digit. For `**`, `math.exp` and `math.log`, `draft` uses the same steps as the C library Python
gets them from on Linux ([`libm.blood`](adapters/helpers/src/libm.blood): no difference in 18 million inputs), after testing that your machine's
library gives those digits. If it doesn't, as with other C libraries, and for sines and the like, a function is left out unless `paint.json` sets a
`tolerance`. Sums follow your Python, as 3.12 and later round them better. A function inside another is written next to it, with its cache if it has one. Classes and regular
expressions aren't translated.

On folders of [TheAlgorithms/Go](https://github.com/TheAlgorithms/Go) at commit
[`5ba447e`](https://github.com/TheAlgorithms/Go/tree/5ba447ec5ff3d1213de65b92e726ee74c5d5cc19), with `draft PORT --seed 11`:

| Folder | Stubs | Drafted and matching | Drafted, not checked |
|---|---:|---:|---:|
| `math` | 51 | 43 | 4 |
| `strings` | 32 | 14 | 1 |
| `dynamic` | 24 | 21 | 1 |
| `conversion` | 6 | 6 | 0 |

`math.Pow` and logarithms, regular expressions, function values, loops over maps and slices shared under two names are left out.

In TypeScript, with `draft PORT --seed 11`:

| Project | Stubs | Drafted and matching | Drafted, not checked |
|---|---:|---:|---:|
| [es-toolkit](https://github.com/toss/es-toolkit) at `e37c4e7`, `src` | 80 | 76 | 0 |
| [TheAlgorithms/TypeScript](https://github.com/TheAlgorithms/TypeScript) at `19b4ced`, `--timeout 5` | 67 | 43 | 14 |

Functions inside functions, objects, `try`, `normalize`, lookaheads and arrays shared under two names are left out.

In Rust, on all of [TheAlgorithms/Rust](https://github.com/TheAlgorithms/Rust) at commit `976f1cd`, `draft PORT --seed 5` wrote
284 of 405 bodies that match, and 35 more that weren't checked. Types are worked out from the source, so a function that leaves
one unclear is left out. So are 128-bit integers and `unsafe`. A generic function is taken for `i64` when that type has all it asks
for, and one with `&mut` arguments gives what it changed back: `fn sort<T: Ord>(xs: &mut [T])` is `sort(xs: Vec<i64>) -> Vec<i64>`,
around a function that sorts in place.

In Python, `draft` also reads dataclasses, `NamedTuple` and `TypedDict`, and a function may use the functions, records and simple
constants of another module of the project. Records from the other languages aren't read yet, nor tuples and maps from TypeScript,
nor maps from Rust. Those functions get stubs, and `check` compares them like the rest.

## Use it in your project

`wire` builds the port as a shared library and makes a Python project call it. Nothing else in the project changes: callers,
names, docstrings and tests stay as they are.

```sh
paint2blood wire blood/              # only what gets faster, the cost of the call included
PAINT2BLOOD=off python app.py        # the originals, for one run
paint2blood unwire blood/            # the project's files exactly as they were
```

It checks every function again first. An argument that Blood can't take, or a call that fails there, goes to the original, so
errors keep their messages and large numbers stay exact. If a source file changes afterwards, its originals are used, with a warning.

Calling into Blood costs up to a few microseconds, so short functions lose and are left alone. Of the drafted functions in the Python
table above, `wire` found 23 worth it in `maths` (1.1x to 25.1x), 7 in `dynamic_programming` (1.4x to 22.4x) and 2 in `strings` (1.2x).
The doctests of the wired files gave the same result as before. Recursive ports, tuples,
maps and records aren't wired yet, and neither are Go, TypeScript and Rust.

## A real library

[es-toolkit in Blood](ports/es-toolkit/): all 80 functions of the TypeScript library that `scan` can handle, out of 834. None
of them differed from the original in six runs with up to 600 inputs each. Blood was faster on 48, slower on 29 and about even
on 3, with a median of 1.3x. Run it yourself with `ports/es-toolkit/run.sh`.

## Languages

| From | Types | A failure is | Needs |
|---|---|---|---|
| Python 3.10+ | `int`, `float`, `str`, `bool`, `list`, `dict`, `tuple`, optional, string `Literal`, dataclasses, `NamedTuple`, `TypedDict` | the exception's class | `python3` |
| Go | all integers, floats, `string`, `bool`, slices, maps, several results, structs with exported fields | `error`, or a panic | `go` |
| TypeScript | `number`, `string`, `boolean`, arrays, tuples, `Record`, `Map`, object types, string unions, `null` and `undefined` | the error's class | `node` 20+ |
| Rust | all integers but 128-bit, floats, `&str`, `String`, `bool`, `Vec`, slices, tuples, `HashMap`, `BTreeMap`, structs with public fields, enums without values, `Option`, `Result` | `Err`, or a panic | `cargo` |

How much of a real project that covers, from `scan`:

| Project | Language | Can be painted |
|---|---|---:|
| [es-toolkit](https://github.com/toss/es-toolkit) | TypeScript | 80 of 834 |
| [keon/algorithms](https://github.com/keon/algorithms) | Python | 305 of 583 |
| [mergeone](https://github.com/haalp/mergeone) gateway | Go | 65 of 276 |
| [rust-anything](https://github.com/erkamyaman/rust-anything) | Rust | 1,425 of 8,137 |

Generics, classes with behavior and functions with side effects are left out, and `scan` says so for each one.

## Is it faster?

Coming from Python, usually a lot. Coming from Rust, usually not. From `bench` on the [examples](examples/):

| From | Functions | Blood is faster on | Range |
|---|---:|---:|---|
| Python | 12 | 12 | 4.2x to 45.6x |
| TypeScript | 8 | 5 | 0.3x to 17.4x |
| Go | 7 | 3 | 0.5x to 2.5x |
| Rust | 7 | 1 | 0.3x to 1.9x |

These are small functions, timed inside each language's own process, on a shared 2 vCPU cloud machine. Calling
Blood from another language costs extra and isn't included. For larger pieces of a real program, see
[mergeone in Go, Rust and Blood](bench/mergeone/). The same idea pointed at Blood itself:
[its `std.f64` against 113-bit results, and its text functions against Python](bench/std/).

## How it checks

- `check` runs the current original each time, so a change there shows up as a difference.
- Inputs come from the types: edge cases first, then random values with a new seed every run. `--seed` repeats a run.
- Failures count: if Python raises `ValueError`, the port must fail with `ValueError`. Messages aren't compared. A panic in Go or Rust matches a trap in Blood.
- A crash or a hang is reported with the input that caused it.
- Fewer than 16 usable inputs, or the same answer for all of them, isn't called painted.
- The order of a map's keys isn't compared. A function that changes its argument is set aside, also when that only shows while it runs.
- `check --all` also fails on functions that aren't written yet, for CI.

Narrow an argument in the port's `paint.json`, for example where results would outgrow 64 bits:

```json
{"source": "../textkit.py", "language": "python", "tolerance": 0,
 "domains": {"textkit.fibonacci": {"n": {"range": [-20, 92]}}}}
```

Use `values` for exact choices, `length` for list sizes, `"whole": true` for a TypeScript `number` that must be an
integer, and `tolerance` for floats. `keys`, `parts` and `fields` narrow what is inside a map, tuple or record.

## How it's built

The rules, code generation, test inputs, comparison and map are Blood, in [`src/`](src/). Reading a language and calling its
functions needs that language, so each one has a small [adapter](adapters/). Supporting another language means writing another adapter.

## Limits

- **It builds and runs your project.** Use it only on code you trust.
- "Pure" is a guess from the source. `scan` misses side effects hidden behind other objects.
- Matching on sampled inputs isn't a proof.
- Rust functions are copied out with their module's constants and `std` imports. One that needs more of its crate is set aside, with the compiler's reason.
- `draft` writes only simple functions. A Go string that isn't UTF-8, or half of a surrogate pair in TypeScript, can't be a Blood `str`, so a port traps there.
- Blood is pre-alpha and changes often. This was tested with 0.0.23 on Linux x86-64. The tool builds with the Blood you have, and a
  new port names that version. A later Blood may refuse a port that names an older one: raise `toolchain` in its `package.blood`.

## Tests

`blood test` runs the unit tests. `python3 -m unittest discover tests` runs the command end to end in every language,
including ports that are deliberately wrong, crash or hang and must be caught.

## Thanks

The idea of porting piece by piece against the original comes from
[rust-anything](https://github.com/erkamyaman/rust-anything) and
[blood-everything](https://github.com/BenPfeffer-bot/blood-everything).
This is an independent project, not affiliated with Anomaly.

MIT licensed.
