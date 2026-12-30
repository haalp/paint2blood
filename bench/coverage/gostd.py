#!/usr/bin/env python3
"""gostd.py SRC OUT : the pure packages of Go's standard library as a module of their own. SRC is the src folder of golang/go.

They can't be read where they are: the module is called std there, and only that may import what is internal. Everything stays as it
is written but for these: imports of the internal packages lead to the copies, what assembly does is done by Go's own version for
other processors, the few functions that only the runtime has are written out, and where unsafe reads the bits of a float or takes
bytes for a text, that is done by math and by a copy. A strings.Builder doesn't look whether it was copied."""
import pathlib, re, shutil, sys

PACKAGES = """bytes cmp container/heap container/list container/ring encoding/ascii85 encoding/base32 encoding/base64 encoding/csv
encoding/hex hash/adler32 hash/fnv html index/suffixarray maps math/bits math/cmplx mime/quotedprintable path regexp/syntax slices
sort strconv strings text/scanner text/tabwriter unicode unicode/utf16 unicode/utf8
internal/bytealg internal/byteorder internal/strconv internal/stringslite""".split()
# Files that need the runtime, reflection or a processor.
LEFT_OUT = re.compile(r"_test\.go$|_native\.go$|index_(?!generic)\w+\.go$|bits_errors\.go$|^slice\.go$|^bytealg_bootstrap\.go$|^make_|gen\.go$|gen_.*\.go$")
RUNTIME = {
    "internal/bytealg/bytealg.go": [(r'(?s)import \(.*?\n\)\n', ""), (r"(?s)// Offsets into internal/cpu.*?\n\)\n", ""),
                                    (r"func MakeNoZero\(n int\) \[\]byte", "func MakeNoZero(n int) []byte { return make([]byte, n) }")],
    "strings/builder.go": [(r'\t"internal/abi"\n', ""), (r"\taddr \*Builder .*\n\n", ""), (r"(?s)// copyCheck implements.*?\n}\n", ""), (r"\tb\.copyCheck\(\)\n", ""),
                           (r"\tb\.addr = nil\n", ""), (r"unsafe\.String\(unsafe\.SliceData\(b\.buf\), len\(b\.buf\)\)", "string(b.buf)"), (r'\t"unsafe"\n', "")],
    "internal/stringslite/strings.go": [(r"unsafe\.String\(&b\[0\], len\(b\)\)", "string(b)"), (r'\t"unsafe"\n', "")],
    "internal/strconv/deps.go": [(r'"unsafe"', '"math"')] + [(rf"return \*\(\*{t}\)\(unsafe\.Pointer\(&{x}\)\)", f"return math.{f}({x})") for t, x, f in (
        ("float64", "b", "Float64frombits"), ("float32", "b", "Float32frombits"), ("uint64", "f", "Float64bits"), ("uint32", "f", "Float32bits"))],
    "maps/maps.go": [(r"(?m)^//go:linkname clone maps.clone\nfunc clone\(m any\) any\n", ""),
                     (r"return clone\(m\)\.\(M\)", "r := make(M, len(m))\n\tfor k, v := range m {\n\t\tr[k] = v\n\t}\n\treturn r"),
                     (r'\n\t_ "unsafe"\n', "\n")],
}


def main(src, out):
    src, out = pathlib.Path(src), pathlib.Path(out)
    shutil.rmtree(out, ignore_errors=True)
    version = re.search(r"(?m)^go (\S+)", (src / "go.mod").read_text())[1]
    out.mkdir(parents=True)
    (out / "go.mod").write_text(f"module gostd\n\ngo {version}\n")
    shutil.copy(src.parent / "LICENSE", out)
    for package in PACKAGES:
        (out / package).mkdir(parents=True, exist_ok=True)
        for file in sorted((src / package).glob("*.go")):
            if LEFT_OUT.search(file.name):
                continue
            text = file.read_text()
            head, mark, rest = text.partition("\npackage ")
            if "//go:build ignore" in head:
                continue
            text = re.sub(r"(?m)^//go:build .*\n", "", head) + mark + rest
            text = re.sub(r'"(internal/(?:bytealg|byteorder|strconv|stringslite))"', r'"gostd/\1"', text)
            if package == "internal/bytealg":
                text = re.sub(r"(?m)^//go:linkname .*\n", "", text)  # the runtime has its own
            for old, new in RUNTIME.get(f"{package}/{file.name}", []):
                text, count = re.subn(old, new, text)
                assert count, f"{package}/{file.name} has changed: {old}"
            (out / package / file.name).write_text(text)


main(*sys.argv[1:])
