# Adapters

paint2blood is written in Blood. The one part that has to be in another language is the adapter:
a small program in the source language that describes the code and calls the original functions.
There is one each for Python, Go, TypeScript and Rust. A new language needs these four commands, a line in
`language_of` and `adapter` in `src/app.blood`, and the pure part of its library in `src/rules.blood`.

## `facts SRC`

Print one JSON object: `root` (passed to `run` later), `skipped` (files that couldn't be read, with the
reason) and `functions`. Each function has:

| Field | Meaning |
|---|---|
| `module`, `name`, `line`, `lines` | where it is, and how long |
| `params` | a list of `name` and `kind` |
| `returns` | a kind |
| `trouble` | why the signature can't be ported, or `""` |
| `uses` | what the body touches outside itself, in reading order |

A kind is a Blood type: `i8` to `i64`, `u8` to `u64`, `f32`, `f64`, `str`, `bool`, `Vec<..>` or `Option<..>`, or `""` when nothing fits.

A use has `what`, `name` and `origin`. `what` is `outer` (writes an outer variable), `generator`, `concurrent`,
`unsafe`, `import`, `mutates` (changes an argument), `function` (`origin` is its module, or `""` for the same one), `module` (`origin` is its name),
`constant`, `variable` or `builtin`. Report facts only: `src/rules.blood` decides what is pure.

## `prepare ROOT WORK`

Build what `run` needs in the directory `WORK`, never in the project. The functions to be called come on stdin, one per line,
as `facts` described them. For a function that can't be built, print `{"key": "module.name", "problem": "why"}`.

## `run ROOT WORK`

For each line `{"module": .., "name": .., "args": [..]}` on stdin, call the function and print one line, then flush:

- `{"ok": value}`
- `{"error": "ValueError"}`, the class name of what it raised; `error` and `panic` in Go and Rust
- `{"skip": "why"}` when the result can't be written as JSON

## `time ROOT WORK`

The same requests, all for one function and all known to return. Decode them, call the function on each, repeat for at least
200 ms, and print the best pass as `{"ns": 12.5}`: nanoseconds per call.
