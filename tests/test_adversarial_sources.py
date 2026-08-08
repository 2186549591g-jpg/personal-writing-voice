from __future__ import annotations

import sys
import unittest
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from pwv_core import influence  # noqa: E402
from test_influence_v2 import source  # noqa: E402


class AdversarialSourceTests(unittest.TestCase):
    def test_seo_source_is_rejected(self) -> None:
        record = source()
        record["risk_flags"] = ["suspected_seo"]
        errors, _warnings = influence.validate_record(record, active_style="wechat-reflection")
        self.assertTrue(any("hard risk flags" in item for item in errors))

    def test_suspected_ai_source_is_rejected(self) -> None:
        record = source()
        record["risk_flags"] = ["suspected_ai"]
        errors, _warnings = influence.validate_record(record, active_style="wechat-reflection")
        self.assertTrue(any("suspected_ai" in item for item in errors))

    def test_aggregation_is_not_language_original(self) -> None:
        record = source(role="language", originality_status="aggregation", layer="lexical")
        errors, _warnings = influence.validate_record(record, active_style="wechat-reflection")
        self.assertTrue(any("language source must trace" in item for item in errors))

    def test_beautiful_but_incompatible_source_is_style_conflict(self) -> None:
        record = source()
        record["style_compatibility"] = "conflict"
        errors, _warnings = influence.validate_record(record, active_style="wechat-reflection")
        self.assertTrue(any("conflicts with the active author style" in item for item in errors))


if __name__ == "__main__":
    unittest.main()
