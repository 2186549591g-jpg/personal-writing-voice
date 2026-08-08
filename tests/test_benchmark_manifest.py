from __future__ import annotations

import json
import unittest
from pathlib import Path


class BenchmarkManifestTests(unittest.TestCase):
    def test_six_genres_and_four_scenarios_each(self) -> None:
        path = Path(__file__).resolve().parent / "benchmarks" / "manifest.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(6, len(data["genres"]))
        for genre in data["genres"]:
            self.assertEqual(
                {"title_only", "material_rich", "existing_draft", "negative_calibration"},
                set(genre["scenarios"]),
            )
        self.assertEqual(24, sum(len(item["scenarios"]) for item in data["genres"]))


if __name__ == "__main__":
    unittest.main()
