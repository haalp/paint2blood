// Package kit is a small library to paint. Two functions are left out on purpose.
package kit

import (
	"errors"
	"fmt"
	"os"
	"strconv"
	"strings"
	"time"
)

const fnvPrime = 16777619

// checksum is FNV-1a. It relies on uint32 wrapping around.
func checksum(s string) uint32 {
	h := uint32(2166136261)
	for i := 0; i < len(s); i++ {
		h ^= uint32(s[i])
		h *= fnvPrime
	}
	return h
}

// ParsePort fails for anything that isn't a port number.
func ParsePort(s string) (int, error) {
	n, err := strconv.Atoi(strings.TrimSpace(s))
	if err != nil {
		return 0, err
	}
	if n < 1 || n > 65535 {
		return 0, fmt.Errorf("port %d is out of range", n)
	}
	return n, nil
}

// Largest panics on an empty slice.
func Largest(xs []int64) int64 {
	best := xs[0]
	for _, x := range xs[1:] {
		best = max(best, x)
	}
	return best
}

func RunLengths(data []byte) []byte {
	out := []byte{}
	for i := 0; i < len(data); {
		j := i
		for j < len(data) && data[j] == data[i] && j-i < 255 {
			j++
		}
		out = append(out, byte(j-i), data[i])
		i = j
	}
	return out
}

func Initials(name string) string {
	var b strings.Builder
	for _, word := range strings.Fields(name) {
		for _, r := range word {
			b.WriteRune(r)
			break
		}
	}
	return b.String()
}

func Label(name string, tries int) string {
	return fmt.Sprintf("%s#%d %08x", name, tries, checksum(name))
}

// MinMax fails on an empty slice.
func MinMax(xs []int) (low, high int, err error) {
	if len(xs) == 0 {
		return 0, 0, errors.New("no numbers")
	}
	low, high = xs[0], xs[0]
	for _, x := range xs[1:] {
		low, high = min(low, x), max(high, x)
	}
	return low, high, nil
}

func Stamp(name string) string { return name + time.Now().String() }

func Home(suffix string) string { return os.Getenv("HOME") + suffix }
