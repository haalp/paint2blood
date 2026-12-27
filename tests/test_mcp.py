"""The MCP server, over a real pipe: python3 -m unittest tests.test_mcp. It needs blood on PATH."""
import json, pathlib, re, shutil, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


class Mcp(unittest.TestCase):
    def setUp(self):
        self.server = subprocess.Popen([str(ROOT / "paint2blood"), "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                       stderr=subprocess.DEVNULL)
        self.addCleanup(self.close)

    def close(self):
        """Closing stdin ends the server, with nothing more on stdout."""
        if self.server.stdin.closed:
            return
        self.server.stdin.close()
        rest = self.server.stdout.read()
        self.server.stdout.close()
        self.assertEqual((self.server.wait(), rest), (0, b""))

    def send(self, line):
        self.server.stdin.write(line if isinstance(line, bytes) else json.dumps(line).encode() + b"\n")
        self.server.stdin.flush()

    def read(self):
        reply = json.loads(self.server.stdout.readline())
        for one in reply if isinstance(reply, list) else [reply]:
            self.assertEqual(one["jsonrpc"], "2.0")
        return reply

    def ask(self, method, params=None, id=1):
        self.send({"jsonrpc": "2.0", "id": id, "method": method, **({} if params is None else {"params": params})})
        reply = self.read()
        self.assertEqual(reply["id"], id)
        return reply

    def call(self, name, **arguments):
        result = self.ask("tools/call", {"name": name, "arguments": arguments})["result"]
        self.assertEqual([c["type"] for c in result["content"]], ["text"])
        return result["content"][0]["text"], result["isError"]

    def test_session(self):
        hello = self.ask("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}})["result"]
        self.assertEqual(hello["protocolVersion"], "2025-06-18")
        self.assertEqual(hello["capabilities"], {"tools": {}})
        self.assertEqual(hello["serverInfo"], {"name": "paint2blood", "version": json.loads((ROOT / "package.json").read_text())["version"]})
        # The next line on stdout is the reply to ping, so this one got none.
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.assertEqual(self.ask("ping", id="a\"b"), {"jsonrpc": "2.0", "id": "a\"b", "result": {}})
        tools = {t["name"]: t for t in self.ask("tools/list")["result"]["tools"]}
        self.assertEqual(list(tools), ["scan", "prime", "draft", "check", "bench"])
        for name in ("draft", "check", "bench"):
            self.assertIn("only on code you trust", tools[name]["description"])

        text, failed = self.call("scan", src=str(ROOT / "examples/python/textkit.py"))
        self.assertFalse(failed)
        self.assertIn("12 of 14 functions can be painted", text)

        with tempfile.TemporaryDirectory() as d:
            project = pathlib.Path(d, "text kit")
            shutil.copytree(ROOT / "examples/python", project, ignore=shutil.ignore_patterns(".blood", "painted", "__pycache__"))
            text, failed = self.call("check", port=str(project / "port"), seed=7, cases=60)
            self.assertFalse(failed, text)
            self.assertRegex(text, r"12 painted, 0 differ.* Seed 7,")
            self.assertRegex(text, r"textkit\.gcd +painted +60 inputs")
            source = project / "port/src/textkit.blood"
            source.write_text(source.read_text().replace("return rest + b", "return rest"))
            text, failed = self.call("check", port=str(project / "port"), seed=7, cases=60)
            self.assertTrue(failed)
            self.assertRegex(text, r"✗ textkit\.floor_mod ")

    def test_failed_command(self):
        text, failed = self.call("check", port="/nowhere")
        self.assertTrue(failed)
        self.assertIn("paint2blood: ", text)
        self.assertEqual(self.ask("ping")["result"], {})

    def test_versions(self):
        for asked, told in {"2024-11-05": "2024-11-05", "2025-11-25": "2025-11-25", "1999-01-01": "2025-11-25"}.items():
            self.assertEqual(self.ask("initialize", {"protocolVersion": asked})["result"]["protocolVersion"], told)

    def test_errors(self):
        self.assertEqual(self.ask("resources/list")["error"]["code"], -32601)
        self.assertEqual(self.ask("tools/list", [1])["error"]["code"], -32602)
        for params in ({"name": "wire", "arguments": {"port": "p"}}, {"name": "scan"}, {"name": "scan", "arguments": {"src": "--help"}},
                       {"name": "check", "arguments": {"port": "p", "seed": "1"}}, {"name": "bench", "arguments": {"port": "p", "all": True}}):
            self.assertEqual(self.ask("tools/call", params)["error"]["code"], -32602, params)
        for line, code in ((b"{oops\n", -32700), (b"\xff\n", -32700), (b"[]\n", -32600), (b"7\n", -32600), (b'{"id":null,"method":"ping"}\n', -32600)):
            self.send(line)
            reply = self.read()
            self.assertEqual((reply["id"], reply["error"]["code"]), (None, code), line)

    def test_lines(self):
        ping = b'{"jsonrpc":"2.0","id":%d,"method":"ping"}'
        # Blank lines, notifications and replies get no answer; two messages can come at once, and one in pieces.
        self.send(b'\n{"jsonrpc":"2.0","method":"nope"}\r\n{"jsonrpc":"2.0","id":9,"result":{}}\n' + ping % 1 + b"\n" + ping % 2 + b"\n" + (ping % 3)[:9])
        self.assertEqual([self.read()["id"], self.read()["id"]], [1, 2])
        self.send((ping % 3)[9:] + b"\n")
        self.assertEqual(self.read()["id"], 3)
        self.send([{"jsonrpc": "2.0", "id": 4, "method": "ping"}, {"jsonrpc": "2.0", "method": "notifications/initialized"}])
        self.assertEqual([r["id"] for r in self.read()], [4])
        # The last line doesn't need an end.
        self.send(ping % 5)
        self.server.stdin.close()
        self.assertEqual(json.loads(self.server.stdout.read())["id"], 5)
        self.server.stdout.close()
        self.assertEqual(self.server.wait(), 0)
