"""A function that the Python adapter can't read leaves the others alone: python3 -m unittest discover tests."""
import json, pathlib, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
LONG = " + ".join(["x"] * 3000)
CHAIN = "".join(f"    elif x == {i}:\n        return {i}\n" for i in range(1, 140))

ODD = f'''
def fine(x: int) -> int:
    return x + 1


def long(x: int) -> int:
    return {LONG}


def chain(x: int) -> int:
    if x == 0:
        return 0
{CHAIN}    return -1


def nothing(x: int) -> int:
    for i in range():
        x += i
    return range()


class P:
    def __init__(self, a: int) -> None:
        self.a = a

    def big(self) -> int:
        return {LONG.replace("x", "self.a")}

    def small(self) -> int:
        return self.a


def takes(p: P) -> P:
    q = p
    return q


def last(x: int) -> int:
    return x * 2
'''

# The same with a fault in the adapter itself, for the functions whose name says so.
FAULT = '''
import json, sys
sys.path.insert(0, sys.argv.pop(1))
import python
part, name = sys.argv.pop(1).split(".")
def broken(before):
    def after(self, *args):
        node = next((x for x in args if getattr(x, "name", "") == "last"), getattr(self, "node", None))
        if getattr(node, "name", "") == "last":
            raise KeyError("a fault")
        return before(self, *args)
    return after
made = getattr(python, part)
setattr(made, name, broken(getattr(made, name)))
getattr(python, sys.argv[1])(sys.argv[2])
'''


class Failures(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = pathlib.Path(self.dir.name)
        (self.root / "lib").mkdir()

    def run_it(self, *args):
        return subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True)

    def test_functions_that_are_too_much(self):
        (self.root / "lib/m.py").write_text(ODD)
        seen = self.run_it("scan", self.root / "lib").stdout
        self.assertIn("m.long: the adapter failed on it: RecursionError", seen)
        self.assertIn("m.P_big: the adapter failed on it: RecursionError", seen)
        self.run_it("prime", self.root / "lib", self.root / "port")
        out = self.run_it("draft", self.root / "port", "--seed", 3, "--cases", 60).stdout
        for name in "fine takes last P_small".split():
            self.assertRegex(out, rf"█ m.{name} ")
        self.assertRegex(out, r"░ m.chain .*nested too deeply")
        self.assertRegex(out, r"░ m.nothing ")
        learned = self.run_it("types", self.root / "lib", "--doctests", "--out", self.root / "types.json")
        self.assertEqual(learned.returncode, 0, learned.stderr)

    def test_faults(self):
        (self.root / "lib/m.py").write_text("def first(x: int):\n    return x\n\ndef last(x: int):\n    return x\n")
        call = lambda *args: subprocess.run([sys.executable, "-c", FAULT, str(ROOT / "adapters"), *args, str(self.root / "lib")], capture_output=True, text=True, check=True, input="").stdout
        found = {f["name"]: f["trouble"] for f in json.loads(call("Types.enter", "facts"))["functions"]}
        self.assertEqual(found["first"], "")
        self.assertRegex(found["last"], "^the adapter failed on it: KeyError: .*a fault")
        problems = {b["key"]: b["problem"] for b in map(json.loads, call("Trees.block", "trees").splitlines())}
        self.assertEqual(problems["m.first"], "")
        self.assertRegex(problems["m.last"], "^the adapter failed on it: KeyError")


if __name__ == "__main__":
    unittest.main()
