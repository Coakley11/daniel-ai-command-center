"""AMI and Basketball Companion use the approved emblems in Command Center."""

from __future__ import annotations

import base64
import hashlib
import json
import unittest
from pathlib import Path

from app_branding import app_brand_html, app_icon, app_logo_data_uri

ROOT = Path(__file__).resolve().parents[1]


class AmiBasketballLogoTests(unittest.TestCase):
    def test_emblems_match_manifest(self) -> None:
        manifest = json.loads((ROOT / "branding" / "logos" / "approved_manifest.json").read_text(encoding="utf-8"))
        for key in ("nba", "applied_intelligence"):
            raw = base64.b64decode(app_logo_data_uri(key).split(",", 1)[1])
            self.assertEqual(hashlib.sha256(raw).hexdigest(), manifest[key]["sha256"], key)

    def test_alt_text_names_the_product(self) -> None:
        self.assertIn('alt="Basketball Companion logo"', app_brand_html("nba", "cc-continue-logo"))
        self.assertIn('alt="AMI logo"', app_brand_html("applied_intelligence", "cc-section-logo"))

    def test_emoji_identity_is_kept_for_fallbacks(self) -> None:
        self.assertEqual(app_icon("nba"), "🏀")
        self.assertEqual(app_icon("applied_intelligence"), "📐")

    def test_recent_ami_questions_heading_uses_logo(self) -> None:
        src = (ROOT / "ai_command_center.py").read_text(encoding="utf-8")
        block = src[src.index("def _render_recent_ami_questions"):src.index("def _render_coach_insights")]
        self.assertIn('app_brand_html("applied_intelligence", "cc-section-logo"', block)
        self.assertEqual(block.count("Recent AMI Questions</div>"), 1)


if __name__ == "__main__":
    unittest.main()
