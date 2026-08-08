from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path


SKILL = Path(__file__).resolve().parents[1]
CLI = SKILL / "scripts" / "pwv.py"


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        text=True,
        encoding="utf-8",
        capture_output=True,
        check=False,
    )


class V5CliTests(unittest.TestCase):
    def test_publish_workflow_passes_with_three_role_separated_sources(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            library = Path(temp) / "profiles"
            common = ["--library-root", str(library), "--yes"]
            prepared = run_cli(
                *common,
                "prepare-task",
                "--author",
                "cc",
                "--style",
                "wechat-reflection",
                "--task-id",
                "publish-task",
                "--mode",
                "publish",
                "--title",
                "教育与技术",
            )
            self.assertEqual(0, prepared.returncode, prepared.stderr + prepared.stdout)
            source_specs = [
                ("语言源", "language", "lexical", "2016-05-01"),
                ("思维源", "thinking", "reasoning", "2018-05-01"),
                ("结构源", "structure", "rhythm", "2019-05-01"),
            ]
            for index, (title, role, layer, date) in enumerate(source_specs, 1):
                feature_file = Path(temp) / f"feature-{index}.json"
                feature_file.write_text(
                    json.dumps(
                        {
                            layer: [
                                {
                                    "description": f"{title}的可迁移机制",
                                    "evidence": {
                                        "quote": f"{title}短证据文本",
                                        "locator": f"第{index}段",
                                    },
                                    "suitability": "适合当前文章和读者",
                                    "transfer_position": ["开头", "核心转折", "结尾"][index - 1],
                                    "intensity": "medium" if index < 3 else "low",
                                    "risks": ["不得复制原场景或原结构"],
                                    "transferable": True,
                                    "post_status": "planned",
                                }
                            ]
                        },
                        ensure_ascii=False,
                    ),
                    encoding="utf-8",
                )
                added = run_cli(
                    *common,
                    "add-task-influence",
                    "--author",
                    "cc",
                    "--style",
                    "wechat-reflection",
                    "--task-id",
                    "publish-task",
                    "--title",
                    title,
                    "--url",
                    f"https://example.com/source-{index}",
                    "--publication-date",
                    date,
                    "--author-or-publication",
                    "作者 / 刊物",
                    "--topic-fit",
                    "high",
                    "--craft-patterns",
                    "结构化摘要",
                    "--do-not-borrow",
                    "标志性句子,独特比喻,完整结构",
                    "--application-plan",
                    "按迁移计划使用",
                    "--source-role",
                    role,
                    "--language-status",
                    "zh_original",
                    "--publication-type",
                    "essay",
                    "--originality-status",
                    "original",
                    "--genre-fit",
                    "high",
                    "--reader-fit",
                    "high",
                    "--quality-signal",
                    "original_source_verified",
                    "--features-file",
                    str(feature_file),
                )
                self.assertEqual(0, added.returncode, added.stderr + added.stdout)
            preflight = run_cli(
                *common,
                "draft-preflight",
                "--author",
                "cc",
                "--style",
                "wechat-reflection",
                "--task-id",
                "publish-task",
            )
            self.assertEqual(0, preflight.returncode, preflight.stderr + preflight.stdout)
            record = json.loads(
                (
                    Path(temp)
                    / "tasks"
                    / "cc"
                    / "publish-task"
                    / "draft-preflight.json"
                ).read_text(encoding="utf-8")
            )
            self.assertEqual(2, record["schema_version"])
            self.assertEqual(3, len(record["transfer_plan"]))

    def test_fast_prepare_preflight_and_check_draft(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            library = Path(temp) / "profiles"
            common = ["--library-root", str(library), "--yes"]
            prepared = run_cli(
                *common,
                "prepare-task",
                "--author",
                "cc",
                "--style",
                "wechat-reflection",
                "--task-id",
                "fast-task",
                "--mode",
                "fast",
                "--title",
                "短文",
            )
            self.assertEqual(0, prepared.returncode, prepared.stderr + prepared.stdout)
            preflight = run_cli(
                *common,
                "draft-preflight",
                "--author",
                "cc",
                "--style",
                "wechat-reflection",
                "--task-id",
                "fast-task",
            )
            self.assertEqual(0, preflight.returncode, preflight.stderr + preflight.stdout)
            draft = Path(temp) / "draft.md"
            draft.write_text("我还没有答案，只能先把问题说清楚。", encoding="utf-8")
            checked = run_cli(
                *common,
                "check-draft",
                "--author",
                "cc",
                "--style",
                "wechat-reflection",
                "--task-id",
                "fast-task",
                "--draft",
                str(draft),
            )
            self.assertEqual(0, checked.returncode, checked.stderr + checked.stdout)
            report = json.loads(checked.stdout)
            self.assertTrue(report["passed_deterministic_checks"])

    def test_preflight_created_after_draft_is_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            library = Path(temp) / "profiles"
            common = ["--library-root", str(library), "--yes"]
            self.assertEqual(
                0,
                run_cli(
                    *common,
                    "prepare-task",
                    "--author",
                    "cc",
                    "--style",
                    "plain",
                    "--task-id",
                    "late-task",
                    "--mode",
                    "fast",
                ).returncode,
            )
            draft = Path(temp) / "draft.md"
            draft.write_text("先写出的草稿。", encoding="utf-8")
            old = time.time() - 120
            os.utime(draft, (old, old))
            self.assertEqual(
                0,
                run_cli(
                    *common,
                    "draft-preflight",
                    "--author",
                    "cc",
                    "--style",
                    "plain",
                    "--task-id",
                    "late-task",
                ).returncode,
            )
            checked = run_cli(
                *common,
                "check-draft",
                "--author",
                "cc",
                "--style",
                "plain",
                "--task-id",
                "late-task",
                "--draft",
                str(draft),
            )
            self.assertEqual(1, checked.returncode)
            self.assertIn("recorded after the draft", checked.stdout)

    def test_v1_cli_migration_preserves_backup(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            library = Path(temp) / "profiles"
            influence_path = Path(temp) / "tasks" / "cc" / "legacy-task" / "influence.jsonl"
            influence_path.parent.mkdir(parents=True)
            original = {
                "schema_version": 1,
                "author_id": "cc",
                "style_id": "plain",
                "task_id": "legacy-task",
                "selected": True,
                "title": "旧文章",
                "url": "https://example.com/old",
                "publication_date": "2015-01-01",
                "author_or_publication": "旧刊",
                "topic_fit": "同题材",
                "craft_patterns": "从困境起笔",
                "do_not_borrow": "原句",
                "application_plan": "开头",
            }
            influence_path.write_text(json.dumps(original, ensure_ascii=False) + "\n", encoding="utf-8")
            migrated = run_cli(
                "--library-root",
                str(library),
                "--yes",
                "migrate-influence",
                "--author",
                "cc",
                "--task-id",
                "legacy-task",
                "--write",
            )
            self.assertEqual(0, migrated.returncode, migrated.stderr + migrated.stdout)
            value = json.loads(influence_path.read_text(encoding="utf-8").strip())
            self.assertEqual(original, value["legacy_v1"])
            self.assertTrue((influence_path.parent / "influence.v1.jsonl").exists())

    def test_learn_feedback_does_not_promote(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            library = Path(temp) / "profiles"
            common = ["--library-root", str(library), "--yes"]
            self.assertEqual(
                0,
                run_cli(*common, "init-author", "--author", "cc").returncode,
            )
            self.assertEqual(
                0,
                run_cli(
                    *common,
                    "new-style",
                    "--author",
                    "cc",
                    "--style",
                    "plain",
                ).returncode,
            )
            learned = run_cli(
                *common,
                "learn-feedback",
                "--author",
                "cc",
                "--style",
                "plain",
                "--feedback",
                "开头不要先讲时代背景。",
            )
            self.assertEqual(0, learned.returncode, learned.stderr + learned.stdout)
            profile = library / "cc" / "styles" / "plain.md"
            text = profile.read_text(encoding="utf-8")
            self.assertIn("Candidate:", text)
            self.assertNotIn("Adopted: 202", text)


if __name__ == "__main__":
    unittest.main()
