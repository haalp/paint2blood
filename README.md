<h1><img src="assets/logo.png" alt="paint2blood" width="100%"></h1>

**Paint your code in blood.** Point it at a Python project. It finds the pure
functions, writes the [Blood](https://github.com/anomalyco/blood) package around
them, and leaves only the function bodies to you or your coding agent. Then it
checks every port against the original. The tool itself is written in Blood.

![Map of the example: each block is a function, red once it matches the original](examples/textkit/port/map.svg)

Each block is one function, and longer functions get wider blocks. Red means the
Blood version gave the same answers as the Python one.

## Try it

You need [Blood 0.0.22](https://github.com/anomalyco/blood/releases/tag/v0.0.22) and Python 3.10+.
The script builds the tool the first time you run it.

```sh
git clone https://github.com/haalp/paint2blood && cd paint2blood
./paint2blood check examples/textkit/port
```

```text
█ textkit.gcd                      painted           300 inputs, 26 distinct results
█ textkit.slug                     painted           300 inputs, 229 distinct results
...
11 painted, 0 differ, 0 too few inputs, 0 not written, 2 can't be painted. Seed 1, 0.7s.
```

Now break something in `examples/textkit/port/src/textkit.blood` and run it again:

```text
✗ textkit.floor_mod                differs           floor_mod(1, -20): original {"ok": -19}, Blood {"ok": 1}
```

## Paint your own project

Paste this into your coding agent:

```text
Set up paint2blood from https://github.com/haalp/paint2blood, read its skill, and paint src/mylib.
```

By hand, it's three commands:

```sh
paint2blood scan  src/mylib          # what can be painted, and why the rest can't
paint2blood prime src/mylib blood/   # typed stubs and all the JSON glue
paint2blood check blood/             # build, compare, redraw blood/map.svg
```

`prime` turns `def clamp(x: int, low: int, high: int) -> int` into this, and you fill it in:

```blood
pub fn clamp(x: i64, low: i64, high: i64) -> i64 fails { paint.Raise } {
    fail paint.Raise { kind: "Unpainted" }
}
```

Your bodies are never overwritten. New functions get new stubs on the next run.

## How it's built

The rules, code generation, test inputs, comparison and map are Blood, in [`src/`](src/). One small part
can't be: something has to read Python and call the original. That is the [adapter](adapters/), about 130 lines
of Python. Supporting another source language means writing another adapter.

## How it checks

- `check` runs the current Python original each time, so a change there shows up as a difference.
- Inputs come from the types: edge cases first, then random values with a new seed every run. `--seed` repeats a run.
- Exceptions count: if Python raises `ValueError`, the port must fail with `ValueError`. Messages aren't compared.
- A crash or a hang is reported with the input that caused it.
- Fewer than 16 usable inputs, or the same answer for all of them, isn't called painted.
- `check --all` also fails on functions that aren't written yet, for CI.

Narrow an argument in the port's `paint.json`, for example where results would outgrow 64 bits:

```json
{"source": "../textkit.py", "tolerance": 0,
 "domains": {"textkit.fibonacci": {"n": {"range": [-20, 92]}}}}
```

Use `values` for exact choices, `length` for list sizes and `tolerance` for floats.

## Is it faster?

It depends on what you port from. We wrote three pure parts of [mergeone](bench/mergeone/), a merge gateway
in Go, in tuned Go, Rust and Blood. Rust was 10 to 17% faster than Blood on two and about even on the third.
Blood was 1.2x and 1.7x faster than tuned Go on those two. Everyday Python is a different story, but we haven't
measured it. [Numbers, method and caveats](bench/mergeone/).

## Limits

- **It imports and runs your project.** Use it only on code you trust.
- It paints top-level functions with annotated `int`, `float`, `str`, `bool`, lists of those, and optional values. Classes, dicts and tuples are left out.
- "Pure" is a guess from the source. `scan` misses side effects hidden behind other objects.
- Matching on sampled inputs isn't a proof.
- Integers are `i64`. Results that don't fit are skipped and counted.
- It checks ports. It doesn't switch your Python project over to them.
- Only Python so far.
- Blood is pre-alpha and changes often. This was tested with 0.0.22 on Linux x86-64.

## Tests

`blood test` runs the unit tests. `python3 -m unittest discover tests` runs the command end to end,
including ports that are deliberately wrong, crash or hang and must be caught.

## Thanks

The idea of porting piece by piece against the original comes from
[rust-anything](https://github.com/erkamyaman/rust-anything) and
[blood-everything](https://github.com/BenPfeffer-bot/blood-everything).
This is an independent project, not affiliated with Anomaly.

MIT licensed.
