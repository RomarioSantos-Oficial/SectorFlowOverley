from __future__ import annotations

import unittest

from src.ui.update_check import (
    is_newer,
    parse_overtake_html,
    parse_release_payload,
    parse_version,
    pick_newest,
)


class UpdateCheckTests(unittest.TestCase):
    def test_parse_version(self) -> None:
        self.assertEqual(parse_version("v1.2.3"), (1, 2, 3))
        self.assertEqual(parse_version("1.3"), (1, 3, 0))
        self.assertIsNone(parse_version("sem versao"))

    def test_is_newer(self) -> None:
        self.assertTrue(is_newer("1.2.2", "1.2.1"))
        self.assertTrue(is_newer("v2.0.0", "1.9.9"))
        self.assertFalse(is_newer("1.2.1", "1.2.1"))
        self.assertFalse(is_newer("1.2.0", "1.2.1"))

    def test_parse_release_payload(self) -> None:
        payload = {
            "tag_name": "v1.3.0",
            "html_url": "https://example.test/releases/v1.3.0",
            "body": "Novidades",
        }
        info = parse_release_payload(payload, current="1.2.1")
        self.assertIsNotNone(info)
        self.assertEqual(info.version, "1.3.0")
        self.assertIsNone(parse_release_payload(payload, current="1.3.0"))
        self.assertIsNone(parse_release_payload({"tag_name": "x"}, current="1.2.1"))
        self.assertIsNone(parse_release_payload(None, current="1.2.1"))


    def test_overtake_html(self) -> None:
        html = """
        <h3 class="structItem-title"><a href="/x">Version 1.3.0</a></h3>
        <time>Dec 8, 2026</time><span>18.000 €</span>
        <h3><a href="/y">1.2.5</a></h3>
        """
        info = parse_overtake_html(html, current="1.2.1")
        self.assertIsNotNone(info)
        self.assertEqual(info.version, "1.3.0")
        self.assertEqual(info.source, "Overtake")
        self.assertIn("overtake.gg", info.url)
        self.assertIsNone(parse_overtake_html(html, current="1.3.0"))
        self.assertIsNone(parse_overtake_html("<p>sem versao</p>", current="1.2.1"))

    def test_pick_newest_between_sources(self) -> None:
        github = parse_release_payload(
            {"tag_name": "v1.3.0", "html_url": "https://example.test/gh"},
            current="1.2.1",
        )
        overtake = parse_overtake_html("<p>Version 1.4.0</p>", current="1.2.1")
        self.assertEqual(pick_newest([github, overtake]).source, "Overtake")
        self.assertEqual(pick_newest([overtake, github]).version, "1.4.0")
        self.assertEqual(pick_newest([github, None]).source, "GitHub")
        self.assertIsNone(pick_newest([None, None]))

    def test_draft_and_prerelease_ignored(self) -> None:
        self.assertIsNone(parse_release_payload(
            {"tag_name": "v9.9.9", "draft": True}, current="1.2.1"))
        self.assertIsNone(parse_release_payload(
            {"tag_name": "v9.9.9", "prerelease": True}, current="1.2.1"))


if __name__ == "__main__":
    unittest.main()
