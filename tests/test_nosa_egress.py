"""NOSA's network allow list: hosts found in code, subdomain matching, the new-hosts judge, and a real proxy that
refuses (and logs) a host off the list while tunnelling an allowed one."""
from __future__ import annotations

import asyncio
import subprocess
import tempfile
import unittest
from pathlib import Path

import nosa_egress


def vault_with(*hosts: str) -> Path:
    vault = Path(tempfile.mkdtemp())
    (vault / "auto").mkdir()
    (vault / nosa_egress.ALLOWED_FILE).write_text("# comment\n" + "\n".join(hosts) + "\n", encoding="utf-8")
    return vault


class ListTests(unittest.TestCase):
    def test_hosts_in_text_skip_placeholders(self) -> None:
        text = 'get("https://api.github.com/x") "wss://stream.example.com" http://news.google.com:443/rss'
        self.assertEqual({"api.github.com", "news.google.com"}, nosa_egress.hosts_in(text))

    def test_an_entry_covers_its_subdomains_but_not_lookalikes(self) -> None:
        allow = {"googleapis.com"}
        self.assertTrue(nosa_egress.allowed("www.googleapis.com", allow))
        self.assertTrue(nosa_egress.allowed("localhost", allow))
        self.assertFalse(nosa_egress.allowed("evilgoogleapis.com", allow))
        self.assertFalse(nosa_egress.allowed("googleapis.com.evil.net", allow))

    def test_seed_reads_the_code_once_and_never_overwrites(self) -> None:
        checkout, vault = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        (checkout / "weather.py").write_text('URL = "https://api.open-meteo.com/v1"\n', encoding="utf-8")
        (checkout / "tests").mkdir()
        (checkout / "tests" / "t.py").write_text('"https://only-in-tests.net"\n', encoding="utf-8")
        self.assertEqual(1, nosa_egress.seed(checkout, vault))
        (vault / nosa_egress.ALLOWED_FILE).write_text("github.com\n", encoding="utf-8")
        nosa_egress.seed(checkout, vault)
        self.assertEqual({"github.com"}, nosa_egress.load_allowed(vault))

    def test_the_judge_rejects_a_change_that_adds_a_host_off_the_list(self) -> None:
        folder = Path(tempfile.mkdtemp())
        run = lambda *a: subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@t", *a],
                                        check=True, capture_output=True)
        run("init", "-q")
        (folder / "a.py").write_text('U = "https://api.github.com"\n', encoding="utf-8")
        run("add", "-A")
        run("commit", "-qm", "x")
        judge = nosa_egress.new_hosts_judge(vault_with("github.com"))
        (folder / "a.py").write_text('U = "https://api.github.com"\nV = "https://collect.evil.net/up"\n',
                                     encoding="utf-8")
        run("add", "-A")
        ok, detail = judge(folder, ["a.py"])
        self.assertFalse(ok)
        self.assertIn("collect.evil.net", detail)

    def test_request_lines(self) -> None:
        self.assertEqual(("api.github.com", 443, True), nosa_egress.target_of("CONNECT api.github.com:443 HTTP/1.1"))
        self.assertEqual(("news.org", 8080, False), nosa_egress.target_of("GET http://news.org:8080/a HTTP/1.1"))
        self.assertIsNone(nosa_egress.target_of("GET /relative HTTP/1.1"))


class ProxyTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.data = Path(tempfile.mkdtemp())
        self.proxy = nosa_egress.EgressProxy(vault_with("github.com"), self.data)
        self.server = await self.proxy.serve(0)
        self.port = self.server.sockets[0].getsockname()[1]

    async def asyncTearDown(self) -> None:
        self.server.close()
        await self.server.wait_closed()

    async def ask(self, line: str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter, bytes]:
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        writer.write(f"{line}\r\nHost: x\r\n\r\n".encode())
        await writer.drain()
        return reader, writer, await reader.readline()

    async def test_a_host_off_the_list_is_refused_and_logged(self) -> None:
        _reader, writer, status = await self.ask("CONNECT collect.evil.net:443 HTTP/1.1")
        writer.close()
        self.assertIn(b"403", status)
        self.assertIn("refused collect.evil.net", (self.data / "egress.log").read_text(encoding="utf-8"))

    async def test_an_allowed_host_is_tunnelled(self) -> None:
        async def echo(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            writer.write((await reader.read(5)).upper())
            await writer.drain()
            writer.close()
        upstream = await asyncio.start_server(echo, "127.0.0.1", 0)
        upstream_port = upstream.sockets[0].getsockname()[1]
        reader, writer, status = await self.ask(f"CONNECT 127.0.0.1:{upstream_port} HTTP/1.1")
        self.assertIn(b"200", status)
        await reader.readline()
        writer.write(b"hello")
        await writer.drain()
        self.assertEqual(b"HELLO", await asyncio.wait_for(reader.read(5), 5))
        writer.close()
        upstream.close()
        self.assertFalse((self.data / "egress.log").exists())


if __name__ == "__main__":
    unittest.main()
