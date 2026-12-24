package main

import (
	"bytes"
	"cmp"
	"crypto/sha256"
	"encoding/hex"
	"path"
	"slices"
	"strings"
	"unicode"
	"unicode/utf8"
)

func tunedHex(b []byte) string {
	s := sha256.Sum256(b)
	return hex.EncodeToString(s[:])
}

func pushContext(out []byte, line string) []byte {
	any, from := false, 0
	push := func(to int) {
		if to > from {
			if !any {
				out = append(out, ' ')
			}
			any = true
			out = append(out, line[from:to]...)
		}
	}
	for i, r := range line {
		if unicode.IsSpace(r) {
			push(i)
			from = i + utf8.RuneLen(r)
		}
	}
	push(len(line))
	if any {
		out = append(out, '\n')
	}
	return out
}

func tunedDiff(diff string) string {
	var sums []string
	var file []byte
	open := false
	for start := 0; start <= len(diff); {
		end := strings.IndexByte(diff[start:], '\n')
		if end < 0 {
			end = len(diff)
		} else {
			end += start
		}
		next := end + 1
		for end > start && diff[end-1] == '\r' {
			end--
		}
		line := diff[start:end]
		start = next
		if strings.HasPrefix(line, "diff --git ") {
			if open {
				sums = append(sums, tunedHex(file))
			}
			file, open = file[:0], true
		}
		if !open || line == "" {
			continue
		}
		switch {
		case strings.HasPrefix(line, "index "), strings.HasPrefix(line, "@@"):
		case strings.HasPrefix(line, "+++ "), strings.HasPrefix(line, "--- "):
			file = append(append(file, line...), '\n')
		case line[0] == '+', line[0] == '-':
			file = append(append(file, strings.TrimRightFunc(line, unicode.IsSpace)...), '\n')
		case line[0] == ' ':
			file = pushContext(file, line)
		default:
			file = append(append(file, line...), '\n')
		}
	}
	if !open {
		return ""
	}
	sums = append(sums, tunedHex(file))
	slices.Sort(sums)
	var all bytes.Buffer
	for i, s := range sums {
		if i > 0 {
			all.WriteByte('\n')
		}
		all.WriteString(s)
	}
	return tunedHex(all.Bytes())
}

type point struct{ x, y float64 }

func tunedGrid(s set) []float64 {
	pts := make([]point, len(s.x))
	for i := range pts {
		pts[i] = point{s.x[i], s.y[i]}
	}
	slices.SortStableFunc(pts, func(a, b point) int {
		if c := cmp.Compare(a.x, b.x); c != 0 {
			return c
		}
		return cmp.Compare(a.y, b.y)
	})
	type block struct {
		v, w float64
		n    int
	}
	var xs, ys []float64
	var stack []block
	for i := 0; i < len(pts); {
		j, sum := i, 0.0
		for j < len(pts) && pts[j].x == pts[i].x {
			sum += pts[j].y
			j++
		}
		n := float64(j - i)
		xs = append(xs, pts[i].x)
		top := block{sum / n, n, 1}
		for len(stack) > 0 && stack[len(stack)-1].v > top.v {
			a := stack[len(stack)-1]
			stack = stack[:len(stack)-1]
			w := a.w + top.w
			top = block{(a.v*a.w + top.v*top.w) / w, w, a.n + top.n}
		}
		stack = append(stack, top)
		i = j
	}
	for _, b := range stack {
		v := min(1, max(0, b.v))
		for k := 0; k < b.n; k++ {
			ys = append(ys, v)
		}
	}
	out := make([]float64, 0, 101)
	for k := 0; k < 101; k++ {
		g := float64(k) * 0.01
		if k == 100 {
			g = 1
		}
		out = append(out, IsotonicPredict(xs, ys, g))
	}
	return out
}

func tunedCompile(pattern string) string {
	p := strings.TrimPrefix(strings.TrimPrefix(strings.TrimSpace(pattern), "./"), "/")
	if strings.HasSuffix(p, "/") {
		p += "**"
	}
	if !strings.Contains(p, "/") {
		p = "**/" + p
	}
	return p
}

func globMatch(p string, i int, f string, j int) bool {
	for i < len(p) {
		c := p[i]
		if c == '*' && i+1 < len(p) && p[i+1] == '*' {
			if i+2 < len(p) && p[i+2] == '/' {
				if globMatch(p, i+3, f, j) {
					return true
				}
				for k := j; k < len(f); k++ {
					if f[k] == '/' && globMatch(p, i+3, f, k+1) {
						return true
					}
				}
				return false
			}
			if i+2 == len(p) {
				return true
			}
			for k := j; k <= len(f); k++ {
				if globMatch(p, i+2, f, k) {
					return true
				}
			}
			return false
		}
		if c == '*' {
			for k := j; ; k++ {
				if globMatch(p, i+1, f, k) {
					return true
				}
				if k == len(f) || f[k] == '/' {
					return false
				}
			}
		}
		if j == len(f) {
			return false
		}
		if c == '?' {
			if f[j] == '/' {
				return false
			}
			j++
			for j < len(f) && f[j] >= 128 && f[j] < 192 {
				j++
			}
		} else {
			if f[j] != c {
				return false
			}
			j++
		}
		i++
	}
	return j == len(f)
}

func tunedMatchAny(patterns []string, file string) bool {
	file = path.Clean(strings.TrimPrefix(file, "./"))
	for _, p := range patterns {
		if globMatch(p, 0, file, 0) {
			return true
		}
	}
	return false
}
