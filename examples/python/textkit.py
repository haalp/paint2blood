"""A small library to paint. Two functions are left out on purpose."""
import random
from dataclasses import dataclass
from typing import Optional

VOWELS = "aeiou"


@dataclass
class Span:
    start: int
    end: int


def clamp(x: int, low: int, high: int) -> int:
    if low > high:
        raise ValueError("low is above high")
    return max(low, min(x, high))


def gcd(a: int, b: int) -> int:
    a, b = abs(a), abs(b)
    while b:
        a, b = b, a % b
    return a


def fibonacci(n: int) -> int:
    if n < 0:
        raise ValueError("n is negative")
    a, b = 0, 1
    for _ in range(n):
        a, b = b, a + b
    return a


def floor_mod(a: int, b: int) -> int:
    return a % b


def count_vowels(text: str) -> int:
    return sum(1 for c in text if c in VOWELS)


def slug(text: str) -> str:
    out = ""
    for c in text:
        if "a" <= c <= "z" or "0" <= c <= "9":
            out += c
        elif "A" <= c <= "Z":
            out += chr(ord(c) + 32)
        elif out and not out.endswith("-"):
            out += "-"
    return out[:-1] if out.endswith("-") else out


def is_palindrome(text: str) -> bool:
    return text == text[::-1]


def run_lengths(xs: list[int]) -> list[int]:
    out: list[int] = []
    last = None
    for x in xs:
        if x == last:
            out[-1] += 1
        else:
            out.append(1)
            last = x
    return out


def mean(xs: list[float]) -> float:
    total = 0.0
    for x in xs:
        total += x
    return total / len(xs)


def first_above(xs: list[int], limit: int) -> Optional[int]:
    for x in xs:
        if x > limit:
            return x
    return None


def simplify(a: int, b: int) -> list[int]:
    if b == 0:
        raise ZeroDivisionError("denominator is zero")
    d = gcd(a, b)
    if b < 0:
        d = -d
    return [a // d, b // d]


def overlap(a: Span, b: Span) -> Optional[Span]:
    start, end = max(a.start, b.start), min(a.end, b.end)
    return Span(start, end) if start < end else None


def roll(sides: int) -> int:
    return random.randint(1, sides)


def shout(text: str) -> None:
    print(text + "!")
