"""Task modes and task-level workflow records."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any, Dict


WORKFLOW_SCHEMA_VERSION = 1
WORKFLOW_FILENAME = "workflow.json"
MODES = {"fast", "standard", "publish"}
MODE_ALIASES = {
    "快速": "fast",
    "快速写": "fast",
    "fast": "fast",
    "正常": "standard",
    "正常写": "standard",
    "标准": "standard",
    "standard": "standard",
    "发表": "publish",
    "准备发表": "publish",
    "publish": "publish",
}


def normalize_mode(value: str) -> str:
    mode = MODE_ALIASES.get(value.strip().lower(), value.strip().lower())
    if mode not in MODES:
        raise ValueError(f"unsupported writing mode: {value}")
    return mode


def workflow_path(task_directory: Path) -> Path:
    return task_directory / WORKFLOW_FILENAME


def build_workflow(author: str, style: str, task_id: str, mode: str) -> Dict[str, Any]:
    normalized = normalize_mode(mode)
    return {
        "schema_version": WORKFLOW_SCHEMA_VERSION,
        "author_id": author,
        "style_id": style,
        "task_id": task_id,
        "mode": normalized,
        "created_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "status": "prepared",
        "permanent_rule_promotion_allowed": False,
    }


def read_workflow(task_directory: Path) -> Dict[str, Any] | None:
    path = workflow_path(task_directory)
    if not path.exists():
        return None
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"workflow record must be an object: {path}")
    return value


def write_workflow(task_directory: Path, record: Dict[str, Any]) -> Path:
    path = workflow_path(task_directory)
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path
