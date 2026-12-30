<h1><img src="assets/logo.png" alt="paint2blood" width="100%"></h1>

**Port your Python, Go, TypeScript and Rust to [Blood](https://github.com/anomalyco/blood). It writes the functions, runs them against the originals, and keeps only what matches.**

[![10,316 functions from open source projects; the 8,360 that paint2blood ported by itself turn red](assets/wall.gif)](https://paint2blood.dev)

Each block is a real function from an open source project. Red ones were ported with no hand edits and gave the same answers as the
original. **[See all of them, with both versions side by side](https://paint2blood.dev).**

| | Ported by itself | Of |
|---|---:|---:|
| Rust: TheAlgorithms, regex, chrono, image and 9 more | 3,558 | 4,203 |
| Python: TheAlgorithms, keon/algorithms, more-itertools and 2 more | 2,036 | 2,511 |
| Go: the standard library, gods, TheAlgorithms, samber/lo and 6 more | 2,030 | 2,649 |
| TypeScript: es-toolkit, TheAlgorithms, remeda | 736 | 953 |

The second number is the functions it can take: ones that only work on their input. It lists the rest with the reason. What `draft` can't
translate stays a typed stub for you or your coding agent, and gets the same check. Then it times both versions. The tool itself is
written in Blood.

[![opensimplex drawing the same animation: Python finishes 2 frames while Blood draws over 300](assets/race.gif)](bench/opensimplex/)

[opensimplex](bench/opensimplex/), a noise library in Python, after paint2blood translated its 1,800 lines of maths: 2,753 ms per frame in Python, 17.5 ms in Blood,
and not one of 32 million pixels differs. With numba on two cores, Python takes 12 ms.

[![Sunfish in Python plays its port to Blood: with the same time for a move, Blood looks at 52 times more positions](assets/chess.gif)](bench/sunfish/)

[Sunfish](bench/sunfish/), a chess engine in Python, against its port to Blood with half a second a move: Blood won 19 games of 20 and drew one.
At equal depth both visit the same 4 million positions. paint2blood ported the rules, a coding agent wrote the faster engine that plays.

## Install

```sh
npm install -g paint2blood
```

or without npm:

```sh
curl -fsSLO https://raw.githubusercontent.com/haalp/paint2blood/main/install.sh && sh install.sh
```

or with Homebrew, which asks you to trust a tap once:

```sh
brew trust --formula haalp/tap/paint2blood && brew install haalp/tap/paint2blood
```

The script puts the latest release in `~/.local/share/paint2blood` and a link in `~/.local/bin`. Run it again to update. You also need
[Blood 0.0.27](https://github.com/anomalyco/blood/releases/tag/v0.0.27) and the tools of the language you port from. paint2blood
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
paint2blood worth src/mylib -- app.py   # run your own Python script: which functions are worth it
paint2blood prime src/mylib blood/   # typed stubs and all the JSON glue
paint2blood draft blood/             # write the simple bodies, keep what matches
paint2blood check blood/             # build, compare, redraw blood/map.svg and card.png
paint2blood bench blood/             # check, then time both versions
paint2blood wire  blood/             # make a Python project call the painted functions
```

`check` and `bench` also draw `card.png`, a picture of your project to share. This one is the `strings` folder of TheAlgorithms, after `bench`:

<img src="assets/card.png" width="600" alt="49 of 69 Python functions painted in Blood, median 2.2 times faster, with a wall of blocks, most of them red">

`worth` runs a Python script of yours under a profiler and shows where its time goes. "At most" is what you would get if that function
took no time at all, so a real port gives less. Here with a small script that counts chess positions:

```text
$ paint2blood worth bench/sunfish/src -- perft.py
function           of the run calls      own time
rules.king_capture 76.9%      9322       10.0 ms    can be painted: at most 4.3x faster overall
rules.gen_moves    63.8%      9743       423.5 ms   can be painted: at most 2.8x faster overall
...
Start with rules.king_capture: if it took no time at all, the whole run would be at most 4.3x faster.
```

A function's share includes what it calls. Give the script a job like your real one. What it prints isn't shown, it gets no input, and work in other
processes or threads isn't counted reliably. The profiler slows down short calls most, so their share looks larger than it is.

### Python without type annotations

A function needs types before it can be ported. An annotation in the source always wins. Where there is none, `scan`, `prime` and `draft` read,
without running anything:

1. the `.pyi` file next to the module. A type variable such as the `T` in `Iterable[T]` is taken as an `int`, as in the source itself.
2. the examples in the function's docstring, `>>> count([1, 2, 1], 1)`. All of them have to agree on a type.
3. for the result only, what the function returns, when the source tells for each `return`.

The port is then only for those types, and says so: `scan`, `draft`, `check` and the stub end with "types from more.pyi" or "types from its doctests".

When that isn't enough, `types` learns them from calls: it runs a script of yours once, or the doctests, and notes what each function was given and
what it returned.

```text
$ paint2blood types TheAlgorithms/other --doctests
░ magicdiamondpattern.floyd         n: int, return: str; from 3 calls
· greedy.build_menu                 name: list[str], value: list[int], weight: list[int]; the result was a list with a value of class Things inside; from 1 call
· sdes.function                     it wasn't called
...
Learned the types of 9 of 14 functions that lack some. 18 of 49 functions can be painted with them, 12 without.
```

```sh
paint2blood types src/mylib -- app.py                        # or --doctests; writes types.json
paint2blood prime src/mylib blood/ --types types.json        # scan takes --types too; the port remembers them
```

Your files stay as they are. A type counts only when every value that was seen fits it. When whole
numbers and floats both came in, the function is called again with floats only, and has to give equal results. An empty list says
nothing about its items. The fields of a class are learned the same way, and in a class, what was seen with an `int` as well as with a `str` or an object is taken as a place for an `int`. It looks at the first 200 calls of a function and at 100 items of a long list, so a rarer type can be missed; `types.json` is
plain text, and you can correct it. A bare `list`, `dict[str, Any]` and the like count as missing too, and what is learned has to go with them.
In 10 folders of TheAlgorithms/Python, 224 functions lack some of their types. The doctests made 75 more functions paintable, and `draft`
matched 45 of the functions it learned types for. Code that passes objects, functions or iterators around gains little.

`prime` turns `func ParsePort(s string) (int, error)` into this, and you fill it in:

```blood
pub fn parse_port(s: str) -> i64 fails { paint.Raise } {
    fail paint.Raise { kind: "Unpainted" }
}
```

Your bodies are never overwritten. New functions get new stubs on the next run.

`draft` translates the functions it knows how to, builds them, and compares each with the original. One that doesn't
compile or gives another answer goes back to a stub, with the reason, and so does whatever calls it. The rest is yours to write.

[The coverage workflow](.github/workflows/coverage.yml) measures that from scratch on GitHub's machines, for the
[projects of this list](bench/coverage/projects.json), and then checks everything again with 300 other inputs. What differs then isn't counted.
Anyone can run it in a fork; [its runs](https://github.com/haalp/paint2blood/actions/workflows/coverage.yml) have every log. In Python, after
`types --doctests`:

| Project | Functions | Stubs | Drafted and matching | Drafted, not checked |
|---|---:|---:|---:|---:|
| [TheAlgorithms/Python](https://github.com/TheAlgorithms/Python) at `9059f70` | 3,105 | 1,940 | 1,604 | 72 |
| [keon/algorithms](https://github.com/keon/algorithms) at `bd1d152` | 674 | 486 | 400 | 24 |
| [more-itertools/more-itertools](https://github.com/more-itertools/more-itertools) at `a49d0c5` | 186 | 67 | 22 | 0 |
| [jpvanhal/inflection](https://github.com/jpvanhal/inflection) at `1d1699d` | 13 | 12 | 7 | 0 |
| [python-humanize/humanize](https://github.com/python-humanize/humanize) at `5455ef8` | 36 | 6 | 3 | 0 |

"Matching" leaves out what matches only for smaller numbers and what matches only for calls without some optional arguments, which `draft` counts apart. "Not checked" means too few usable inputs to tell; give those a domain in `paint.json` and run `check`. That second look
found two that take too long there: the adjugate of a matrix in Python and a search in Rust.

Floats have to match to the last digit. For `**`, `math.exp`, `math.log`, `math.log2` and `math.log10`, `draft` uses the same steps as the C library Python
gets them from on Linux ([`libm.blood`](adapters/helpers/src/libm.blood): no difference in 18 million inputs), after testing that your machine's
library gives those digits. If it doesn't, as with other C libraries, and for sines and the like, a Python function that only goes on calculating with them is compared within 1e-9 (relative
above 1): its line starts with ▓ and says so, the last line of `draft` counts it apart, and `paint.json` has its name under `close`. Where the last digit could decide something else, as in `floor(log10(x))`, and
in the other languages, a function is left out unless `paint.json` sets a `tolerance`. Sums follow your Python, as 3.12 and later round them better. A function inside another is written next to it, with its cache if it has one; when its types aren't written, its calls tell. A `deque` is a list, so taking from its front costs more.
A function that takes a function, as in `Callable[[int], bool]`, is tried with a few small ones, the same on both sides. `*args` is a list and keyword-only arguments are ordinary ones in the port; a function with `**kwargs` stays out.
A generator, or a function that returns an iterator, becomes one that gives a list of everything, and its stub says so; `wire` leaves it alone, and one that may never end stays out. So does a result of `tuple[T, ...]`, or of iterators inside a tuple or list. An optional argument that has no counterpart in Blood, such as `too_short: Exception | None = None`, is left out when nothing in the project gives it: the stub says `only for calls without too_short`, its line in `draft` starts with ▓ and isn't counted as matching, all comparisons leave it out too, and `wire` doesn't use such a port.
Regular expressions run on a small engine of their own ([`pyre.blood`](adapters/pylists/src/pyre.blood)), which stops at what it doesn't know; `re.VERBOSE`, atomic groups and conditions
in a pattern are left out. The nodes of
trees and linked lists, classes with `left: Node | None` or the like, are kept in one list, and a reference is a place in it. Functions that read such a structure, build one or change
the one they are given are translated. One is left out when it changes a structure and gives back another part of it. Regular expressions aren't translated.

In Go:

| Project | Functions | Stubs | Drafted and matching | Drafted, not checked |
|---|---:|---:|---:|---:|
| [emirpasic/gods](https://github.com/emirpasic/gods) at `1d83d5a` | 688 | 606 | 509 | 13 |
| [golang/go](https://github.com/golang/go) at `f5502b7` | 1,189 | 751 | 440 | 49 |
| [TheAlgorithms/Go](https://github.com/TheAlgorithms/Go) at `5ba447e` | 723 | 513 | 419 | 25 |
| [samber/lo](https://github.com/samber/lo) at `9996d8f` | 726 | 267 | 230 | 0 |
| [montanaflynn/stats](https://github.com/montanaflynn/stats) at `58db283` | 223 | 213 | 194 | 1 |
| [lucasb-eyer/go-colorful](https://github.com/lucasb-eyer/go-colorful) at `f00d1de` | 221 | 119 | 110 | 4 |
| [Masterminds/semver](https://github.com/Masterminds/semver) at `dd2b995` | 62 | 48 | 44 | 1 |
| [bits-and-blooms/bitset](https://github.com/bits-and-blooms/bitset) at `68a95e3` | 102 | 77 | 43 | 0 |
| [dustin/go-humanize](https://github.com/dustin/go-humanize) at `40bf541` | 40 | 23 | 23 | 0 |
| [google/uuid](https://github.com/google/uuid) at `2d3c2a9` | 77 | 32 | 18 | 3 |

The standard library is its pure packages, such as `strings`, `strconv`, `sort` and `unicode/utf8`, copied into a module of their own by [`gostd.py`](bench/coverage/gostd.py), as nothing else may import what is internal.

`math.Log`, `Exp` and `Pow` take the same steps as Go on x86-64. Sines and the like, regular expressions for more than one kind of character, `any`, functions that arrive as arguments or in fields, and slices shared under two names are left out.

- A method is a function with its type in front: `func (v *Version) Compare(o *Version) int` is `version_compare(this: Version, o: Version) -> i64`.
- What a function changes behind a pointer, or inside a slice or map it is given, it gives back: `func (s *Stack) Pop() (int, error)` is
  `stack_pop(this: Vec<i64>) -> (i64, Vec<i64>)`, around a function that works in place, which other drafts call without a copy.
  What it changed before an error isn't compared.
- A pointer that comes back is an `Option`. One that goes in is never nil, unless its type leads back to itself. A field
  that is nil, handed on to a function that may not look at it, gets that function a second time, as it works for nil.
- Lists and trees, whose pointers lead to their own type, are `Option<Box<Node>>`. Inside the drafts every node has a place in one list, in the generated
  `src/linked.blood`, so two pointers to one node stay one node. Inputs are trees or nil. An input whose result leads
  back to itself is skipped, and a node that a result holds twice is compared as two.
- A function inside another is written next to it. An error that is kept, as in `if err != nil`, is only there or not: `errors.Is` is left out.
- A loop over a map is translated when no order gives another result: sums and counts of whole numbers, filling another map, a largest value, a list that is sorted next.
- Methods of a generic type are taken for the first type that its constraint allows, as generic functions are.

In TypeScript:

| Project | Functions | Stubs | Drafted and matching | Drafted, not checked |
|---|---:|---:|---:|---:|
| [toss/es-toolkit](https://github.com/toss/es-toolkit) at `e37c4e7` | 849 | 524 | 393 | 13 |
| [TheAlgorithms/TypeScript](https://github.com/TheAlgorithms/TypeScript) at `19b4ced` | 245 | 219 | 180 | 3 |
| [remeda/remeda](https://github.com/remeda/remeda) at `b7d47c0` | 395 | 210 | 163 | 3 |

A `Set`, a `Map` and an object used as one keep JavaScript's order and its rules for `NaN` and -0. Other objects are read when they are
arguments and written when they are the result. Where a function changes one, keeps one in an array or follows links from one to the next, as in lists and trees,
every object has a place in a list in the generated `src/linked.blood`, so two names for one object stay that. One that has no objects inside and only one name, such as a stack's `this`, is changed without that list. Inputs are trees: no object is in one twice. A function that takes a function is handed a few simple ones, the same on both sides, or none where it may be left out.
A list of functions is one of those simple ones. A function that is written where it is handed over stands by itself in the port. When it uses what is around it, what it is handed to gets a copy next to the caller, with that function called in it; it may not set a variable outside.
What it changes in an array, `Map` or `Set` that it was handed is given back after its result, as in Python.
A generic function is taken for `number`, for `string` where it makes keys, and for `Record<string, number>` where it asks for any object. A function that calls one with other types gets its own copy of it.
When its types name the keys of such a type, `keyof T`, that is a `Record<string, number>` too, and `Record<PropertyKey, T>` is a `Record<string, T>`.
So is a function that hands `unknown` values to one that it is given, unless it asks what they are. Of `number | bigint` only the number is taken.
A list that is never empty, `[T, ...T[]]`, is a list, and so is one under a name of the project, `T extends IterableContainer`.
A function that takes its data first or last, by how many arguments it gets or by what the first one is, is the one that gets them all; its stub says so. A function to sort by is only tried with ones that don't contradict themselves, as JavaScript leaves open what comes out then.
`unknown`, `any` and unions such as `string | string[]` are a `js.Value`, an enum of what JavaScript has. What it does with one of those is in the port's `src/anys.blood`, and anything that isn't sure traps, such as the text of a `Date`. An object that is made in a function can have any names, with any of these under them.
An `Iterable` argument is a list, and so is an `Iterator` that is only read with `next()` or handed on once; one of a function's own is a list too, with everything that it gives, whether the function is a generator, returns an object with `next()` or
passes on what `Iterator.from(..).map(..)` or another function makes. Its stub says so, and one that may never end stays out.
The key of an object, `string | number | symbol`, is a string, except in a function that asks for its type.
Arguments that change must be of another type than the others, as both could be one array, unless only its own file can call the function.
One that gives back a function, `add = a => b => a + b`, takes the arguments of both in its port, `add(a, b)`, when nothing is kept from one call of
the second to the next. Properties that are put on the function given back aren't compared.
Regular expressions, also those that `new RegExp` makes of fixed text, may have the flags `g`, `i`, `m`, `s` and `u`, `\p{...}` for letters, numbers, punctuation, symbols and emoji, look ahead, but not back, and ask with `\1` for what a group took, when that surely took something.
A method of a class is a function `Stack_push(this, x)` that gives `this` back when it changes it, and `new Stack(n)` is `Stack_new(n)`. A class that extends another one of
the project also gets the methods of that one which it uses. When they are from another file, what they name there has to be exported. `private` fields are filled in
like any others, but half of the objects are ones that the class made ([how](#how-it-checks)). Classes with `#` names are left out, and so are `try`, `normalize` and
arrays shared under two names.

In Rust, functions and methods:

| Project | Functions | Stubs | Drafted and matching | Drafted, not checked |
|---|---:|---:|---:|---:|
| [TheAlgorithms/Rust](https://github.com/TheAlgorithms/Rust) at `976f1cd` | 1,243 | 1,083 | 975 | 20 |
| [rust-lang/regex](https://github.com/rust-lang/regex), `regex-automata`, at `fde4946` | 1,915 | 843 | 734 | 52 |
| [chronotope/chrono](https://github.com/chronotope/chrono) at `e7742ad` | 713 | 551 | 421 | 17 |
| [rust-lang/regex](https://github.com/rust-lang/regex), `regex-syntax`, at `fde4946` | 527 | 407 | 358 | 6 |
| [rust-lang/libm](https://github.com/rust-lang/libm) at `8f7436d` | 414 | 275 | 265 | 5 |
| [image-rs/image](https://github.com/image-rs/image) at `e70e9fe` | 1,036 | 335 | 259 | 8 |
| [serde-rs/json](https://github.com/serde-rs/json) at `fb0e084` | 654 | 183 | 135 | 14 |
| [rust-itertools/itertools](https://github.com/rust-itertools/itertools) at `1cfc0a7` | 460 | 169 | 122 | 0 |
| [image-rs/imageproc](https://github.com/image-rs/imageproc) at `f28465e` | 423 | 113 | 85 | 6 |
| [BurntSushi/memchr](https://github.com/BurntSushi/memchr) at `9a17961` | 444 | 73 | 68 | 4 |
| [marshallpierce/rust-base64](https://github.com/marshallpierce/rust-base64) at `fe14bcf` | 98 | 76 | 53 | 4 |
| [rust-lang/log](https://github.com/rust-lang/log) at `38d4dd4` | 115 | 47 | 41 | 1 |
| [dtolnay/ryu](https://github.com/dtolnay/ryu) at `75f9e70` | 40 | 28 | 27 | 1 |
| [rust-lang/regex](https://github.com/rust-lang/regex) at `fde4946` | 208 | 17 | 13 | 0 |
| [dtolnay/itoa](https://github.com/dtolnay/itoa) at `9339ca9` | 8 | 3 | 2 | 0 |

- A method is a function with its type in front: `fn area(&self)` of `Rect` is `rect_area(this: Rect)`.
- One with `&mut` arguments gives what it changed back: `fn sort<T: Ord>(xs: &mut [T])` is `sort(xs: Vec<i64>) -> Vec<i64>`, around a
  function that sorts in place, which other drafts call without a copy.
- A generic function or type is taken for `i64` when that type has all it asks for, for `f64` when it asks for `Into<f64>`, and for `String` when it
  asks for `AsRef<str>`. Methods of generic types are ones like any other.
- `fn fmt(&self, f)` of `Display` is `rect_fmt(this: Rect, f: str) -> str`: it gives `f` with the text at its end.
- A function that takes a function is tried with a few simple ones that both sides have, in `given.blood`.
- 128-bit integers are structs in `wide.blood`. The project's own `macro_rules!` are written out.
- `use`, `crate::` and `super::` are followed through the crate, and `#[cfg]` is what `cargo build` gives by default.

Most of a real crate still has no stub: traits, trait objects, const generics, references kept in structs, raw pointers and `unsafe` are left out.
Types are worked out from the source, so a function that leaves one unclear is left out too.

In Python, `draft` also reads dataclasses, `NamedTuple` and `TypedDict`, and a function may use the functions, records and simple
constants of another module of the project. A function that changes a list, dict or set it was given gives that back, after its result if it
has one: `def drop(xs: list[int]) -> int` is `drop(xs: Vec<i64>) -> (i64, Vec<i64>)`, and `bubble_sort(xs)` that ends with `return xs` gives the list once. It is
left out when two arguments could be the same list, or when the result only sometimes is the argument. When it raises, only the exception is compared. 

A class, also one with a parent in the same file, is a record of the fields that its `__init__` sets, and its methods are functions with it in front, as in Rust. One that
changes the object gives it back: `Stack.pop` is `stack_pop(this: Stack) -> (i64, Stack)`, and `Stack(5)` is `stack_new(5)`. What a field holds comes from
its annotation, from what `__init__` and the methods put into it, or from `types`. `check` tries methods on objects with any values in their fields, also
ones that the class itself wouldn't get to. Lists, dicts and floats in a text are written as `repr()` does. A class is left out when a field has no clear type, when another method adds fields, or when it says itself how attributes are read or set.

A method that yields, such as `__iter__`, gives a list of all of it, and loops over the object use that. `len(x)`, `x[i]`, `y in x` and conditions go
to the class's own methods.

Draft also knows
`combinations`, `permutations`, `product`, `chain`, `accumulate` and `pairwise`, as whole lists.
What `draft` leaves out gets a stub, and `check` compares it like the rest.

## Use it from a coding agent

`paint2blood mcp` is a [Model Context Protocol](https://modelcontextprotocol.io) server. Add it to your agent's MCP configuration:

```json
{"mcpServers": {"paint2blood": {"command": "npx", "args": ["-y", "paint2blood", "mcp"]}}}
```

The agent gets `scan`, `prime`, `draft`, `check` and `bench` as tools, with the same output as the commands. All but `scan` run the
project's code, and `scan` loads a TypeScript project's own compiler, so use them only on code you trust. The first start builds paint2blood, which can take longer than your agent waits: run
`npx -y paint2blood --help` once before.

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
maps, records, methods and functions that change an argument aren't wired yet, and neither are Go, TypeScript and Rust.

## A real library

[es-toolkit in Blood](ports/es-toolkit/): 126 functions of the TypeScript library, out of 834. None
of them differed from the original. Among the 80 that take input and aren't generic, Blood was faster on 48, slower on 29 and about even
on 3, with a median of 1.3x. Run it yourself with `ports/es-toolkit/run.sh`.

## Languages

| From | Types | A failure is | Needs |
|---|---|---|---|
| Python 3.10+ | `int`, `float`, `str`, `bool`, `list`, `dict`, `tuple`, `set`, `Sequence`, `Iterable`, optional, string `Literal`, type variables as `int` where they allow one, names for types, `NewType`, `int \| float`, dataclasses, `NamedTuple`, `TypedDict`, trees and linked lists of them | the exception's class | `python3` |
| Go | all integers, floats, `string`, `bool`, slices, maps, `...T`, several results, structs and pointers to them, lists and trees, `map[K]struct{}` as a set, methods, generic functions | `error`, or a panic | `go` |
| TypeScript | `number`, `string`, `boolean`, arrays, tuples, `Record`, `Map`, `Set`, object types, methods, generic functions, unions, `null` and `undefined`, `unknown` and `any` | the error's class | `node` 20+ |
| Rust | all integers, floats, `&str`, `String`, `char`, `bool`, `Vec`, `VecDeque`, slices, arrays, tuples, ranges, maps, sets, structs, enums, `Box`, `Option`, `Result`, `Ordering` | `Err`, or a panic | `cargo` |

A generic function, and in Go and Rust a generic type, is taken for one type that its constraint allows, `int` before the others in Go and Python and `number` in
TypeScript: `Max[T cmp.Ordered](xs []T)` is `max(xs: Vec<i64>)`, and `head<T>(xs: T[])` is `head(xs: Vec<f64>)`. Python's classes with behavior and functions with side effects are left out, and `scan`
says so for each one.

In Python, `int | float` is taken as a float when whole numbers and the same floats give equal results; `check` calls the original with both.

## Is it faster?

Coming from Python, usually a lot. Coming from Rust, usually not. From `bench` on the [examples](examples/):

| From | Functions | Blood is faster on | Range |
|---|---:|---:|---|
| Python | 12 | 12 | 4.2x to 45.6x |
| TypeScript | 8 | 5 | 0.3x to 17.4x |
| Go | 7 | 3 | 0.5x to 2.5x |
| Rust | 8 | 1 | 0.4x to 1.7x |

These are small functions, timed inside each language's own process, on a shared 2 vCPU cloud machine. Calling
Blood from another language costs extra and isn't included. For larger pieces of a real program, see
[mergeone in Go, Rust and Blood](bench/mergeone/). The same idea pointed at Blood itself:
[its `std.f64` against 113-bit results, and its text functions against Python](bench/std/).

## How it checks

- `check` runs the current original each time, so a change there shows up as a difference.
- Inputs come from the types: edge cases first, then random values with a new seed every run. A third of those fit each other: lists of
  one length, and numbers that are places in them. A name or a path that TypeScript looks for in an object or a value of any type is often one that is there. For Rust, some are made from the texts and numbers in the original's own source.
- A method of a class would mostly get objects that the class never has, such as a heap out of order. So in TypeScript every other input starts from one that the
  original makes itself: its constructor is called, and then up to 12 of its methods that change it, picked at random, with random arguments. The object after each step is an
  input for any method. A `private` or `protected` method gets what it was called with on the way. When a method differs only on objects that the class doesn't make, it counts as a match, and its line
  says "on objects as the class makes them".
- A JavaScript `number` is often meant to be whole, or a place in a list or an object, as in `swap(xs, 0, 3)` or `find(3)` of a set made for 8. A TypeScript draft that differs on others, or says
  nothing about them, is tried with whole numbers from -1000 to 1000, then from 0 to 30, and then with small ones and lists that they are places in; one that takes `unknown` with plain data, without functions, `Map`s and such; a method with objects made with small whole numbers. When it
  matches on those, with seven seeds, it gets a ▓ and that as its domain, as below.
- An input that hangs or stops the original is left out, twice at most. After that the function is tried again with small numbers and short lists
  only, and its line says so. `--seed` repeats a run.
- A Python draft that outgrows 64 bits on the way, where Python's own numbers can't, gets numbers of 128 bits inside when its result still fits in 64, or numbers of any size where
  that isn't enough; the others stay as they are. When that isn't enough, it is tried with smaller numbers. When it matches on those, with
  three different seeds, `draft` keeps it and writes them into `paint.json` as the function's domain. That isn't a full match: its line starts with ▓ and
  says for which numbers it holds, the last line counts those functions apart from the ones that match, and `check` only tries numbers from that domain. An input that takes the original more memory than there is says nothing.
- A Python function that calls itself fails with `RecursionError` at the same depth as in Python, 1000 calls, instead of ending the process.
- Failures count: if Python raises `ValueError`, the port must fail with `ValueError`. Messages aren't compared. A panic in Go or Rust matches a trap in Blood.
- A crash or a hang is reported with the input that caused it.
- Fewer than 16 usable inputs, or the same answer for all of them, isn't called painted. A function without input needs only its one
  result to match; 34 of those counted above are like that.
- The order of a map's keys isn't compared. What a function changes in its arguments is compared too. A TypeScript function
  that changes an object with fields is set aside, also when that only shows while it runs.
- `check --all` also fails on functions that aren't written yet, for CI.

Narrow an argument in the port's `paint.json`, for example where results would outgrow 64 bits:

```json
{"source": "../textkit.py", "language": "python", "tolerance": 0,
 "domains": {"textkit.fibonacci": {"n": {"range": [-20, 92]}}}}
```

Use `values` for exact choices, `length` for list sizes, `"whole": true` for a TypeScript `number` that must be an
integer, `"plain": true` for values of any type that are only data, `"near": true` for small whole numbers, lists that they are places in and objects made with them, and `tolerance` for floats. `keys`, `parts` and `fields` narrow what is inside a map, tuple or record. For a record
or an enum with values, `values` can also list whole ones, and the `fields` of an enum are its variants:
`{"fields": {"Rect": {"fields": {"w": {"range": [0, 9]}}}}}`.

## How it's built

The rules, code generation, test inputs, comparison and map are Blood, in [`src/`](src/). Reading a language and calling its
functions needs that language, so each one has a small [adapter](adapters/). Supporting another language means writing another adapter.

## What it starts

paint2blood compares two programs, so it has to run them. It starts:

- `blood`, to build a port and to ask for its version (`src/app.blood`, `src/prime.blood`)
- the source language's own tool with the adapter: `python3`, `go`, `node` or `cargo`
- the original's functions and the port, with made-up inputs
- the command after `--` in `worth` and `types`, which is yours
- itself, for the tools that a coding agent asks for (`src/mcp.blood`)

Programs and arguments are passed as lists. No text from a project, an input or an option becomes a shell command: [`adapters/run.sh`](adapters/run.sh) is
the only shell file that a run goes through. It gives the program its input and holds its memory and output, so that a random input can't fill your disk.
There is no sandbox, so only use it on code that you would run yourself. [SECURITY.md](SECURITY.md) says more.

## Limits

- **It builds and runs your project.** Use it only on code you trust.
- "Pure" is a guess from the source. `scan` misses side effects hidden behind other objects.
- A function that reaches the network, starts processes or writes files, itself or through others of the project, is refused by `scan` with that as the reason, and no command runs it; `types --doctests` leaves
  out the examples that name one. For Python, whatever `scan` misses is stopped when it tries to, also while a module is loaded, except in a script that you give to `types` or `worth`.
- Matching on sampled inputs isn't a proof.
- Rust functions are copied out with the constants, types and functions of the crate that they use. One that needs more is set aside, with the compiler's reason. Types of other crates are read where Cargo has already put them: run `cargo fetch` first. Nothing is downloaded, and the functions of those crates aren't counted. One with a build script isn't read.
- `draft` writes only simple functions. A Go string that isn't UTF-8, or half of a surrogate pair in TypeScript, can't be a Blood `str`, so a port traps there.
- Blood is pre-alpha and changes often. This was tested with 0.0.27 on Linux x86-64. The tool builds with the Blood you have, and a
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
