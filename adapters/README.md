# Adapters

paint2blood is written in Blood. The one part that has to be in another language is the adapter:
a small program in the source language that describes the code and calls the original functions.
There is one each for Python, Go, TypeScript and Rust. A new language needs `facts`, `prepare`, `run` and `time`, a line in
`language_of` and `adapter` in `src/app.blood`, and the pure part of its library in `src/rules.blood`. `trees` is only for
`draft`, and the Rust adapter doesn't have it.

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

A kind is a Blood type, or `""` when nothing fits. The third column is how its values are written in requests and replies:

| Kind | From | As JSON |
|---|---|---|
| `i8` to `i64`, `u8` to `u64`, `f32`, `f64`, `str`, `bool` | | a number, string or boolean |
| `Vec<T>` | a list | a list |
| `Option<T>`, never directly inside another | a value that may be missing | the value or `null` |
| `(T, U)`, two or more | a tuple, or several results of a Go function | a list |
| `Map<K, V>`, where `K` is `str` or an integer | a dict, a map, a JavaScript object with any keys | a list of `[key, value]` pairs |
| `geo/shapes.Point{x: f64, y: f64}` | a record: its module, its name and all its fields | an object with those fields |
| `str{"left", "right"}` | a string that is one of these, or an enum's variants by name | a string |

A record is a type that is nothing but its fields: making one runs no code of the project, and every field can be set and has a kind.
Its name has only letters, digits, `_`, `$`, `.`, `/` and `-`. A type that contains itself has no kind. What each adapter takes:

- Python: `@dataclass` without a base class or `__post_init__`, `NamedTuple`, and `TypedDict` with all keys required.
- Go: structs with only exported fields. Any other type the project declares stands for what is under it, so `type ID string` is a `str`.
- TypeScript: interfaces and object types, not classes. One without a name is named after the function and argument. An enum of strings
  counts by its values.
- Rust: structs with only `pub` fields, enums without values, and `type` names, all from the function's own module and without generics.
  What is implemented on them isn't copied.

`src/prime.blood` writes each record as a Blood struct into the port's generated `paint.blood`, under the namespace of its module. A choice is a plain `str` in Blood.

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
- `{"skip": "why"}` when the result can't be written as JSON, or isn't of the kind `facts` gave: an object with another field, a list
  where a tuple should be
- `{"changes": "name"}` when the call changed that argument. Write the arguments down before the call and compare them after it.
  Rust doesn't need this. `check` then sets the function aside, also when `facts` saw nothing

The order of a map's keys isn't compared, in any language, but a port gets the keys in the same order as the original, except that JavaScript
puts keys that look like whole numbers first, and Go and Rust's `HashMap` have no fixed order. Two results that differ only
in that order count as one result.

## `time ROOT WORK`

The same requests, all for one function and all known to return. Decode them, call the function on each, repeat for at least
200 ms, and print the best pass as `{"ns": 12.5}`: nanoseconds per call.

## `trees SRC`

Print one line per function: `{"key": "module.name", "problem": "", "body": NODE}`. When the body uses something that has no
node, `problem` names it (`"a lambda"`) and `body` is an empty block. `src/draft.blood` turns the nodes into Blood and refuses
what it can't translate surely. It calls the helpers in `helpers/src/py.blood`, which `draft` copies into the port.

The Go adapter's nodes also have `t`, the Blood type of the expression, and go through `src/draft_go.blood` with the helpers in
`helpers/src/golang.blood`. TypeScript's have it too, with `text` for a string that may hold half of a surrogate pair and `none`
for null or undefined; they go through `src/draft_ts.blood`, with the helpers in `helpers/src/ecma.blood`. The kinds below are Python's.

A node is `{"k": kind, "v": text, "a": [nodes]}`. Values:

| `k` | `v` | `a` |
|---|---|---|
| `int` `float` `str` `bool` | the value as text | |
| `none` | | |
| `name` | the variable | |
| `list`, `set of` | | the items; a tuple is a `list` |
| `table` | | a dict written out: a `list` of keys and a `list` of values |
| `bin` | `+ - * / // % ** & \| ^ << >>` | left, right |
| `neg` `pos` `flip` `not` | | one value |
| `and` `or` | | two or more values |
| `cmp` | `== != < <= > >= in is`, `not in`, `is not` | left, right; `a < b < c` is an `and` of two |
| `if` | | condition, value if true, value if false |
| `concat` | | the parts of an f-string |
| `shown` | how, such as `x` or `f2`, or empty | a value formatted that way |
| `wide` | `<`, `>`, `^`, `0`, or empty | a text, its width |
| `index` | | list or string, position |
| `slice` | | list or string, start, stop, and the step if there is one |
| `reversed` | | `xs[::-1]` |
| `comp` | the names, with spaces between | item, what it goes over, conditions |
| `isa` | the type names | a value |
| `call` | a builtin or `math.name`; also `commas`, `max_length`, `min_length` | arguments |
| `method` | its name | the object, then arguments |
| `own` | the key of a function of the project | every argument in order, defaults filled in |

Statements:

| `k` | `v` | `a` |
|---|---|---|
| `block` | | statements |
| `return` | | a value |
| `raise` | the exception's class | |
| `set` | the annotated kind, or empty | name, value |
| `put` | | list, position, value |
| `change` | the operator of `+=` and the like | name, value |
| `swap` | | the targets, then as many values, all worked out before anything is set |
| `unpack` | | one value, then the targets |
| `do` | | a call made for its effect, such as `xs.append(1)` |
| `if` | | condition, block, block for else |
| `while` | | condition, block |
| `for` | | what it goes over, block, the names |
| `else` | | a `while` or `for`, and the block that runs when it wasn't left with `break` |
| `break` `continue` | | |
