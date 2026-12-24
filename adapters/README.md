# Adapters

paint2blood is written in Blood. The one part that has to be in another language is the adapter:
a small program in the source language that describes the code and calls the original functions.
`python.py` is the only one so far. A new language needs these two commands, and a line in
`adapter()` in `src/app.blood`.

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

A kind is a Blood type: `i64`, `f64`, `str`, `bool`, `Vec<..>` or `Option<..>`, or `""` when nothing fits.

A use has `what`, `name` and `origin`. `what` is `outer` (writes an outer variable), `generator`, `import`,
`mutates` (changes an argument), `function` (in the same module), `module` (`origin` is its name),
`constant`, `variable` or `builtin`. Report facts only: `src/rules.blood` decides what is pure.

## `run ROOT`

For each line `{"module": .., "name": .., "args": [..]}` on stdin, call the function and print one line, then flush:

- `{"ok": value}`
- `{"error": "ValueError"}`, the class name of what it raised
- `{"skip": "why"}` when the result can't be written as JSON
