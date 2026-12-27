"""End-to-end tests of `draft` on Go: python3 -m unittest discover tests. They need blood and go on PATH."""
import json, pathlib, re, shutil, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Every function here must be drafted and match, whatever Blood would do by itself.
FINE = '''package fine

import (
	"errors"
	"fmt"
	"math"
	"math/bits"
	"sort"
	"strconv"
	"strings"
)

const limit = 1 << 10

type level int

func Wrap8(a, b uint8) uint8     { return a*b + 200 - b }
func WrapSigned(a int8) int8     { return -a*3 - 100 }
func Shift(a int32, n uint8) int32 { return a<<n ^ a>>n }
func ShiftSigned(a int, n int) int { return a << n } // a negative count panics
func ShiftOut(a uint16) uint16   { return a<<15 | a>>9>>1 }
func Divide(a, b int) int        { return a/b + a%b }
func Smallest(a int32) int32     { return (math.MinInt32 + a&1) / (a&1 - 1) }
func Not(a uint32) uint32        { return ^a &^ 6 }
func Narrow(a int) int8          { return int8(a) + int8(uint8(a>>3)) }
func Unsigned(a uint64) uint64   { return -a - 1 }
func Constant(a int) int         { return a%limit + int(level(3)) }

func Shadow(x int) int {
	y := x
	if y := x * 2; y > 10 {
		x := y + 1
		return x
	} else if x := 5; y < 0 {
		return x + y
	}
	{
		y := 7
		x += y
	}
	return x + y
}

func Clauses(n int) int {
	total := 0
	for i := 0; i < n%50; i++ {
		if i%3 == 0 {
			continue
		}
		if i > 40 {
			break
		}
		total += i
	}
	for i, j := 0, 10; i < j; i, j = i+1, j-1 {
		if i == 2 {
			continue
		}
		total += i * j
	}
	for {
		total++
		if total%7 == 0 {
			return total
		}
	}
}

func Jumping(n int) (count int) {
	for i := 0; i < n; i++ {
		i += 2
		count++
	}
	for i := range 5 {
		i *= 2
		count += i
	}
	return
}

func Choose(n int) string {
	switch {
	default:
		return "other"
	case n < 0, n > 500:
		return "far"
	case n < 10:
		return "small"
	}
}

func Tagged(s string) int {
	n := len(s)
	switch n % 5 {
	case 0:
		n = -1
	case 1, 2:
		n *= 2
	default:
		n++
	}
	switch s {
	case "a", "b":
		return n + 100
	}
	return n
}

func Offsets(s string) int {
	sum := 0
	for i, r := range s {
		sum += i * int(r)
	}
	for i := range s {
		sum -= i
	}
	for i := 0; i < len(s); i++ {
		sum += int(s[i])
	}
	return sum
}

func Halves(s string) bool { return len(s)%2 == 0 || s[:len(s)/2] == s[len(s)/2:] }

func Quote(s string) string { return "$" + s + "${s}\\\\ \\"" + strconv.Itoa(len(s)) }

func Bytes(s string) string {
	b := []byte(s)
	for i, j := 0, len(b)-1; i < j; i, j = i+1, j-1 {
		b[i], b[j] = b[j], b[i]
	}
	for i, j := 0, len(b)-1; i < j; i, j = i+1, j-1 {
		b[i], b[j] = b[j], b[i]
	}
	return string(b)
}

func Turned(s string) string {
	r := []rune(s)
	for i := len(r)/2 - 1; i >= 0; i-- {
		o := len(r) - 1 - i
		r[i], r[o] = r[o], r[i]
	}
	return string(r) + string(rune(len(s)*200))
}

func Built(s string) string {
	var b strings.Builder
	for i := 0; i < len(s); i++ {
		b.WriteByte(s[i]) // one byte at a time, so not UTF-8 in between
	}
	b.WriteRune('é')
	b.WriteString("!")
	return fmt.Sprintf("%s:%d:%x", b.String(), b.Len(), len(s))
}

func Library(s string, t string) string {
	out := strings.ToUpper(s) + "|" + strings.ToLower(t) + "|" + strings.TrimSpace(s) + "|" + strings.Trim(t, " a.")
	out += strings.Join(strings.Fields(s+t), "-") + strings.Repeat("=", len(t)%4) + strings.ReplaceAll(s, t, "_")
	return out + strings.TrimPrefix(s, "a") + strings.TrimSuffix(t, "c") + strings.TrimLeft(s, "\\t ") + strings.TrimRight(s, " ")
}

func Finding(s, t string) int {
	n := strings.Index(s, t)*1000 + strings.LastIndex(s, " ")*100 + strings.Count(s, t) + len(strings.Split(s, t))
	if strings.Contains(s, t) || strings.HasPrefix(s, "a") || strings.HasSuffix(s, "c") || strings.ContainsRune(s, 'é') {
		n = -n
	}
	return n + strings.IndexByte(t, 'b')
}

func Format(n int, u uint16, ok bool) string {
	return fmt.Sprintf("%d %x %X %08b %5d %05d %o %c %t %v %%", n, n, u, u, n, n, u, u, ok, n)
}

func Based(n int) string { return strconv.FormatInt(int64(n), 36) + strconv.FormatUint(uint64(n), 2) }

func Halve(n int) (int, error) {
	if n%2 != 0 {
		return -1, fmt.Errorf("%d is odd", n)
	}
	return n / 2, nil
}

func Quarter(n int) (int, error) {
	half, err := Halve(n)
	if err != nil {
		return 0, err
	}
	return Halve(half)
}

func Lenient(n int) int {
	half, err := Halve(n)
	if err != nil {
		if n < 0 {
			return -7
		}
		return n
	}
	return half
}

func Parsed(s string) (int, error) {
	total := 0
	for _, word := range strings.Fields(s) {
		n, err := strconv.Atoi(word)
		if err != nil {
			continue
		}
		total += n
	}
	if n, err := strconv.Atoi(s); err != nil {
		return 0, errors.New("no")
	} else if n > 5 {
		return n, nil
	}
	return total, nil
}

func Strict(n int) int {
	if n < 0 {
		panic("negative")
	}
	return n
}

func Table(n int) [][]int {
	n %= 9
	rows := make([][]int, 0, 4)
	for i := 0; i < n; i++ {
		row := make([]int, i+1)
		for j := range row {
			row[j] = i * j
		}
		row = append(row, 1, 2)
		rows = append(rows, row)
	}
	for i := range rows {
		rows[i][0]++
	}
	return rows
}

func Ordered(xs []int) []int {
	ys := make([]int, len(xs))
	copy(ys, xs)
	sort.Ints(ys)
	if len(ys) > 2 {
		ys = append(ys[:1], ys[2:]...)
	}
	return ys
}

func Live(xs []int) int {
	ys := append([]int{}, xs...)
	sum := 0
	for i, y := range ys {
		if i+1 < len(ys) {
			ys[i+1] += y // the next step sees this
		}
		sum += y
	}
	return sum
}

func Arrays(n int) int {
	a := [3]int{1, 2, 3}
	b := a // a copy
	b[0] = n
	var zero [2][2]int
	zero[1][0] = n
	return a[0]*100 + b[0] + zero[1][0] + zero[0][1] + len(a)
}

func Grouped(xs []int) int {
	by := make(map[int][]int)
	for _, x := range xs {
		by[x%3] = append(by[x%3], x)
	}
	return len(by)*1000 + len(by[0])*10 + len(by[-1])
}

func Kinds(kind string) string {
	n, err := strconv.Atoi(kind)
	if err != nil {
		if len(kind) > 3 {
			return "word " + kind
		}
		return kind
	}
	return strconv.Itoa(n + 1)
}

func Sums(n int) (total int) {
	grid := make([][]int, 4)
	for i := range grid {
		grid[i] = make([]int, 3)
		grid[i][i%3] = n
	}
	for _, line := range grid {
		for _, x := range line {
			total += x
		}
	}
	return total
}

func Counts(s string) int {
	seen := map[rune]int{}
	for _, r := range s {
		seen[r]++
	}
	best := 0
	for _, r := range s {
		if n, ok := seen[r]; ok && n > best {
			best = n
		}
	}
	delete(seen, ' ')
	return best*100 + len(seen) + seen['a'] + seen['\\u1234']
}

func Floats(x float64, y float64) float64 {
	z := math.Sqrt(math.Abs(x)) + math.Floor(y)*0.1 + math.Max(x, y)/3
	z += float64(int(x)) + float64(float32(y)) + math.Round(x)
	return z - math.Trunc(y) + min(x, y, 2)
}

func Bits(x uint32) int { return bits.OnesCount32(x)*100 + bits.Len32(x) + int(bits.RotateLeft32(x, -3)%7) }

func Fib(n int) int {
	if n%20 < 2 {
		return 1
	}
	return Fib(n%20-1) + Fib(n%20-2)
}
'''

# None of these has a sure translation. Each comes with the reason that must be given.
# The same for functions with several results, and for maps in signatures.
SEVERAL = r'''package several

import (
	"errors"
	"fmt"
)

func MinMax(xs []int) (int, int) {
	if len(xs) == 0 {
		return 0, 0
	}
	low, high := xs[0], xs[0]
	for _, x := range xs {
		if x < low {
			low = x
		}
		if x > high {
			high = x
		}
	}
	return low, high
}

func Spread(xs []int) int {
	low, high := MinMax(xs)
	return high - low
}

func High(xs []int) int {
	_, high := MinMax(xs)
	return high
}

func Split(s string, at int) (string, string, error) {
	if at < 0 || at > len(s) {
		return "", "", fmt.Errorf("no position %d", at)
	}
	return s[:at], s[at:], nil
}

func Swap(s string, at int) (string, error) {
	a, b, err := Split(s, at%5)
	if err != nil {
		return "", err
	}
	return b + a, nil
}

func Either(s string) string {
	a, b, err := Split(s, 2)
	if err != nil {
		return "short"
	}
	return b + "|" + a
}

func Named(n int) (half int, odd bool) {
	half = n / 2
	if n%2 != 0 {
		odd = true
		return
	}
	return half, false
}

func Parts(xs []int) ([]int, []int) {
	var low, high []int
	for _, x := range xs {
		if x < 0 {
			low = append(low, x)
		} else {
			high = append(high, x)
		}
	}
	return low, high
}

func Forward(xs []int) ([]int, []int) { return Parts(xs) }

func Gcd(a, b int) (int, int, int) {
	if b == 0 {
		return a, 1, 0
	}
	g, x, y := Gcd(b, a%b)
	return g, y, x - (a/b)*y
}

func Tally(words []string) map[string]int {
	out := make(map[string]int)
	for _, w := range words {
		out[w]++
	}
	return out
}

func Find(m map[string]int, k string) (int, bool) {
	v, ok := m[k]
	return v, ok
}

func Count(m map[string]int) (int, error) {
	if len(m) == 0 {
		return 0, errors.New("empty")
	}
	return len(m), nil
}

func Halves(xs []int) ([]int, []int) {
	return xs[:len(xs)/2], xs[len(xs)/2:]
}
'''

REFUSED = '''package refused

import (
	"math"
	"strconv"
	"strings"
)

func Alias(n int) int { // slices that share memory and change
	a := make([]int, 3)
	b := a
	b[0] = n
	return a[0]
}

func Window(n int) int { // slices that share memory and change
	a := []int{1, 2, 3}
	b := a[1:]
	b[0] = n
	return a[1]
}

func Overwrite(n int) int { // an append that may write into a
	a := []int{1, 2, 3}
	b := append(a[:1], n)
	return a[1] + len(b)
}

func Rows(n int) int { // slices that share memory and change
	row := make([]int, 2)
	rows := [][]int{}
	for i := 0; i < 3; i++ {
		row[0] = i + n
		rows = append(rows, row)
	}
	return rows[0][0]
}

func grow(xs []int) int {
	xs = append(xs, 9)
	return len(xs)
}

func Lent(n int) int { // an append that writes into a
	a := []int{n, 2, 3}
	x := grow(a[:1])
	return a[1] + x
}

func Unordered(s string) int { // a loop over a map
	m := map[string]int{s: 1, "b": 2}
	last := 0
	for _, v := range m {
		last = v
	}
	return last
}

func Late(n int) (out int) { // defer
	defer func() { out = 5 }()
	return n
}

func Labelled(n int) int { // a label
outer:
	for i := 0; i < n; i++ {
		for {
			continue outer
		}
	}
	return n
}

func Leaving(n int) int { // a break out of a switch
	for i := 0; i < 3; i++ {
		switch n {
		case 1:
			break
		}
		n++
	}
	return n
}

func Falling(n int) int { // fallthrough
	switch n {
	case 1:
		n++
		fallthrough
	default:
		n++
	}
	return n
}

func Curve(x float64) float64 { return math.Sinh(x) } // a call to math.Sinh
func Room(xs []int) int       { return cap(xs) }          // cap()
func Verb(x float64) string   { return strconv.FormatFloat(x, 'g', -1, 64) } // a call to strconv.FormatFloat
func Mapped(s string) string { // a function value
	return strings.Map(func(r rune) rune { return r + 1 }, s)
}

func Ignored(n string) int { // an error that is handled and then forgotten
	x, err := strconv.Atoi(n)
	if err != nil {
		x = 3
	}
	return x
}

func Tear(xs []int) ([]int, []int) { return append(xs[:1], 5), xs } // an append that may write into another result

func tearHalves(xs []int) ([]int, []int) { return xs[:len(xs)/2], xs[len(xs)/2:] }

func TearLater(xs []int) []int { // slices that share memory and grow
	a, b := tearHalves(xs)
	a = append(a, 7)
	return b
}
'''

# Generic functions, taken for one type, functions with any number of arguments, and errors that are always set.
OPEN = '''package open

import (
	"cmp"
	"errors"
	"io"
	"math"
)

type Number interface{ ~int | ~float64 }
type Real interface{ ~float32 | ~float64 }
type Text interface{ ~string | ~[]byte }

type bad struct{ at int }

func (b *bad) Error() string { return "bad" }

var ErrEmpty = errors.New("empty")
var ErrMoved = errors.New("moved")

func moved() { ErrMoved = nil }

func Biggest[T cmp.Ordered](xs []T) (T, error) {
	var best T
	if len(xs) == 0 {
		return best, ErrEmpty
	}
	best = xs[0]
	for _, x := range xs {
		if x > best {
			best = x
		}
	}
	return best, nil
}

func Sum[T Number](xs ...T) T {
	var total T
	for _, x := range xs {
		total += x
	}
	return total
}

func Uniq[S ~[]E, E comparable](xs S) S {
	seen, out := make(map[E]bool), S{}
	for _, x := range xs {
		if !seen[x] {
			seen[x] = true
			out = append(out, x)
		}
	}
	return out
}

func Double[T Real](x T) T { return x * 2 }
func Size[T Text](x T) int { return len(x) }
func Zero[T any]() T       { var x T; return x }

func Joined(first string, rest ...string) string {
	for _, x := range rest {
		first += "," + x
	}
	return first
}

func Calls(a int, xs []int) int { return Sum(a, a, 3) + Sum(xs...) + Sum[int]() }
func Joins(a string) string     { return Joined(a) + Joined(a, "x", a) }

func Logs(x float64) (float64, float64, float64) {
	x = math.Abs(x) + 1e-9
	return math.Log(x), math.Log2(x), math.Log10(x)
}
func Exp(x float64) float64           { return math.Exp(x / 7) }
func Pow(x, y float64) float64        { return math.Pow(math.Abs(x), y/9) }
func PowInt(x float64, y int) float64 { return math.Pow(x, float64(y%40)) }

func Half(a int) (int, error) {
	if a < 0 {
		return 0, io.EOF
	}
	if a%2 == 1 {
		return 0, &bad{a}
	}
	return a / 2, nil
}
'''

# What a type parameter or an error variable leaves open is refused.
CLOSED = '''package closed

import (
	"errors"
	"fmt"
)

type Named interface{ comparable; Name() string }

var ErrMoved = errors.New("moved")

func Move() { ErrMoved = nil }

func Moved(a int) (int, error)     { return a, ErrMoved } // reads the module variable ErrMoved
func Name[T Named](x T) string     { return x.Name() } // is generic
func Print[T fmt.Stringer](x T) string { return x.String() } // is generic
'''


def run(*args):
    return subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True)


@unittest.skipUnless(shutil.which("go"), "needs go")
class DraftGo(unittest.TestCase):
    def draft(self, name, source, *options):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = pathlib.Path(folder.name)
        (root / "go.mod").write_text(f"module example.com/{name}\n\ngo 1.22\n")
        (root / f"{name}.go").write_text(source)
        port = root / "port"
        done = run("prime", root, port)
        self.assertEqual(done.returncode, 0, done.stderr)
        done = run("draft", port, *options)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return port, done.stdout

    def test_what_go_does_is_kept(self):
        port, out = self.draft("fine", FINE, "--seed", 5)
        names = re.findall(r"^func (\w+)", FINE, re.M)
        for name in names:
            with self.subTest(name):
                self.assertRegex(out, rf"█ fine\.{name} +drafted, \d+ inputs")
        self.assertIn(f"{len(names)} of {len(names)} unwritten functions drafted", out)
        done = run("check", port, "--all", "--seed", 6)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        text = (port / "src/fine.blood").read_text()
        self.assertIn("@overflow(wrap)\npub fn wrap8(", text)
        self.assertNotIn("@overflow(wrap)\npub fn choose(", text)

    def test_several_results_and_maps(self):
        port, out = self.draft("several", SEVERAL, "--seed", 5)
        names = re.findall(r"^func (\w+)", SEVERAL, re.M)
        self.assertIn(f"{len(names)} of {len(names)} unwritten functions drafted", out)
        self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)

    def test_generics_and_any_number_of_arguments(self):
        port, out = self.draft("open", OPEN, "--seed", 5)
        names = re.findall(r"^func ([A-Z]\w*)", OPEN, re.M)
        self.assertIn(f"{len(names)} of {len(names)} unwritten functions drafted", out)
        self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)
        text = (port / "src/open.blood").read_text()
        for line in ["biggest(xs: Vec<i64>) -> i64", "double(x: f64) -> f64", "size(x: str) -> i64", "joined(first: str, rest: Vec<str>) -> str"]:
            self.assertIn(line, text)
        self.assertEqual(run("bench", port).returncode, 0)

    def test_what_a_type_leaves_open_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "go.mod").write_text("module example.com/closed\n\ngo 1.22\n")
            (root / "closed.go").write_text(CLOSED)
            out = run("scan", root).stdout
            for name, why in re.findall(r"^func (\w+)[\[(].*// (.+)$", CLOSED, re.M):
                self.assertIn(f"closed.{name}: {why}", out)

    def test_what_is_not_sure_is_refused(self):
        port, out = self.draft("refused", REFUSED)
        for name, why in re.findall(r"^func ([A-Z]\w*)\(.*// (.+)$", REFUSED, re.M):
            with self.subTest(name):
                self.assertRegex(out, rf"░ refused\.{name} +can't translate {re.escape(why)}")
        text = (port / "src/refused.blood").read_text()
        self.assertEqual(text.count('kind: "Unpainted"'), len(re.findall(r"^func [A-Z]", REFUSED, re.M)))

    def test_a_difference_is_put_back(self):
        """A string that isn't UTF-8 can't be a Blood str, and such a slice stops the port."""
        port, out = self.draft("cut", "package cut\n\nfunc First(s string) int {\n\tif s == \"\" {\n\t\treturn 0\n\t}\n"
                                      "\tt := s[:1]\n\treturn len(t) + len(s)\n}\n")
        self.assertRegex(out, r"░ cut\.First +translated, but it differs: First\(")
        self.assertIn('kind: "Unpainted"', (port / "src/cut.blood").read_text())

    def test_written_bodies_are_left_alone(self):
        port, _ = self.draft("own", "package own\n\nfunc Next(n int) int { return n + 1 }\n")
        source = port / "src/own.blood"
        mine = source.read_text().replace("return n + 1", "return 1 + n")
        source.write_text(mine)
        self.assertIn("Every function already has a body", run("draft", port).stdout)
        self.assertEqual(source.read_text(), mine)

    def test_example(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d, "go")
            shutil.copytree(ROOT / "examples/go", root, ignore=shutil.ignore_patterns("port"))
            port = pathlib.Path(d, "port")
            run("prime", root, port)
            shutil.copy(ROOT / "examples/go/port/paint.json", port)
            config = json.loads((port / "paint.json").read_text())
            config["source"] = "../go"
            (port / "paint.json").write_text(json.dumps(config))
            self.assertIn("7 of 7 unwritten functions drafted", run("draft", port).stdout)
            self.assertIn("7 painted, 0 differ", run("check", port, "--all").stdout)


if __name__ == "__main__":
    unittest.main()
