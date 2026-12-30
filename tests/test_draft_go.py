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

func Appended(n int, u uint8) string {
	b := []byte("n")
	b = strconv.AppendInt(b, int64(n), 10)
	return string(append(strconv.AppendUint(b, uint64(u), 16), '.'))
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
	"errors"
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

func Digits(n int) int { // an append that may write into a
	a := []byte("abc")
	b := strconv.AppendInt(a[:1], int64(n), 10)
	return int(a[1]) + len(b)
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




func Curve(x float64) float64 { return math.J0(x) } // a call to math.J0
func Room(xs []int) int       { return cap(xs) }          // cap()
func Verb(x float64) string   { return strconv.FormatFloat(x, 'g', -1, 32) } // this format of a float
func Mapped(s string) string { // a method used as a value
	f := strings.ToUpper
	return f(s)
}

func Ignored(n string) bool { // an error that may hold another one
	_, err := strconv.Atoi(n)
	return errors.Is(err, strconv.ErrSyntax)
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

func (b *bad) Error() string { if b.at > 3 { return "bad" }; return "worse" }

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

# Methods, structs and what is changed behind pointers. All of it must be drafted and match.
METHODS = r'''package kit

import (
	"errors"
	"fmt"
)

var ErrEmpty = errors.New("empty")

type base struct{ id int }

func (b base) ID() int { return b.id }
func (b *base) Next()  { b.id++ }

type point struct{ x, y int }

func (p point) Sum() int      { return p.x + p.y }
func (p *point) Shift(by int) { p.x += by; p.y += by }

type Box struct {
	base
	w, h float64
	at   point
	tags []string
	seen map[string]int
}

func (b Box) Area() float64 { return b.w * b.h }
func (b *Box) Grow(by float64) float64 {
	b.w += by
	b.tags = append(b.tags, "g")
	return b.w
}
func (b *Box) Twice() error {
	b.h++
	if b.w < 0 {
		return errors.New("no")
	}
	b.Grow(b.w)
	return nil
}
func (b *Box) Survives() float64 {
	if err := b.Twice(); err != nil {
		return b.h // what it changed before the error stays
	}
	return b.w
}
func (b *Box) Number() int { return b.ID() + b.at.Sum() }
func (b *Box) Same() *Box {
	if b == nil || b.w < 0 {
		return nil
	}
	return b
}
func (b *Box) Mark(k string)  { b.seen[k]++ }
func (b *Box) Promoted() int  { b.Next(); b.base.Next(); return b.id }
func (b Box) Wider() Box      { b.w++; b.at.x = 7; return b }
func (b *Box) MoveAll(by int) { b.at.Shift(by); b.at.Shift(b.at.x) }
func (b *Box) Clear()         { *b = Box{w: b.h, tags: b.tags, seen: map[string]int{}} }
func (b *Box) Count() (n int) {
	for i, t := range b.tags {
		n += len(t)
		b.at.x += i
	}
	return
}
func (b *Box) Doubled() {
	for _, t := range b.tags {
		b.tags = append(b.tags, t+"!") // goes on over the old ones
	}
}

type Stack []int
type Set map[string]bool
type Celsius float64

func (s *Stack) Push(x int) { *s = append(*s, x) }
func (s *Stack) Pop() (int, error) {
	if len(*s) == 0 {
		return 0, ErrEmpty
	}
	x := (*s)[len(*s)-1]
	*s = (*s)[:len(*s)-1]
	return x, nil
}
func (s Stack) Peek() int { return s[len(s)-1] }
func (s *Stack) Turn() error {
	a, err := s.Pop()
	if err != nil {
		return err
	}
	b, err := s.Pop()
	if err != nil {
		return err
	}
	s.Push(a)
	s.Push(b)
	return nil
}
func (s *Stack) Again() error            { return s.Turn() }
func (s Stack) Swap(i, j int)            { s[i], s[j] = s[j], s[i] }
func (s Set) Add(k string)               { s[k] = true }
func (c Celsius) Add(d Celsius) Celsius  { return c + d }

func Drain(n int) int {
	s := Stack{}
	for i := 0; i < n%20; i++ {
		s.Push(i)
	}
	sum := 0
	for len(s) > 2 {
		x, err := s.Pop()
		if err != nil {
			break
		}
		sum += x
	}
	return sum*10 + s.Peek()
}

type Counter struct {
	total, calls int
	last         string
}

func NewCounter(n int) *Counter { return &Counter{total: n} }
func (c *Counter) Add(n int)    { c.total += n; c.calls++; c.last = fmt.Sprintf("%d", n) }
func (c *Counter) Next() int    { c.calls++; return c.calls }
func (c *Counter) Until() (n int) {
	for i := 0; i < c.Next()/2 && n < 50; i++ {
		n++
	}
	return n
}
func (c Counter) Mean() int { return c.total / c.calls }
func Totals(xs []int) (int, string) {
	c := &Counter{}
	for _, x := range xs {
		c.Add(x)
	}
	return c.total, c.last
}
func Copied(xs []int) Counter {
	var c Counter
	for _, x := range xs {
		c.Add(x)
	}
	d := c
	d.total = 0
	return Counter{c.total + d.total, d.calls, c.last}
}
func Maybe(n int) (*Counter, error) {
	if n < 0 {
		return nil, ErrEmpty
	}
	if n == 0 {
		return nil, nil
	}
	return &Counter{calls: n}, nil
}
func Uses(n int) (int, error) {
	c, err := Maybe(n)
	if err != nil {
		return 0, err
	}
	return c.calls, nil // panics for 0
}

func (s *Stack) Two() (low int, rest []int, ok bool) {
	if len(*s) < 2 {
		return 0, nil, false
	}
	low, rest = (*s)[0], append([]int{}, (*s)[1:]...)
	(*s)[0] = 5
	return low, rest, true
}

func set(p *int, v int)    { *p = v }
func swap(a, b *int)       { *a, *b = *b, *a }
func Swapped(a, b int) int { swap(&a, &b); set(&a, a+b); return a*10 + b }

func Best(ps []point) point {
	var best point
	for i, p := range ps {
		if i == 0 || p.Sum() > best.Sum() {
			best = p
		}
	}
	return best
}
func Moved(ps []point) []point {
	out := make([]point, len(ps))
	for i := range ps {
		out[i] = ps[i]
		out[i].x++
		out[i].Shift(2)
	}
	for _, p := range ps {
		p.Shift(1) // a copy
	}
	return append(out, point{y: 3}, point{})
}
func Equal(a, b point) bool { return a == b || a == point{1, 2} }
func Lookup(m map[string]point, k string) (int, bool) {
	p, ok := m[k]
	return p.x + m["a"].y, ok
}
func Quick(xs []int, low, high int) {
	if low >= high {
		return
	}
	p, at := xs[high], low
	for i := low; i < high; i++ {
		if xs[i] < p {
			xs[i], xs[at] = xs[at], xs[i]
			at++
		}
	}
	xs[at], xs[high] = xs[high], xs[at]
	Quick(xs, low, at-1)
	Quick(xs, at+1, high)
}
func Sorted(xs []int) []int { Quick(xs, 0, len(xs)-1); return xs }
'''

# What may show under another name is refused, and so is what a copy would hide.
SHAKY = r'''package shaky

import "fmt"

type bag struct {
	n      int
	xs, ys []int
	seen   map[string]int
}
type cell struct{ v int }
type level int
type hidden struct{ a int }

func (l level) String() string { return "level" }
func (b *bag) next() int       { b.n++; return b.n }
func (b *bag) take(xs []int)   { b.ys = xs }
func (b *bag) fill()           { for i := range b.xs { b.xs[i] = b.n } }
func (b *bag) checked() error  { if b.n > 3 { return fmt.Errorf("no") }; return nil }
func (c *cell) set(n int)      { c.v = n }
func same(c *cell) *cell       { return c }
func first(in <-chan []int) []int { return (<-in)[1:] }
func spot(c *cell) *int        { return &same(c).v }
func both(a, b *cell)          { a.v = b.v }
func perhaps(n int) *cell      { if n < 0 { return nil }; return &cell{n} }

func ReadAndNext(b *bag) int      { return b.n + b.next() } // b, which one statement reads and changes
func Formats(l level) string      { return fmt.Sprintf("%v", l) } // a value that formats itself
func Shared(b bag) int            { c := b; c.xs[0] = 5; return b.xs[0] } // pointers to the same memory, which changes: c, b
func Kept(b *bag, xs []int) int   { b.take(xs); b.ys[0] = 5; return xs[0] } // slices that share memory and change
func Before(b *bag) int           { ys := b.xs; b.fill(); return ys[0] } // slices that share memory and change
func Parts(b *bag)                { b.ys = b.xs[:1]; b.ys = append(b.ys, 9) } // parts of b that share memory
func Address(n int) int           { x := n; p := &x; *p = 5; return x } // the address of a variable
func Alias(b *bag) int            { c := b; c.n = 5; return b.n } // pointers to the same memory
func Behind(n int) int            { a := cell{1}; p := same(&a); a.v = n; return p.v } // pointers to the same memory
func Behind2(n int) int           { a := cell{1}; p := same(&a); a.set(n); return p.v } // pointers to the same memory
func Twice(n int) int             { a := cell{n}; both(&a, &a); return a.v } // a, which one statement reads and changes
func Positions(b *bag, n int) int { b.n, b.xs[b.n] = n, 1; return b.n } // b, set and used on the left at once
func Given(n int) int             { perhaps(n).set(1); return n } // a function that changes a value nobody keeps
func NilMap(n int) map[string]int { b := bag{n: n}; b.seen["a"] = n; return b.seen } // a map that is nil
func Which(b, c *bag) bool        { return b == c } // a comparison of pointers
func Other(b *bag) int            { b = &bag{}; b.n++; return b.n } // a pointer that is set again
func Method(b *bag) int           { f := b.next; return f() } // a method used as a value
func Mixed(b bag, i int)          { b.xs[i] = 4; b.n = 1 } // an argument that is set, and changed inside
func Longer(xs []int)             { xs[0] = 1; xs = append(xs, 1); xs[0] = 2 } // an argument that is set
'''

# Lists and trees, whose pointers lead to each other, and other pointers that structs and slices hold.
TREES = r'''package tree

import "errors"

type Node struct {
	val         int
	left, right *Node
}
type Item struct {
	v          string
	next, prev *Item
	tags       []int
}
type List struct {
	first, last *Item
	size        int
}
type Trie struct {
	kids map[string]*Trie
	end  bool
}
type Many struct {
	n    int
	kids []*Many
}
type Ver struct{ major, minor int }
type Rule struct {
	con  *Ver
	name string
	ors  [][]*Ver
}

func Insert(n *Node, v int) *Node {
	if n == nil {
		return &Node{val: v}
	}
	if v < n.val {
		n.left = Insert(n.left, v)
	} else if v > n.val {
		n.right = Insert(n.right, v)
	}
	return n
}
func (n *Node) Size() int {
	if n == nil {
		return 0
	}
	return 1 + n.left.Size() + n.right.Size()
}
func (n *Node) Walk(out []int) []int {
	if n == nil {
		return out
	}
	out = n.left.Walk(out)
	out = append(out, n.val)
	return n.right.Walk(out)
}
func (n *Node) Rotate() *Node {
	x := n.left
	n.left = x.right
	x.right = n
	return x
}
func (n *Node) Min() *Node {
	for n.left != nil {
		n = n.left
	}
	return n
}
func Build(xs []int) int {
	var root *Node
	for _, x := range xs {
		root = Insert(root, x)
	}
	return root.Size()
}
func (l *List) Add(v string) {
	it := &Item{v: v, prev: l.last}
	if l.last == nil {
		l.first = it
	} else {
		l.last.next = it
	}
	l.last = it
	l.size++
}
func (l *List) Front() (string, error) {
	if l.first == nil {
		return "", errors.New("empty")
	}
	return l.first.v, nil
}
func (l *List) Pop() string {
	v := l.first.v
	l.first = l.first.next
	if l.first == nil {
		l.last = nil
	} else {
		l.first.prev = nil
	}
	l.size--
	return v
}
func (l *List) Values() []string {
	out := []string{}
	for p := l.first; p != nil; p = p.next {
		out = append(out, p.v)
	}
	return out
}
func Joined(xs []string) string {
	l := &List{}
	for _, x := range xs {
		l.Add(x)
	}
	s := ""
	for l.size > 0 {
		s += l.Pop() + ","
	}
	return s
}
func (l *List) AddAll(xs []string) {
	for _, x := range xs {
		l.Add(x)
	}
}
func (l *List) Reverse() {
	var before *Item
	for p := l.first; p != nil; {
		after := p.next
		p.next, p.prev = before, after
		before = p
		p = after
	}
	l.first, l.last = l.last, l.first
}
func (t *Trie) Put(w string) {
	at := t
	for _, c := range w {
		k := string(c)
		if at.kids[k] == nil {
			at.kids[k] = &Trie{kids: map[string]*Trie{}}
		}
		at = at.kids[k]
	}
	at.end = true
}
func (t *Trie) Has(w string) bool {
	at := t
	for _, c := range w {
		at = at.kids[string(c)]
		if at == nil {
			return false
		}
	}
	return at.end
}
func (m *Many) Sum() int {
	t := m.n
	for _, k := range m.kids {
		if k != nil {
			t += k.Sum()
		}
	}
	return t
}
func (m *Many) Grow(n int) *Many { m.kids = append(m.kids, &Many{n: n}); return m.kids[0] }
func (m *Many) Mark() {
	for _, k := range m.kids {
		k.n = m.n
	}
}
func Same(a, b *Node) bool       { return a == b || a.left == b.right }
func (l List) Last() *Item       { return l.last }
func (i Item) Copy() Item        { i.v += "!"; return i }
func NewRule(a, b int) *Rule     { return &Rule{con: &Ver{a, b}, ors: [][]*Ver{{{a, 1}, nil}, {}}} }
func (r *Rule) Major() int       { return r.con.major }
func (r *Rule) Any() bool {
	for _, o := range r.ors {
		for _, v := range o {
			if v != nil && v.major == r.con.major {
				return true
			}
		}
	}
	return false
}
func (r *Rule) Set(v *Ver)       { r.con = v }
func (r *Rule) Clear()           { r.con = nil; r.name = "" }
func Sorted(vs []*Ver) []*Ver {
	for i := range vs {
		for j := i + 1; j < len(vs); j++ {
			if vs[j].major < vs[i].major {
				vs[i], vs[j] = vs[j], vs[i]
			}
		}
	}
	return vs
}
func Pick(vs []*Ver, n int) int {
	var best *Ver
	for _, v := range vs {
		if v == nil {
			continue
		}
		if best == nil || v.minor > best.minor {
			best = v
		}
	}
	if best == nil {
		return n
	}
	return best.major
}
func (m *Many) Deep() []int {
	out := []int{}
	for _, k := range m.kids {
		if k == nil { continue }
		for _, g := range k.kids { if g != nil { out = append(out, g.n+k.n) } }
	}
	return out
}
func (r *Rule) Ref() *Ver { return r.con }
func (r *Rule) Ref2() int { v := r.Ref(); w := r.con; if v == nil || w == nil { return 0 }; return v.major + w.minor }
func fill(ps []*Ver) int { t := 0; for _, p := range ps { if p != nil { t += p.major } }; return t }
func Make(a int) int { return fill([]*Ver{{a, 2}, {major: 3}}) }
func (i *Item) Tags() []int { return i.tags }
func (l *List) Rec(n int) int { if n%5 <= 0 { return l.size }; l.Add("x"); return l.Rec(n%5 - 1) }
'''

# What is shared behind such a pointer is only refused where it is a slice, or where the pointer isn't part of a list.
KNOTS = r'''package knots

type node struct {
	val  int
	next *node
	tags []int
}
type ver struct{ major int }
type rule struct{ con *ver }

func (n *node) bump() int      { n.val++; return n.val }
func (n *node) keep() []int    { return n.tags }
func Reads(n *node) int        { return n.val + n.bump() } // a statement that calls what may change a list, and reads it
func Tags(n *node, k int) int  { t := n.tags; n.tags[0] = k; return t[0] } // slices that share memory and change
func Kept(n *node, k int) int  { t := n.keep(); n.tags = append(n.tags[:0], k); return t[0] } // slices that share memory
func Deep(r *rule, v *ver) int { r.con = v; v.major = 7; return r.con.major } // pointers to the same memory
func Local(v int) int          { n := node{val: v}; p := &n; p.val = 3; return n.val } // the address of a variable
func Loop(n *node) (t int)     { for i, x := range n.tags { n.tags = n.tags[:i]; n.next.tags[0] = 1; t += x }; return t } // a loop over part of
'''

# Generic types are taken for one type each, with their methods.
GENERIC = r'''package pile

import "example.com/pile/rules"

type List[T comparable] struct {
	items []T
	size  int
}
type Table[K comparable, V rules.Ordered] struct{ of map[K]V }
type Queue[T any] []T

func New[T comparable](xs ...T) *List[T] { return &List[T]{items: append([]T{}, xs...), size: len(xs)} }
func (l *List[T]) Add(x T)               { l.items = append(l.items, x); l.size++ }
func (l *List[E]) Index(x E) int {
	for i, y := range l.items {
		if y == x {
			return i
		}
	}
	return -1
}
func (l List[_]) Len() int               { return l.size }
func (t *Table[K, V]) Put(k K, v V)      { t.of[k] = v }
func (t *Table[K, V]) Get(k K) (V, bool) { v, ok := t.of[k]; return v, ok }
func (q *Queue[T]) Push(x T)             { *q = append(*q, x) }
func Uses(n int) int                     { l := List[int]{}; l.Add(n); l.Add(3); return l.Index(3)*10 + l.Len() }
func Max[T rules.Ordered](a, b T) T      { if a > b { return a }; return b }
func Of(h rules.Hold) int                { return h.N + 1 }
'''

# The library, functions inside functions, sets and errors that are kept. All of it must be drafted and match.
LIBRARY = r'''package shelf

import (
	"bytes"
	"cmp"
	"errors"
	"fmt"
	"maps"
	"math"
	"math/bits"
	"slices"
	"sort"
	"strconv"
	"strings"
	"unicode"
	"unicode/utf8"
)

var ErrBad = errors.New("bad")

type person struct {
	name string
	age  int
}

func Slices(xs []int, x int) (int, bool, []int) {
	ys := slices.Clone(xs)
	slices.Reverse(ys)
	ys = slices.Insert(ys, len(ys)/2, x, 7)
	if slices.Contains(xs, x) {
		ys = slices.Delete(ys, 0, 1)
	}
	return slices.Index(ys, 7), slices.Equal(xs, ys), slices.Compact(ys)
}
func Extremes(xs []int) int { return slices.Max(xs)*100 + slices.Min(xs) }
func Where(xs []string, n int) int {
	return slices.IndexFunc(xs, func(s string) bool { return len(s) > n%10 })
}
func Keys(m map[string]int) []string { return slices.Sorted(maps.Keys(m)) }
func Down(xs []int) []int {
	ys := append([]int(nil), xs...)
	sort.Slice(ys, func(i, j int) bool { return ys[i] > ys[j] })
	return ys
}
func Down2(xs []string) []string { sort.Sort(sort.Reverse(sort.StringSlice(xs))); return xs }
func ByAge(ps []person) []person {
	sort.SliceStable(ps, func(i, j int) bool {
		if ps[i].age != ps[j].age {
			return ps[i].age < ps[j].age
		}
		return len(ps[i].name) > len(ps[j].name)
	})
	return ps
}
func ByName(ps []person) []person {
	slices.SortStableFunc(ps, func(a, b person) int { return cmp.Compare(a.name, b.name) })
	return ps
}
func Letters(s string) string {
	return strings.Map(func(r rune) rune {
		if unicode.IsLetter(r) || unicode.IsDigit(r) {
			return unicode.ToUpper(r)
		}
		if unicode.IsPunct(r) {
			return '.'
		}
		return -1
	}, s)
}
func Shift(s string, n int) string {
	return strings.Map(func(r rune) rune { return r + rune(n%5) }, s)
}
func Words(s string) []string {
	return strings.FieldsFunc(s, func(r rune) bool { return !unicode.IsLetter(r) && r != '\'' })
}
func Trimmed(s string) string {
	return strings.TrimFunc(s, unicode.IsSpace) + "|" + strings.TrimLeftFunc(s, unicode.IsUpper) + "|" + strings.TrimRightFunc(s, unicode.IsLower)
}
func Kinds(s string) (n int) {
	for i, r := range s {
		if unicode.IsUpper(r) {
			n += i
		}
		if unicode.IsLower(r) {
			n += 100
		}
		if unicode.IsSymbol(r) || unicode.IsNumber(r) || unicode.IsControl(r) {
			n += 10000
		}
	}
	return
}
func Splits(s, t string) []string {
	a, b, ok := strings.Cut(s, t)
	out := append(strings.SplitN(s, t, 2), strings.SplitAfter(s, t)...)
	return append(out, a, b, strconv.FormatBool(ok), strings.Replace(s, t, "-", 2))
}
func Ints(s string) (int64, error) { return strconv.ParseInt(s, 16, 32) }
func Uints(s string) uint64 {
	n, err := strconv.ParseUint(s, 10, 8)
	if err != nil {
		return n + 1000
	}
	return n
}
func clear(xs []int)       { for i := range xs { xs[i] = 0 } }
func Tail(xs []int) int    { clear(xs[1:]); return xs[0] }
func Bools(s string) (bool, error) { return strconv.ParseBool(s) }
func Reals(s string) (float64, error) { return strconv.ParseFloat(s, 64) }
func Reread(x float64) (float64, error) { return strconv.ParseFloat(strconv.FormatFloat(x, 'g', -1, 64), 64) }
func Floats(x float64) string {
	return strconv.FormatFloat(x, 'f', -1, 64) + " " + strconv.FormatFloat(x, 'e', -1, 64) + " " + strconv.FormatFloat(x, 'g', -1, 64) + " " + strconv.FormatFloat(x, 'f', 3, 64)
}
func Scaled(x float64, n int) string {
	y := x * math.Pow10(n%25)
	return fmt.Sprintf("%v %g %f %.2f %8.1f|%-9.3f|%06.1f %.0f", y, y, x, y, x, x, x, x)
}
func Padded(s string, n int) string { return fmt.Sprintf("[%5s|%-6s|%-5d|%3v]", s, s, n, n) }
func Lists(xs []int, ys []string) string { return fmt.Sprintf("%v %v %d", xs, ys, len(xs)) + fmt.Sprint(xs) }
func Quoted(n int) string { return fmt.Sprintf("%q", "a\"\\\n"+strconv.Itoa(n)) }
func Buffered(xs []string) string {
	var b bytes.Buffer
	for i, x := range xs {
		if i > 0 {
			b.WriteByte(',')
		}
		fmt.Fprintf(&b, "%s=%d", x, i)
	}
	b.Write([]byte("!"))
	return b.String()
}
func Runes(s string) int {
	r, n := utf8.DecodeRuneInString(s)
	q, k := utf8.DecodeLastRuneInString(s)
	return int(r) + n + int(q)*3 + k + utf8.RuneLen(q)
}
func Bits(x uint32) int { return bits.TrailingZeros32(x)*100 + bits.LeadingZeros32(x) }
func Rest(x, y float64) float64 {
	if math.IsInf(x, 0) || y == 0 {
		return math.Inf(1)
	}
	return math.Mod(x, y)
}
func Unique(xs []int) []int {
	seen := map[int]struct{}{3: {}}
	out := []int{}
	for _, x := range xs {
		if _, ok := seen[x]; !ok {
			seen[x] = struct{}{}
			out = append(out, x)
		}
	}
	delete(seen, 4)
	return append(out, len(seen))
}
func Common(a map[string]struct{}, b string) bool { _, ok := a[b]; return ok }
func Nested(xs []int) int {
	m := map[int]map[int]int{0: {}, 1: {5: 5}}
	g := map[string][]int{"a": {1, 2}}
	for _, x := range xs {
		if x%3 == 0 || x%3 == 1 {
			m[x%3][x]++
		}
		g["a"][1] += x
	}
	return len(m[0])*1000 + m[1][1] + g["a"][1]
}
func Closure(xs []int, by int) int {
	total := 0
	add := func(x int) int {
		total += x * by
		return total
	}
	for _, x := range xs {
		add(x)
	}
	last := add(1)
	return last + total
}
func Paths(n int) [][]int {
	n %= 6
	out := [][]int{}
	seen := make([]bool, 7)
	var walk func(at, left int)
	walk = func(at, left int) {
		if left == 0 {
			out = append(out, []int{at})
			return
		}
		for i := at; i < n; i++ {
			if !seen[i] {
				seen[i] = true
				walk(i+1, left-1)
				seen[i] = false
			}
		}
	}
	walk(0, 2)
	return out
}
func Fib(n int) int {
	memo := map[int]int{}
	var fib func(int) int
	fib = func(k int) int {
		if k < 2 {
			return k
		}
		if v, ok := memo[k]; ok {
			return v
		}
		memo[k] = fib(k-1) + fib(k-2)
		return memo[k]
	}
	return fib(n % 40)
}
func half(n int) (int, error) {
	if n%2 != 0 {
		return 0, ErrBad
	}
	return n / 2, nil
}
func Keeps(a, b int) (int, error) {
	x, err := half(a)
	y, err2 := half(b)
	if err != nil && err2 != nil {
		return 0, err
	}
	if err != nil {
		return y, nil
	}
	z, _ := half(x)
	return x + y*3 + z, err2
}
func Late(a int) (n int, err error) {
	if a > 5 {
		err = ErrBad
	}
	n = a + 1
	if a < 0 {
		err = nil
	}
	return
}
func Looped(ss []string) (int, error) {
	var last error
	sum := 0
	for _, s := range ss {
		n, err := strconv.Atoi(s)
		if err != nil {
			last = err
			continue
		}
		sum += n
	}
	if sum > 3 {
		return sum, nil
	}
	return 0, last
}
func Fold(a, b string) bool { return a == "" || strings.EqualFold("abC", "aBc") == (a == b) }
'''

HELD = r'''package held

import (
	"sort"
	"strings"
)

type pair struct{ key, rank int }

func Ties(ps []pair) []pair        { sort.Slice(ps, func(i, j int) bool { return ps[i].rank < ps[j].rank }); return ps } // a sort that may change the order of equal elements
func Whole(xs []string) []string   { sort.SliceStable(xs, func(i, j int) bool { return len(xs[i]) < len(xs) }); return xs } // a comparison that uses positions or the whole list
func Counted(s string) (n int)     { strings.Map(func(r rune) rune { n++; return r }, s); return } // a call used for its effect
func Hands(s string) (int, string) { n := 0; t := strings.Map(func(r rune) rune { n++; return r }, s); return n, t } // a function that changes what is around it, handed over
func Both(xs []int) int            { n := 0; add := func(x int) int { n += x; return n }; return add(1) + n } // n, which one statement reads and changes
func Swaps(a int) int              { f := func(x int) int { return x + 1 }; if a > 3 { f = func(x int) int { return x } }; return f(a) } // a function value
func NilMap(k string) int          { var m map[string]int; if k != "" { m[k] = 1 }; return len(m) } // a map that is nil
func bad(n int) (int, error)       { if n > 5 { return n, errBad{} }; return n, nil }

type errBad struct{}

func (errBad) Error() string { return "bad" }
'''

# What depends on how a variable was set: formats, regular expressions, buffers, maps that are only read.
WORKED = r'''package worked

import (
	"bytes"
	"fmt"
	"math"
	"regexp"
	"strings"
)

func I64(x float64, k uint8) int64   { return int64(x * float64(int64(1)<<(k%63))) }
func I32(x float64, k uint8) int32   { return int32(x * float64(int64(1)<<(k%63))) }
func I16(x float64, k uint8) int16   { return int16(x * float64(int64(1)<<(k%63))) }
func I8(x float64, k uint8) int8     { return int8(x * float64(int64(1)<<(k%63))) }
func U64(x float64, k uint8) uint64  { return uint64(x * float64(int64(1)<<(k%63))) }
func U32(x float64, k uint8) uint32  { return uint32(x * float64(int64(1)<<(k%63))) }
func U16(x float64, k uint8) uint16  { return uint16(x * float64(int64(1)<<(k%63))) }
func U8(x float32, k uint8) uint8    { return uint8(x * float32(int64(1)<<(k%63))) }
func Decimals(x float64, n int) string {
	digits := max(n%7, 0)
	f := fmt.Sprintf("%%.%df %%s%%%%", digits)
	return fmt.Sprintf(f, x, "ok")
}
func added(xs []int, sum int) int {
	for _, x := range xs {
		sum += x % 100
		sum = sum * 3
	}
	return sum
}
func Again(xs []int, sum int) int { sum = added(xs, sum); return sum + 1 }
func Digit(s string) bool   { return regexp.MustCompile(`\d`).MatchString(s) }
func Hex(s string) bool     { return regexp.MustCompile("^[0-9A-Fa-f]{1,}$").MatchString(s) }
func Letters(s string) bool { re := regexp.MustCompile(`^\p{L}+$`); return re.MatchString(s) }
func Words(s string) string {
	re, _ := regexp.Compile(`[^\p{L}\p{N} ]+`)
	return re.ReplaceAllString(s, "-") + regexp.MustCompile(`[a-c\s]`).ReplaceAllString(s, "_")
}
func Joined(xs []string) string {
	b := &bytes.Buffer{}
	sep := new(strings.Builder)
	for _, x := range xs {
		b.WriteString(x)
		b.Write([]byte{','})
		sep.WriteByte('.')
	}
	if b.Len() > 0 {
		b.Truncate(b.Len() - 1)
	}
	return b.String() + sep.String()
}

type Point struct{ x, y int; name string }

func (p Point) String() string { return p.name }
func Made(x int) *Point {
	p := Point{x: x}
	p.y = x * 2
	p.name = p.String() + "!"
	return &p
}
func Checked(xs []int, i int) (int, error) {
	if len(xs) > 4 {
		return xs[i], fmt.Errorf("at %d of %v", xs[i+1], xs[1:])
	}
	return i, nil
}
func Counts(xs []rune) (res map[rune]int) {
	res = make(map[rune]int)
	for _, x := range xs {
		res[x]++
	}
	return res
}
func Reach(edges map[int]map[int]int, seen map[int]bool, v int) int {
	next := edges[v]
	total := len(next)
	for _, w := range next {
		total += w
	}
	if _, ok := edges[v][v]; ok {
		seen[v] = true
	}
	return total
}

func Exact(m uint64, e uint64, n int) string {
	digits := max(n%400, 0)
	f := fmt.Sprintf("%%.%df", digits)
	return fmt.Sprintf(f, math.Float64frombits(m%4503599627370496 | (e%2047)<<52 | (m>>63)<<63))
}
func Exact2(x float64, n int) string {
	digits := max(n%80, 0)
	f := fmt.Sprintf("%%.%df", digits)
	return fmt.Sprintf(f, x)
}
'''

# Pointers in fields that may be nil, functions that only panic, and JSON.
WIDE = r'''package wide

import "encoding/json"

type List struct {
	items []int
	name  string
}
type Cursor struct {
	list *List
	at   int
}

func (l *List) inside(i int) bool { return i >= 0 && i < len(l.items) }
func (l *List) known() bool       { return l != nil && l.name != "" }
func (c *Cursor) Next() bool {
	c.at++
	return c.list.inside(c.at)
}
func (c *Cursor) Named() bool  { return c.list.known() }
func (c *Cursor) First() bool { c.at = -1; return c.Next() }
func (l *List) Copy() []int {
	out := make([]int, len(l.items))
	copy(out, l.items)
	return out
}
func (l *List) JSON() ([]byte, error) { return json.Marshal(l.Copy()) }
func Text(s string) string {
	b, err := json.Marshal(s)
	if err != nil {
		return "?"
	}
	return string(b)
}
func Counts(xs []string, ns []int) ([]byte, error) {
	m, n := map[string]int{}, map[int]string{}
	for i, x := range xs {
		m[x] = i
		n[len(ns)*(i-1)*7] = x
	}
	a, err := json.Marshal(m)
	if err != nil {
		return nil, err
	}
	b, err := json.Marshal(n)
	if err != nil {
		return nil, err
	}
	return append(a, b...), nil
}
func (l *List) verify(n int) {
	if len(l.items) > n {
		panic("too many")
	}
}
func (l *List) Put(x int) {
	l.verify(5)
	l.items = append(l.items, x)
}
func low(s string) string { return s[:min(len(s), 1)] }
func Controls(n []byte) string {
	out := []rune{}
	for _, x := range n {
		out = append(out, rune(x)*37%0x2030, rune(x)%64)
	}
	b, _ := json.Marshal(string(out))
	return string(b)
}
'''

# Parts of lists that change where they are, numbers as bytes, and maps in maps that may not be there.
PARTS = r'''package parts

import (
	"encoding/binary"
	"slices"
	"sort"
)

func Insert(xs []int, i, x int) []int {
	ys := append(slices.Clone(xs), 0)
	copy(ys[i+1:], ys[i:])
	ys[i] = x
	return ys
}
func Middle(xs []int, from, to int) { sort.Ints(xs[from:to]) }
func Front(xs []int, n int)         { slices.Reverse(xs[:n]); copy(xs, xs[1:]) }
func Paste(xs, ys []int, at int) int { copy(xs[at:], ys); return len(xs) }
func Grid(xs [][]int, i, j int)      { copy(xs[i][j:], xs[j]) }
func Pad(message []byte) []byte {
	size := len(message) * 8
	message = append(message, 0x80)
	for len(message)%16 != 8 {
		message = append(message, 0)
	}
	tail := make([]byte, 8)
	binary.BigEndian.PutUint64(tail, uint64(size))
	return append(message, tail...)
}
func Numbers(xs []byte, n uint32) uint64 {
	binary.LittleEndian.PutUint16(xs[1:], uint16(n))
	binary.BigEndian.PutUint32(xs[2:], n)
	return binary.BigEndian.Uint64(xs) ^ uint64(binary.LittleEndian.Uint32(xs[4:])) + uint64(binary.LittleEndian.Uint16(xs))
}
func Rows(ids []int) map[int]map[int]bool {
	out := map[int]map[int]bool{}
	for i, x := range ids {
		if out[x%5] == nil {
			out[x%5] = make(map[int]bool)
		}
		out[x%5][i] = true
	}
	return out
}
'''

# Loops over maps where no order gives another result, and those where one may.
MAPS = r'''package bag

import "sort"

type graph struct {
	edges map[int][]int
	nodes map[int]bool
}

func Sum(m map[string]int) (t int) {
	for _, v := range m {
		t += v
	}
	return
}
func Count(m map[int]int, by int) (n, odd int) {
	for k, v := range m {
		if v > by {
			n++
		} else if k%2 != 0 {
			odd -= 2
			continue
		}
		n += k
	}
	return
}
func Flip(m map[string]int) map[string]int {
	out := make(map[string]int, len(m))
	for k, v := range m {
		out[k] = v * 2
	}
	return out
}
func Best(m map[string]int) int {
	best := -5000
	for _, v := range m {
		if v > best {
			best = v
		}
	}
	return best
}
func Keys(m map[int]string) []int {
	keys := make([]int, 0, len(m))
	for k := range m {
		keys = append(keys, k)
	}
	sort.Ints(keys)
	return keys
}
func Equal(a, b map[string]int) bool {
	if len(a) != len(b) {
		return false
	}
	for k, v := range a {
		if w, ok := b[k]; !ok || w != v {
			return false
		}
	}
	return true
}
func Any(m map[string]int, n int) bool {
	found := false
	for _, v := range m {
		if v == n {
			found = true
			break
		}
	}
	return found
}
func (g graph) Degree() int {
	n := 0
	for _, to := range g.edges {
		for _, t := range to {
			if g.nodes[t] {
				n++
			}
		}
	}
	return n
}
func (g *graph) Mark(b bool) {
	for k := range g.edges {
		g.nodes[k] = b
	}
}
func Union(a, b map[string]struct{}) int {
	all := map[string]struct{}{}
	for k := range a {
		all[k] = struct{}{}
	}
	for k := range b {
		all[k] = struct{}{}
	}
	return len(all)
}
func Lists(m map[int][]int) map[int]int {
	out := map[int]int{}
	for k, xs := range m {
		s := 0
		for _, x := range xs {
			s += x
		}
		out[k] = s
	}
	return out
}
func turned(xs []int, n int) []int { for i, j := 0, n; i < j; i, j = i+1, j-1 { xs[i], xs[j] = xs[j], xs[i] }; return xs }
func Pancake(xs []int) []int { for n := len(xs) - 1; n > 0; n-- { if xs[0] > xs[n] { xs = turned(xs, n) } }; return xs }
func Stooge(xs []int, a, b int) []int { if b-a > 5 || a < 0 || b >= len(xs) || a >= b { return xs }; if xs[a] > xs[b] { xs[a], xs[b] = xs[b], xs[a] }; xs = Stooge(xs, a+1, b); return xs }
func zero(xs []int, k int) int { for i := range xs { if i >= k { xs[i] = 0 } }; return len(xs) }
func Parts(xs []int, n int) int { zero(xs[len(xs)/2:], n); k := zero(xs[:2], 1); return k + xs[0] }
func Halves(xs []int) { if len(xs) < 2 { return }; m := len(xs) / 2; Halves(xs[:m]); Halves(xs[m:]); xs[0], xs[m] = xs[m], xs[0] }
'''

ORDERED = r'''package ordered

func Last(m map[string]int) (l int)       { for _, v := range m { l = v }; return } // that keeps what it is at in l
func Names(m map[string]int) []string     { out := []string{}; for k := range m { out = append(out, k) }; return out } // that puts its keys in a list without sorting it
func Total(m map[string]float64) (t float64) { for _, v := range m { t += v }; return } // that changes f64 with +=
func First(m map[string]int) int          { for _, v := range m { if v > 3 { return v } }; return 0 } // that gives back what it is at
func Which(m map[string]int) string       { b, w := -1, ""; for k, v := range m { if v > b { b, w = v, k } }; return w } // that keeps what it is at in b
func Until(m map[string]int) (n int)      { for _, v := range m { if v == 3 { break }; n++ }; return } // that ends early and changes n
func Risky(m map[string]int) bool         { for _, v := range m { if 10/v == 2 { return true } }; return false } // that may end or fail first
func Mixed(m map[string]int) (n int)      { for _, v := range m { n += v; n *= 2 }; return } // that changes n in two ways
func Reads(m map[string]int) (n, k int)   { for _, v := range m { n += v; k += n }; return } // that reads n, which it changes
func Grow(m map[int]int)                  { for k := range m { m[k+1] = 1 } } // that changes the map
func Marks(m map[int]int) marks           { s := marks{map[int]bool{}}; for k, v := range m { s.on(k); s.off(v) }; return s } // that changes s in two ways
func Fresh(m map[int]int) marks           { s := marks{map[int]bool{}}; for k, v := range m { s.on(k); s.seen[v] = false }; return s } // that changes s in two ways
func More(m map[int]int) marks            { s := marks{map[int]bool{}}; for k := range m { s.on(k); s.on(len(s.seen)) }; return s } // that reads s, which it changes
func Turned(m map[int]int) marks          { s := marks{map[int]bool{}}; for k := range m { s.turn(k) }; return s } // with a call inside

type marks struct{ seen map[int]bool }

func (s *marks) on(k int)   { s.seen[k] = true }
func (s *marks) off(k int)  { s.seen[k] = false }
func (s *marks) turn(k int) { s.seen[k] = !s.seen[k] }
'''

# A package that keeps its fields to itself, orders as values, and variables that nothing changes.
STORE = r'''// Package store keeps what it has to itself.
package store

import "cmp"

type Order[T any] func(x, y T) int

type List[T comparable] struct {
	items []T
}

func New[T comparable](items ...T) *List[T] {
	l := &List[T]{}
	if len(items) > 0 {
		l.Add(items...)
	}
	return l
}

func (l *List[T]) Add(items ...T) {
	n := len(l.items)
	l.grow(len(items))
	for i := range items {
		l.items[n+i] = items[i]
	}
}

func (l *List[T]) grow(n int) {
	room := cap(l.items)
	if len(l.items)+n >= room {
		l.resize(len(l.items)+n, 2*(room+n))
	} else {
		l.items = l.items[:len(l.items)+n]
	}
}

func (l *List[T]) resize(n, room int) {
	items := make([]T, n, room)
	copy(items, l.items)
	l.items = items
}

func (l *List[T]) Size() int { return len(l.items) }

func (l *List[T]) Get(i int) (T, bool) {
	if i < 0 || i >= len(l.items) {
		var none T
		return none, false
	}
	return l.items[i], true
}

type Tree[K comparable] struct {
	root  *Node[K]
	size  int
	order Order[K]
}

type Node[K comparable] struct {
	Key         K
	Left, Right *Node[K]
}

func NewTree() *Tree[int]                               { return &Tree[int]{order: cmp.Compare[int]} }
func NewTreeWith[K comparable](order Order[K]) *Tree[K] { return &Tree[K]{order: order} }

func (t *Tree[K]) Put(key K) bool {
	t.order(key, key)
	if t.root == nil {
		t.root = &Node[K]{Key: key}
		t.size++
		return true
	}
	for n := t.root; ; {
		switch way := t.order(key, n.Key); {
		case way == 0:
			return false
		case way < 0:
			if n.Left == nil {
				n.Left = &Node[K]{Key: key}
				t.size++
				return true
			}
			n = n.Left
		default:
			if n.Right == nil {
				n.Right = &Node[K]{Key: key}
				t.size++
				return true
			}
			n = n.Right
		}
	}
}

func (t *Tree[K]) Has(key K) bool {
	for n := t.root; n != nil; {
		way := t.order(key, n.Key)
		if way == 0 {
			return true
		}
		if way < 0 {
			n = n.Left
		} else {
			n = n.Right
		}
	}
	return false
}

// Chain is a list whose items know the next.
type Couple[A, B any] struct {
	A A
	B B
}

func Coupled[A, B any](a A, b B) Couple[A, B] { return Couple[A, B]{A: a, B: b} }

type Chain[T comparable] struct {
	first, last *link[T]
	size        int
}

type link[T comparable] struct {
	value T
	next  *link[T]
}

func NewChain[T comparable](values ...T) *Chain[T] {
	c := &Chain[T]{}
	c.Append(values...)
	return c
}

func (c *Chain[T]) Append(values ...T) {
	for _, v := range values {
		one := &link[T]{value: v}
		if c.size == 0 {
			c.first, c.last = one, one
		} else {
			c.last.next = one
			c.last = one
		}
		c.size++
	}
}

func (c *Chain[T]) At(i int) (T, bool) {
	for l := c.first; l != nil; l = l.next {
		if i == 0 {
			return l.value, true
		}
		i--
	}
	var none T
	return none, false
}

// Set holds each value once.
type Set[T comparable] struct{ items map[T]struct{} }

var there = struct{}{}

func NewSet[T comparable](values ...T) *Set[T] {
	s := &Set[T]{items: make(map[T]struct{})}
	s.Add(values...)
	return s
}

func (s *Set[T]) Add(values ...T) {
	for _, v := range values {
		s.items[v] = there
	}
}

func (s *Set[T]) Has(v T) bool { _, ok := s.items[v]; return ok }

func (s *Set[T]) Both(other *Set[T]) *Set[T] {
	out := NewSet[T]()
	for v := range s.items {
		if _, ok := other.items[v]; ok {
			out.Add(v)
		}
	}
	return out
}

func (s *Set[T]) Either(other *Set[T]) *Set[T] {
	out := NewSet[T]()
	for v := range s.items {
		out.Add(v)
	}
	for v := range other.items {
		out.Add(v)
	}
	return out
}

// Turn goes over a chain, which stays as it is.
type Turn[T comparable] struct {
	chain *Chain[T]
	at    *link[T]
	begun bool
}

func (c *Chain[T]) Turn() *Turn[T] { return &Turn[T]{chain: c} }

func (t *Turn[T]) Next() bool {
	if t.begun && t.at != nil {
		t.at = t.at.next
	} else if !t.begun {
		t.begun, t.at = true, t.chain.first
	}
	return t.at != nil
}

func (t *Turn[T]) Value() T { return t.at.value }

func (c *Chain[T]) Map(change func(T) T) *Chain[T] {
	out := &Chain[T]{}
	for t := c.Turn(); t.Next(); {
		out.Append(change(t.Value()))
	}
	return out
}
'''
NEAR = r'''package near

import (
	"math"
	"sort"

	"example.com/near/store"
)

type fault struct{ text string }

func (f fault) Error() string { return f.text }

var (
	ErrEmpty = fault{"nothing there"}
	errOther = ErrEmpty
	weights  = [3]float64{0.25, 0.5, 0.25}
	names    = map[string]int{"one": 1, "two": 2, "three": 3}
	steps    = []int{1, 10, 100}
	most     = 7
)

func Named(s string) int { return len(s)*names["two"] + names[s] + most }

func Weighed(xs [3]float64) (out [3]float64) {
	for i, w := range weights {
		out[i] = xs[i] * w
	}
	xs[0] = 0
	return out
}

func Stepped(n int) int {
	total := 0
	for _, s := range steps {
		total += n / s
	}
	return total + steps[1]
}

func Mean(xs []float64) (float64, error) {
	if len(xs) == 0 {
		return math.NaN(), ErrEmpty
	}
	total := 0.0
	for _, x := range xs {
		total += x
	}
	return total / float64(len(xs)), nil
}

func Middle(xs []float64) (float64, error) {
	if len(xs) == 1 {
		return math.NaN(), errOther
	}
	return Mean(xs)
}

func Spread(xs []float64) float64 {
	m, _ := Middle(xs)
	return math.Sin(m) + math.Atan2(m, 2) + math.Erf(m/100) + math.Tanh(m/10)
}

func Sorted(xs []float64) []float64 {
	out := append([]float64(nil), xs...)
	sort.Float64s(out)
	return out
}

func Keep(n int, test func(int) bool) int {
	total := 0
	for i := 0; i < n%40; i++ {
		if test(i) {
			total += i
		}
	}
	return total
}

func Joined(a, b int, join func(a, b int) int) int { return join(join(a, b), b) }

// Climb leaves its loop for one of two ends.
func Climb(n int) int {
	at := 0
	for i := 1; i < 60; i++ {
		at += i
		if at > n {
			goto over
		}
		if at == n {
			goto there
		}
	}

over:
	at = -at
	return at

there:
	at *= 10
	return at
}

func corners(n int) (int, int) { return n / 2, n % 7 }
func add(a, b int) int        { return a - b*2 }
func Added(n int) int         { return add(corners(n)) }

// Pair holds what can be anything, here an int.
type Pair struct{ left, right any }

func (p Pair) Same() bool          { return p.left == p.right }
func (p *Pair) Turn()              { p.left, p.right = p.right, p.left }
func (p Pair) Sum() int            { return p.left.(int) + 2*p.right.(int) }
func Pick(all []interface{}, i int) any { return all[i] }

// Queue holds a list of another package, which may not be there.
type Queue struct {
	list *store.List[int]
	tree store.Tree[int]
}

func NewQueue() *Queue              { return &Queue{list: store.New[int](), tree: *store.NewTree()} }
func (q *Queue) Enter(x int)        { q.list.Add(x) }
func (q *Queue) EnterAll(xs ...int) { q.list.Add(xs...) }
func (q *Queue) Mark(x int) bool    { return q.tree.Put(x) }
func (q *Queue) Marked(x int) bool  { return q.tree.Has(x) }
func (q *Queue) Peek() (int, bool)  { return q.list.Get(0) }
func (q *Queue) Each() *Walk        { return &Walk{list: q.list, at: -1} }
func (q *Queue) Total() (total int) {
	for w := q.Each(); w.Next(); {
		total += w.Value()
	}
	return total
}

// Kept holds numbers in the order in which they came first.
type Kept struct {
	seen  map[int]int
	order *store.Chain[int]
}

func (k *Kept) Put(key, value int) {
	if _, there := k.seen[key]; !there {
		k.order.Append(key)
	}
	k.seen[key] = value
}

func (k *Kept) PutAll(keys ...int) {
	for i, key := range keys {
		k.Put(key, i)
	}
}

func (k *Kept) First() (int, bool) { return k.order.At(0) }

func Common(a, b []int, x int) (bool, bool) {
	s, t := store.NewSet(a...), store.NewSet(b...)
	return s.Both(t).Has(x), s.Either(t).Has(x)
}

func Shifted(xs []int, by, i int) (int, bool) {
	c := store.NewChain(xs...)
	out := &store.Chain[int]{}
	for t := c.Turn(); t.Next(); {
		out.Append(t.Value() + by)
	}
	return out.At(i)
}

// Walk goes over a list that it doesn't change.
type Walk struct {
	list *store.List[int]
	at   int
}

func (w *Walk) Next() bool {
	if w.at < w.list.Size() {
		w.at++
	}
	return w.at >= 0 && w.at < w.list.Size()
}

func (w *Walk) Value() int {
	x, _ := w.list.Get(w.at)
	return x
}
'''

READ = r'''package read

import (
	"encoding/json"
	"errors"
	"strings"
)

type fault struct{ text string }

func (f fault) Error() string { return f.text }

type Stack struct{ items []int }

func (s *Stack) Fill(data []byte) error {
	var xs []int
	err := json.Unmarshal(data, &xs)
	if err == nil {
		s.items = nil
		for _, x := range xs {
			s.items = append(s.items, x)
		}
	}
	return err
}

func (s *Stack) FillAll(data []byte) error { return s.Fill(data) }

// Known gives what is there beside an error too.
func Known(data []byte) ([]int, bool) {
	var xs []int
	if err := json.Unmarshal(data, &xs); err != nil {
		return xs, false
	}
	return append(xs, 1), true
}

func odd(n int) error {
	if n%2 == 0 {
		return errors.New("even")
	}
	return nil
}
func Even(n int) bool { return odd(n) != nil }
func Fine(n int) bool { return odd(n/3) == nil }
func (s *Stack) Size() int    { return len(s.items) }
func (s *Stack) Cut(i int)    { s.items = s.items[:i] }
func (s *Stack) DropLast()    { s.Cut(s.Size() - 1) }
func (s *Stack) Add(x int) int { s.items = append(s.items, x); return x }
func Made(x int) int          { return new(Stack).Add(x) }

func Places(xs []int) ([]byte, error) {
	m := make(map[int]int)
	for i, x := range xs {
		m[x] = i
	}
	return json.Marshal(&m)
}

func Assign(all []map[int]int) map[int]int {
	out := map[int]int{}
	for i := range all {
		for k, v := range all[i] {
			out[k] = v
		}
	}
	return out
}

// Tagged and Sized are only looked into with the text and the length that they ask for.
func Tagged(s string) bool { return strings.HasPrefix(s, "urn:") }
func Sized(data []byte) (int, error) {
	if len(data) != 16 {
		return 0, errors.New("size")
	}
	return int(data[3]), nil
}
func Told(xs []string, n int) (int, error) {
	if n > 3 {
		return 0, fault{xs[n-4]}
	}
	return len(xs), nil
}
'''

BYTES = r'''package signs

import (
	"cmp"
	"errors"
	"math/bits"
	"unicode"
	"unicode/utf8"
)

var kinds = [8]int{2: 7, 1, 6: 9}

func Kind(i int) int              { more := [4]int{3: 1}; return kinds[i&7] + more[i&3] }
func Same(a, b []byte) bool       { return string(a) == string(b) }
func Other(a []byte) bool         { return string(a) != string(a[:len(a)/2]) }
func Under(a, b int) bool         { return cmp.Less(a, b) }
func First(b []byte) (rune, int)  { return utf8.DecodeRune(b) }
func Last(b []byte) (rune, int)   { return utf8.DecodeLastRune(b) }
func Rune(c rune) bool            { return utf8.ValidRune(c) }
func Kept(xs []int, i int) []int  { return append(xs[:i:i], 5) }

func Put(to []byte, s string) (int, byte) {
	n := copy(to[1:], s)
	n += copy(to, "ab")
	return n, to[0]
}

func Magic(b []byte) bool         { return len(b) >= 2 && string(b[:2]) == "ab" }
func Wide(a, b uint) (uint, uint) { return bits.Mul(a*a, b*b) }
func Add(b []byte, c rune) []byte { return utf8.AppendRune(append([]byte{}, b...), c) }

func where(s []rune, test func(rune) bool) int {
	for i, c := range s {
		if test(c) {
			return i
		}
	}
	return -1
}
func Blank(s string) int        { return where([]rune(s), unicode.IsSpace) }
func At(s string) int           { return where([]rune(s), func(x rune) bool { return x == 'a' || x > 200 }) }

const mark = "ok:"

func Read(b []byte) (int, error) {
	if string(b[:min(len(b), len(mark))]) != mark {
		return 0, errors.New("mark")
	}
	if len(b) != len(mark)+4 {
		return 0, errors.New("size")
	}
	return int(b[3]) + int(b[6]), nil
}

// All gives those characters that the test takes, changed.
func All(s string, test func(rune) bool, change func(rune) rune) string {
	out := []rune{}
	for _, c := range s {
		if test(c) {
			out = append(out, change(c))
		}
	}
	return string(out)
}

// Woven takes one letter of a and one of b in turn: that is hardly ever so by chance.
func Woven(a, b, c string) bool {
	if len(a) != len(b) || len(a) == 0 || len(c) != 2*len(a) {
		return false
	}
	for i := range a {
		if c[2*i] != a[i] || c[2*i+1] != b[i] {
			return false
		}
	}
	return true
}
'''

JUMPS = r'''package jumps

import (
	"strconv"
	"unicode/utf8"
)

type code int

const (
	_ code = iota
	short
	odd
)

func (c code) Error() string { return "code " + strconv.Itoa(int(c)) }

func Cut(s string, i int) (int, int, []rune) {
	c, size := utf8.DecodeRuneInString(s[i:])
	total := 0
	for at, r := range s[i:] {
		total += at * int(r)
	}
	return int(c), size + total + utf8.RuneCountInString(s[i:]), []rune(s[i:])
}

func Bytes(b, to []byte, s string, i int) (n int, at int) {
	n = copy(to, s[i:])
	for range string(b) {
		n++
	}
	for _, c := range string(b) {
		at = at*3 + int(c)
	}
	return n + utf8.RuneCount(b), at
}

func search(n int, f func(int) bool) int {
	i, j := 0, n
	for i < j {
		h := (i + j) / 2
		if !f(h) {
			i = h + 1
		} else {
			j = h
		}
	}
	return i
}
func Place(xs []int, x int) int { return search(len(xs), func(i int) bool { return xs[i] >= x }) }

func double(x int) int { return 2 * x }
func each(xs []int, f func(int) int, g func(x, i int) int) (out []int) {
	for i, x := range xs {
		out = append(out, g(f(x), i))
	}
	return out
}
func Changed(xs []int, by int) []int {
	return each(xs, double, func(x, i int) int {
		if i == 0 {
			return by
		}
		return x + by*len(xs)
	})
}

// Nothing sets this one, and the two names are one in Blood.
var limit int

func Sum(xs []int) int { return sum(xs) + limit }
func sum(xs []int) (t int) {
	for _, x := range xs {
		t += x
	}
	return t
}

func cut(s string, at int) (string, int, error) {
	if at < 0 || at > 5 {
		return "", 0, odd
	}
	return s, at * 2, nil
}
func Kept(s string, n int) (string, int, bool) {
	t, twice, err := cut(s, n)
	twice++
	if twice > 6 {
		_, _, err = cut(s, twice)
	}
	return t, twice, err == nil
}

type page struct{ lines []string }

func (p *page) Write(line string) (int, error) {
	if len(line) > 6 {
		p.lines = append(p.lines, "")
		return 0, odd
	}
	p.lines = append(p.lines, line)
	return len(line), nil
}
func room(n int) []string { return make([]string, n) }
func (p *page) grow(n int) {
	lines := room(2*cap(p.lines) + n)[:len(p.lines)]
	copy(lines, p.lines)
	p.lines = lines
}
func (p *page) Grow(n int) {
	if n < 0 {
		panic("negative")
	}
	if cap(p.lines)-len(p.lines) < n {
		p.grow(n)
	}
}
func Pages(xs []string) []string {
	var p page
	p.Grow(len(xs))
	for _, x := range xs {
		p.Write(x)
	}
	return p.lines
}

func Leaving(n int) int {
	for i := 0; i < 3; i++ {
		switch n {
		case 1:
			break
		}
		n++
	}
	return n
}
func Labelled(n int) int {
outer:
	for i := 0; i < n; i++ {
		for {
			continue outer
		}
	}
	return n
}
func Falling(n int) int {
	switch n {
	case 1:
		n++
		fallthrough
	default:
		n++
	}
	return n
}

// Where is called with texts and with bytes.
func where[T string | []byte](s T, c byte) int {
	for i := 0; i < len(s); i++ {
		if s[i] == c {
			return i
		}
	}
	return -1
}
func twice[T string | []byte](s T, c byte) int { return where(s, c) + where(s[len(s)/2:], c) }
func InText(s string) int                      { return twice(s, 'a') }
func InBytes(b []byte) int                     { return twice(b, 7) }

func Stripped(s string, low byte) string {
	for len(s) > 0 && s[0] >= low {
		s = s[1:]
	}
	for len(s) > 0 && s[len(s)-1] >= low {
		s = s[:len(s)-1]
	}
	return s
}

// lazy copies the text only when something else is put in: until then its list is nil.
type lazy struct {
	text string
	buf  []byte
	size int
}

func (l *lazy) put(c byte) {
	if l.buf == nil {
		if l.size < len(l.text) && l.text[l.size] == c {
			l.size++
			return
		}
		l.buf = make([]byte, len(l.text)+1)
		copy(l.buf, l.text[:l.size])
	}
	l.buf[l.size] = c
	l.size++
}
func Swapped(s string, a, b byte) (string, bool) {
	l := lazy{text: s}
	for i := range len(s) {
		if s[i] == a%128 {
			l.put(b % 128)
		} else {
			l.put(s[i])
		}
	}
	if l.buf == nil {
		return s, false
	}
	return string(l.buf[:l.size]), true
}

func at(s string, c byte) int {
	for i := range len(s) {
		if s[i] == c {
			return i
		}
	}
	return -1
}
func starts(s, with string) bool { return len(s) >= len(with) && s[:len(with)] == with }
func ends(s, with string) bool   { return starts(s[max(0, len(s)-len(with)):], with) }

// After works on parts that begin inside a character.
func After(s string, i int, c byte) (int, bool, bool) {
	return at(s[i:], c), starts(s[i:], s[i+1:]), ends(s, s[i:])
}

func Even(xs []int) (int, error) {
	if len(xs) == 0 {
		return 0, short
	}
	if xs[0]%2 != 0 {
		return 0, odd
	}
	return xs[0] / 2, nil
}

// Pairs counts rows whose numbers are all below n, up to one that has a 0.
func Pairs(rows [][]int, n int) (count, seen int) {
rows:
	for i, row := range rows {
		for _, x := range row {
			switch {
			case x >= n:
				continue rows
			case x == 0:
				break rows
			}
			seen += i
		}
		count++
	}
	return count, seen
}

func Class(n int) (out int) {
	for i := 0; i < 3; i++ {
		switch n & 7 {
		case 0, 1:
			out += 1
			fallthrough
		case 2:
			if i == 1 {
				break
			}
			out += 10
			if i == 2 {
				continue
			}
			out += 5
		case 3:
			out += 100
		default:
			if n < 0 {
				return -1
			}
			out--
		}
		out *= 2
	}
	return out
}

// Find looks for the last letter first, and gives up after three that nearly fit.
func Find(s, of string) int {
	if len(of) == 0 {
		return 0
	}
	last, fails := len(of)-1, 0
	i := last
	for i < len(s) {
		for j := 0; j < len(of); j++ {
			if s[i-j] != of[last-j] {
				goto next
			}
		}
		return i - last
	next:
		fails++
		i++
		if fails > 3 {
			goto slow
		}
	}
	return -1

slow:
	for ; i < len(s); i++ {
		if s[i-last:i+1] == of {
			return i - last
		}
	}
	return -1
}

type limits struct{ low, high int }

var known = [3]limits{{0, 9}, {10, 99}, {100, 999}}

func Digits(n int) int {
	for i, l := range known {
		if n >= l.low && n <= l.high {
			return i + 1
		}
	}
	return 0
}

func Runs(xs []int) int {
	type run struct{ from, to int }
	runs := []run{}
	for i, x := range xs {
		if i > 0 && xs[i-1] == x {
			runs[len(runs)-1].to = i
			continue
		}
		runs = append(runs, run{i, i})
	}
	longest := 0
	for _, r := range runs {
		longest = max(longest, r.to-r.from+1)
	}
	return longest
}

func joined(to []int, xs []int) []int { return append(to, xs...) }
func Again(xs []int) []int            { return joined(nil, xs) }
'''

ERRORS = r'''package which

import (
	"errors"
	"fmt"
	"strconv"
)

type code int

const (
	ErrShort code = iota + 1
	ErrLong
)

func (c code) Error() string { return "code " + strconv.Itoa(int(c)) }

var (
	ErrOdd  = errors.New("odd")
	errSame = ErrOdd
	ErrNone = errors.New("none")
)

type Fault struct {
	Text string
	Err  error
}

func (f *Fault) Error() string { return f.Text + ": " + f.Err.Error() }

// Read gives a number beside some errors.
func Read(xs []int, n int) (int, error) {
	switch {
	case len(xs) == 0:
		return 0, ErrShort
	case len(xs) > 6:
		return len(xs), ErrLong
	case n%2 != 0:
		return n, errSame
	case n < 0:
		return -1, fmt.Errorf("%d is below 0", n)
	}
	return xs[0], nil
}

func Most(xs []int, n int) (int, error) {
	x, err := Read(xs, n)
	if err != nil && err != ErrLong {
		return 0, err
	}
	if err == ErrLong {
		x *= 2
	}
	return x + 1, nil
}

func Kind(xs []int, n int) string {
	_, err := Read(xs, n)
	switch err {
	case nil:
		return "fine"
	case ErrShort, ErrLong:
		return "length"
	case ErrOdd:
		return "odd"
	}
	return "other"
}

func wrapped(what string, n int, err error) error {
	switch err {
	case ErrShort:
		return short(what)
	case ErrNone:
		return nil
	}
	return err
}
func short(what string) *Fault { return &Fault{what + strconv.Itoa(len(what)), ErrShort} }

func Both(xs []int, n int) (int, error) {
	x, err := Read(xs, n)
	if err != nil {
		return x, wrapped("both", n, err)
	}
	return x, nil
}

func Last(xs []int, n int) (int, bool) {
	var last error
	total := 0
	for i := range n % 5 {
		x, err := Read(xs, n+i)
		if errors.Is(err, ErrOdd) {
			total += x
			continue
		}
		last = err
	}
	return total, last == ErrShort
}
func Text(s string) (n int, ok bool) {
	n, err := strconv.Atoi(s)
	return n, err != ErrNone && err == nil
}
'''

TABLES = r'''package tables

import "unsafe"

type info struct {
	bits uint
	bias int
}

var (
	small = info{23, -127}
	large = info{52, -1023}
	table = []uint16{3, 8, 9, 40, 1000}
)

func size(x int, of *info) int {
	if of == &small {
		return x
	}
	return x<<(of.bits&7) + of.bias
}
func Size(x int, b bool) int {
	if b {
		return size(x, &small)
	}
	return size(x, &large)
}

// Split gives parts of one list, which nothing writes into.
func Split(xs []int, by int) [][]int {
	count := 1
	for _, x := range xs {
		if x == by {
			count++
		}
	}
	out := make([][]int, count)
	at := 0
	for i := 0; i < len(xs); {
		if xs[i] == by {
			out[at] = xs[:i:i]
			at++
			xs = xs[i+1:]
			i = 0
			continue
		}
		i++
	}
	out[at] = xs
	return out[:at+1]
}
func Replaced(xs []int, n int) (t int) {
	a := [][]int{xs, {1, 2}, {3}}
	for _, row := range a {
		a[1] = []int{n, n, n}
		a[0] = nil
		if len(row) > 0 {
			t = t*3 + row[0] + len(row)
		}
	}
	return t
}
func Lines(b []byte) [][]byte {
	out := [][]byte{}
	from := 0
	for i, c := range b {
		if c%16 == 0 {
			out = append(out, b[from:i])
			from = i + 1
		}
	}
	return append(out, b[from:])
}

func Printed(x float64, how byte, size int) string {
	switch size {
	case 32, 64:
		if how == 'f' {
			return "f"
		}
		return "other"
	}
	panic("size")
}

type digits struct {
	d [20]byte
	n int
}

func (a *digits) set(x int) {
	for x > 0 {
		a.d[a.n] = byte(x % 10)
		a.n++
		x /= 10
	}
}
func Digits(x int) (int, int) {
	a, b := new(digits), digits{n: 2}
	a.set(x)
	b.set(x)
	return a.n + int(a.d[0]), int(b.d[2]) + len(b.d)
}

type steps uint64

func one[T ~int | ~uint64](b bool) T {
	if b {
		return 1
	}
	return 0
}
func (s steps) half() steps { return s/2 | one[steps](s%2 != 0) }
func Half(x uint64) uint64  { return uint64(steps(x).half()) + uint64(one[int](x > 5)) }

func Wide[F float32 | float64](m int) int { return m * int(unsafe.Sizeof(F(0))) }
func Eight(m int) int {
	type F = float64
	return Wide[F](m) + Wide[float32](m)
}
func find[S ~[]E, E ~uint16 | ~uint32](s S, v E) (int, bool) {
	for i := range s {
		if s[i] >= v {
			return i, s[i] == v
		}
	}
	return len(s), false
}
func Known(x int) (int, bool) {
	v, all := uint16(x&1023), table
	i, ok := find(all, v)
	return i + len(all), ok
}
'''

TORN = r'''package torn

func Torn(n int) int  { xs := []int{1, 2, 3, 4}; a := make([][]int, 2); a[0] = xs[:2]; xs[0] = n; return a[0][0] } // slices that share memory and change: xs, a
func Inner(n int) int { xs := []int{1, 2, 3, 4}; a := make([][]int, 2); a[0] = xs[:2]; a[0][0] = n; return xs[0] } // slices that share memory and change: a, xs
func Twice(n int) int { xs := []int{1, 2, 3, 4}; a := make([][]int, 2); a[0], a[1] = xs[:3], xs[1:]; a[1][0] = n; return a[0][1] } // slices that share memory and change: a, xs
'''

UNNIL = r'''package unnil

type box struct{ xs []int }

func Boxed(xs []int) *box { return &box{xs} }
func Empty(b box) bool    { return b.xs == nil }
'''

UNERRORS = r'''package unwhich

import (
	"errors"
	"fmt"
)

type fault struct{ text string }

func (f fault) Error() string { return f.text }

var ErrA = fault{"a"}
var ErrB = errors.New("b")

func give(n int) error { if n > 3 { return fault{"a"} }; return nil }
func wrap(n int) error { if n > 3 { return fmt.Errorf("more: %w", ErrB) }; return nil }
func fresh(n int) error { return errors.New("x") }
func Alike(n int) bool { return give(n) == ErrA } // an error whose origin isn't known
func Inside(n int) bool { return errors.Is(wrap(n), ErrB) } // an error whose origin isn't known
func Two(n int) bool { a, b := fresh(n), fresh(n); return a == b } // a comparison of two errors that are made somewhere
'''

UNREAD = r'''package unread

import "encoding/json"

type box struct{ xs []int }

func Again(data []byte, xs []int) []int { _ = xs; err := json.Unmarshal(data, &xs); if err != nil { return nil }; return xs } // JSON that is read into a list that may hold something
func Boxed(data []byte, b box) int { err := json.Unmarshal(data, &b.xs); if err != nil { return 0 }; return len(b.xs) } // JSON that is read into this
func Pairs(data []byte) int { var m map[string]int; err := json.Unmarshal(data, &m); if err != nil { return 0 }; return len(m) } // JSON that is read into a value of type map[string]int
func Twice(data []byte) int { var xs []int; for i := 0; i < 2; i++ { err := json.Unmarshal(data, &xs); if err != nil { return 0 } }; return len(xs) } // JSON that is read into a list that may hold something
'''

LEFT = r'''package left

import "example.com/left/sub"

type tree struct{ left func() }
type list[T interface{ Name() string }] struct{ xs []T }

func (t *tree) Depth() int { return 1 } // uses tree, whose field left has an unsupported type
func (l list[T]) Len() int { return len(l.xs) } // is a method of the generic type list
func Foreign(s sub.Hidden) int { return s.A() } // uses Hidden, whose field a has an unsupported type
func Many(xs ...int) int { xs[0] = 1; return 1 } // changes its argument xs
'''


def run(*args):
    return subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True)


@unittest.skipUnless(shutil.which("go"), "needs go")
class DraftGo(unittest.TestCase):
    def draft(self, name, source, *options, go="1.22"):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = pathlib.Path(folder.name)
        (root / "go.mod").write_text(f"module example.com/{name}\n\ngo {go}\n")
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
        names = re.findall(r"^func (?:\(.*?\) )?([A-Z]\w*)", OPEN, re.M)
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

    def test_methods_and_structs(self):
        port, out = self.draft("kit", METHODS, "--seed", 5)
        for of, name in re.findall(r"^func (?:\(\w+ \*?(\w+)\) )?(\w+)", METHODS, re.M):
            with self.subTest(name):
                self.assertRegex(out, rf"█ kit\.{of + '_' if of else ''}{name} +drafted, \d+ inputs")
        done = run("check", port, "--all", "--seed", 6)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        text = (port / "src/kit.blood").read_text()
        for line in ["pub fn stack_push(this: Vec<i64>, x: i64) -> Vec<i64>", "pub fn stack_pop(this: Vec<i64>) -> (i64, Vec<i64>)",
                     "pub fn box_twice(this: Box_) -> Box_", "pub fn box_same(this: Box_) -> Option<Box_>", "kit.stack_push_in_place(mut this, a)?"]:
            self.assertIn(line, text)
        done = run("bench", port)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_methods_of_generic_types(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "go.mod").write_text("module example.com/pile\n\ngo 1.22\n")
            (root / "pile").mkdir()
            (root / "rules").mkdir()
            (root / "pile/pile.go").write_text(GENERIC)
            # Outside of what is ported, but still read for its types.
            (root / "rules/rules.go").write_text("package rules\n\ntype Ordered interface{ ~int | ~string }\ntype Hold struct{ N int }\n")
            port = root / "port"
            self.assertEqual(run("prime", root / "pile", port).returncode, 0)
            out = run("draft", port, "--seed", 5).stdout
            self.assertIn("10 of 10 unwritten functions drafted", out)
            self.assertIn("pub fn list_add(this: List, x: i64) -> List", (port / "src/pile.blood").read_text())
            self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)

    def test_lists_and_trees(self):
        port, out = self.draft("tree", TREES, "--seed", 5)
        for of, name in re.findall(r"^func (?:\(\w+ \*?(\w+)\) )?(\w+)", TREES, re.M):
            with self.subTest(name):
                self.assertRegex(out, rf"█ tree\.{of + '_' if of else ''}{name} +drafted, \d+ inputs")
        self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)
        text = (port / "src/tree.blood").read_text()
        self.assertIn("pub fn insert(n: Option<Box<Node>>, v: i64) -> (Option<Box<Node>>, Option<Box<Node>>)", text)
        self.assertIn("tree.insert_linked(heap.tree_node[n - 1].left, v, mut heap)?", text)
        done = run("bench", port)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_slices_shared_in_lists_are_refused(self):
        _, out = self.draft("knots", KNOTS)
        for name, why in re.findall(r"^func ([A-Z]\w*)\(.*// (.+)$", KNOTS, re.M):
            with self.subTest(name):
                self.assertRegex(out, rf"░ knots\.{name} +can't translate {re.escape(why)}")

    def drafts_all(self, name, source, go="1.23"):
        port, out = self.draft(name, source, "--seed", 5, go=go)
        for of, function in re.findall(r"^func (?:\(\w+ \*?(\w+)\) )?(\w+)", source, re.M):
            with self.subTest(function):
                self.assertRegex(out, rf"█ {name}\.{of + '_' if of else ''}{function}(Inner)? +drafted, \d+ inputs")
        self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)
        return port

    def refuses_all(self, name, source):
        _, out = self.draft(name, source)
        for function, why in re.findall(r"^func ([A-Z]\w*)\(.*// (.+)$", source, re.M):
            with self.subTest(function):
                self.assertRegex(out, rf"░ {name}\.{function} +can't translate (a loop over a map )?{re.escape(why)}")

    def test_library_and_functions_inside(self):
        port = self.drafts_all("shelf", LIBRARY)
        # The tables of characters come along only for those that need them.
        self.assertTrue((port / "src/runes.blood").exists())
        self.refuses_all("held", HELD)

    def test_what_was_worked_out_before(self):
        self.drafts_all("worked", WORKED)

    def test_what_may_be_nil_and_json(self):
        self.drafts_all("wide", WIDE)

    def test_errors_and_json_that_is_read(self):
        self.drafts_all("read", READ)
        self.refuses_all("unread", UNREAD)

    def test_jumps_and_what_only_bodies_have(self):
        self.drafts_all("jumps", JUMPS)

    def test_tables_and_types_that_are_named(self):
        self.drafts_all("tables", TABLES)
        self.refuses_all("torn", TORN)

    def test_which_error_it_is(self):
        # Those that get an error, or give one of their own type, are only part of the others.
        source = re.sub(r"(?m)^func (\(f \*Fault\) Error|wrapped|short)\(", r"func  \1(", ERRORS)
        self.drafts_all("which", source)
        self.refuses_all("unwhich", UNERRORS)
        _, out = self.draft("unnil", UNNIL)
        self.assertRegex(out, r"░ unnil\.Empty +can't translate a comparison with nil")
        self.assertRegex(out, r"█ unnil\.Boxed +drafted")

    def test_bytes_and_characters(self):
        self.drafts_all("signs", BYTES)

    def test_a_function_that_the_adapter_fails_on(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "bad").mkdir()
            (root / "bad/go.mod").write_text("module example.com/bad\n\ngo 1.22\n")
            (root / "bad/bad.go").write_text("package bad\n\nfunc Fine(x int) int { return x + 1 }\nfunc Trap(x int) int { return x + 2 }\nfunc Calls(x int) int { return Trap(x) }\n")
            # An adapter with a mistake: one that stops at the body, and one that stops before it.
            for place, command in (("func (m *maker) body(d *ast.FuncDecl) (made Node, problem string) {", "trees"),
                                   ("func (p *project) look(c *checker, k *pkg, f *ast.File, d *ast.FuncDecl, gives map[*ast.FuncDecl]lead) *effects {", "facts")):
                files = []
                for at in sorted((ROOT / "adapters/go").glob("*.go")):
                    files.append(root / at.name)
                    files[-1].write_text(at.read_text().replace(place, place + '\nif d.Name.Name == "Trap" { panic("a mistake") }\n'))
                done = subprocess.run(["go", "run", *files, command, root / "bad"], capture_output=True, text=True)
                self.assertEqual(done.returncode, 0, done.stderr)
                if command == "trees":
                    found = {r["key"]: r["problem"] for r in map(json.loads, done.stdout.splitlines())}
                    self.assertEqual(found, {"bad.Fine": "", "bad.Trap": "it: the adapter failed on it: a mistake", "bad.Calls": ""})
                else:
                    found = {f["name"]: f["trouble"] for f in json.loads(done.stdout)["functions"]}
                    self.assertEqual(found, {"Fine": "", "Trap": "the adapter failed on it: a mistake", "Calls": ""})

    def test_parts_that_change(self):
        self.drafts_all("parts", PARTS)

    def test_loops_over_maps(self):
        port = self.drafts_all("bag", MAPS)
        self.assertFalse((port / "src/runes.blood").exists())
        self.refuses_all("ordered", ORDERED)

    def test_what_shares_memory_is_refused(self):
        _, out = self.draft("shaky", SHAKY)
        for name, why in re.findall(r"^func ([A-Z]\w*)\(.*// (.+)$", SHAKY, re.M):
            with self.subTest(name):
                self.assertRegex(out, rf"░ shaky\.{name} +can't translate {re.escape(why)}")

    def test_two_packages(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "go.mod").write_text("module example.com/near\n\ngo 1.23\n")
            (root / "near.go").write_text(NEAR)
            (root / "store").mkdir()
            (root / "store/store.go").write_text(STORE)
            port = root / "port"
            self.assertRegex(run("scan", root).stdout, r"(\d+) of \1 functions can be painted")
            self.assertEqual(run("prime", root, port).returncode, 0)
            out = run("draft", port, "--seed", 5).stdout
            self.assertRegex(out, r"(\d+) of \1 unwritten functions drafted and matching the original", out)
            self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)
            # What Go's math works out itself comes along only for those that need it.
            self.assertTrue((port / "src/gomath.blood").exists())

    def test_structs_without_a_kind_are_left_out(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "go.mod").write_text("module example.com/left\n\ngo 1.22\n")
            (root / "left.go").write_text(LEFT)
            (root / "sub").mkdir()
            (root / "sub/sub.go").write_text("package sub\n\ntype Secret struct{ a int }\n\nfunc (s Secret) A() int { return s.a }\n\ntype Hidden struct{ a chan int }\n\nfunc (s Hidden) A() int { return 1 }\n")
            out = run("scan", root).stdout
            for of, name, why in re.findall(r"^func (?:\(\w+ \*?(\w+)(?:\[T\])?\) )?(\w+)\(.*// (.+)$", LEFT, re.M):
                self.assertIn(f"left.{of + '_' if of else ''}{name}: {why}", out)
            self.assertIn("░ sub.Secret_A(sub.Secret) -> i64", out)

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
