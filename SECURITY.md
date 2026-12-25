# Security

To report a vulnerability, open an issue that says only that you found one, without the details. You will get a private way to send them.

## What paint2blood runs

- `check`, `draft`, `bench` and `wire` run the functions of the project you point it at, with made-up inputs. Only use it on code that you
  would run yourself. It has no sandbox.
- It starts the source language's own tools and `blood`. Go and Rust may download the project's dependencies while they build.
- `wire` changes the source files of the project. `unwire` puts them back.

Blood is pre-alpha. Its cryptography and TLS are unaudited, and the tool uses neither.
