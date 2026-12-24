<h1><img src="assets/logo.png" alt="paint2blood" width="100%"></h1>

**Paint your code in blood.** Point it at a Python project. It finds the pure
functions, writes the [Blood](https://github.com/anomalyco/blood) package around
them, and leaves only the function bodies to you or your coding agent. Then it
checks every port against the original.

![Map of the example: each block is a function, red once it matches the original](examples/textkit/port/map.svg)

Each block is one function, and longer functions get wider blocks. Red means the
Blood version gave the same answers as the Python one.

## Try it

You need Python 3.10+ and [Blood 0.0.22](https://github.com/anomalyco/blood/releases/tag/v0.0.22).

```sh
git clone https://github.com/haalp/paint2blood && cd paint2blood
python3 plugin/skills/paint/paint.py check examples/textkit/port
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

With Claude Code, install the skill from the repository root and ask it to paint a folder:

```sh
claude plugin marketplace add haalp/paint2blood
claude plugin install paint2blood
```

For another agent, copy `plugin/skills/paint/` into its skills folder.
By hand, it's three commands:

```sh
python3 paint.py scan  src/mylib          # what can be painted, and why the rest can't
python3 paint.py prime src/mylib blood/   # typed stubs and all the JSON glue
python3 paint.py check blood/             # build, compare, redraw blood/map.svg
```

`prime` turns `def clamp(x: int, low: int, high: int) -> int` into this, and you fill it in:

```blood
pub fn clamp(x: i64, low: i64, high: i64) -> i64 fails { paint.Raise } {
    fail paint.Raise { kind: "Unpainted" }
}
```

Your bodies are never overwritten. New functions get new stubs on the next run.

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

Sometimes. We ported three pure parts of [mergeone](bench/mergeone/), a merge gateway in Go.
Against Go code using the same algorithm, Blood was 1.7x faster on one, about even on another (1.1x),
and slower on the third (0.8x). [Numbers, method and caveats](bench/mergeone/).

## Limits

- **It imports and runs your project.** Use it only on code you trust.
- It paints top-level functions with annotated `int`, `float`, `str`, `bool`, lists of those, and optional values. Classes, dicts and tuples are left out.
- "Pure" is a guess from the source. `scan` misses side effects hidden behind other objects.
- Matching on sampled inputs isn't a proof.
- Integers are `i64`. Results that don't fit are skipped and counted.
- It checks ports. It doesn't switch your Python project over to them.
- Blood is pre-alpha and changes often. This was tested with 0.0.22 on Linux x86-64.

## Tests

`python3 -m unittest discover tests` includes five deliberately wrong ports that must be caught.

## Thanks

The idea of porting piece by piece against the original comes from
[rust-anything](https://github.com/erkamyaman/rust-anything) and
[blood-everything](https://github.com/BenPfeffer-bot/blood-everything).
This is an independent project, not affiliated with Anomaly.

MIT licensed.
