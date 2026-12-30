"""Functions that reach outside, through the network, other processes or files, are refused and never run: python3 -m unittest discover tests."""
import json, pathlib, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

SOURCE = '''
import os, pathlib, socket, subprocess, urllib.request
from urllib.request import urlopen as fetch

LOG = pathlib.Path(r"TRACE")
SESSION = socket.socket


def ran(word: str) -> int:
    """
    >>> ran("a")
    1
    """
    with open(r"TRACE", "a") as f:
        f.write(word)
    return 1


def through(n: int) -> int:
    """
    >>> through(4)
    5
    """
    return ran("b") + n


def page(at: str) -> str:
    """
    >>> page("http://localhost:1")
    'x'
    """
    return fetch(at).read().decode()


def whole(at):
    return urllib.request.urlopen(at)


def bound(n: int) -> int:
    SESSION()
    return n


def shell(n: int) -> int:
    return subprocess.run(["true"]).returncode + n


def gone(name: str) -> int:
    os.remove(name)
    return 1


def noted(n: int) -> int:
    LOG.write_text("c")
    return n


def reads(name: str) -> str:
    return open(name).read()


def later(mode: str) -> int:
    import urllib.request as web
    web.urlopen("http://localhost:1")
    return 1


def pure(n):
    """
    >>> pure(3)
    6
    """
    return n * 2


def mixed(n):
    """
    >>> ran("d") + mixed(2)
    3
    """
    return n


def named(n: int) -> int:
    # This only has the name of such a thing.
    requests = [n]
    return len(requests) + n


class Kept:
    """
    >>> Kept(3).save()
    3
    """
    def __init__(self, n: int):
        self.n = n

    def save(self) -> int:
        ran("e")
        return self.n
'''
REASONS = {"ran": "writes files", "through": "calls ran, which writes files", "page": "reaches the network through urllib.request", "whole": "reaches the network through urllib.request",
           "bound": "reaches the network through socket", "shell": "starts or stops processes through subprocess", "gone": "writes files through os.remove", "noted": "writes files",
           "reads": "uses open", "later": "reaches the network through urllib.request", "Kept_save": "calls ran, which writes files"}


class Reach(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)
        self.trace = self.root / "trace"
        (self.root / "lib").mkdir()

    def write(self, name, text):
        (self.root / "lib" / name).write_text(text.replace("TRACE", str(self.trace)))

    def run_(self, *args):
        return subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True)

    def test_refused_and_never_run(self):
        self.write("m.py", SOURCE)
        lib, port, seen = self.root / "lib", self.root / "port", self.root / "seen.json"
        out = self.run_("scan", lib).stdout
        for name, reason in REASONS.items():
            self.assertRegex(out, rf"· m\.{name}: {reason}")
        self.assertIn("░ m.named(", out)
        out = self.run_("types", lib, "--doctests", "--out", seen).stdout
        self.assertRegex(out, r"m\.pure +n: int")
        self.assertNotIn("m.mixed  n: int", out)
        self.run_("prime", lib, port, "--types", seen)
        self.assertRegex(self.run_("draft", port, "--seed", 3).stdout, r"█ m\.pure ")
        self.assertIn(" 0 differ", self.run_("check", port, "--seed", 7).stdout)
        self.run_("bench", port)
        self.assertFalse(self.trace.exists())

    def test_what_a_scan_misses_is_stopped(self):
        script = ("import sys, os; sys.path.insert(0, sys.argv[1]); import python_reach as r; r.guard(sys.argv[2])\n"
                  "import socket, subprocess\n"
                  "def tried(f):\n    try: f()\n    except r.Reaches as e: print(e)\n"
                  "tried(lambda: socket.create_connection(('localhost', 1)))\ntried(lambda: subprocess.run(['true']))\ntried(lambda: os.system('true'))\n"
                  "tried(lambda: open(sys.argv[3], 'w'))\ntried(lambda: os.mkdir(sys.argv[3]))\nopen(sys.argv[1] + '/python_reach.py').close(); open(os.devnull, 'w').close()\nprint(len(r.stopped))")
        done = subprocess.run(["python3", "-c", script, str(ROOT / "adapters"), str(self.root), str(self.trace)], capture_output=True, text=True)
        self.assertEqual([x.partition(": it ")[2].partition(" (")[0] for x in done.stdout.splitlines()[:-1]],
                         ["reaches the network", "starts or stops processes", "starts or stops processes", "writes files", "writes files"], done.stderr)
        self.assertEqual(done.stdout.splitlines()[-1], "5")
        self.assertFalse(self.trace.exists())

    def test_a_module_that_does_it_while_it_is_loaded(self):
        self.write("m.py", 'open(r"TRACE", "w").write("x")\n\ndef twice(n: int) -> int:\n    return n * 2\n')
        done = self.run_("prime", self.root / "lib", self.root / "port")
        self.assertIn("it writes files", done.stdout + done.stderr)
        self.assertFalse(self.trace.exists())


if __name__ == "__main__":
    unittest.main()
