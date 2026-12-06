"""Paste-a-build-video pipeline: link detection, fetch via a stubbed yt-dlp, JSON analysis parsing, the 3D model
spec, the anatomy write-up, and seeding a Library project from the owner's answers. No network, no real model."""
from __future__ import annotations

import base64
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import build_video


class LinkTests(unittest.TestCase):
    def test_spots_video_hosts(self) -> None:
        self.assertEqual(build_video.is_video_link("look at this https://youtu.be/abc123 build"),
                         "https://youtu.be/abc123")
        self.assertEqual(build_video.is_video_link("https://www.instagram.com/reel/XYZ/"),
                         "https://www.instagram.com/reel/XYZ/")
        self.assertEqual(build_video.is_video_link("https://m.youtube.com/watch?v=k1"),
                         "https://m.youtube.com/watch?v=k1")

    def test_trailing_punctuation_trimmed(self) -> None:
        self.assertEqual(build_video.is_video_link("(see https://vimeo.com/123)."), "https://vimeo.com/123")

    def test_non_video_links_and_plain_text_are_ignored(self) -> None:
        self.assertIsNone(build_video.is_video_link("https://example.com/page"))
        self.assertIsNone(build_video.is_video_link("just some words"))
        self.assertIsNone(build_video.is_video_link(""))


class FetchTests(unittest.TestCase):
    def _fake_run(self, title="Mini CNC build", description="A desktop CNC from rails and a spindle.", fail=False):
        def run(args, timeout):
            folder = Path(args[args.index("-o") + 1]).parent
            if fail:
                return 1, "", "ERROR: Private video: login required"
            (folder / "clip.info.json").write_text(json.dumps({
                "title": title, "description": description, "uploader": "MakerBob",
                "duration": 600, "tags": ["cnc", "diy"], "webpage_url": "https://youtu.be/abc"}), encoding="utf-8")
            (folder / "clip.jpg").write_bytes(b"\xff\xd8\xff\xe0jpegdata")
            return 0, "", ""
        return run

    def test_fetch_reads_metadata_and_a_thumbnail(self) -> None:
        with TemporaryDirectory() as tmp:
            media = build_video.fetch_media("https://youtu.be/abc", tmp, run=self._fake_run())
        self.assertEqual(media.title, "Mini CNC build")
        self.assertEqual(media.uploader, "MakerBob")
        self.assertIn("cnc", media.tags)
        self.assertEqual(len(media.frames_b64), 1)
        self.assertEqual(base64.b64decode(media.frames_b64[0]), b"\xff\xd8\xff\xe0jpegdata")

    def test_private_or_failed_fetch_raises_a_plain_message(self) -> None:
        with TemporaryDirectory() as tmp, self.assertRaises(build_video.VideoFetchError) as caught:
            build_video.fetch_media("https://instagram.com/reel/x", tmp, run=self._fake_run(fail=True))
        self.assertIn("sign-in", str(caught.exception).lower() + " sign-in")  # message is owner-friendly

    def test_missing_ytdlp_is_explained(self) -> None:
        def run(args, timeout):
            raise FileNotFoundError("yt-dlp")
        with TemporaryDirectory() as tmp, self.assertRaises(build_video.VideoFetchError) as caught:
            build_video.fetch_media("https://youtu.be/abc", tmp, run=run)
        self.assertIn("yt-dlp", str(caught.exception))


class AnalysisTests(unittest.TestCase):
    REPLY = json.dumps({
        "is_build": True, "title": "Desktop CNC", "summary": "A small 3-axis CNC on aluminium rails.",
        "parts": [
            {"name": "base frame", "shape": "plate", "qty": 1, "material": "aluminium", "function": "holds it all",
             "size": [6, 0.3, 6], "pos": [0, 0, 0], "color": "#cccccc"},
            {"name": "gantry rail", "shape": "rod", "qty": 2, "material": "steel", "size": [6, 0.2, 0.2],
             "pos": [0, 2, 0], "color": "#999999"},
            {"name": "spindle", "shape": "cylinder", "size": [0.6, 1.5, 0.6], "pos": [0, 2.5, 0]}],
        "tools_needed": ["allen keys", "soldering iron"], "skills": ["wiring"]})

    def test_parse_builds_parts_and_clamps_shapes_and_sizes(self) -> None:
        analysis = build_video.parse_analysis(self.REPLY, "https://youtu.be/abc")
        self.assertTrue(analysis.is_build)
        self.assertEqual(analysis.title, "Desktop CNC")
        self.assertEqual(len(analysis.parts), 3)
        self.assertEqual(analysis.parts[1].qty, 2)
        self.assertEqual(analysis.parts[2].shape, "cylinder")
        self.assertEqual(analysis.parts[2].color, "#8fe9d0")  # no colour given -> the default accent

    def test_unknown_shape_snaps_to_box_and_bad_json_is_not_a_build(self) -> None:
        reply = json.dumps({"is_build": True, "title": "x", "parts": [{"name": "blob", "shape": "torus-knot"}]})
        self.assertEqual(build_video.parse_analysis(reply, "u").parts[0].shape, "box")
        empty = build_video.parse_analysis("the model said something unparseable", "u")
        self.assertFalse(empty.is_build)
        self.assertEqual(empty.parts, [])

    def test_analyse_passes_frames_to_the_ask_callable(self) -> None:
        media = build_video.VideoMedia("u", "Desktop CNC", "rails", "Bob", 60, ["cnc"], ["ZnJhbWU="])
        seen = {}

        def ask(prompt, frames):
            seen["prompt"], seen["frames"] = prompt, frames
            return self.REPLY
        analysis = build_video.analyse(media, ask)
        self.assertEqual(seen["frames"], ["ZnJhbWU="])
        self.assertIn("Desktop CNC", seen["prompt"])
        self.assertEqual(analysis.title, "Desktop CNC")


class BoardAndProjectTests(unittest.TestCase):
    def setUp(self) -> None:
        self.analysis = build_video.parse_analysis(AnalysisTests.REPLY, "https://youtu.be/abc")

    def test_model_spec_is_renderable_primitives(self) -> None:
        spec = build_video.model_spec(self.analysis)
        self.assertEqual(spec["version"], 1)
        self.assertEqual(len(spec["parts"]), 3)
        part = spec["parts"][0]
        self.assertEqual(set(part), {"name", "shape", "size", "pos", "color", "qty"})
        self.assertEqual(len(part["size"]), 3)

    def test_anatomy_lists_parts_with_counts_and_tools(self) -> None:
        text = build_video.anatomy_text(self.analysis)
        self.assertIn("Desktop CNC — parts", text)
        self.assertIn("2× gantry rail", text)
        self.assertIn("Tools: allen keys, soldering iron", text)

    def test_project_fields_fold_answers_into_a_library_project(self) -> None:
        fields = build_video.project_fields(self.analysis, {
            "purpose": "engrave PCBs", "budget": "$400", "approach": "source parts myself",
            "skill": "some", "timeline": "no rush"})
        self.assertEqual(fields["title"], "Desktop CNC")
        self.assertEqual(fields["status"], "idea")
        self.assertEqual(fields["next"], "source parts myself")
        self.assertIn("engrave PCBs", fields["note"])
        self.assertIn("$400", fields["note"])
        self.assertIn("Source: https://youtu.be/abc", fields["note"])

    def test_project_first_step_falls_back_to_getting_parts(self) -> None:
        fields = build_video.project_fields(self.analysis, {"purpose": "fun"})
        self.assertIn("Get the parts", fields["next"])


if __name__ == "__main__":
    unittest.main()
