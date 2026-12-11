"""The shared page reader (fetching, main content) and the adaptive parser, on saved pages in tests/pages."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import adaptive_html
import page_reader
import web_search
from page_reader import Fetcher, FetchError, httpx

PAGES = Path(__file__).with_name("pages")


def saved_page(name: str) -> str:
    return (PAGES / name).read_text(encoding="utf-8")


class Answer:
    def __init__(self, status: int, body: bytes = b"", headers: dict | None = None) -> None:
        self.status_code, self.content, self.headers = status, body, headers or {}
        self.text = body.decode()


class Client:
    def __init__(self, *answers) -> None:
        self.answers, self.calls = list(answers), 0

    def get(self, url, params=None, headers=None):
        self.calls += 1
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


class FetchTests(unittest.TestCase):
    def fetch_with(self, *answers) -> tuple[bytes | Exception, Client, list[float]]:
        client, waits = Client(*answers), []
        with mock.patch.object(page_reader, "_shared", Fetcher(retries=1, client=client, sleep=waits.append)):
            try:
                return page_reader.fetch("https://www.bing.com/news/search?q=AI&format=rss"), client, waits
            except FetchError as exc:
                return exc, client, waits

    def test_a_passing_network_failure_is_tried_once_more_a_real_error_is_not(self) -> None:
        body, client, _waits = self.fetch_with(httpx.ReadTimeout("slow"), Answer(200, b"<rss/>"))
        self.assertEqual((body, client.calls), (b"<rss/>", 2))
        failed, client, _waits = self.fetch_with(httpx.ReadTimeout("slow"), httpx.ReadTimeout("slow"))
        self.assertIsInstance(failed, FetchError)
        self.assertIsInstance(failed, OSError)  # callers that handle network failures handle this too
        missing, client, _waits = self.fetch_with(Answer(404, b"Not Found"))
        self.assertEqual((missing.status, client.calls), (404, 1))

    def test_githubs_search_limit_is_waited_out_once_a_long_wait_is_not(self) -> None:
        soon = str(int(time.time()) + 20)
        body, client, waits = self.fetch_with(Answer(403, b"rate limit", {"X-RateLimit-Reset": soon}), Answer(200, b"[]"))
        self.assertEqual((body, client.calls), (b"[]", 2))
        self.assertTrue(15 < waits[0] <= 22, waits)
        later = str(int(time.time()) + 3600)
        refused, client, _waits = self.fetch_with(Answer(403, b"rate limit", {"X-RateLimit-Reset": later}))
        self.assertEqual((refused.status, client.calls), (403, 1))  # an hour's stall is never worth it

    def test_a_body_is_cut_at_two_megabytes(self) -> None:
        body, _client, _waits = self.fetch_with(Answer(200, b"x" * (page_reader.MAX_BODY_BYTES + 10)))
        self.assertEqual(len(body), page_reader.MAX_BODY_BYTES)

    def test_keys_never_reach_a_message(self) -> None:
        self.assertEqual(page_reader.redact("https://x.example/?q=a&apikey=SECRET&token=T2"),
                         "https://x.example/?q=a&apikey=***&token=***")


class MainContentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.empty = Path(tempfile.mkdtemp())  # Defuddle not installed here
        self.addCleanup(shutil.rmtree, self.empty, ignore_errors=True)

    def test_the_python_reader_keeps_the_article_and_drops_the_rest(self) -> None:
        page = page_reader.main_content(saved_page("news_article.html"), "https://coastaldaily.example/a",
                                        folder=self.empty)
        self.assertEqual(page.reader, "Python reader")
        self.assertEqual(page.title, "Port of Wilmington opens a new cold-storage terminal | Coastal Daily")
        self.assertTrue(page.markdown.startswith("# Port of Wilmington opens a new cold-storage terminal"), page.markdown)
        self.assertIn("## What changes for shippers", page.markdown)
        self.assertIn("- Refrigerated containers can be unloaded straight into the terminal.", page.markdown)
        for clutter in ("ADVERTISEMENT", "cookies", "Subscribe", "Accept all", "Sports"):
            self.assertNotIn(clutter, page.markdown)

    def test_links_keep_their_address_and_words_keep_their_spaces(self) -> None:
        html = '<p>Read the <a href="https://ncports.example/news">authority\'s announcement</a> today.</p>'
        markdown = page_reader.main_content(html, "https://x.example", folder=self.empty).markdown
        self.assertEqual(markdown, "Read the [authority's announcement](https://ncports.example/news) today.")

    def test_a_page_without_a_main_part_keeps_all_its_text(self) -> None:
        html = "<html><body><nav>Menu</nav><h2>Notice</h2><p>Office closed Friday.</p></body></html>"
        markdown = page_reader.main_content(html, "https://x.example", folder=self.empty).markdown
        self.assertEqual(markdown, "## Notice\n\nOffice closed Friday.")

    def installed_folder(self) -> Path:
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        for name in page_reader.DEFUDDLE_PACKAGES:
            package = folder / "node_modules" / name.split("@")[0]
            package.mkdir(parents=True)
            (package / "package.json").write_text("{}")
        return folder

    def test_defuddle_answers_when_installed_and_the_python_reader_covers_its_failures(self) -> None:
        folder = self.installed_folder()
        answer = SimpleNamespace(returncode=0, stdout=json.dumps({"title": "T", "markdown": "Clean text."}))
        run = mock.Mock(return_value=answer)
        page = page_reader.main_content("<p>Clean text.</p>", "https://x.example", Path("node"), folder, run)
        self.assertEqual(page, page_reader.Page("T", "Clean text.", "Defuddle"))
        command = run.call_args.args[0]
        self.assertEqual(command[1:], [str(page_reader.SCRIPT), str(folder), "https://x.example"])
        self.assertEqual(run.call_args.kwargs["input"], "<p>Clean text.</p>")
        for failure in (SimpleNamespace(returncode=1, stdout=""), SimpleNamespace(returncode=0, stdout="not json"),
                        SimpleNamespace(returncode=0, stdout='{"markdown": " "}'),
                        subprocess.TimeoutExpired("node", 20), OSError("no node")):
            run = mock.Mock(side_effect=[failure] if isinstance(failure, Exception) else None, return_value=failure)
            page = page_reader.main_content("<p>Still read.</p>", "https://x.example", Path("node"), folder, run)
            self.assertEqual((page.reader, page.markdown), ("Python reader", "Still read."), failure)

    def test_without_node_defuddle_is_never_tried(self) -> None:
        run = mock.Mock()
        with mock.patch.object(page_reader.node_runtime, "find", return_value=None):
            page = page_reader.main_content("<p>x</p>", "https://x.example", folder=self.installed_folder(), run=run)
        self.assertEqual(page.reader, "Python reader")
        run.assert_not_called()

    def test_the_defuddle_script_ships_in_the_package(self) -> None:
        spec = (Path(__file__).resolve().parent.parent / "Alfred.spec").read_text()
        self.assertIn("('scripts/defuddle_page.mjs', 'scripts')", spec)  # beside page_reader in the build, as SCRIPT expects
        self.assertEqual(page_reader.SCRIPT.parent.name, "scripts")

    def test_install_pins_the_versions_and_runs_no_install_scripts(self) -> None:
        folder = Path(tempfile.mkdtemp()) / "page_reader"
        self.addCleanup(shutil.rmtree, folder.parent, ignore_errors=True)

        def npm(command, **_kwargs):
            for name in page_reader.DEFUDDLE_PACKAGES:
                package = folder / "node_modules" / name.split("@")[0]
                package.mkdir(parents=True, exist_ok=True)
                (package / "package.json").write_text("{}")
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        run = mock.Mock(side_effect=npm)
        page_reader.install_defuddle(Path("/no/node"), folder, run)
        command = run.call_args.args[0]
        self.assertIn("--ignore-scripts", command)
        self.assertEqual(command[-2:], list(page_reader.DEFUDDLE_PACKAGES))
        self.assertTrue(page_reader.defuddle_installed(folder))
        broken = mock.Mock(return_value=SimpleNamespace(returncode=1, stdout="", stderr="E404 not found"))
        with self.assertRaisesRegex(RuntimeError, "E404"):
            page_reader.install_defuddle(Path("/no/node"), Path(tempfile.mkdtemp()), broken)


@unittest.skipUnless(os.environ.get("ALFRED_DEFUDDLE_DIR") and shutil.which("node"),
                     "real Defuddle only when ALFRED_DEFUDDLE_DIR names a folder it was installed in")
class RealDefuddleTests(unittest.TestCase):
    def test_defuddle_reads_the_saved_article(self) -> None:
        page = page_reader.main_content(saved_page("news_article.html"), "https://coastaldaily.example/a",
                                        Path(shutil.which("node")), Path(os.environ["ALFRED_DEFUDDLE_DIR"]))
        self.assertEqual(page.reader, "Defuddle")
        self.assertIn("cold-storage terminal", page.markdown)
        for clutter in ("ADVERTISEMENT", "Accept all", "Subscribe"):
            self.assertNotIn(clutter, page.markdown)


class AdaptiveSearchTests(unittest.TestCase):
    EXPECTED = [("Wilmington, North Carolina - Wikipedia", "https://en.wikipedia.org/wiki/Wilmington,_North_Carolina")]

    def setUp(self) -> None:
        self.shapes = Path(tempfile.mkdtemp()) / "page_shapes.json"
        self.addCleanup(shutil.rmtree, self.shapes.parent, ignore_errors=True)

    def test_todays_page_gives_every_result_with_its_snippet_and_real_address(self) -> None:
        results = web_search.parse_results(saved_page("duckduckgo_results.html"), shapes=self.shapes)
        self.assertEqual(len(results), 3)
        self.assertTrue(all(item["title"] and item["snippet"] for item in results), results)
        self.assertTrue(all(item["url"].startswith("https://") for item in results), results)
        self.assertNotIn("duckduckgo.com/l/", json.dumps(results))
        saved = json.loads(self.shapes.read_text())
        self.assertEqual(set(saved), {web_search.LINK, web_search.SNIPPET})

    def test_a_redesign_is_survived_with_or_without_shapes_seen_before(self) -> None:
        before = web_search.parse_results(saved_page("duckduckgo_results.html"), shapes=self.shapes)
        after_seen = web_search.parse_results(saved_page("duckduckgo_redesigned.html"), shapes=self.shapes)
        after_seed = web_search.parse_results(saved_page("duckduckgo_redesigned.html"))  # only the built-in example
        self.assertEqual(after_seen, before)
        self.assertEqual(after_seed, before)

    def test_a_page_with_no_results_gives_none_not_its_menu(self) -> None:
        web_search.parse_results(saved_page("duckduckgo_results.html"), shapes=self.shapes)
        self.assertEqual(web_search.parse_results(saved_page("duckduckgo_no_results.html"), shapes=self.shapes), [])
        self.assertEqual(web_search.parse_results(saved_page("duckduckgo_no_results.html")), [])

    def test_the_limit_is_kept(self) -> None:
        self.assertEqual(len(web_search.parse_results(saved_page("duckduckgo_results.html"), limit=2)), 2)


class AdaptiveParserTests(unittest.TestCase):
    def test_text_is_in_page_order_and_unclosed_tags_close_with_their_parent(self) -> None:
        elements = adaptive_html.parse("<div><p>Capital of <b>Vietnam</b>.<p>Second</div><span>after</span>")
        paragraphs = [item for item in elements if item.tag == "p"]
        self.assertEqual([item.text for item in paragraphs], ["Capital of Vietnam.", "Second"])
        span = next(item for item in elements if item.tag == "span")
        self.assertEqual(span.parent.tag, "#root")

    def test_nothing_is_guessed_without_an_example(self) -> None:
        elements = adaptive_html.parse("<a class='x'>one</a>")
        self.assertEqual(adaptive_html.Adaptive().select(elements, "anything", lambda _item: False), [])

    def test_an_unwritable_shapes_file_still_gives_the_elements(self) -> None:
        elements = adaptive_html.parse("<a class='hit'>one</a>")
        with mock.patch.object(adaptive_html, "atomic_write", side_effect=OSError("read-only")):
            found = adaptive_html.Adaptive(Path("/nowhere/shapes.json")).select(elements, "hit", lambda item: "hit" in item.classes)
        self.assertEqual([item.text for item in found], ["one"])


if __name__ == "__main__":
    unittest.main()
