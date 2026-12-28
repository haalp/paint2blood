"""Functions to hand to functions that take one, the same as those of given.blood."""


def wrapped(x):
    """A whole number in the 64 bits that a port has for it."""
    return (x + 2 ** 63) % 2 ** 64 - 2 ** 63


FUNCTIONS = {
    "fn(i64) -> i64": {"half": lambda x: x // 2 if x >= 0 else -(-x // 2), "bowl": lambda x: wrapped(x * x - 2), "down": lambda x: wrapped(3 - x)},
    "fn(i64) -> bool": {"even": lambda x: x % 2 == 0, "above": lambda x: x > 3},
    "fn(i64, i64) -> i64": {"least": lambda x, y: min(x, y), "most": lambda x, y: max(x, y), "sum": lambda x, y: wrapped(x + y)},
    "fn(i64, i64) -> bool": {"less": lambda x, y: x < y, "more": lambda x, y: x > y},
    "fn(f64) -> f64": {"half": lambda x: x / 2.0, "bowl": lambda x: x * x - 2.0, "down": lambda x: 3.0 - x, "hill": lambda x: 1.5 - (x - 1.0) * (x - 1.0)},
    "fn(f64) -> bool": {"above": lambda x: x > 3.0, "below": lambda x: x < 20.0},
    "fn(f64, f64) -> f64": {"sum": lambda x, y: x + y, "least": lambda x, y: x if x < y else y, "after": lambda x, y: x - y, "half": lambda x, y: x / 2.0},
    "fn(f64, f64) -> bool": {"less": lambda x, y: x < y, "above": lambda x, y: x > 3.0},
}
for kind, by_name in FUNCTIONS.items():
    for name, made in by_name.items():
        made.given = name


def kind_of(arguments, result):
    """The kind of a function with arguments and a result of these kinds, or "" when there are none to try it with."""
    name = f"fn({', '.join(arguments)}) -> {result}"
    return name + "{" + ", ".join(f'"{x}"' for x in FUNCTIONS[name]) + "}" if name in FUNCTIONS else ""
