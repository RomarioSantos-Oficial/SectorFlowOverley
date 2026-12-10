from __future__ import annotations

import unittest

from src.ui.update_check import is_newer, parse_release_payload, parse_version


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


if __name__ == "__main__":
    unittest.main()
