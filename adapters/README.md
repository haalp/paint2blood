# Adapters

paint2blood is written in Blood. The one part that has to be in another language is the adapter:
a small program in the source language that describes the code and calls the original functions.
There is one each for Python, Go, TypeScript and Rust. A new language needs `facts`, `prepare`, `run` and `time`, a line in
`language_of` and `adapter` in `src/app.blood`, and the pure part of its library in `src/rules.blood`. `trees` is only for
`draft`. `wire`, `worth` and `types` need a few more commands, which only the Python adapter has.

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
| `hints` | texts and numbers that are written in the body, each as JSON. Inputs are made from them too. It can be left out |
| `changes` | arguments that the function changes and a port gives back. They come after its own result in `returns`, as a tuple when there are several values. Leave it out when there are none |
| `gives` | the one of `changes` that is the result itself, which is then in `returns` only once |
| `typed` | where the types come from when the source doesn't have them all, such as `its doctests`; shown after the function's name |
| `either` | true when some float of the signature may be a whole number too, as in Python's `int \| float`. `run` then checks that it makes no difference |
| `listed` | true when the original gives its values one by one, as a generator does. `returns` is then a list of all of them, and `run` replies with that |
| `rest` `named` | the argument that is Python's `*args`, a list here, and those that can only be given by name |
| `method` | true for a method of a class, as Python's `wire` only replaces functions |
| `inside` | true for a method that only its class calls, such as a private one |
| `local` | true for a function that only its own file can call. Two of its arguments are never the same array then, as no draft does that |

A kind is a Blood type, or `""` when nothing fits. The third column is how its values are written in requests and replies:

| Kind | From | As JSON |
|---|---|---|
| `i8` to `i64`, `u8` to `u64`, `f32`, `f64`, `str`, `bool` | | a number, string or boolean |
| `Vec<T>` | a list | a list |
| `Option<T>` | a value that may be missing | the value or `null`; in an option of an option, a value is in a list of one: `null`, `[null]`, `[5]` |
| `(T, U)`, two or more | a tuple, or several results of a Go function | a list |
| `Map<K, V>`, where `K` is `str` or an integer; in Rust also a tuple of those, or a type of the project | a dict, a map, a JavaScript object with any keys | a list of `[key, value]` pairs |
| `geo/shapes.Point{x: f64, y: f64}` | a record: its module, its name and all its fields | an object with those fields |
| `geo/shapes.Shape{Circle{f0: f64}, Rect{w: f64, h: f64}, Empty{}}` | a union: a value that is one of several variants, each with fields of its own | an object with the variant's name as its only key and its fields inside: `{"Circle": {"f0": 1.5}}`, `{"Empty": {}}` |
| `str{"left", "right"}` | a string that is one of these, or the variants of an enum without values by name | a string |
| `[T; 16]` | an array, whose length is part of its type | a list of that length |
| `Set<T>`, where `T` is like `K` above | a set | a list, in any order |
| `i128`, `u128` | | a number with all its digits |
| `Ordering{"Less", "Equal", "Greater"}` | Rust's `Ordering` | a string |
| `()` | what a function gives that only fails or doesn't | `[]` |
| `m.Tree{left: Option<Box<m.Tree>>}` | a type that contains itself: inside it, its name alone stands for it | like any record or union |
| `js.Value{Undefined{}, Null{}, Flag{f0: bool}, ..}` | TypeScript's `unknown` and `any`, and unions such as `string \| string[]`, with only the variants that those have. A port has one type for all, and `Other` stands for a new `Map`, a function and the like by its name | like any union |
| `fn(f64) -> f64{"half", "bowl"}` | a function that is handed over, by the names it has in `helpers/src/given.blood` | a string; in a result, what it gives for the pairs of five numbers |

Everything from the array on comes only from Rust so far, except `js.Value`, `()` and functions, and that Go also has `Set<T>`, from `map[T]struct{}`, and types that contain themselves.

A record is a type that is nothing but its fields: making one runs no code of the project, and every field can be set and has a kind.
Its name has only letters, digits, `_`, `$`, `.`, `/` and `-`. What each adapter takes:

- Python: a class, with what it has from a parent in the same module, is a record of the fields that its `__init__` sets, when all have a kind. `Type_new` makes one. Methods and properties of records are functions of
  their module, named `Type_method`, with `this` for `self`. `Sequence`, `MutableSequence`, `Iterable` and `Collection` are lists. `set` crosses as a sorted list. A type variable is an `int` when its
  bound or limits allow one. `@dataclass` without a base class or `__post_init__`, `NamedTuple`, and `TypedDict` with all keys required.
- Go: structs, unless a field has no kind. Any other type the project
  declares stands for what is under it, so `type ID string` is a `str`. An array is a list of its length. A function of whole numbers
  or floats, as a field or an argument, is one of the few in `helpers/src/given.blood`. `any` is taken for an `int`; an answer with anything else there never matches. A variable of a package that nothing changes is read where it is used. A pointer is what it points to, and an `Option` as a result. One to a type that
  contains itself is an `Option<Box<T>>` in fields and lists, and as an argument that the function compares with nil. Methods
  are named, and what a function changes is given back, as in Rust.
- TypeScript: interfaces and object types. A class is a record of its fields, and its methods
  are `Type_method`. What `new` makes, `Type_new` gives. A type that contains itself is an `Option<Box<T>>` in its own fields. One without a name is named after the function and argument. An enum of strings
  counts by its values. A function as an argument is one that takes and gives numbers, strings and booleans; the last arguments may
  be left out when they are something else, such as the whole array. The key of an object is taken for a string.
  `typescript_classes.cjs` shows the compiler each method as a function that takes the fields first, `Stack_push(this_items, x)`.
  `typescript_iterators.cjs` shows it one that takes an iterator as one that takes a list and keeps its place there, and
  `typescript_lists.cjs` one that gives its values one by one as one that gives a list of all.
  `typescript_either.cjs` gives one that takes its data first or last the arguments of the one that does the work, by going through what it does when all are there.
  `typescript_copies.cjs` adds copies of what a function calls, for its types and for the functions that it hands over; `copy` nodes at the end of its tree have them.
  `typescript_curried.cjs` shows the compiler a function that gives back a function as one with the arguments of both; `run` calls the original twice.
- Rust: structs, enums, and `type` names. A generic one is taken for one type, mostly `i64`. An enum is a union when any of its variants has values, and those can't
  be references. A field without a name is `f0`. An iterator that goes in is a list, `I: Iterator` one of whole numbers, and
  one that comes back is the list of what it gives, up to a million items; one that a struct holds is what is left of it. A field like
  `Option<Finder>`, when `Finder` has no kind, is left out and always `None`; functions that name such a field or its type aren't taken. The crates that a project has in its workspace and depends
  on are read for their types; their functions aren't part of it. Lifetimes make no
  difference: a port has its own copy of what a type borrows. Their methods are functions of
  their module, named `Type_method`, with `this` for `self`. A function that changes what it is handed gives that back, after its own result.

`src/prime.blood` writes each record as a Blood struct into the port's generated `paint.blood`, under the namespace of its module, and
each union as a Blood enum. A choice is a plain `str` in Blood.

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
  Rust doesn't need this. `check` then sets the function aside, also when `facts` saw nothing. The arguments in `changes` are part of the value instead
- `{"differs": "2, [3]"}`, with the arguments, when such a function does something else with whole numbers than with the same floats
- `{"shares": "name"}` when such an argument, or something in it, is also in the result, where a port would have two copies

The order of a map's keys isn't compared, in any language, but a port gets the keys in the same order as the original, except that JavaScript
puts keys that look like whole numbers first, and Go and Rust's `HashMap` have no fixed order. Two results that differ only
in that order count as one result.

## `lives ROOT WORK`

Make objects as a program would, so that methods are tried on states that their class can reach. Only the TypeScript adapter has it so far; `src/fuzz.blood` writes
the lines from what `facts` said, for any language: `make` is a `method` that returns the kind and takes none of it, `then` are methods that have the object first and in `changes`.
For each line `{"make": CALL, "then": [CALL, ..], "watch": [{"module", "name"}, ..]}`, where a call is a request of `run` and those in `then` leave out the object itself:

- call `make`, then each of `then` on what it gave. One that fails is no reason to stop
- print `{"states": [..], "calls": {"module.name": [[args], ..]}}`: the object after `make` and after each of `then`, and the arguments, with the object first, of the calls that
  the methods in `watch` got on the way, as they were before the call. An argument that wasn't given is there as its default

Values are written as in requests, a function by its name. Leave out what can't be, and an object of more than 5000 bytes.

## `time ROOT WORK`

The same requests, all for one function and all known to return. Decode them, call the function on each, repeat for at least
200 ms, and print the best pass as `{"ns": 12.5}`: nanoseconds per call.

## For `wire`

`wire` builds the port as a shared library with one C function for each Blood function, and the adapter makes the project call it.
**Every other command is about the originals.** A wired project calls Blood, so the adapter has to switch that off before it loads any of the
project (`PAINT2BLOOD=off`), leave the marks out of what `facts` and `trees` say, and stop when a function it should call is a wired one.
Otherwise `check` would compare Blood with itself.

- `root SRC` prints the directory that the names of modules start from.
- `homes ROOT` prints the file of each module on stdin, one per line.
- `wire` reads a plan and writes nothing itself. It prints `{"module": text, "files": [{"path", "text", "lines"}]}`: the module that calls the
  library, and each file with its marks. `lines` are the added lines as they are in the file, with their endings. Each has to be there only
  once, because `unwire` removes exactly those. The plan has `library` (its file name), `target` (where the module will be),
  `functions` (`f` as `facts` described it, `number`, and `domain`, its part of `paint.json` as JSON text) and `files` (`module`, `path`, `text` without marks, and `fresh`,
  which is false when the file was edited after its functions were checked).
- `run ROOT WORK WIRED` and `time ROOT WORK WIRED` go through the module and library in the directory `WIRED`. Replies of `run` also have
  `"by": "blood"` or `"original"`, and `{"shares": "what"}` stands for a result that the original shares with its caller, such as a list it was given.
- `proof ROOT` reads `{"module", "name"}` lines, imports the project as it is on disk, and prints `{"key", "problem"}` for each function that doesn't
  lead to Blood.

What crosses, as `src/library.blood` writes it and `python_wire.py` calls it. The function at `N` in the library is `p2b_N`:

| Kind | As an argument | As the result |
|---|---|---|
| `i64` | `int64` | `int64`, XOR 1540483477 |
| `f64` | `double` | `double`; NaN is no answer |
| `bool` | `int64` | 1 for false, 2 for true |
| `str` | UTF-8 bytes, length | in the caller's memory |
| `Vec<i64>`, `Vec<f64>` | 8 bytes each, count | in the caller's memory |
| `Option` of a scalar | an `int64` that is 0 for none, then the value | -1 for none; otherwise in the caller's memory |
| other `Vec` and `Option` | JSON bytes, length | JSON, in the caller's memory |

"In the caller's memory" means two more arguments, a place and its size. The function returns the length in bytes plus one, and writes only when it
fits; otherwise the caller comes back with more. 0 is never a result: it means the port failed or trapped, as Blood's C functions return 0 after
a trap, and `blood_last_trap_code()` is then above 0. A 0.0 from a `double` function needs that same look. The caller then asks the original.

## `profile SRC SCRIPT ARG...`

For `worth`. Run the user's script under a profiler, throw away what it prints to stdout, and print
`{"seconds": 2.5, "functions": [{"key", "top", "calls", "entries", "own", "total"}]}`: how long it all took, and each function under SRC that was
called. `top` is false for methods and functions inside others, which `facts` doesn't list. `entries` are the calls that don't come from inside
the function itself, `own` is the time in the function alone, and `total` includes what it calls; both are in seconds. When the script fails, print why
to stderr and exit with an error.

## `observe SRC [SCRIPT ARG...]`

For `types`. Run the user's script, or the doctests under SRC when there is none, throw away what it prints to stdout, and print
`{"functions": [{"key", "calls", "more", "types", "problems"}], "skipped": []}` with every top-level function that lacks an annotation. `types` has
what was learned as Python annotations, by argument and for `return`; `problems` says why the rest is missing. `more` is true when only the first calls
were looked at. `skipped` are modules that couldn't be imported for their doctests. The keys on stdin are the functions that only work on their
input: those may be called again to see whether whole numbers and floats are the same to them.

`facts SRC TYPES` takes a file with those `types` by key, and uses them where the source has no annotation.

## `trees SRC [TYPES]`

Print one line per function: `{"key": "module.name", "problem": "", "body": NODE}`. When the body uses something that has no
node, `problem` names it (`"a lambda"`) and `body` is an empty block. `src/draft.blood` turns the nodes into Blood and refuses
what it can't translate surely. It calls the helpers in `helpers/src/py.blood`, which `draft` copies into the port.

The Go adapter's trees also have `gives`, the type of the result alone, `changes`, the arguments it gives back, `takes`, the types of the arguments, and `inner`, the functions inside. `s` in a call of an `own` says what the
result may share with the arguments: ` 0 ` is the first one. Its nodes have `t`, the Blood type of the expression, and go through `src/draft_go.blood` with the helpers in
`helpers/src/golang.blood`. TypeScript's have it too, with `text` for a string that may hold half of a surrogate pair and `none`
for null or undefined; they go through `src/draft_ts.blood`, with the helpers in `helpers/src/ecma.blood`. `Set<f64>`, `Map<f64, V>`
and `Dict<str, V>`, an object with any keys, are types of its own too, and `R:` stands before the name of an object type. `lend` is around an argument that the `own`
it is in changes, and `run` is a call for its effect. The first statement of a method is `fields`, with a `name` for each field, around `skip` when the method
changes it, and `v` says whether two fields (`fields`), or a field and an argument too (`all`), are surely never the same array. A function that changes an object under its only name sets its `field`. One that works on objects with a place in a list starts with `heap`, which has that
`fields` in it. There a value of type `L:m.T` is such a place, `get` takes a field from it, `make` is a new object, and a call that needs the lists ends with a
`heap` of its own: in `v` the fields that it changes, and in `reads` those whose arrays it could give back. `typescript_whole.cjs` finds the numbers that only point into
arrays: those are `i64`, `int` works with them, and `real` makes an ordinary number of one. A value of any type is `Any`, and a call of `any x` is one of `x` in `helpers/src/anys.blood`. The kinds below are Python's.

A node is `{"k": kind, "v": text, "a": [nodes]}`. Values:

| `k` | `v` | `a` |
|---|---|---|
| `int` `float` `str` `bool` | the value as text | |
| `none` | | |
| `name` | the variable | |
| `list`, `set of` | | the items; a tuple is a `list` |
| `table` | | a dict written out: a `list` of keys and a `list` of values |
| `record` | its module and class, such as `geo.shapes.Point` | a value for each field, in order, defaults filled in |
| `def` | a function inside | its `block`, a `kind` it returns, `cached` or `plain`, `captures` with a `name` each, and `params` with a `param` and its `kind` each. A kind is `?` when it isn't written; its calls and results tell |
| `inner` | a function inside | a call to it: an argument for each parameter |
| `try` | | the `block`, then a `catch` for each `except`: the exceptions it takes (none for all) and its `block`; `raise again` is a bare `raise` |
| `field` | the field | the record; where one is set it is an `index` whose position is an `attr` with that name |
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
| `comps` | | the same with several loops: the item, then an `each` for every loop, the outermost first |
| `each` | the names | what it goes over, conditions |
| `lazy` | | a generator: the `comp` or `comps` it would be as a list. any(), all(), next() and `in` stop as soon as they can |
| `isa` | the type names | a value |
| `call` | a builtin or `math.name`; also `itertools.name`, `commas`, `max_length`, `min_length` | arguments |
| `method` | its name | the object, then arguments |
| `own` | the key of a function of the project | every argument in order, defaults filled in |
| `handed` | | the name of an argument that the `own` around it changes. Only a statement's whole value has one |

Statements:

| `k` | `v` | `a` |
|---|---|---|
| `block` | | statements |
| `return` | | a value |
| `raise` | the exception's class | |
| `tried` | | something in an exception's message that could fail before the exception is made |
| `set` | the annotated kind, or empty | name, value |
| `put` | | list, position, value |
| `refill` | | a name, and what its list has from now on: the list itself stays the same one |
| `change` | the operator of `+=` and the like | name, value |
| `swap` | | the targets, then as many values, all worked out before anything is set |
| `unpack` | | one value, then the targets |
| `do` | | a call made for its effect, such as `xs.append(1)` |
| `if` | | condition, block, block for else |
| `while` | | condition, block |
| `for` | | what it goes over, block, the names |
| `else` | | a `while` or `for`, and the block that runs when it wasn't left with `break` |
| `break` `continue` | | |
