"""Versao 1.3 consistente em todas as fontes espelhadas."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class Version13Tests(unittest.TestCase):
    def test_version_everywhere(self) -> None:
        version_py = (ROOT / "src/version.py").read_text(encoding="utf-8")
        self.assertIn('VERSION = "1.3"', version_py)

        header = json.loads(
            (ROOT / "src/config/menu_header.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(header["version"], "1.3")
        self.assertIn("VERSÃO 1.3", header["update_note"])

        installer = (ROOT / "build/sectorflow_installer.iss").read_text(
            encoding="utf-8"
        )
        self.assertIn('#define MyAppVersion "1.3"', installer)

        version_info = (ROOT / "build/version_info.txt").read_text(
            encoding="utf-8"
        )
        self.assertIn("(1, 3, 0, 0)", version_info)
        self.assertIn("'1.3'", version_info)

        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertIn("## 1.3", changelog)
        for section in (
            "### Melhorias",
            "### Alterações",
            "### Correções de erros",
        ):
            self.assertIn(section, changelog)

        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("**1.3**", readme)
        self.assertNotIn("1.2.1", readme)


if __name__ == "__main__":
    unittest.main()
