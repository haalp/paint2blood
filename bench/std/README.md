# Blood's standard library, checked

`run.sh` runs 22 functions of `std.f64` and compares them with 113-bit results from libquadmath, then compares 17 text and number
functions, and the case of every Unicode character, with Python's.

With Blood 0.0.23 on Linux x86-64:

- **48.4 million calls to `std.f64`** (seed 1 with 100,000 inputs per function, seeds 2, 3 and 4 with 700,000): every result is the nearest
  `f64` or the one next to it, except two of `erfc`, which are two away. Its documentation allows two.
- **306,000 calls to text and number functions**: no difference, once what Blood documents to do differently is allowed for, such as rounding
  halves away from zero.

Inputs are random, so this isn't a proof.
