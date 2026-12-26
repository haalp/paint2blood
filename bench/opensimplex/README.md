# opensimplex in Blood

[opensimplex](https://github.com/lmas/opensimplex) makes the noise behind generated terrain, clouds and water, in Python. `draft`
translated all six of its noise functions, about 1,800 lines, with no hand edits.

| One 320x180 frame, four layers of 3D noise | Time |
|---|---:|
| Python, as pip installs it | 2,753 ms |
| Blood | **17.5 ms** |
| Python with [numba](https://numba.pydata.org) on two cores, not installed by default | 12.2 ms |

That's 157x faster than the library as it comes, on one core, and slower than numba on two. 560 frames, 32,256,000 pixels, were the same in
Blood and Python, down to the last bit.

- [`src/simplex.py`](src/simplex.py) is the library's `internals.py` with types added, its numpy tables written as lists and the numba
  decorators left out. The bodies are unchanged. The times above are for the library itself, not for this copy.
- 157x is against numpy arrays read one item at a time, which is slow. Against the copy with lists, one `noise3` is about 40x faster.
- Medians of 9 frames in Python and 60 in Blood 0.0.23, Python 3.13, on a shared 2.1 GHz cloud machine.

`./run.sh` checks the port and draws 9 frames with both. `./run.sh --numba 100` uses numba. It needs numpy.

Derived from opensimplex, MIT licensed, copyright A. Svensson. See [LICENSE](LICENSE).
