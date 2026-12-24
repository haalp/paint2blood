// main dump|bench|dump-tuned|bench-tuned CORPUS_DIR
//
// original.go holds mergeone's own code, extracted unchanged by run.sh.
// The -tuned modes run tuned.go: the same algorithms as the Blood port, in Go.
package main

import (
	"fmt"
	"math"
	"os"
	"sort"
	"strconv"
	"strings"
	"time"
)

type set struct{ x, y []float64 }

func originalGrid(s set) []float64 {
	xs, ys := IsotonicFit(s.x, s.y)
	grid := CalibrationGrid()
	out := make([]float64, len(grid))
	for i, g := range grid {
		out[i] = IsotonicPredict(xs, ys, g)
	}
	return out
}

func read(path string) string {
	b, err := os.ReadFile(path)
	if err != nil {
		panic(err)
	}
	return string(b)
}

func report(name string, rounds []int64, items int) {
	sort.Slice(rounds, func(a, b int) bool { return rounds[a] < rounds[b] })
	fmt.Println(name, rounds[len(rounds)/2], rounds[0], items)
}

func main() {
	mode, dir := os.Args[1], os.Args[2]
	diffs := strings.Split(read(dir+"/diffs.txt"), "\n@@@@RECORD@@@@\n")
	paths := strings.Split(read(dir+"/paths.txt"), "\n")
	patterns := strings.Split(read(dir+"/patterns.txt"), "\n")
	var sets []set
	for _, line := range strings.Split(read(dir+"/points.txt"), "\n") {
		var s set
		for i, c := range strings.Split(line, " ") {
			v, err := strconv.ParseFloat(c, 64)
			if err != nil {
				panic(err)
			}
			if i%2 == 0 {
				s.x = append(s.x, v)
			} else {
				s.y = append(s.y, v)
			}
		}
		sets = append(sets, s)
	}
	regexes, err := compileGlobs(patterns)
	if err != nil {
		panic(err)
	}
	id, grid := Diff, originalGrid
	match := func(p string) bool { return matchAny(regexes, p) }
	if strings.HasSuffix(mode, "-tuned") {
		compiled := make([]string, len(patterns))
		for i, p := range patterns {
			compiled[i] = tunedCompile(p)
		}
		id, grid = tunedDiff, tunedGrid
		match = func(p string) bool { return tunedMatchAny(compiled, p) }
	}
	if strings.HasPrefix(mode, "dump") {
		for _, d := range diffs {
			fmt.Println(id(d))
		}
		for _, s := range sets {
			for _, v := range grid(s) {
				fmt.Print(math.Float64bits(v), " ")
			}
			fmt.Println()
		}
		for _, p := range paths {
			fmt.Println(p, match(p))
		}
		return
	}
	sink := 0
	var a, b, c []int64
	for round := 0; round < 15; round++ {
		t0 := time.Now()
		for _, d := range diffs {
			sink += len(id(d))
		}
		t1 := time.Now()
		for rep := 0; rep < 20; rep++ {
			for _, s := range sets {
				sink += len(grid(s))
			}
		}
		t2 := time.Now()
		for rep := 0; rep < 20; rep++ {
			for _, p := range paths {
				if match(p) {
					sink++
				}
			}
		}
		t3 := time.Now()
		a = append(a, t1.Sub(t0).Nanoseconds())
		b = append(b, t2.Sub(t1).Nanoseconds()/20)
		c = append(c, t3.Sub(t2).Nanoseconds()/20)
	}
	report("patchid", a, len(diffs))
	report("isotonic", b, len(sets))
	report("glob", c, len(paths))
	fmt.Fprintln(os.Stderr, sink)
}
