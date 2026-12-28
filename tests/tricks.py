# Functions where Python and Blood disagree. The tests draft them all; the ones named bad_ must be refused.
import math
import string
from math import floor as ceil

RATES = {"day": 86400, "hour": 3600.0, "odd": 0.1}


class Custom(Exception):
    pass


def divide(a: int, b: int) -> list[int]:
    q, r = divmod(a, b)
    return [q, r, a // b, a % b]


def divide_floats(a: float, b: float) -> list[float]:
    return [a // b, a % b, a / b]


def round_places(x: float, n: int) -> list[float]:
    return [round(x, 2), round(x, n % 7 - 3), round(x / 8, 2), round(x * 100) / 100]


def shown(n: int, x: float, s: str) -> str:
    return f"{n:b}|{n:08b}|{n:x}|{n:>7}|{n:<7}|{n:^7}|{n:,}|{x:.2f}|{x:,.1f}|{x:010.3f}|{s:>5}|{s:5}|{n:X}|{n:o}|{{}}$n"


def bases(n: int) -> list[str]:
    return [bin(n), hex(n), oct(n), format(n, "b")]


def parse(s: str) -> int:
    return int(s)


def parse_base(s: str, b: int) -> int:
    return int(s, abs(b) % 40 + 2)


def slices(xs: list[int], a: int, b: int, c: int) -> list[int]:
    a, b, c = a % 12 - 6, b % 12 - 6, c % 5 - 2
    return xs[a:b] + xs[a:b:c] + xs[::-1] + xs[::2] + xs[a:] + xs[:b]


def text_slices(s: str, a: int, c: int) -> str:
    return s[a % 9 - 4 :: c % 5 - 2] + s[::-2]


def classes(s: str) -> list[bool]:
    return [s.isalpha(), s.isalnum(), s.isdigit(), s.isspace(), s.isupper(), s.islower()]


def cases(s: str) -> list[str]:
    return [s.upper(), s.lower(), s.capitalize(), s.strip(), s.lstrip(), s.rstrip("dc "), s.zfill(9), s.ljust(7), s.rjust(7), s.swapcase()]


def searched(s: str) -> int:
    for i, c in enumerate(s, start=2):
        if c == "a":
            break
    else:
        return -1
    return i


def first_factor(n: int) -> int:
    i = 2
    while i * i <= n:
        if n % i == 0:
            break
        i += 1
    else:
        return n
    return i


def nested(n: int) -> list[list[int]]:
    size = abs(n) % 6
    grid = [[0] * size for _ in range(size)]
    for i in range(size):
        for j in range(size):
            grid[i][j] = i * j + n
            grid[i][j] += 1
        grid[i][0], grid[i][-1] = grid[i][-1], grid[i][0]
    return grid


def rows(xs: list[int]) -> list[int]:
    row = [0]
    for x in xs:
        new = [x]
        for y in row:
            new.append(y + x)
        row = new
    return row


def popping(xs: list[int]) -> list[int]:
    ys = xs[:]
    out = []
    while ys:
        last = ys.pop()
        out.append(last)
        if len(ys) > 3:
            ys.pop(1)
        ys.reverse()
    out.extend(xs)
    out.insert(1, 7)
    out.insert(-2, 8)
    out.sort()
    return out


def scale(x: int, by: int = 3, add: int = 1) -> int:
    return x * by + add


def scaled(x: int) -> int:
    return scale(x) + scale(x, add=5) + scale(add=2, x=4)


def pairs(a: list[int], s: str) -> list[int]:
    out = [x * i for i, x in enumerate(a)] + [x + ord(c) for x, c in zip(a, s)]
    for x, c in zip(a, s):
        out.append(x - ord(c))
    return out


def chained(a: int) -> int:
    x = y = a
    x += 1
    return x * 10 + y


def average(xs: list[int]) -> float:
    total = 0
    for x in xs:
        total += x / 4
    return total


def fallback(s: str, xs: list[int]) -> str:
    return (s or "none") + str(len(xs) and 5)


def two(s: str) -> str:
    a, b = s.split(" ")
    return b + a


def letters(s: str) -> int:
    return sum(1 for c in s if c in string.ascii_letters + string.digits) + len(set(s))


def rate(s: str, n: int) -> float:
    if s not in RATES and n % 3 == 0:
        s = "day" if n % 2 else "odd"
    return RATES[s] * n


def renamed(x: float) -> int:
    return ceil(x) + math.ceil(x) + math.trunc(x)


def powers(a: int, b: int) -> int:
    return pow(a, b % 9, 1009) + (a % 7) ** (b % 5) + math.gcd(a, b) + math.isqrt(abs(a))


def fails(x: int) -> int:
    message = f"{type(x).__name__} is wrong"
    if x % 3 == 0:
        raise Custom(message)
    if x % 3 == 1:
        raise ValueError(message)
    return x


def best(words: list[str], xs: list[int]) -> str:
    return max(words, key=len) + min(words, key=len) + str(sorted(xs, reverse=True)[0]) + str(3 in xs)


def shares(xs: list[int]) -> list[int]:
    ys = xs
    zs = [ys, ys]
    zs[0] = [1]
    return zs[1]


def popped(xs: list[int], n: int) -> list[int]:
    ys = list(xs) + [n, 2]
    last = ys.pop()
    first = ys.pop(0)
    ys.insert(n % 5 - 2, last)
    ys.insert(99, first)
    middle = ys.pop(n % 7 - 3)
    return ys + [middle] + [n] * 3 + xs * (n % 3)


def popped_words(s: str) -> str:
    out = s.split()
    out.append(s)
    last = out.pop()
    out.insert(1, last + "!")
    first = out.pop(0)
    return "-".join(out) + first


def joined(a: str, b: str, n: int) -> str:
    out = a + b
    out += a + "-" + b
    out = "<" + out + ">" + a + f"{a}{b}" + f"{a}:{n}" + f"[{out}]"
    return ("x" if n > 3 else a) + out


def spelled(s: str) -> str:
    out = ""
    for c in s:
        out += {"a": "alpha", "b": "beta", " ": "", "9": "nine", "\u00e7": "cedilla", "a ": "?"}[c] if c in "ab 9\u00e7" else c
    return out


def counts(s: str, t: str) -> list[int]:
    return [s.count(t or "a"), s.count(""), s.count("aa"), (s * 3).count(s or " "), len(s.split(t or " ")), s.find(t), len((s * 30)[:99])]


def ends(s: str, t: str) -> str:
    return "|".join([s.strip(t), s.lstrip(t), s.rstrip(t), s.strip(), s.rstrip(), s[::-1], s[1:-1], s[-3:], (s + t).capitalize(), (t * 40).upper()[-5:]])


def bad_rows(n: int) -> list[list[int]]:
    grid = [[0] * 2] * 2
    grid[0][0] = n
    return grid


def bad_alias(n: int) -> list[int]:
    a = [n]
    b = a
    b.append(1)
    return a


def bad_kept(n: int) -> list[list[int]]:
    a = [n]
    out = []
    for i in range(3):
        out.append(a)
        a.append(i)
    return out


def bad_inner(n: int) -> list[list[int]]:
    a = [[n], [2]]
    b = a[:]
    b[0][0] = 5
    return a


def own_rows(n: int) -> list[list[int]]:
    a = [[n], [2]]
    for row in a:
        row.append(3)
    return a


def bad_grow(n: int) -> int:
    a = [n % 5]
    for x in a:
        if x < 5:
            a.append(x + 1)
    return len(a)


def bad_sine(x: float) -> str:
    return str(math.sin(x))


def float_sum(xs: list[float]) -> float:
    return sum(xs)
