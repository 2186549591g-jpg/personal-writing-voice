from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from pwv_core import influence  # noqa: E402


def feature(layer: str = "reasoning", intensity: str = "medium") -> tuple[str, dict]:
    return layer, {
        "description": "先承认真实边界，再推进核心判断",
        "evidence": {"quote": "我只能先把问题放在这里", "locator": "第4段末句"},
        "suitability": "适合保留作者的犹豫和边界",
        "transfer_position": "核心转折",
        "intensity": intensity,
        "risks": ["不得制造虚假犹豫"],
        "transferable": True,
        "post_status": "planned",
    }


def source(
    *,
    title: str = "来源A",
    style: str = "wechat-reflection",
    role: str = "thinking",
    language_status: str = "zh_original",
    originality_status: str = "original",
    published: str = "2016-05-01",
    layer: str = "reasoning",
    intensity: str = "medium",
) -> dict:
    features = influence.empty_features()
    feature_layer, value = feature(layer, intensity)
    features[feature_layer].append(value)
    return influence.normalize_v2_record(
        {
            "schema_version": 2,
            "author_id": "cc",
            "style_id": style,
            "task_id": "task-1",
            "selected": True,
            "title": title,
            "url": f"https://example.com/{title}",
            "publication_date": published,
            "author_or_publication": "作者 / 刊物",
            "source_role": role,
            "language_status": language_status,
            "publication_type": "essay",
            "originality_status": originality_status,
            "genre_fit": "high",
            "reader_fit": "high",
            "topic_fit": "high",
            "quality_signals": ["original_source_verified"],
            "risk_flags": [],
            "features": features,
            "do_not_borrow": ["标志性开头", "独特比喻", "完整结构路径"],
            "style_compatibility": "compatible",
        }
    )


class InfluenceV2Tests(unittest.TestCase):
    def test_non_chinese_original_cannot_be_language_source(self) -> None:
        record = source(role="language", language_status="zh_translation", layer="lexical")
        errors, _warnings = influence.validate_record(record, active_style="wechat-reflection")
        self.assertTrue(any("language source must be zh_original" in item for item in errors))
        self.assertTrue(any("cannot transfer Chinese lexical" in item for item in errors))

    def test_translation_can_be_fact_source_without_language_transfer(self) -> None:
        record = source(
            role="fact",
            language_status="zh_translation",
            originality_status="original",
            layer="reasoning",
        )
        errors, _warnings = influence.validate_record(record, active_style="wechat-reflection")
        self.assertEqual([], errors)

    def test_unverified_repost_cannot_be_core_language_source(self) -> None:
        record = source(role="language", originality_status="repost", layer="sentence")
        record["quality_signals"] = []
        errors, warnings = influence.validate_record(record, active_style="wechat-reflection")
        self.assertTrue(any("language source must trace" in item for item in errors))
        self.assertTrue(any("repost has no verified" in item for item in warnings))

    def test_v1_migration_is_lossless_and_nontransferable(self) -> None:
        v1 = {
            "schema_version": 1,
            "author_id": "cc",
            "style_id": "wechat-reflection",
            "task_id": "task-1",
            "selected": True,
            "title": "旧记录",
            "url": "https://example.com/old",
            "publication_date": "2015-01-01",
            "author_or_publication": "旧刊",
            "topic_fit": "同题材",
            "craft_patterns": "从具体困境起笔",
            "do_not_borrow": "不复制原句",
            "application_plan": "开头提醒",
            "custom_field": {"must": "survive"},
        }
        migrated = influence.migrate_v1_record(v1)
        self.assertEqual(2, migrated["schema_version"])
        self.assertEqual(v1, migrated["legacy_v1"])
        self.assertFalse(migrated["features"]["reasoning"][0]["transferable"])

    def test_style_source_cannot_leak(self) -> None:
        record = source(style="academic-plain")
        errors, _warnings = influence.validate_record(record, active_style="wechat-reflection")
        self.assertTrue(any("not active style" in item for item in errors))

    def test_transferable_feature_requires_evidence(self) -> None:
        record = source()
        record["features"]["reasoning"][0]["evidence"]["quote"] = ""
        errors, _warnings = influence.validate_record(record, active_style="wechat-reflection")
        self.assertTrue(any("lacks short evidence" in item for item in errors))

    def test_do_not_borrow_is_required(self) -> None:
        record = source()
        record["do_not_borrow"] = []
        errors, _warnings = influence.validate_record(record, active_style="wechat-reflection")
        self.assertTrue(any("do_not_borrow cannot be empty" in item for item in errors))

    def test_candidate_status_is_explicit_and_not_selected(self) -> None:
        record = source()
        record["selection_status"] = "candidate"
        normalized = influence.normalize_v2_record(record)
        self.assertEqual("candidate", normalized["selection_status"])
        self.assertFalse(normalized["selected"])

    def test_feature_confidence_is_recorded(self) -> None:
        record = source()
        normalized = influence.normalize_v2_record(record)
        self.assertEqual("medium", normalized["features"]["reasoning"][0]["confidence"])

    def test_multiple_high_intensity_sources_are_blocked(self) -> None:
        records = [
            source(title="A", intensity="high"),
            source(title="B", intensity="high"),
            source(title="C", intensity="low"),
        ]
        errors, _warnings, _selected = influence.validate_task_records(
            records, "publish", "wechat-reflection"
        )
        self.assertTrue(any("multiple sources" in item for item in errors))

    def test_publish_requires_pre2017_chinese_original(self) -> None:
        records = [
            source(title="A", published="2024-01-01"),
            source(title="B", published="2024-02-01"),
            source(title="C", published="2024-03-01"),
        ]
        errors, _warnings, _selected = influence.validate_task_records(
            records, "publish", "wechat-reflection"
        )
        self.assertTrue(any("on or before 2016-12-31" in item for item in errors))

    def test_standard_accepts_three_features_from_one_source(self) -> None:
        record = source()
        base = copy.deepcopy(record["features"]["reasoning"][0])
        for index in range(2):
            extra = copy.deepcopy(base)
            extra["description"] += str(index)
            extra.pop("feature_id", None)
            record["features"]["reasoning"].append(extra)
        record = influence.normalize_v2_record(record)
        errors, _warnings, _selected = influence.validate_task_records(
            [record], "standard", "wechat-reflection"
        )
        self.assertEqual([], errors)


if __name__ == "__main__":
    unittest.main()
