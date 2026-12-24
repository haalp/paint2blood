---
name: paint2blood
description: Port the pure functions of a Python project to the Blood language and check each against the original. Use when the user wants to paint, port or rewrite Python code in Blood.
---

`paint2blood` is the script in the root of this repository; it builds itself on first use and needs
`blood` 0.0.22 and `python3` on PATH. It runs the project it checks, so use it only on code the user trusts.

1. Run `paint2blood scan SRC`. Show the user what can be painted and what
   can't. If a function is only missing type annotations, offer to add them.
   Never change the original's behavior to make it paintable.
2. Run `paint2blood prime SRC PORT`. This writes a Blood package with one
   typed stub per function. `src/app.blood` and `src/paint.blood` in it are
   generated: don't edit them.
3. Read `blood guide` and `blood guide std` once. Then write the bodies in
   `PORT/src/<module>.blood`, callees first, several at a time.
   - Raise a Python exception as `fail paint.Raise { kind: "ValueError" }`,
     using the class name the original raises.
   - Call a sibling as `gcd(a, b)?`.
   - Python `//` and `%` round toward negative infinity; Blood rounds toward zero.
   - Python strings index code points; Blood strings index bytes. Use `.chars()`.
   - `std.text.char_width` is the width on screen, not the UTF-8 length.
   - Blood traps on i64 overflow, where Python keeps growing.
4. Run `paint2blood check PORT`. For each function that differs, the output
   gives a failing call and both answers. Fix the Blood body, then rerun with the
   printed `--seed`, then once without it.
5. If the original hangs, overflows or gives too few distinct results, set a
   domain in `PORT/paint.json` and tell the user which inputs it leaves out:
   `"domains": {"module.function": {"n": {"range": [0, 92]}}}`.
   `values` lists exact choices and `length` bounds a list. Set `tolerance` only
   for floats, and explain why.
6. Finish with `paint2blood check PORT --all`. Report the painted, differing and
   unpaintable counts as printed. Never call a function painted unless `check` did.
