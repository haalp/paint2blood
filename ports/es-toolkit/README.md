# es-toolkit in Blood

[es-toolkit](https://github.com/toss/es-toolkit) is a TypeScript utility library. `scan` finds 130 functions
in it that can be painted, out of 834. 126 of them are here and match the original, with 300 inputs and four different seeds. Of the rest, two give
the same answer for every number, one returns NaN and one changes its argument. Generic functions are ported for numbers. Of the 37 that came with
generics, `draft` wrote 14 and the others were written by hand.

![Map: the 126 painted functions among all 834](port/map.svg)

Run it with `./run.sh`, or `./run.sh bench` for timings. It fetches es-toolkit at commit `e37c4e7`.

## Speed

These are the functions that aren't generic.

Per call, against Node 22.24 on a shared 2 vCPU cloud machine, Blood is faster on 48 of 79 functions, slower on 28 and
about even on 3. The median is 1.3x, from 0.1x to 29.6x. `parseHex`, timed later, is 6.1x faster.

| Function | Node | Blood | Blood is |
|---|---:|---:|---:|
| `inverseLerp` | 15.7 ns | 1.1 ns | 13.8x |
| `deburr` | 145.8 ns | 47.5 ns | 3.1x |
| `escape` | 104.8 ns | 24.3 ns | 4.3x |
| `percentile` | 150.8 ns | 47.4 ns | 3.2x |
| `dedent` | 184.3 ns | 76.1 ns | 2.4x |
| `compareStrings` | 15.4 ns | 35.0 ns | 0.4x |
| `pad` | 36.4 ns | 153.1 ns | 0.2x |
| `serializeNumber` | 17.4 ns | 204.4 ns | 0.1x |

- Small math functions gain most. Much of a 15 ns call in Node is the call itself.
- 24 of the 28 slower ones only join short strings, such as the terminal colors. Node can join strings lazily and copies nothing until
  they are read; the Blood port always builds the result.
- `pad`, `compareStrings`, `trimEnd` and `serializeNumber` copy JavaScript's rules step by step and haven't been tuned.

## What was easy to get wrong

- JavaScript counts UTF-16 units, so `pad` and `endsWith` see two where Blood sees one character above U+FFFF.
- `ß` has a two-letter capital, `SS`, and `İ` a two-character small letter. `check` caught both.
- `trim` and `\s` cut U+FEFF but not U+0085. Unicode's own definition does the opposite.
- `Math.round` rounds halves up, also below zero.

## Limits

- The other 742 functions are mostly generic, or take objects and callbacks.
- `deburrChar` is internal and always gets one character, so that's all it was checked with.
- Some inputs are lists in [`paint.json`](port/paint.json), chosen because random text rarely has an `&amp;` in it.

Derived from es-toolkit, MIT licensed, copyright Viva Republica, Inc. See [LICENSE](LICENSE).
