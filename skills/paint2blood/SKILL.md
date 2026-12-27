---
name: paint2blood
description: Port the pure functions of a Python, Go, TypeScript or Rust project to the Blood language, check each against the original and benchmark it. Use when the user wants to paint, port or rewrite code in Blood.
---

`paint2blood` is on PATH after `install.sh`, or is the script in the root of the repository; it builds itself on first use and needs
`blood` 0.0.25 and the source language's own tools on PATH. It builds and runs the project it checks, so use it only on code the user trusts.

1. Run `paint2blood scan SRC`. Show the user what can be painted and what
   can't. If a function is only missing type annotations, offer to add them.
   Never change the original's behavior to make it paintable.
2. Run `paint2blood prime SRC PORT`. This writes a Blood package with one
   typed stub per function. `src/app.blood` and `src/paint.blood` in it are
   generated: don't edit them.
3. Run `paint2blood draft PORT` before writing anything. It writes
   the bodies it can translate and keeps those that match. For each stub left (`░`) it says why:
   what it can't translate, or an input where its translation differs. A `▒` draft had too few usable
   inputs: read it, give it a domain (step 6), and don't count it as painted. `src/py.blood` (`src/golang.blood` for Go, `src/ecma.blood` for TypeScript, `src/rust.blood` for Rust) holds
   the helpers drafts call; `draft` overwrites it. Sines and other float functions of the C library are left out unless
   `paint.json` sets a `tolerance`, except Python's powers, `math.exp` and `math.log`, which match exactly on Linux; run `draft` again after setting one, or after writing a body that others call.
4. Read `blood guide` and `blood guide std` once. Then write the remaining bodies in
   `PORT/src/<module>.blood`, callees first, several at a time.
   - Raise an exception as `fail paint.Raise { kind: "ValueError" }`, using the class
     name the original raises. A Go `error` or a Rust `Err` is `kind: "error"`.
     Where Go or Rust panics, let Blood trap, or fail with `kind: "panic"`.
   - Call a sibling as `gcd(a, b)?`.
   - Python `//` and `%` round toward negative infinity; Blood rounds toward zero.
   - Python strings index code points; Blood strings index bytes. Use `.chars()`.
   - `std.text.char_width` is the width on screen, not the UTF-8 length.
   - Blood traps on overflow. Python keeps growing; Go wraps, so use `wrapping_add` and `wrapping_mul`.
   - TypeScript strings count UTF-16 units: a character above U+FFFF is two.
   - `Math.round` rounds halves up; Blood's `trim` cuts only ASCII spaces.
   - Names become snake_case: `parsePort` is `parse_port`.
   - A dataclass, struct or object type becomes a struct in the generated `src/paint.blood`, named after its module:
     `Point` in `src/geo.blood`, `geo.Point` elsewhere. Several results of a Go function are a tuple.
   - Dicts, maps and JavaScript objects are a `Map`. The order of its keys isn't compared.
   - A `Literal`, string union or plain Rust enum is a `str`, for Rust with the variant's name. A Rust enum with values is a Blood enum
     in `paint.blood`; a field without a name is `f0`.
5. Run `paint2blood check PORT`. For each function that differs, the output
   gives a failing call and both answers. Fix the Blood body, then rerun with the
   printed `--seed`, then once without it.
6. If the original hangs, overflows or gives too few distinct results, set a
   domain in `PORT/paint.json` and tell the user which inputs it leaves out:
   `"domains": {"module.function": {"n": {"range": [0, 92]}}}`.
   `values` lists exact choices, `length` bounds a list or map, and `"whole": true` keeps a
   TypeScript `number` to integers. A domain covers everything inside its argument; `"keys": {..}` for a map,
   `"parts": [{..}, null]` for a tuple and `"fields": {"x": {..}}` for a record give the inside a domain of its own. Set `tolerance` only
   for floats, and explain why.
7. Finish with `paint2blood bench PORT --all`, and report the timings with their losses. Report the painted, differing and
   unpaintable counts as printed. Never call a function painted unless `check` did.
8. For a Python project, offer `paint2blood wire PORT`; run it only when the user agrees, since it edits their source files.
   Show `--dry-run` first. It wires the functions that get faster with the call included. Then run the project's own tests, also with
   `PAINT2BLOOD=off`. `paint2blood unwire PORT` takes everything out. Don't edit the marked lines by hand.
