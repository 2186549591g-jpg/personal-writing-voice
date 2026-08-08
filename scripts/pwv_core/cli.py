#!/usr/bin/env python3
"""Personal Writing Voice V5 local profile CLI implementation.

This script intentionally uses only the Python standard library. It manages
Markdown profiles with small YAML-like frontmatter and performs explainable
draft checks. It does not call an LLM and does not browse the web.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence, Tuple

import revision_guard
from pwv_core import evaluation as influence_evaluation
from pwv_core import influence as influence_v2
from pwv_core import materials as materials_core
from pwv_core import tasks as task_workflow


SCHEMA_VERSION = "3"
RULE_SCHEMA_VERSION = 1
SUPPORTED_SCHEMA_VERSIONS = {"2", "3"}
VALID_ID = re.compile(r"^[a-z0-9][a-z0-9-]*$")
PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_LIBRARY_ROOT = PROJECT_ROOT / "profiles"
DEFAULT_CONTEXT_PACK_ROOT = PROJECT_ROOT / "context-packs"
PUBLIC_EXPORT_ITEMS = [
    "personal-writing-voice",
    "profiles.example",
    "README.md",
    "LICENSE",
    ".gitignore",
    "tests",
    "scripts",
]
PUBLIC_EXCLUDE_NAMES = {
    "profiles",
    "context-packs",
    "tasks",
    "private",
    "samples",
    "influence-notes",
    "__pycache__",
    "dist",
    "build",
}
PUBLIC_EXCLUDE_SUFFIXES = {".pyc"}
REQUIRED_GITIGNORE_RULES = ["/profiles/", "/context-packs/", "/tasks/", "/private/", "/samples/", "*.context.md"]
FORBIDDEN_GIT_PATHS = {"profiles", "context-packs", "tasks", "private", "samples", "influence-notes"}
RULE_LIFECYCLES = {"候选", "已采纳", "冲突", "已退休"}
GATE_STATUSES = {"遵守", "违反", "不适用", "规则冲突", "待审查"}
RULE_CHECK_MODES = {"字面", "正则", "语义", "人工确认", "literal", "regex", "semantic", "manual"}
RULE_KINDS = {"boundary", "instruction", "preference", "context", "example"}
RULE_PRIORITIES = {"critical", "high", "normal", "low"}
MATCH_SEMANTICS = {"forbid", "require"}
RULE_REQUIRED_FIELDS = (
    "rule_id", "scope", "strength", "lifecycle", "category", "source_text",
    "operational_rule", "applies_when", "check_mode", "source_refs", "supersedes",
    "examples",
)
AI_TERMS = [
    "总的来说",
    "综上所述",
    "值得注意的是",
    "与此同时",
    "此外",
    "首先",
    "其次",
    "最后",
    "赋能",
    "生态",
    "底层逻辑",
    "深度融合",
    "重要意义",
    "moreover",
    "furthermore",
    "it is worth noting",
    "in conclusion",
    "overall",
    "robust",
    "comprehensive",
    "seamless",
    "transformative",
]
EMPTY_ENDINGS = ["总之", "总的来说", "综上所述", "in conclusion", "overall", "未来可期", "共同努力"]
PRIVACY_PATTERNS = {
    "possible phone number": re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"),
    "possible mainland ID number": re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)"),
    "possible email address": re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}"),
}
PRE2017_INFLUENCE_CUTOFF = dt.date(2016, 12, 31)
PRE2017_REQUIRED_STYLES = {"wechat-reflection"}
TASK_INFLUENCE_FILENAME = "influence.jsonl"
DRAFT_PREFLIGHT_FILENAME = "draft-preflight.json"
DRAFT_REVIEW_FILENAME = "draft-review.json"


def today() -> str:
    return dt.date.today().isoformat()


def ensure_id(value: str, label: str) -> str:
    if not VALID_ID.match(value):
        raise SystemExit(f"{label} must use lowercase letters, digits, and hyphens: {value}")
    return value


def library_root(args: argparse.Namespace) -> Path:
    if args.library_root:
        return Path(args.library_root).resolve()
    env_root = os.environ.get("PWV_LIBRARY_ROOT")
    if env_root:
        return Path(env_root).resolve()
    return DEFAULT_LIBRARY_ROOT.resolve()


def context_pack_root(root: Path) -> Path:
    return root.parent / "context-packs"


def task_root(root: Path) -> Path:
    return root.parent / "tasks"


def task_dir(root: Path, author: str, task_id: str) -> Path:
    return task_root(root) / author / task_id


def task_influence_path(root: Path, author: str, task_id: str) -> Path:
    return task_dir(root, author, task_id) / TASK_INFLUENCE_FILENAME


def draft_preflight_path(root: Path, author: str, task_id: str) -> Path:
    return task_dir(root, author, task_id) / DRAFT_PREFLIGHT_FILENAME


def requires_pre2017_influence(style: str) -> bool:
    return style in PRE2017_REQUIRED_STYLES


def parse_publication_date(value: str) -> dt.date:
    try:
        return dt.date.fromisoformat(value)
    except ValueError as exc:
        raise SystemExit(f"publication date must use YYYY-MM-DD: {value}") from exc


def read_task_influence_records(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    records: List[Dict[str, Any]] = []
    for line_number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip():
            continue
        try:
            record = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise SystemExit(f"{path}:{line_number}: invalid influence JSONL: {exc}") from exc
        if not isinstance(record, dict):
            raise SystemExit(f"{path}:{line_number}: influence record must be an object")
        records.append(record)
    return records


def write_task_influence_records(path: Path, records: Sequence[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(influence_v2.canonical_json(record) + "\n" for record in records),
        encoding="utf-8",
    )


def task_workflow_record(root: Path, author: str, task_id: str) -> Dict[str, Any] | None:
    try:
        return task_workflow.read_workflow(task_dir(root, author, task_id))
    except (ValueError, json.JSONDecodeError) as exc:
        raise SystemExit(str(exc)) from exc


def strict_influence_validation(
    root: Path,
    author: str,
    style: str,
    task_id: str,
    mode: str,
) -> Tuple[List[str], List[str], List[Dict[str, Any]]]:
    records = read_task_influence_records(task_influence_path(root, author, task_id))
    return influence_v2.validate_task_records(records, mode, style)


def validate_pre2017_influence(root: Path, author: str, style: str, task_id: str) -> Tuple[List[str], List[Dict[str, Any]]]:
    if not requires_pre2017_influence(style):
        return [], []
    path = task_influence_path(root, author, task_id)
    if not path.exists():
        return [f"missing mandatory pre-2017 influence record: {path}"], []
    errors: List[str] = []
    selected: List[Dict[str, Any]] = []
    required = (
        "title", "url", "publication_date", "author_or_publication", "topic_fit",
        "craft_patterns", "do_not_borrow", "application_plan",
    )
    for index, record in enumerate(read_task_influence_records(path), 1):
        if record.get("selected") is not True:
            continue
        missing = [field for field in required if not str(record.get(field, "")).strip()]
        if missing:
            errors.append(f"influence record {index} missing: {', '.join(missing)}")
            continue
        date_value = str(record["publication_date"])
        try:
            published = dt.date.fromisoformat(date_value)
        except ValueError:
            errors.append(f"influence record {index} has invalid publication_date: {date_value}")
            continue
        if published > PRE2017_INFLUENCE_CUTOFF:
            errors.append(f"influence record {index} is newer than 2016-12-31: {date_value}")
            continue
        if not re.match(r"^https?://", str(record["url"]).strip(), flags=re.IGNORECASE):
            errors.append(f"influence record {index} URL must start with http:// or https://")
            continue
        selected.append(record)
    if not selected and not errors:
        errors.append("no selected public influence source published on or before 2016-12-31")
    return errors, selected


def describe_private_confirmation(target: Path, purpose: str) -> str:
    return (
        "Personal Writing Voice is about to create or write private author material.\n\n"
        f"Purpose: {purpose}\n"
        f"Path: {target}\n\n"
        "This may contain real author profiles, samples, feedback, research notes, or context packs. "
        "Keep it out of public uploads. Use --yes only when you intentionally approve this write."
    )


def ask_gui_confirmation(message: str) -> bool | None:
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        answer = messagebox.askyesno("Create private writing data?", message)
        root.destroy()
        return bool(answer)
    except Exception:
        return None


def ask_terminal_confirmation(message: str) -> bool | None:
    if not sys.stdin or not sys.stdin.isatty():
        return None
    print(message)
    try:
        answer = input("Continue? Type y to create/write private files: ")
    except EOFError:
        return None
    return answer.strip().lower() == "y"


def confirm_private_write(args: argparse.Namespace, target: Path, purpose: str) -> bool:
    if getattr(args, "yes", False):
        return True
    message = describe_private_confirmation(target, purpose)
    decision = ask_gui_confirmation(message)
    if decision is None:
        decision = ask_terminal_confirmation(message)
    if decision:
        return True
    print("Refused to create private writing data without confirmation.")
    print("Run again with --yes for automation, or confirm manually in an interactive session.")
    return False


def confirm_if_missing(args: argparse.Namespace, target: Path, purpose: str) -> bool:
    if target.exists():
        return True
    return confirm_private_write(args, target, purpose)


def author_dir(root: Path, author: str) -> Path:
    return root / author


def style_path(root: Path, author: str, style: str) -> Path:
    return author_dir(root, author) / "styles" / f"{style}.md"


def styles_dir(root: Path, author: str) -> Path:
    return author_dir(root, author) / "styles"


def write_if_missing(path: Path, text: str, force: bool = False) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not force:
        return False
    path.write_text(text, encoding="utf-8")
    return True


def frontmatter(fields: Dict[str, str]) -> str:
    lines = ["---"]
    for key, value in fields.items():
        lines.append(f"{key}: {value}")
    lines.append("---")
    return "\n".join(lines) + "\n\n"


def parse_frontmatter(path: Path) -> Tuple[Dict[str, str], str]:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        return {}, text
    end = text.find("\n---", 4)
    if end == -1:
        return {}, text
    raw = text[4:end].strip().splitlines()
    fields: Dict[str, str] = {}
    for line in raw:
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        fields[key.strip()] = value.strip().strip('"').strip("'")
    body = text[end + len("\n---") :].lstrip("\r\n")
    return fields, body


def replace_frontmatter_field(text: str, key: str, value: str) -> str:
    if not text.startswith("---\n"):
        return text
    end = text.find("\n---", 4)
    if end == -1:
        return text
    header = text[:end].splitlines()
    replaced = False
    for index, line in enumerate(header):
        if line.startswith(f"{key}:"):
            header[index] = f"{key}: {value}"
            replaced = True
            break
    if not replaced:
        header.append(f"{key}: {value}")
    return "\n".join(header) + text[end:]


def split_terms(value: str) -> List[str]:
    value = value.strip().strip("-").strip()
    if not value or value.endswith(":"):
        return []
    parts = re.split(r"[,，、;；]\s*", value)
    return [part.strip() for part in parts if len(part.strip()) >= 2]


def body_section(body: str, heading: str) -> str:
    pattern = re.compile(rf"(?ms)^## {re.escape(heading)}\s*\n(.*?)(?=^## |\Z)")
    match = pattern.search(body)
    return match.group(1) if match else ""


def bullet_value(line: str) -> str:
    item = line.strip().lstrip("-").strip()
    if ":" in item:
        item = item.split(":", 1)[1].strip()
    return item


def extract_bullet_terms(body: str, section: str, labels: Sequence[str] | None = None) -> List[str]:
    text = body_section(body, section)
    terms: List[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line.startswith("-"):
            continue
        item = line.lstrip("-").strip()
        if labels and ":" in item:
            label, value = item.split(":", 1)
            if label.strip().lower() not in {label.lower() for label in labels}:
                continue
            terms.extend(split_terms(value))
        elif not labels:
            terms.extend(split_terms(bullet_value(line)))
    return unique(terms)


def unique(values: Iterable[str]) -> List[str]:
    seen = set()
    output = []
    for value in values:
        key = value.lower()
        if key not in seen:
            seen.add(key)
            output.append(value)
    return output


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def rules_dir(root: Path, author: str) -> Path:
    return author_dir(root, author) / "rules"


def rules_path(root: Path, author: str, scope: str, style: str | None = None) -> Path:
    if scope == "author":
        return rules_dir(root, author) / "author.jsonl"
    if scope == "style" and style:
        return rules_dir(root, author) / f"{style}.jsonl"
    raise ValueError(f"style is required for {scope} rules")


def task_rules_path(root: Path, author: str, task_id: str) -> Path:
    return task_dir(root, author, task_id) / "rules.jsonl"


def rule_id_for(rule: Dict[str, Any]) -> str:
    identity = "|".join(
        str(rule.get(key, ""))
        for key in ("scope", "category", "source_text", "operational_rule", "applies_when")
    )
    refs = canonical_json([
        {key: ref.get(key) for key in ("file", "line", "content_hash")}
        for ref in rule.get("source_refs", []) if isinstance(ref, dict)
    ])
    return "r-" + sha256_text(identity + "|" + refs)[:20]


def validate_rule_record(rule: Any, line_number: int = 0) -> List[str]:
    errors: List[str] = []
    if not isinstance(rule, dict):
        return [f"line {line_number}: rule must be a JSON object"]
    for field in RULE_REQUIRED_FIELDS:
        if field not in rule:
            errors.append(f"line {line_number}: missing rule field '{field}'")
    if not rule.get("rule_id"):
        errors.append(f"line {line_number}: empty rule_id")
    elif not VALID_ID.match(str(rule["rule_id"])):
        errors.append(f"line {line_number}: invalid rule_id: {rule['rule_id']}")
    if rule.get("scope") not in {"author", "style", "task"}:
        errors.append(f"line {line_number}: invalid scope: {rule.get('scope')}")
    if rule.get("strength") not in {"hard", "soft"}:
        errors.append(f"line {line_number}: invalid strength: {rule.get('strength')}")
    if rule.get("lifecycle") not in RULE_LIFECYCLES:
        errors.append(f"line {line_number}: invalid lifecycle: {rule.get('lifecycle')}")
    if not isinstance(rule.get("source_refs"), list):
        errors.append(f"line {line_number}: source_refs must be a list")
    if not isinstance(rule.get("supersedes"), list):
        errors.append(f"line {line_number}: supersedes must be a list")
    if not isinstance(rule.get("examples"), (list, dict)):
        errors.append(f"line {line_number}: examples must be a list or object")
    if rule.get("check_mode") not in RULE_CHECK_MODES:
        errors.append(f"line {line_number}: invalid check_mode: {rule.get('check_mode')}")
    if "rule_kind" in rule and rule["rule_kind"] not in RULE_KINDS:
        errors.append(f"line {line_number}: invalid rule_kind: {rule.get('rule_kind')}")
    if "phases" in rule and (not isinstance(rule["phases"], list) or not all(isinstance(item, str) for item in rule["phases"])):
        errors.append(f"line {line_number}: phases must be a list of strings")
    if "priority" in rule and rule["priority"] not in RULE_PRIORITIES:
        errors.append(f"line {line_number}: invalid priority: {rule.get('priority')}")
    if "match_semantics" in rule and rule["match_semantics"] not in MATCH_SEMANTICS:
        errors.append(f"line {line_number}: invalid match_semantics: {rule.get('match_semantics')}")
    return errors


def read_rules_jsonl(path: Path, *, missing_ok: bool = True) -> List[Dict[str, Any]]:
    if not path.exists():
        if missing_ok:
            return []
        raise SystemExit(f"Missing rule file: {path}")
    rules: List[Dict[str, Any]] = []
    seen: set[str] = set()
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except UnicodeDecodeError as exc:
        raise SystemExit(f"{path}: rules must be UTF-8 JSONL: {exc}") from exc
    for line_number, raw in enumerate(lines, 1):
        if not raw.strip():
            continue
        try:
            rule = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise SystemExit(f"{path}: invalid JSON on line {line_number}: {exc.msg}") from exc
        errors = validate_rule_record(rule, line_number)
        if errors:
            raise SystemExit(f"{path}: " + "; ".join(errors))
        rule_id = str(rule["rule_id"])
        if rule_id in seen:
            raise SystemExit(f"{path}: duplicate rule_id: {rule_id}")
        seen.add(rule_id)
        rules.append(rule)
    return rules


def write_rules_jsonl(path: Path, rules: Sequence[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(canonical_json(rule) + "\n" for rule in rules),
        encoding="utf-8",
    )


def rule_snapshot_hash(rules: Sequence[Dict[str, Any]]) -> str:
    return sha256_text("\n".join(canonical_json(rule) for rule in rules))


def all_rule_files(root: Path, author: str, style: str | None = None, task_id: str | None = None) -> List[Path]:
    paths = [rules_path(root, author, "author")]
    if style:
        paths.append(rules_path(root, author, "style", style))
    if task_id:
        paths.append(task_rules_path(root, author, task_id))
    return paths


def load_effective_rules(root: Path, author: str, style: str, task_id: str | None = None) -> List[Dict[str, Any]]:
    rules: List[Dict[str, Any]] = []
    seen: set[str] = set()
    for path in all_rule_files(root, author, style, task_id):
        for rule in read_rules_jsonl(path):
            if rule["lifecycle"] == "已退休":
                continue
            if rule["rule_id"] in seen:
                raise SystemExit(f"Duplicate effective rule_id across rule files: {rule['rule_id']}")
            seen.add(rule["rule_id"])
            rules.append(rule)
    return rules


def rule_is_blocking(rule: Dict[str, Any]) -> bool:
    return rule.get("lifecycle") in {"已采纳", "冲突"}


def rule_terms_for_mechanical_check(rule: Dict[str, Any]) -> List[str]:
    terms = rule.get("check_terms", [])
    if isinstance(terms, str):
        terms = [terms]
    return [str(term) for term in terms if str(term).strip()]


def mechanical_rule_review(text: str, rule: Dict[str, Any]) -> Dict[str, Any] | None:
    """Return deterministic evidence only for explicitly machine-checkable rules."""
    terms = rule_terms_for_mechanical_check(rule)
    mode = str(rule.get("check_mode", ""))
    semantics = rule.get("match_semantics")
    if not terms or semantics not in MATCH_SEMANTICS or mode not in {"字面", "literal", "正则", "regex"}:
        return None
    evidence = [hit for term in terms for hit in locate_text_evidence(text, term, mode)]
    violated = bool(evidence) if semantics == "forbid" else not bool(evidence)
    return {"status": "违反" if violated else "遵守", "evidence": evidence, "mechanical": True}


def locate_text_evidence(text: str, term: str, mode: str) -> List[Dict[str, Any]]:
    matches: List[Dict[str, Any]] = []
    pattern = re.compile(term) if mode in {"正则", "regex"} else None
    for paragraph_number, paragraph in enumerate(split_paragraphs(text), 1):
        hit = pattern.search(paragraph) if pattern else re.search(re.escape(term), paragraph, re.I)
        if hit:
            matches.append({
                "location": f"paragraph {paragraph_number}",
                "quote": hit.group(0),
                "reason": "mechanical prefill; confirm in context",
            })
            break
    return matches


def declared_styles(index: Path) -> List[str]:
    if not index.exists():
        return []
    _, body = parse_frontmatter(index)
    for raw in body.splitlines():
        line = raw.strip()
        if line.lower().startswith("- existing style profiles:"):
            return split_terms(line.split(":", 1)[1])
    return []


def actual_styles(root: Path, author: str) -> List[str]:
    directory = styles_dir(root, author)
    if not directory.exists():
        return []
    return sorted(path.stem for path in directory.glob("*.md"))


def sync_index_styles(root: Path, author: str) -> None:
    index = author_dir(root, author) / "index.md"
    styles = actual_styles(root, author)
    if not index.exists() or not styles:
        return
    text = index.read_text(encoding="utf-8")
    styles_text = ", ".join(styles)
    lines = text.splitlines()
    replaced = False
    for idx, line in enumerate(lines):
        if line.strip().lower().startswith("- existing style profiles:"):
            prefix = line[: len(line) - len(line.lstrip())]
            lines[idx] = f"{prefix}- Existing style profiles: {styles_text}"
            replaced = True
        if line.strip().lower().startswith("- last updated:"):
            prefix = line[: len(line) - len(line.lstrip())]
            lines[idx] = f"{prefix}- Last updated: {today()}"
    if not replaced:
        for idx, line in enumerate(lines):
            if line.strip() == "## Author-Wide Constants":
                lines.insert(idx + 1, f"- Existing style profiles: {styles_text}")
                replaced = True
                break
    updated = "\n".join(lines) + ("\n" if text.endswith("\n") else "")
    updated = replace_frontmatter_field(updated, "updated_at", today())
    index.write_text(updated, encoding="utf-8")


def append_to_section(path: Path, heading: str, block: str) -> None:
    text = path.read_text(encoding="utf-8")
    pattern = re.compile(rf"(?ms)(^## {re.escape(heading)}\s*\n)(.*?)(?=^## |\Z)")
    match = pattern.search(text)
    block = block.rstrip() + "\n"
    if match:
        insert_at = match.end(2)
        separator = "" if text[:insert_at].endswith("\n") else "\n"
        text = text[:insert_at] + separator + block + text[insert_at:]
    else:
        text = text.rstrip() + f"\n\n## {heading}\n\n{block}"
    text = replace_frontmatter_field(text, "updated_at", today())
    path.write_text(text, encoding="utf-8")


def author_index_template(author: str, language: str) -> str:
    fields = {
        "schema_version": SCHEMA_VERSION,
        "type": "author_index",
        "author_id": author,
        "language": language,
        "state": "provisional",
        "created_at": today(),
        "updated_at": today(),
    }
    return frontmatter(fields) + f"""# Author Index: {author}

## Status

- Author ID: {author}
- Library state: provisional
- Last updated: {today()}
- Source evidence:

## Author-Wide Constants

- Preferred working language: {language}
- General audience fields:
- Recurring subjects:
- Permanent taboo words:
- Privacy boundaries:
- Ethical boundaries:
- Factual boundaries:
- General dislike of AI-like patterns:
- Existing style profiles: default

## Writing Philosophy

- Long-term writing principles:
- What the author refuses to fake:
- What makes an article worth writing:

## Durable Boundaries

- Private life boundaries:
- Fact and verification boundaries:
- Expression boundaries:
- Public release boundaries:

## Reader Relationships

- Familiar readers:
- First-time readers:
- Opposing or skeptical readers:
- Readers who should not be over-served:

## Cross-Style Notes

- Traits seen across multiple styles:
- Traits that must remain style-specific:
- Open questions:
"""


def style_template(author: str, style: str, language: str, purpose: str) -> str:
    fields = {
        "schema_version": SCHEMA_VERSION,
        "type": "style_profile",
        "author_id": author,
        "style_id": style,
        "language": language,
        "state": "provisional",
        "created_at": today(),
        "updated_at": today(),
    }
    return frontmatter(fields) + f"""# Style: {style}

## Style Identity

- Style ID: {style}
- Style name:
- Purpose: {purpose}
- Typical formats:
- Typical readers:
- Profile state: provisional
- Last updated: {today()}
- Source evidence:

## Audience And Reader Effect

- Primary readers:
- Reader situation:
- Desired reaction:
- What the reader should do, feel, or understand after reading:

## Stable Voice Traits

- Stance:
- Emotional temperature:
- Level of directness:
- Humor or irony:
- First-person use:
- Relationship with the reader:

## Structure Preferences

- Preferred openings:
- Preferred body structure:
- Preferred endings:
- Title or hook tendencies:
- Formats to avoid:

## Generative Moves

- Opening moves:
- Judgment moves:
- Turn moves:
- Closing moves:
- Moves to avoid:

## Material Habits

- Strong material sources:
- Personal experience:
- External evidence:
- Detail types that fit the author:
- Material gaps to ask about:
- Facts that must be verified before use:
- Things not to invent:

## Rhythm And Language

- Sentence rhythm:
- Paragraph shape:
- Transition habits:
- Vocabulary register:
- Recurring phrases or moves:
- Useful rough edges to preserve:

## Taboo List

- Words the author dislikes:
- Sentence shapes the author would not use:
- AI-like patterns to avoid:
- Tone boundaries:

## Influence Notes

- Preferred authors/articles:
- What to borrow at a high level:
- What not to borrow:

## Current Risks

- Where this style most easily becomes fake:
- Fake specificity risks:
- Fake emotion risks:
- Fake conclusion risks:
- Over-polish risks:

## Controlled Blends

- Allowed auxiliary styles:
- What auxiliary styles may contribute:
- What the primary style must always control:
- Forbidden blends:

## Rule Status

- Candidate:
- Adopted:
- Conflict:
- Retired:

## Calibration Log

- Classification confidence: low
- Why this belongs to this style:
- What should not leak into other styles:
- Most like the author:
- Least like the author:
- Corrections from the author:
- Rules to apply next time:

## Retired Rules

- Retired:
"""


def cmd_init_author(args: argparse.Namespace) -> int:
    root = library_root(args)
    author = ensure_id(args.author, "author")
    language = args.language
    if not confirm_if_missing(args, root, "create the private profile library root"):
        return 1
    base = author_dir(root, author)
    created = []
    for sub in ["research", "samples", "styles"]:
        (base / sub).mkdir(parents=True, exist_ok=True)
    if write_if_missing(base / "index.md", author_index_template(author, language), args.force):
        created.append(base / "index.md")
    if write_if_missing(
        base / "styles" / "default.md",
        style_template(author, "default", language, "General-purpose author voice profile."),
        args.force,
    ):
        created.append(base / "styles" / "default.md")
    print(f"Author library: {base}")
    for path in created:
        print(f"Created: {path}")
    if not created:
        print("No files changed.")
    return 0


def cmd_new_style(args: argparse.Namespace) -> int:
    root = library_root(args)
    author = ensure_id(args.author, "author")
    style = ensure_id(args.style, "style")
    if not confirm_if_missing(args, root, "create a private style profile"):
        return 1
    index = author_dir(root, author) / "index.md"
    if not index.exists():
        raise SystemExit(f"Author does not exist. Run init-author first: {author}")
    fields, _ = parse_frontmatter(index)
    language = args.language or fields.get("language", "zh")
    path = style_path(root, author, style)
    created = write_if_missing(path, style_template(author, style, language, args.purpose), args.force)
    sync_index_styles(root, author)
    print(("Created" if created else "Exists") + f": {path}")
    return 0


def cmd_list_styles(args: argparse.Namespace) -> int:
    root = library_root(args)
    author = ensure_id(args.author, "author")
    styles_dir = author_dir(root, author) / "styles"
    if not styles_dir.exists():
        raise SystemExit(f"No styles directory for author: {author}")
    for path in sorted(styles_dir.glob("*.md")):
        fields, _ = parse_frontmatter(path)
        state = fields.get("state", "?")
        language = fields.get("language", "?")
        print(f"{path.stem}\t{language}\t{state}\t{path}")
    return 0


def cmd_intake(args: argparse.Namespace) -> int:
    style_line = f"Style: {args.style}" if args.style else "Style: <new or existing style>"
    print(f"""# Fast Intake

Author: {args.author}
{style_line}

1. 读者是谁，读完后你希望他发生什么变化？
2. 给一段最像你的旧文字，或说一个你喜欢的作者/文章以及你喜欢的具体原因。
3. 你最不想要哪种 AI 味或哪类词句？
4. 这属于你已有的哪种写法，还是要单独存成一个新风格？

## Profile-Ready Notes

- Author-wide constants:
- Style-specific rules:
- Task-only constraints:
- Open questions:
""")
    return 0


def cmd_research_plan(args: argparse.Namespace) -> int:
    mode = getattr(args, "mode", None) or "publish"
    requirements = {
        "fast": "No mandatory external influence research.",
        "standard": "Select 1-2 sources and 3-4 evidence-backed transferable features.",
        "publish": (
            "Select 3-5 sources with distinct roles and 3-6 transferable features; "
            "include at least one verified zh_original source published on or before 2016-12-31."
        ),
    }
    print(f"""# Influence Research Plan

Author: {args.author}
Active style: {args.style}
Topic: {args.topic}
Mode: {mode}
Requirement: {requirements[mode]}

## Search Queries

- {args.topic} 中文 原创 essay
- {args.topic} 中文 commentary
- site:<trusted-domain> {args.topic} 2015

## Candidate Sources

- Title:
  URL:
  Date:
  Keep / reject:
  Reason:

## Selected Source

- Title:
  URL:
  Publication date:
  Source role: language / thinking / structure / counterexample / fact
  Language status: zh_original / zh_translation / unknown
  Originality status: original / repost / aggregation / unknown
  Genre / reader / topic fit:
  Quality signals:
  Risk flags:

## Four-Layer Evidence

- Lexical:
- Sentence:
- Reasoning progression:
- Article rhythm:
- Each transferable feature needs a short quote, locator, use position, intensity, and risk.

## Transfer Plan

- Use only 3-6 task-level features.
- Do not let multiple sources control the draft at high intensity.
- Record forbidden phrases, metaphors, sentence patterns, and full-structure paths.
- Run `add-task-influence`, then `draft-preflight`; do not start prose before it passes.

## Optional Profile-Ready Note

- Add only after explicit user confirmation that the pattern should persist.
""")
    return 0


def cmd_add_task_influence(args: argparse.Namespace) -> int:
    root = library_root(args)
    author = ensure_id(args.author, "author")
    style = ensure_id(args.style, "style")
    task_id = ensure_id(args.task_id, "task-id")
    published = parse_publication_date(args.publication_date)
    if getattr(args, "require_pre2017", False) and published > PRE2017_INFLUENCE_CUTOFF:
        print(
            "Influence source rejected: this task requires "
            f"publication on or before {PRE2017_INFLUENCE_CUTOFF.isoformat()}."
        )
        return 1
    if not re.match(r"^https?://", args.url.strip(), flags=re.IGNORECASE):
        print("Influence source rejected: --url must start with http:// or https://")
        return 1
    target = task_influence_path(root, author, task_id)
    if not confirm_if_missing(args, target.parent, "record mandatory task-specific influence research"):
        return 1
    target.parent.mkdir(parents=True, exist_ok=True)
    existing = read_task_influence_records(target)
    features = influence_v2.empty_features()
    if args.features_file:
        payload = json.loads(Path(args.features_file).read_text(encoding="utf-8"))
        if isinstance(payload, list):
            for item in payload:
                if not isinstance(item, dict) or item.get("layer") not in influence_v2.FEATURE_LAYERS:
                    raise SystemExit("features file list items require a valid 'layer'")
                features[item["layer"]].append({key: value for key, value in item.items() if key != "layer"})
        elif isinstance(payload, dict):
            raw_features = payload.get("features", payload)
            for layer in influence_v2.FEATURE_LAYERS:
                value = raw_features.get(layer, [])
                if not isinstance(value, list):
                    raise SystemExit(f"features file field '{layer}' must be a list")
                features[layer] = value
        else:
            raise SystemExit("features file must contain an object or list")
    elif args.feature_description or args.craft_patterns:
        layer = args.feature_layer
        features[layer].append(
            {
                "description": args.feature_description or args.craft_patterns,
                "evidence": {
                    "quote": args.evidence_quote or "",
                    "locator": args.evidence_locator or "",
                },
                "suitability": args.feature_suitability or args.application_plan,
                "transfer_position": args.feature_position or args.application_plan,
                "intensity": args.feature_intensity,
                "confidence": args.feature_confidence,
                "risks": influence_v2.string_list(args.feature_risk),
                "transferable": bool(args.transferable),
                "post_status": "planned",
            }
        )
    record = influence_v2.normalize_v2_record({
        "schema_version": influence_v2.INFLUENCE_SCHEMA_VERSION,
        "author_id": author,
        "style_id": style,
        "task_id": task_id,
        "selected": args.selected,
        "selection_status": args.selection_status or ("selected" if args.selected else "candidate"),
        "title": args.title.strip(),
        "url": args.url.strip(),
        "publication_date": published.isoformat(),
        "author_or_publication": args.author_or_publication.strip(),
        "source_role": args.source_role,
        "language_status": args.language_status,
        "publication_type": args.publication_type,
        "originality_status": args.originality_status,
        "genre_fit": args.genre_fit,
        "reader_fit": args.reader_fit,
        "topic_fit": args.topic_fit,
        "quality_signals": influence_v2.string_list(args.quality_signal),
        "risk_flags": influence_v2.string_list(args.risk_flag),
        "craft_patterns": args.craft_patterns.strip(),
        "features": features,
        "do_not_borrow": influence_v2.string_list(args.do_not_borrow),
        "application_plan": args.application_plan.strip(),
        "style_compatibility": args.style_compatibility,
        "recorded_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
    })
    record_errors, record_warnings = influence_v2.validate_record(record, active_style=style)
    if record_warnings:
        print("Influence source warnings:")
        for warning in record_warnings:
            print(f"- {warning}")
    if record_errors and record.get("selected"):
        print("Influence source rejected:")
        for error in record_errors:
            print(f"- {error}")
        return 1
    identity = (record["title"], record["url"], record["publication_date"])
    if any((item.get("title"), item.get("url"), item.get("publication_date")) == identity for item in existing):
        print(f"Influence source already recorded: {target}")
        return 0
    with target.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"Recorded mandatory task influence: {target}")
    return 0


def draft_preflight_errors(root: Path, author: str, style: str, task_id: str) -> Tuple[List[str], List[Dict[str, Any]]]:
    base = task_dir(root, author, task_id)
    errors: List[str] = []
    for name in ("brief.md", "materials.md"):
        if not (base / name).exists():
            errors.append(f"missing task file: {base / name}")
    workflow = task_workflow_record(root, author, task_id)
    if workflow:
        if workflow.get("author_id") != author or workflow.get("style_id") != style or workflow.get("task_id") != task_id:
            errors.append("task workflow identity does not match author/style/task")
        try:
            mode = task_workflow.normalize_mode(str(workflow.get("mode", "")))
        except ValueError as exc:
            errors.append(str(exc))
            mode = "standard"
        influence_errors, influence_warnings, selected = strict_influence_validation(
            root, author, style, task_id, mode
        )
        errors.extend(influence_errors)
        for warning in influence_warnings:
            print(f"Influence warning: {warning}")
    else:
        influence_errors, selected = validate_pre2017_influence(root, author, style, task_id)
        errors.extend(influence_errors)
    return errors, selected


def cmd_draft_preflight(args: argparse.Namespace) -> int:
    root = library_root(args)
    author = ensure_id(args.author, "author")
    style = ensure_id(args.style, "style")
    task_id = ensure_id(args.task_id, "task-id")
    errors, selected = draft_preflight_errors(root, author, style, task_id)
    if errors:
        print("Draft preflight blocked:")
        for error in errors:
            print(f"- {error}")
        return 1
    target = draft_preflight_path(root, author, task_id)
    if not confirm_if_missing(args, target.parent, "write a private pre-draft gate record"):
        return 1
    target.parent.mkdir(parents=True, exist_ok=True)
    rules = load_effective_rules(root, author, style, task_id)
    workflow = task_workflow_record(root, author, task_id)
    normalized_selected = [influence_v2.to_v2_record(item) for item in selected]
    record = {
        "schema_version": 2,
        "author_id": author,
        "style_id": style,
        "task_id": task_id,
        "mode": workflow.get("mode") if workflow else "legacy",
        "passed_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "rules_snapshot_sha256": rule_snapshot_hash(rules),
        "influence_snapshot_sha256": influence_v2.influence_snapshot(normalized_selected),
        "mandatory_pre2017_influence": bool(workflow and workflow.get("mode") == "publish") or requires_pre2017_influence(style),
        "selected_influence_sources": [
            {
                "title": item["title"],
                "url": item["url"],
                "publication_date": item["publication_date"],
                "source_id": item.get("source_id"),
                "source_role": item.get("source_role"),
            }
            for item in normalized_selected
        ],
        "transfer_plan": influence_v2.transfer_plan(normalized_selected),
    }
    target.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Draft preflight passed: {target}")
    if selected:
        for item in selected:
            print(f"- influence: {item['publication_date']} | {item['title']} | {item['url']}")
    return 0


def brief_template(author: str, task_id: str, style: str, title: str, reader: str, core_judgment: str) -> str:
    return f"""# Draft Brief: {task_id}

Author: {author}
Active style: {style}
Title/topic: {title}
Created at: {today()}

## Author State Brief

- Why write this now:
- Current real stance:
- Hesitation:
- Anger or pressure:
- Restraint:
- Risk boundary:

## Reader

- Primary reader: {reader}
- Reader situation:
- Reader resistance:
- Desired reader effect:

## Core Judgment

{core_judgment or "- Main judgment:"}

## Material List

- Known facts:
- Personal experience:
- Cases:
- Quotes:
- Numbers:
- To verify:
- Do not invent:
- Emotional anchors:
- Light-touch materials:
- Judgments requiring support:
- Questions that must remain open:

## Gaps

- Missing material:
- Missing verification:
- Missing personal stake:

## Boundaries

- Private details not to use:
- Claims not yet earned:
- Facts that require source checking:

## Next Questions

1. What concrete event, scene, or contradiction makes this worth writing?
2. Which fact or example would change the argument if it were false?
3. What should remain rough rather than polished flat?
"""


def materials_template(author: str, task_id: str) -> str:
    return f"""# Material Ledger: {task_id}

Author: {author}
Created at: {today()}

## Known Facts

## Personal Experience

## Cases

## Quotes

## Numbers

## To Verify

## Do Not Invent

## Emotional Anchors

## Light-Touch Materials

## Judgments Requiring Support

## Questions That Must Remain Open
"""


def reader_sim_template(author: str, task_id: str, style: str = "") -> str:
    return f"""# Reader Simulation: {task_id}

Author: {author}
Active style: {style}
Created at: {today()}

## Familiar Reader

- Where they keep reading:
- Where they drift:
- Where they believe the author:
- Where they resist:
- Sentence that stays:

## First-Time Reader

- Where they keep reading:
- Where they drift:
- Where they believe the author:
- Where they resist:
- Sentence that stays:

## Skeptical Opposing Reader

- Where they keep reading:
- Where they drift:
- Where they believe the author:
- Where they resist:
- Sentence that stays:
"""


def cmd_draft_brief(args: argparse.Namespace) -> int:
    root = library_root(args)
    author = ensure_id(args.author, "author")
    task_id = ensure_id(args.task_id, "task-id")
    style = ensure_id(args.style, "style")
    base = task_dir(root, author, task_id)
    if not confirm_if_missing(args, base, "create a private task brief and material ledger"):
        return 1
    base.mkdir(parents=True, exist_ok=True)
    brief = base / "brief.md"
    materials = base / "materials.md"
    write_if_missing(
        brief,
        brief_template(author, task_id, style, args.title or "", args.reader or "", args.core_judgment or ""),
        args.force,
    )
    write_if_missing(materials, materials_template(author, task_id), args.force)
    print(f"Wrote draft brief: {brief}")
    print(f"Wrote material ledger: {materials}")
    if requires_pre2017_influence(style):
        print(
            "Mandatory next step: research and record at least one same-topic public article "
            "published on or before 2016-12-31, then run draft-preflight before prose."
        )
    return 0


def influence_plan_template(author: str, style: str, task_id: str, mode: str, topic: str) -> str:
    return f"""# Influence Plan: {task_id}

Author: {author}
Active style: {style}
Mode: {mode}
Topic: {topic}
Created at: {today()}

## Search Boundaries

- Language influence must come from verified zh_original writing.
- Translation or foreign-language material may serve facts, not Chinese wording or syntax.
- Reject SEO farms, scraped copies, suspected batch-AI content, and untraceable reposts.

## Source Roles

- Anchor:
- Language:
- Thinking:
- Structure:
- Counterexample:

## Candidate Sources

- Title:
  - URL:
  - Date:
  - Source role:
  - Language/originality status:
  - Genre/reader/topic fit:
  - Quality signals:
  - Risk flags:

## Transfer Limits

- Keep only 3-6 evidence-backed task features.
- Record a short quote and locator for every transferable feature.
- Do not transfer signature wording, metaphors, recognizable cadence, or a full structure path.
- Do not allow multiple sources to control the draft at high intensity.
"""


def cmd_prepare_task(args: argparse.Namespace) -> int:
    root = library_root(args)
    author = ensure_id(args.author, "author")
    style = ensure_id(args.style, "style")
    task_id = ensure_id(args.task_id, "task-id")
    try:
        mode = task_workflow.normalize_mode(args.mode)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    base = task_dir(root, author, task_id)
    if not confirm_if_missing(args, base, "prepare a private V5 writing task"):
        return 1
    base.mkdir(parents=True, exist_ok=True)
    existing = task_workflow_record(root, author, task_id)
    if existing and not args.force:
        identity = (existing.get("author_id"), existing.get("style_id"), existing.get("mode"))
        if identity != (author, style, mode):
            print("Task already has a different workflow record; use --force only after checking the task.")
            return 1
    brief = base / "brief.md"
    materials = base / "materials.md"
    write_if_missing(
        brief,
        brief_template(
            author,
            task_id,
            style,
            args.title or "",
            args.reader or "",
            args.core_judgment or "",
        ),
        args.force,
    )
    write_if_missing(materials, materials_template(author, task_id), args.force)
    workflow = task_workflow.build_workflow(author, style, task_id, mode)
    workflow["title"] = args.title or ""
    workflow["reader"] = args.reader or ""
    workflow_path = task_workflow.write_workflow(base, workflow)
    if mode != "fast":
        write_if_missing(
            base / "influence-plan.md",
            influence_plan_template(author, style, task_id, mode, args.title or ""),
            args.force,
        )
    print(f"Prepared V5 task ({mode}): {base}")
    print(f"- workflow: {workflow_path}")
    print(f"- brief: {brief}")
    print(f"- materials: {materials}")
    if mode == "fast":
        print("Next: complete the brief/material boundaries, draft, then run check-draft.")
    elif mode == "standard":
        print("Next: record 1-2 screened sources and 3-4 evidence-backed features, then run draft-preflight.")
    else:
        print(
            "Next: record 3-5 role-separated sources, including one pre-2017 zh_original source, "
            "then run draft-preflight."
        )
    return 0


def cmd_migrate_influence(args: argparse.Namespace) -> int:
    root = library_root(args)
    author = ensure_id(args.author, "author")
    if args.task_id:
        task_id = ensure_id(args.task_id, "task-id")
        paths = [task_influence_path(root, author, task_id)]
    else:
        paths = sorted((task_root(root) / author).glob(f"*/{TASK_INFLUENCE_FILENAME}"))
    paths = [path for path in paths if path.exists()]
    if not paths:
        print("No influence records found.")
        return 0
    changed_total = 0
    for path in paths:
        original = read_task_influence_records(path)
        migrated = [influence_v2.to_v2_record(record) for record in original]
        changed = sum(1 for before, after in zip(original, migrated) if before != after)
        changed_total += changed
        print(f"{path}: {changed}/{len(original)} record(s) require V2 migration")
        if not args.write or not changed:
            continue
        if not confirm_if_missing(args, path.parent, "migrate private influence records to schema V2"):
            return 1
        backup = path.parent / "influence.v1.jsonl"
        if not backup.exists():
            write_task_influence_records(backup, original)
        write_task_influence_records(path, migrated)
        reread = read_task_influence_records(path)
        if len(reread) != len(original):
            raise SystemExit(f"lossless migration verification failed: {path}")
        for before, after in zip(original, reread):
            if before.get("schema_version") != influence_v2.INFLUENCE_SCHEMA_VERSION:
                if after.get("legacy_v1") != before:
                    raise SystemExit(f"legacy record preservation failed: {path}")
        print(f"Migrated with backup: {backup}")
    if not args.write:
        print("Dry run only; use --write to migrate.")
    print(f"Influence migration complete: {changed_total} record(s) affected.")
    return 0


MATERIAL_HEADINGS = materials_core.MATERIAL_HEADINGS


def cmd_add_material(args: argparse.Namespace) -> int:
    root = library_root(args)
    author = ensure_id(args.author, "author")
    task_id = ensure_id(args.task_id, "task-id")
    base = task_dir(root, author, task_id)
    if not confirm_if_missing(args, base, "write private task material"):
        return 1
    base.mkdir(parents=True, exist_ok=True)
    ledger = base / "materials.md"
    if not ledger.exists():
        ledger.write_text(materials_template(author, task_id), encoding="utf-8")
    heading = MATERIAL_HEADINGS[args.kind]
    source = f" source={args.source}" if args.source else ""
    block = f"- {today()} [{args.kind}{source}] {args.text.strip()}\n"
    append_to_section(ledger, heading, block)
    print(f"Added material to {heading}: {ledger}")
    return 0


def material_ledger_text(root: Path, author: str, task_id: str) -> str:
    path = task_dir(root, author, task_id) / "materials.md"
    if not path.exists():
        raise SystemExit(f"Missing material ledger: {path}")
    return path.read_text(encoding="utf-8")


def extract_registered_materials(ledger: str) -> Dict[str, List[str]]:
    materials: Dict[str, List[str]] = {heading: [] for heading in MATERIAL_HEADINGS.values()}
    for heading in materials:
        section = body_section(ledger, heading)
        for raw in section.splitlines():
            line = raw.strip()
            if line.startswith("-"):
                value = re.sub(r"^-\s*\d{4}-\d{2}-\d{2}\s*\[[^\]]+\]\s*", "", line)
                value = value.lstrip("-").strip()
                if value:
                    materials[heading].append(value)
    return materials


def material_fragments(values: Sequence[str]) -> List[str]:
    fragments: List[str] = []
    for value in values:
        cleaned = re.sub(r"\s+", " ", value).strip()
        if len(cleaned) >= 8:
            fragments.append(cleaned[:40])
        fragments.extend(re.findall(r"\d+(?:\.\d+)?%?|\d{4}年?|\d{4}-\d{1,2}-\d{1,2}", cleaned))
    return unique(fragments)


def check_material_risks(draft: str, ledger: str) -> List[str]:
    materials = extract_registered_materials(ledger)
    registered_blob = "\n".join(item for values in materials.values() for item in values)
    findings: List[str] = []
    for fragment in material_fragments(materials["To Verify"]):
        if fragment and fragment in draft:
            findings.append(f"pending material appears in draft: {fragment}")
    for fragment in material_fragments(materials["Do Not Invent"]):
        if fragment and fragment in draft:
            findings.append(f"do-not-invent material appears in draft: {fragment}")
    for number in unique(re.findall(r"\d+(?:\.\d+)?%?|\d{4}年?|\d{4}-\d{1,2}-\d{1,2}", draft)):
        if number not in registered_blob:
            findings.append(f"possible unregistered number/date: {number}")
    for quote in re.findall(r"[“\"]([^”\"]{8,})[”\"]", draft):
        if quote not in registered_blob:
            findings.append(f"possible unregistered quote: {quote[:40]}")
    return unique(findings)


def cmd_check_materials(args: argparse.Namespace) -> int:
    root = library_root(args)
    author = ensure_id(args.author, "author")
    task_id = ensure_id(args.task_id, "task-id")
    draft = Path(args.draft).read_text(encoding="utf-8")
    ledger = material_ledger_text(root, author, task_id)
    findings = check_material_risks(draft, ledger)
    if findings:
        print("Material check found risks:")
        for finding in findings:
            print(f"- {finding}")
        return 1
    print("Material check passed: no deterministic material risks found.")
    return 0


def split_paragraphs(text: str) -> List[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]


def count_matches(text: str, terms: Sequence[str]) -> List[str]:
    lowered = text.lower()
    hits = []
    for term in terms:
        if term.lower() in lowered:
            hits.append(term)
    return hits


def heading_count(text: str) -> int:
    return len(re.findall(r"(?m)^\s{0,3}#{1,6}\s+", text))


def list_marker_count(text: str) -> int:
    return len(re.findall(r"(?m)^\s*(?:[-*+]|\d+[.)])\s+", text))


def extract_style_taboo_terms(style_file: Path) -> List[str]:
    if not style_file.exists():
        return []
    _, body = parse_frontmatter(style_file)
    return extract_bullet_terms(body, "Taboo List")


def extract_author_taboo_terms(index: Path) -> List[str]:
    if not index.exists():
        return []
    _, body = parse_frontmatter(index)
    return extract_bullet_terms(
        body,
        "Author-Wide Constants",
        labels=["Permanent taboo words", "General dislike of AI-like patterns"],
    )


def style_signal_terms(style_file: Path) -> Dict[str, List[str]]:
    if not style_file.exists():
        return {"taboo": [], "typical_formats": [], "formats_to_avoid": [], "endings": []}
    _, body = parse_frontmatter(style_file)
    identity = body_section(body, "Style Identity")
    structure = body_section(body, "Structure Preferences")
    return {
        "taboo": extract_style_taboo_terms(style_file),
        "typical_formats": extract_terms_from_lines(identity, ["Typical formats"]),
        "formats_to_avoid": extract_terms_from_lines(structure, ["Formats to avoid"]),
        "endings": extract_terms_from_lines(structure, ["Preferred endings"]),
    }


def extract_terms_from_lines(text: str, labels: Sequence[str]) -> List[str]:
    wanted = {label.lower() for label in labels}
    terms: List[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line.startswith("-") or ":" not in line:
            continue
        label, value = line.lstrip("-").strip().split(":", 1)
        if label.strip().lower() in wanted:
            terms.extend(split_terms(value))
    return unique(terms)


def isolation_risks(root: Path, author: str, active_style: str, text: str) -> List[str]:
    risks: List[str] = []
    active = style_signal_terms(style_path(root, author, active_style))
    lowered = text.lower()
    for term in active["formats_to_avoid"]:
        if term.lower() in lowered:
            risks.append(f"active style forbids format: {term}")
    for style_file in sorted(styles_dir(root, author).glob("*.md")):
        other_style = style_file.stem
        if other_style == active_style:
            continue
        signals = style_signal_terms(style_file)
        for term in signals["taboo"]:
            if term.lower() in lowered:
                risks.append(f"{other_style} taboo appears: {term}")
        for label, terms in [
            ("typical format", signals["typical_formats"]),
            ("ending habit", signals["endings"]),
        ]:
            for term in terms:
                if term.lower() in lowered:
                    risks.append(f"possible {other_style} {label}: {term}")
    return unique(risks)


def evaluate_text(
    text: str,
    taboo_terms: Sequence[str] = (),
    isolation_terms: Sequence[str] = (),
) -> Tuple[Dict[str, int], List[str]]:
    paragraphs = split_paragraphs(text)
    para_lengths = [len(p) for p in paragraphs]
    ai_hits = count_matches(text, AI_TERMS)
    taboo_hits = count_matches(text, taboo_terms)
    headings = heading_count(text)
    lists = list_marker_count(text)
    ending_hits = count_matches(text[-500:], EMPTY_ENDINGS)
    digit_count = len(re.findall(r"\d", text))
    concrete_punct = len(re.findall(r"[：:《》“”\"（）()]", text))
    fixes: List[str] = []

    voice = 25
    if taboo_hits:
        voice -= min(10, 2 * len(taboo_hits))
        fixes.append("Remove author/style taboo terms: " + ", ".join(taboo_hits[:6]))
    if ai_hits:
        voice -= min(5, len(ai_hits))

    task = 10
    if len(text.strip()) < 300:
        task -= 2
        fixes.append("Draft is very short; verify it actually satisfies the task.")
    if not re.search(r"[？?]", text) and len(paragraphs) <= 2:
        task -= 1

    density = 20
    if digit_count + concrete_punct < 3:
        density -= 4
        fixes.append("Add concrete material: people, places, cases, numbers, scenes, or consequences.")
    if paragraphs:
        thin = sum(1 for p in paragraphs if len(p) < 80)
        if thin >= max(3, len(paragraphs) // 2):
            density -= 3
            fixes.append("Several paragraphs are too thin to add new information.")
    if len(set(ai_hits)) >= 4:
        density -= 2

    structure = 20
    if headings + lists > max(4, len(paragraphs)):
        structure -= 4
        fixes.append("Reduce headings or lists; the formatting is doing too much of the thinking.")
    if len(paragraphs) >= 4 and statistics.mean(para_lengths) > 0:
        spread = statistics.pstdev(para_lengths) / statistics.mean(para_lengths)
        if spread < 0.25:
            structure -= 3
            fixes.append("Vary paragraph length; the rhythm is unusually uniform.")
    if len(paragraphs) <= 1 and len(text) > 600:
        structure -= 3
        fixes.append("Break the draft into paragraphs with distinct jobs.")

    anti_ai = 15
    if ai_hits:
        anti_ai -= min(6, len(ai_hits))
        fixes.append("Replace generic AI-like scaffolding: " + ", ".join(ai_hits[:8]))
    if ending_hits:
        anti_ai -= min(3, len(ending_hits))
        fixes.append("Rewrite the ending so it lands on a specific implication instead of a summary slogan.")
    if re.search(r"(?m)^(在当今|随着.*发展|in today's|with the development)", text.strip(), re.I):
        anti_ai -= 2
        fixes.append("Open closer to the concrete matter; avoid broad era framing.")

    isolation = 10
    if taboo_hits:
        isolation -= min(4, len(taboo_hits))
    if isolation_terms:
        isolation -= min(6, 2 * len(isolation_terms))
        fixes.append("Check mechanical style-isolation risks: " + "; ".join(isolation_terms[:4]))
    if "What should not leak into other styles:" in text:
        isolation -= 2

    scores = {
        "Voice fit": max(0, voice),
        "Task fit": max(0, task),
        "Information density": max(0, density),
        "Structure": max(0, structure),
        "Anti-AI risk": max(0, anti_ai),
        "Style isolation": max(0, isolation),
    }
    if not fixes:
        fixes.append("No major mechanical risks found; do a human voice pass against the active style.")
    return scores, fixes


def format_evaluation(scores: Dict[str, int], fixes: Sequence[str]) -> str:
    maxima = {
        "Voice fit": 25,
        "Task fit": 10,
        "Information density": 20,
        "Structure": 20,
        "Anti-AI risk": 15,
        "Style isolation": 10,
    }
    overall = sum(scores.values())
    lines = [
        f"Overall: {overall}/100 mechanical screen",
        "Note: this is not an article-quality score; it only reports detectable mechanical risks.",
    ]
    for key in maxima:
        lines.append(f"{key}: {scores[key]}/{maxima[key]}")
    lines.append("Highest-risk fixes:")
    for fix in fixes[:8]:
        lines.append(f"- {fix}")
    return "\n".join(lines)


def editorial_findings(text: str) -> List[str]:
    paragraphs = split_paragraphs(text)
    findings: List[str] = []
    question_count = len(re.findall(r"[？?]", text))
    judgment_markers = re.findall(r"(我认为|问题在于|真正|不是.*而是|关键|代价|矛盾|therefore|because)", text, re.I)
    if len(text.strip()) < 500:
        findings.append("Worth-writing risk: the draft may be too short to develop a real judgment.")
    if not judgment_markers:
        findings.append("Core judgment risk: the draft has little explicit pressure or argument edge.")
    if question_count == 0 and len(paragraphs) >= 5:
        findings.append("Reader momentum risk: no questions or friction points interrupt the exposition.")
    if paragraphs and all(len(p) < 180 for p in paragraphs[: min(4, len(paragraphs))]):
        findings.append("Progression risk: early paragraphs may be moving by format instead of accumulating force.")
    if count_matches(text[-600:], EMPTY_ENDINGS):
        findings.append("Ending risk: the ending summarizes instead of leaving a specific aftertaste.")
    if not findings:
        findings.append("No obvious editorial risks found by deterministic checks; still do a human judgment pass.")
    return findings


def reader_experience_findings(text: str) -> List[str]:
    paragraphs = split_paragraphs(text)
    findings: List[str] = []
    if len(paragraphs) >= 3:
        first = paragraphs[0]
        if len(first) > 320:
            findings.append("First-time reader may drift in the opening paragraph before the situation becomes clear.")
        if not re.search(r"\d|“|”|我|我们|他|她|学生|老师|同事|朋友", first):
            findings.append("First-time reader may not see a concrete human or situation in the opening.")
    if list_marker_count(text) > 6:
        findings.append("Familiar reader may feel the piece is managed by outline rather than the author's mind.")
    if len(count_matches(text, AI_TERMS)) >= 4:
        findings.append("Skeptical reader may distrust the generic connective tissue.")
    if not findings:
        findings.append("No obvious reader-experience risks found by deterministic checks.")
    return findings


def format_editorial_evaluation(text: str) -> str:
    lines = ["# Editorial Judgment", "", "Highest-value edits:"]
    for finding in editorial_findings(text):
        lines.append(f"- {finding}")
    lines.extend(["", "Preserve roughness:", "- Keep any concrete hesitation, local detail, or earned discomfort that carries real stance."])
    lines.extend(["", "Delete false polish:", "- Remove claims that sound resolved before the material earns them."])
    return "\n".join(lines)


def format_full_evaluation(scores: Dict[str, int], fixes: Sequence[str], text: str) -> str:
    lines = [format_evaluation(scores, fixes), "", format_editorial_evaluation(text), "", "# Reader Experience"]
    for finding in reader_experience_findings(text):
        lines.append(f"- {finding}")
    return "\n".join(lines)


def cmd_evaluate_draft(args: argparse.Namespace) -> int:
    root = library_root(args)
    text = Path(args.draft).read_text(encoding="utf-8")
    taboo = []
    isolation = []
    if args.author and args.style:
        author = ensure_id(args.author, "author")
        style = ensure_id(args.style, "style")
        taboo = unique(
            extract_author_taboo_terms(author_dir(root, author) / "index.md")
            + extract_style_taboo_terms(style_path(root, author, style))
        )
        isolation = isolation_risks(root, author, style, text)
    scores, fixes = evaluate_text(text, taboo, isolation)
    if args.mode == "mechanical":
        print(format_evaluation(scores, fixes))
    elif args.mode == "editorial":
        print(format_editorial_evaluation(text))
    else:
        print(format_full_evaluation(scores, fixes, text))
    return 0


def rule_category(section: str, label: str) -> str:
    text = f"{section} {label}".lower()
    if any(term in text for term in ["private", "privacy", "私人", "隐私"]):
        return "隐私"
    if any(term in text for term in ["fact", "verify", "factual", "研究", "数据", "事实"]):
        return "真实性"
    if any(term in text for term in ["invent", "fake", "边界", "identity", "身份", "伪造"]):
        return "身份边界"
    if any(term in text for term in ["material", "case", "detail", "素材", "案例"]):
        return "素材"
    if any(term in text for term in ["structure", "opening", "ending", "paragraph", "段", "开头", "结尾"]):
        return "结构"
    if any(term in text for term in ["rhythm", "language", "vocabulary", "sentence", "词", "句"]):
        return "语言"
    if any(term in text for term in ["reader", "audience", "读者", "平台"]):
        return "平台"
    if any(term in text for term in ["style", "blend", "风格", "跨"]):
        return "文体隔离"
    return "文体"


def rule_strength(section: str, label: str, value: str) -> str:
    text = f"{section} {label} {value}".lower()
    hard_terms = [
        "不得", "不能", "禁止", "不编", "不伪造", "隐私", "private", "fact", "verify",
        "身份", "边界", "must", "never", "do not invent", "不进入公开",
    ]
    return "hard" if any(term in text for term in hard_terms) else "soft"


def rule_lifecycle_from_line(label: str) -> str:
    mapping = {"candidate": "候选", "adopted": "已采纳", "conflict": "冲突", "retired": "已退休"}
    return mapping.get(label.lower(), "已采纳")


def profile_rule_records(path: Path, scope: str, style: str | None = None) -> List[Dict[str, Any]]:
    raw_text = path.read_text(encoding="utf-8")
    _, body = parse_frontmatter(path)
    body_start = raw_text.find(body) if body else -1
    body_line_offset = raw_text[:body_start].count("\n") if body_start >= 0 else 0
    records: List[Dict[str, Any]] = []
    seen_sources: set[str] = set()
    current_section = ""
    ignored_labels = {
        "author id", "library state", "last updated", "source evidence", "style id", "style name",
        "purpose", "profile state", "classification confidence", "why this belongs to this style",
        "what should not leak into other styles", "most like the author", "least like the author",
        "corrections from the author", "rules to apply next time", "source", "url", "publication date",
    }
    lines = body.splitlines()
    for line_number, raw in enumerate(lines, 1):
        heading = re.match(r"^##\s+(.+?)\s*$", raw)
        if heading:
            current_section = heading.group(1).strip()
            continue
        stripped = raw.strip()
        if not stripped.startswith("-"):
            continue
        item = stripped[1:].strip()
        if not item:
            continue
        label, separator, value = item.partition(":")
        label = label.strip()
        value = value.strip() if separator else item
        if not value or label.lower() in ignored_labels:
            continue
        if value in {"", "-", "<missing>"}:
            continue
        lifecycle = rule_lifecycle_from_line(label) if label.lower() in {"candidate", "adopted", "conflict", "retired"} else "已采纳"
        if label.lower() in {"candidate", "adopted", "conflict", "retired"} and "|" in value:
            value = value.split("|", 1)[-1].strip()
        source_text = item
        source_hash = sha256_text(raw)
        if source_hash in seen_sources:
            continue
        seen_sources.add(source_hash)
        reference = {
            "file": str(path),
            "date": today(),
            "line": line_number + body_line_offset,
            "content_hash": source_hash,
        }
        record: Dict[str, Any] = {
            "rule_id": "",
            "scope": scope,
            "strength": rule_strength(current_section, label, value),
            "lifecycle": lifecycle,
            "category": rule_category(current_section, label),
            "source_text": source_text,
            "operational_rule": value,
            "applies_when": f"使用{style}文体" if scope == "style" and style else "作者级默认边界",
            "check_mode": "字面" if len(value) <= 30 and any(term in value for term in ["禁止", "不得", "不要", "禁用"]) else "语义",
            "source_refs": [reference],
            "supersedes": [],
            "examples": [],
        }
        record["rule_id"] = rule_id_for(record)
        records.append(record)
    return records


def validate_source_anchors(rule: Dict[str, Any], base: Path) -> List[str]:
    errors: List[str] = []
    for ref in rule.get("source_refs", []):
        if not isinstance(ref, dict):
            errors.append(f"{rule['rule_id']}: source_refs entries must be objects")
            continue
        raw_file = str(ref.get("file", ""))
        source = Path(raw_file)
        candidates = [source, base / source, PROJECT_ROOT / source]
        source_path = next((candidate for candidate in candidates if candidate.exists()), None)
        if source_path is None:
            errors.append(f"{rule['rule_id']}: source file not found: {raw_file}")
            continue
        try:
            lines = source_path.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            errors.append(f"{rule['rule_id']}: source file is not UTF-8: {raw_file}")
            continue
        line_number = ref.get("line")
        if line_number is not None:
            try:
                line = lines[int(line_number) - 1]
            except (ValueError, IndexError):
                errors.append(f"{rule['rule_id']}: source line not found: {raw_file}:{line_number}")
                continue
            if rule.get("source_text") not in line and sha256_text(line) != ref.get("content_hash"):
                errors.append(f"{rule['rule_id']}: source_text does not match anchor: {raw_file}:{line_number}")
            if ref.get("content_hash") and sha256_text(line) != ref.get("content_hash"):
                errors.append(f"{rule['rule_id']}: source anchor hash mismatch: {raw_file}:{line_number}")
        elif ref.get("content_hash"):
            if not any(sha256_text(line) == ref.get("content_hash") for line in lines):
                errors.append(f"{rule['rule_id']}: source anchor hash not found: {raw_file}")
    return errors


def cmd_migrate_rules(args: argparse.Namespace) -> int:
    root = library_root(args)
    author = ensure_id(args.author, "author")
    base = author_dir(root, author)
    index = base / "index.md"
    if not index.exists():
        raise SystemExit(f"Missing author index: {index}")
    candidates: Dict[Path, List[Dict[str, Any]]] = {
        rules_path(root, author, "author"): profile_rule_records(index, "author")
    }
    for style_file in sorted((base / "styles").glob("*.md")):
        candidates[rules_path(root, author, "style", style_file.stem)] = profile_rule_records(
            style_file, "style", style_file.stem
        )
    planned = 0
    changed: List[Path] = []
    for path, records in candidates.items():
        existing = read_rules_jsonl(path) if path.exists() else []
        existing_ids = {rule["rule_id"] for rule in existing}
        existing_by_source = {}
        for old_rule in existing:
            refs = old_rule.get("source_refs", [])
            if refs and isinstance(refs[0], dict):
                existing_by_source[(old_rule.get("scope"), old_rule.get("source_text"), refs[0].get("content_hash"))] = old_rule
        additions = []
        repaired = 0
        for rule in records:
            if rule["rule_id"] in existing_ids:
                continue
            refs = rule.get("source_refs", [])
            key = (rule.get("scope"), rule.get("source_text"), refs[0].get("content_hash") if refs else None)
            old_rule = existing_by_source.get(key)
            if old_rule:
                if old_rule.get("source_refs") != rule["source_refs"]:
                    old_rule["source_refs"] = rule["source_refs"]
                    repaired += 1
                continue
            additions.append(rule)
        merged = existing + additions
        added = len(additions)
        planned += added
        if args.write and (added or repaired or not path.exists()):
            write_rules_jsonl(path, merged)
            changed.append(path)
        print(f"{path}: {len(existing)} existing, {added} new, {repaired} repaired, {len(merged)} total")
    if args.write:
        print(f"Rule migration written: {planned} new rule(s) across {len(changed)} file(s).")
    else:
        print(f"Dry run only: {planned} new rule(s) would be written. Use --write to apply.")
    return 0


def import_rule_records(path: Path) -> List[Dict[str, Any]]:
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise SystemExit(f"{path}: import must be UTF-8: {exc}") from exc
    if path.suffix.lower() == ".json":
        try:
            value = json.loads(text)
        except json.JSONDecodeError as exc:
            raise SystemExit(f"{path}: invalid JSON: {exc.msg}") from exc
        records = value if isinstance(value, list) else [value]
    else:
        records = []
        for line_number, raw in enumerate(text.splitlines(), 1):
            if not raw.strip():
                continue
            try:
                records.append(json.loads(raw))
            except json.JSONDecodeError as exc:
                raise SystemExit(f"{path}: invalid JSONL on line {line_number}: {exc.msg}") from exc
    return records


def cmd_rule_import(args: argparse.Namespace) -> int:
    root = library_root(args)
    author = ensure_id(args.author, "author")
    if not args.input and not args.rules_file:
        raise SystemExit("rule-import requires --input or --rules-file")
    input_path = Path(args.input or args.rules_file).resolve()
    records = import_rule_records(input_path)
    errors: List[str] = []
    seen_ids: set[str] = set()
    seen_sources: set[Tuple[str, str]] = set()
    for index, rule in enumerate(records, 1):
        errors.extend(validate_rule_record(rule, index))
        if isinstance(rule, dict):
            if rule.get("rule_id") in seen_ids:
                errors.append(f"line {index}: duplicate imported rule_id: {rule.get('rule_id')}")
            seen_ids.add(str(rule.get("rule_id")))
            source_key = (str(rule.get("scope")), str(rule.get("source_text")))
            if source_key in seen_sources:
                errors.append(f"line {index}: duplicate imported source_text for scope: {rule.get('source_text')}")
            seen_sources.add(source_key)
            errors.extend(validate_source_anchors(rule, input_path.parent))
            if args.style and rule.get("scope") == "style" and rule.get("style_id", args.style) != args.style:
                errors.append(f"line {index}: style rule does not belong to {args.style}")
    if errors:
        print("Rule import validation failed:")
        for error in errors:
            print(f"- {error}")
        return 1
    destinations: Dict[Path, List[Dict[str, Any]]] = {}
    for rule in records:
        if rule["scope"] == "author":
            destination = rules_path(root, author, "author")
        elif rule["scope"] == "style":
            style = args.style or rule.get("style_id")
            if not style:
                raise SystemExit("Style rules require --style or style_id in each imported rule")
            destination = rules_path(root, author, "style", ensure_id(style, "style"))
        else:
            task_id = args.task_id or rule.get("task_id")
            if not task_id:
                raise SystemExit("Task rules require --task-id or task_id in each imported rule")
            destination = task_rules_path(root, author, ensure_id(task_id, "task-id"))
        destinations.setdefault(destination, []).append(rule)
    duplicates: List[str] = []
    for destination, incoming in destinations.items():
        existing = read_rules_jsonl(destination)
        existing_ids = {rule["rule_id"] for rule in existing}
        for rule in incoming:
            if rule["rule_id"] in existing_ids:
                duplicates.append(f"{destination}: duplicate rule_id {rule['rule_id']}")
    if duplicates:
        print("Rule import rejected duplicates:")
        for error in duplicates:
            print(f"- {error}")
        return 1
    if not confirm_if_missing(args, root, "write imported private V4 rules"):
        return 1
    for destination, incoming in destinations.items():
        write_rules_jsonl(destination, read_rules_jsonl(destination) + incoming)
        print(f"Imported {len(incoming)} rule(s): {destination}")
    return 0


def gate_path(root: Path, author: str, task_id: str) -> Path:
    return task_dir(root, author, task_id) / "memory-gate.json"


def parse_overrides(values: Sequence[str]) -> Dict[str, str]:
    output: Dict[str, str] = {}
    for value in values:
        if "=" in value:
            rule_id, reason = value.split("=", 1)
        elif ":" in value:
            rule_id, reason = value.split(":", 1)
        else:
            rule_id, reason = value, "explicit task exception"
        output[rule_id.strip()] = reason.strip()
    return output


def material_preflight(root: Path, author: str, task_id: str, draft_text: str) -> List[str]:
    materials = task_dir(root, author, task_id) / "materials.md"
    if not materials.exists():
        return []
    return check_material_risks(draft_text, materials.read_text(encoding="utf-8"))


def validate_draft_preflight_record(root: Path, author: str, style: str, task_id: str, draft: Path | None = None) -> List[str]:
    workflow = task_workflow_record(root, author, task_id)
    if not workflow and not requires_pre2017_influence(style):
        return []
    errors, selected = draft_preflight_errors(root, author, style, task_id)
    if errors:
        return errors
    path = draft_preflight_path(root, author, task_id)
    if not path.exists():
        return [f"missing mandatory pre-draft gate record: {path}"]
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return [f"invalid pre-draft gate record: {path}: {exc}"]
    if not isinstance(record, dict):
        return [f"pre-draft gate record must be an object: {path}"]
    expected = {"author_id": author, "style_id": style, "task_id": task_id}
    for field, value in expected.items():
        if record.get(field) != value:
            errors.append(f"pre-draft gate {field} mismatch: expected {value}")
    rules = load_effective_rules(root, author, style, task_id)
    if record.get("rules_snapshot_sha256") != rule_snapshot_hash(rules):
        errors.append("pre-draft rule snapshot changed; re-run draft-preflight before drafting")
    normalized_selected = [influence_v2.to_v2_record(item) for item in selected]
    selected_keys = {
        (item["title"], item["url"], item["publication_date"])
        for item in normalized_selected
    }
    recorded_keys = {
        (item.get("title"), item.get("url"), item.get("publication_date"))
        for item in record.get("selected_influence_sources", [])
        if isinstance(item, dict)
    }
    mode = str(workflow.get("mode")) if workflow else "legacy"
    if mode != "fast" and (not selected_keys or not selected_keys.issubset(recorded_keys)):
        errors.append("pre-draft gate does not cover the current selected influence source")
    if workflow:
        if record.get("schema_version") != 2:
            errors.append("V5 task requires draft-preflight schema_version 2")
        expected_influence_hash = influence_v2.influence_snapshot(normalized_selected)
        if record.get("influence_snapshot_sha256") != expected_influence_hash:
            errors.append("selected influence records changed; re-run draft-preflight")
    if draft is not None:
        try:
            passed_at = dt.datetime.fromisoformat(str(record.get("passed_at", "")))
        except ValueError:
            errors.append("pre-draft gate has invalid passed_at timestamp")
        else:
            if passed_at.tzinfo is None:
                passed_at = passed_at.astimezone()
            draft_modified = dt.datetime.fromtimestamp(draft.stat().st_mtime).astimezone()
            if passed_at > draft_modified:
                errors.append("draft-preflight was recorded after the draft; run research and preflight before starting prose")
    return errors


def cmd_check_draft(args: argparse.Namespace) -> int:
    root = library_root(args)
    author = ensure_id(args.author, "author")
    style = ensure_id(args.style, "style")
    task_id = ensure_id(args.task_id, "task-id")
    draft_path = Path(args.draft).resolve()
    draft_text = draft_path.read_text(encoding="utf-8")
    base = task_dir(root, author, task_id)
    workflow = task_workflow_record(root, author, task_id)
    mode = str(workflow.get("mode")) if workflow else "legacy"
    records = read_task_influence_records(task_influence_path(root, author, task_id))
    normalized = [influence_v2.to_v2_record(record) for record in records]
    influence_errors: List[str] = []
    influence_warnings: List[str] = []
    if workflow:
        influence_errors, influence_warnings, _selected = influence_v2.validate_task_records(
            normalized, mode, style
        )
    materials_path = base / "materials.md"
    material_risks = (
        check_material_risks(draft_text, materials_path.read_text(encoding="utf-8"))
        if materials_path.exists()
        else [f"missing material ledger: {materials_path}"]
    )
    preflight_risks = validate_draft_preflight_record(root, author, style, task_id, draft_path)
    imitation_risks = influence_evaluation.imitation_risks(draft_text, normalized)
    report = {
        "schema_version": 1,
        "author_id": author,
        "style_id": style,
        "task_id": task_id,
        "mode": mode,
        "draft_path": str(draft_path),
        "draft_sha256": sha256_text(draft_text),
        "checked_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "deterministic_blockers": unique(influence_errors + material_risks + preflight_risks),
        "warnings": unique(influence_warnings + imitation_risks),
        "transfer_plan": influence_v2.transfer_plan(normalized),
        "editorial_review_required": [
            "Does the draft still sound like the author rather than the sources?",
            "Did any source introduce a stronger judgment than the author actually holds?",
            "Were hesitation, uncertainty, and factual boundaries preserved?",
            "Is any opening, ending, metaphor, transition sequence, or argument path recognizably close?",
            "For each planned feature: naturally applied / over-applied / not applied / no longer applicable / voice conflict.",
        ],
        "passed_deterministic_checks": not bool(influence_errors + material_risks + preflight_risks),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.write:
        if not confirm_if_missing(args, base, "write a private V5 draft review"):
            return 1
        target = base / DRAFT_REVIEW_FILENAME
        target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote draft review: {target}")
    return 0 if report["passed_deterministic_checks"] else 1


def prepare_gate_record(root: Path, author: str, style: str, task_id: str, draft: Path, overrides: Dict[str, str], *, anchor: Path | None = None, source: Path | None = None, revision_mode: str | None = None, findings_path: str | None = None) -> Dict[str, Any]:
    text = draft.read_text(encoding="utf-8")
    rules = load_effective_rules(root, author, style, task_id)
    reviews: List[Dict[str, Any]] = []
    for rule in rules:
        review: Dict[str, Any] = {"status": "待审查", "evidence": []}
        mechanical = mechanical_rule_review(text, rule)
        if mechanical:
            review = mechanical
        reviews.append({"rule_id": rule["rule_id"], "review": review})
    gate = {
        "schema_version": 4,
        "author_id": author,
        "style_id": style,
        "task_id": task_id,
        "draft_path": str(draft.resolve()),
        "draft_sha256": sha256_text(text),
        "rules_snapshot_sha256": rule_snapshot_hash(rules),
        "rules": rules,
        "reviews": reviews,
        "accepted_exceptions": [
            {"rule_id": rule_id, "reason": reason} for rule_id, reason in overrides.items()
        ],
        "preflight": {
            "material_risks": material_preflight(root, author, task_id, text),
            "draft_preflight_risks": validate_draft_preflight_record(root, author, style, task_id, draft),
            "hard_conflicts": [
                rule["rule_id"] for rule in rules if rule.get("lifecycle") == "冲突" and rule.get("strength") == "hard"
            ],
        },
        "revision_count": 0,
        "created_at": today(),
        "updated_at": today(),
    }
    if anchor or source or revision_mode or findings_path:
        if not (anchor and source and revision_mode and findings_path):
            raise SystemExit("revision safety requires --anchor, --source, --revision-mode, and --findings together")
        anchor_text = anchor.read_text(encoding="utf-8")
        source_text = source.read_text(encoding="utf-8")
        report = revision_guard.compare(anchor_text, source_text, text, revision_mode, revision_guard.load_findings(findings_path))
        gate["revision_safety"] = {
            "anchor_path": str(anchor.resolve()), "source_path": str(source.resolve()), "candidate_path": str(draft.resolve()),
            "anchor_sha256": revision_guard.sha256_text(anchor_text), "source_sha256": revision_guard.sha256_text(source_text),
            "candidate_sha256": revision_guard.sha256_text(text), "report": report,
        }
    return gate


def cmd_prepare_gate(args: argparse.Namespace) -> int:
    root = library_root(args)
    author = ensure_id(args.author, "author")
    style = ensure_id(args.style, "style")
    task_id = ensure_id(args.task_id, "task-id")
    draft = Path(args.draft).resolve()
    if not draft.exists():
        raise SystemExit(f"Missing draft: {draft}")
    target = gate_path(root, author, task_id)
    if not confirm_if_missing(args, target.parent, "create a private memory gate"):
        return 1
    target.parent.mkdir(parents=True, exist_ok=True)
    gate = prepare_gate_record(root, author, style, task_id, draft, parse_overrides(args.override_rule + args.accept_change), anchor=Path(args.anchor).resolve() if args.anchor else None, source=Path(args.source).resolve() if args.source else None, revision_mode=args.revision_mode, findings_path=args.findings)
    target.write_text(json.dumps(gate, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Prepared memory gate: {target}")
    print(f"Compiled {len(gate['rules'])} active rule(s); candidate reminders are non-blocking.")
    if gate["preflight"]["hard_conflicts"]:
        print("Preflight blocked: unresolved hard rule conflict(s) require author confirmation.")
        return 1
    if gate["preflight"]["material_risks"]:
        print("Preflight found material risks; resolve them before writing or verifying.")
        return 1
    if gate["preflight"]["draft_preflight_risks"]:
        print("Preflight blocked: mandatory pre-draft research or gate evidence is missing.")
        for error in gate["preflight"]["draft_preflight_risks"]:
            print(f"- {error}")
        return 1
    if gate.get("revision_safety", {}).get("report", {}).get("verdict") == "block":
        print("Preflight blocked: revision safety guard rejected an unbound, unauthorized, or out-of-budget change.")
        return 1
    return 0


def gate_rule_map(gate: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    reviews = gate.get("reviews", [])
    if not isinstance(reviews, list):
        return {}
    return {str(item.get("rule_id")): item.get("review", {}) for item in reviews if isinstance(item, dict)}


def verify_gate_data(root: Path, author: str, style: str, task_id: str, draft: Path, gate: Dict[str, Any]) -> List[str]:
    errors: List[str] = []
    if gate.get("schema_version") != 4:
        errors.append("unsupported memory gate schema_version")
    text = draft.read_text(encoding="utf-8")
    if gate.get("draft_sha256") != sha256_text(text):
        errors.append("draft hash changed after the gate was prepared; re-run prepare-gate")
    current = load_effective_rules(root, author, style, task_id)
    current_ids = {rule["rule_id"] for rule in current}
    gate_rules = gate.get("rules", [])
    gate_ids = [rule.get("rule_id") for rule in gate_rules if isinstance(rule, dict)]
    if len(gate_ids) != len(set(gate_ids)):
        errors.append("gate contains duplicate rule records")
    if set(gate_ids) != current_ids:
        errors.append(f"rule coverage mismatch: current={len(current_ids)}, gate={len(set(gate_ids))}")
    if gate.get("rules_snapshot_sha256") != rule_snapshot_hash(current):
        errors.append("rule snapshot changed after the gate was prepared; re-run prepare-gate")
    raw_reviews = gate.get("reviews", [])
    if not isinstance(raw_reviews, list):
        errors.append("gate reviews must be a list")
        raw_reviews = []
    review_ids = [item.get("rule_id") for item in raw_reviews if isinstance(item, dict)]
    if len(review_ids) != len(set(review_ids)):
        errors.append("gate contains duplicate review slots")
    if set(review_ids) != current_ids:
        errors.append(f"review coverage mismatch: current={len(current_ids)}, reviews={len(set(review_ids))}")
    reviews = gate_rule_map(gate)
    for rule in current:
        rule_id = rule["rule_id"]
        review = reviews.get(rule_id)
        if not isinstance(review, dict):
            errors.append(f"{rule_id}: missing review")
            continue
        status = review.get("status")
        evidence = review.get("evidence")
        mechanical = mechanical_rule_review(text, rule)
        if mechanical and status != mechanical["status"]:
            errors.append(f"{rule_id}: stored status conflicts with recomputed mechanical evidence")
        if status not in GATE_STATUSES - {"待审查"}:
            if not (status == "待审查" and rule.get("lifecycle") == "候选"):
                errors.append(f"{rule_id}: review status is missing or pending")
            continue
        evidence_ok = isinstance(evidence, list) and any(
            (isinstance(item, dict) and any(str(value).strip() for value in item.values()))
            or (isinstance(item, str) and item.strip())
            for item in evidence
        )
        mechanically_compliant = bool(mechanical and mechanical["status"] == "遵守")
        if not evidence_ok and status != "不适用" and not mechanically_compliant:
            errors.append(f"{rule_id}: {status} requires locatable evidence or an explicit rationale")
        if isinstance(evidence, list):
            for item in evidence:
                if isinstance(item, dict) and item.get("quote") and str(item["quote"]) not in text:
                    errors.append(f"{rule_id}: evidence quote is not present in the current draft")
        if status == "不适用" and not review.get("reason"):
            errors.append(f"{rule_id}: not-applicable status requires an explicit reason")
        if status == "违反" and rule_is_blocking(rule):
            exceptions = {item.get("rule_id"): item.get("reason", "") for item in gate.get("accepted_exceptions", [])}
            if rule.get("strength") == "hard":
                errors.append(f"{rule_id}: hard rule violated")
            elif not exceptions.get(rule_id):
                errors.append(f"{rule_id}: soft rule violated without an explicit task exception")
        if status == "规则冲突":
            conflict_ids = review.get("conflict_rule_ids", [])
            if not conflict_ids or not review.get("impact") or not review.get("pending_question"):
                errors.append(f"{rule_id}: unresolved conflict needs conflict_rule_ids, impact, and pending_question")
            else:
                errors.append(f"{rule_id}: unresolved rule conflict")
    preflight = gate.get("preflight", {})
    for risk in preflight.get("material_risks", []):
        errors.append(f"material preflight risk: {risk}")
    for risk in preflight.get("draft_preflight_risks", []):
        errors.append(f"draft preflight risk: {risk}")
    for rule_id in preflight.get("hard_conflicts", []):
        errors.append(f"unresolved hard rule conflict: {rule_id}")
    revision = gate.get("revision_safety")
    if revision:
        try:
            anchor = Path(revision["anchor_path"]).read_text(encoding="utf-8")
            source = Path(revision["source_path"]).read_text(encoding="utf-8")
            if revision.get("anchor_sha256") != revision_guard.sha256_text(anchor):
                errors.append("A0 anchor changed after prepare; explicitly rebuild the baseline")
            if revision.get("source_sha256") != revision_guard.sha256_text(source):
                errors.append("Cn source changed after prepare; re-run prepare-gate")
            if revision.get("candidate_sha256") != revision_guard.sha256_text(text):
                errors.append("Pn candidate changed after prepare; re-run prepare-gate")
            report = revision.get("report", {})
            if report.get("verdict") != "pass":
                errors.append("revision safety guard is not pass")
        except (OSError, KeyError) as exc:
            errors.append(f"revision safety artifact unavailable: {exc}")
    return unique(errors)


def cmd_verify_gate(args: argparse.Namespace) -> int:
    root = library_root(args)
    author = ensure_id(args.author, "author")
    style = ensure_id(args.style, "style")
    task_id = ensure_id(args.task_id, "task-id")
    draft = Path(args.draft).resolve()
    path = Path(args.gate).resolve() if args.gate else gate_path(root, author, task_id)
    if not path.exists():
        print(f"Gate verification failed: missing gate: {path}")
        return 1
    try:
        gate = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        print(f"Gate verification failed: invalid gate JSON: {exc}")
        return 1
    errors = verify_gate_data(root, author, style, task_id, draft, gate)
    if errors:
        print("Gate verification failed:")
        for error in errors:
            print(f"- {error}")
        return 1
    gate["verified_at"] = dt.datetime.now().isoformat(timespec="seconds")
    gate["updated_at"] = today()
    path.write_text(json.dumps(gate, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Gate verification passed: {path}")
    print_gate_summary(gate)
    return 0


def print_gate_summary(gate: Dict[str, Any]) -> None:
    formal = [rule for rule in gate.get("rules", []) if rule.get("lifecycle") == "已采纳"]
    reviews = gate_rule_map(gate)
    hard = [rule for rule in formal if rule.get("strength") == "hard"]
    soft = [rule for rule in formal if rule.get("strength") == "soft"]
    count = lambda rules: sum(1 for rule in rules if reviews.get(rule["rule_id"], {}).get("status") in {"遵守", "不适用"})
    conflicts = sum(1 for review in reviews.values() if review.get("status") == "规则冲突")
    print(
        f"硬规则 {count(hard)}/{len(hard)}；软规则 {count(soft)}/{len(soft)}；"
        f"局部修订 {gate.get('revision_count', 0)} 处；"
        f"不适用 {sum(1 for review in reviews.values() if review.get('status') == '不适用')} 条；"
        f"未解决冲突 {conflicts} 条。"
    )


def cmd_gate_report(args: argparse.Namespace) -> int:
    root = library_root(args)
    author = ensure_id(args.author, "author")
    style = ensure_id(args.style, "style")
    task_id = ensure_id(args.task_id, "task-id")
    path = Path(args.gate).resolve() if args.gate else gate_path(root, author, task_id)
    if not path.exists():
        raise SystemExit(f"Missing memory gate: {path}")
    gate = json.loads(path.read_text(encoding="utf-8"))
    print(f"# Memory Gate Report\n\nAuthor: {author}\nStyle: {style}\nTask: {task_id}\n")
    print_gate_summary(gate)
    if args.full:
        print("\n## Rule-by-rule review\n")
        reviews = gate_rule_map(gate)
        for rule in gate.get("rules", []):
            review = reviews.get(rule["rule_id"], {})
            print(f"### {rule['rule_id']} [{rule.get('strength')}/{rule.get('lifecycle')}] {rule.get('category')}")
            print(f"- Operational rule: {rule.get('operational_rule')}")
            print(f"- Status: {review.get('status', '待审查')}")
            print(f"- Evidence: {json.dumps(review.get('evidence', []), ensure_ascii=False)}")
    return 0


def compact_profile_text(path: Path, excluded_sections: Sequence[str]) -> str:
    fields, body = parse_frontmatter(path)
    kept = ["---"] + [f"{key}: {value}" for key, value in fields.items()] + ["---", ""]
    excluded = set(excluded_sections)
    current = ""
    for line in body.splitlines():
        heading = re.match(r"^##\s+(.+?)\s*$", line)
        if heading:
            current = heading.group(1).strip()
        if current not in excluded:
            kept.append(line)
    return "\n".join(kept).strip()


def cmd_compare_revision(args: argparse.Namespace) -> int:
    try:
        report = revision_guard.compare(
            Path(args.anchor).read_text(encoding="utf-8"), Path(args.source).read_text(encoding="utf-8"),
            Path(args.candidate).read_text(encoding="utf-8"), args.mode, revision_guard.load_findings(args.findings),
        )
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Revision comparison failed: {exc}")
        return 2
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"Revision guard: {report['verdict']}")
        for reason in report["reasons"]:
            print(f"- {reason}")
    return 0 if report["verdict"] == "pass" else 1


def cmd_audit_rules(args: argparse.Namespace) -> int:
    root = library_root(args)
    author, style = ensure_id(args.author, "author"), ensure_id(args.style, "style")
    rules = load_effective_rules(root, author, style)
    active_soft = [r for r in rules if r.get("strength") == "soft" and r.get("lifecycle") != "候选"]
    report = {
        "author": author, "style": style, "active_total": len(rules), "active_soft": len(active_soft),
        "mechanically_enforceable": [r["rule_id"] for r in rules if mechanical_rule_review("", r) is not None],
        "review_candidates": [r["rule_id"] for r in active_soft if r.get("rule_kind") in {"context", "example"} or not r.get("phases")],
    }
    print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else f"active={report['active_total']}; active_soft={report['active_soft']}; review_candidates={len(report['review_candidates'])}")
    return 0


def cmd_compact_rules(args: argparse.Namespace) -> int:
    root = library_root(args)
    author, style = ensure_id(args.author, "author"), ensure_id(args.style, "style")
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    items = plan.get("changes", plan) if isinstance(plan, dict) else plan
    if not isinstance(items, list):
        print("Compaction plan must be a list or {changes: [...]}")
        return 2
    path = rules_path(root, author, "style", style)
    rules = read_rules_jsonl(path)
    by_id = {rule["rule_id"]: rule for rule in rules}
    changed = []
    for item in items:
        rule = by_id.get(str(item.get("rule_id", ""))) if isinstance(item, dict) else None
        if not rule or item.get("action") != "retire":
            continue
        if rule.get("strength") == "hard":
            print(f"Refusing to compact hard rule: {rule['rule_id']}")
            return 1
        rule["lifecycle"] = "已退休"
        rule["retired_reason"] = item.get("reason", "explicit compaction plan")
        if item.get("canonical_rule_id"):
            rule["supersedes"] = unique(list(rule.get("supersedes", [])) + [item["canonical_rule_id"]])
        changed.append(rule["rule_id"])
    if args.write:
        write_rules_jsonl(path, rules)
    print(f"{'Applied' if args.write else 'Dry run'} compaction: {len(changed)} retired soft rule(s): {', '.join(changed) or 'none'}")
    return 0


def format_rules_for_context(rules: Sequence[Dict[str, Any]]) -> str:
    if not rules:
        return "- No V4 rules registered yet; run migrate-rules before a gate-backed draft."
    lines = []
    for rule in rules:
        reminder = " (candidate reminder; non-blocking)" if rule.get("lifecycle") == "候选" else ""
        lines.append(f"- [{rule['rule_id']}] {rule['operational_rule']} [{rule['strength']}/{rule['lifecycle']}]" + reminder)
    return "\n".join(lines)


def cmd_pack_context(args: argparse.Namespace) -> int:
    root = library_root(args)
    author = ensure_id(args.author, "author")
    style = ensure_id(args.style, "style")
    index = author_dir(root, author) / "index.md"
    active = style_path(root, author, style)
    if not index.exists():
        raise SystemExit(f"Missing author index: {index}")
    if not active.exists():
        raise SystemExit(f"Missing active style: {active}")
    task = Path(args.task).read_text(encoding="utf-8") if args.task else args.task_text
    research = Path(args.research).read_text(encoding="utf-8") if args.research else ""
    task_id = ensure_id(args.task_id, "task-id") if args.task_id else None
    rules = load_effective_rules(root, author, style, task_id)
    output = f"""# Personal Writing Voice Context Pack

Author: {author}
Active style: {style}

## Author Index

{compact_profile_text(index, ["Status"])}

## Active Style Profile

{compact_profile_text(active, ["Calibration Log", "Rule Status", "Retired Rules", "Influence Notes"])}

## Active V4 Rules

{format_rules_for_context(rules)}

## Task

{(task or '').strip()}
"""
    if research:
        output += f"\n## Research Summary\n\n{research.strip()}\n"
    if task_id:
        base = task_dir(root, author, task_id)
        if args.include_brief:
            brief = base / "brief.md"
            if not brief.exists():
                raise SystemExit(f"Missing task brief: {brief}")
            output += f"\n## Task Brief\n\n{brief.read_text(encoding='utf-8').strip()}\n"
        if args.include_materials:
            materials = base / "materials.md"
            if not materials.exists():
                raise SystemExit(f"Missing material ledger: {materials}")
            output += f"\n## Material Ledger\n\n{materials.read_text(encoding='utf-8').strip()}\n"
    print("Privacy notice: context packs may contain private profile, task, and research notes. Keep them out of public commits.")
    if args.stdout:
        print(output)
    else:
        out = Path(args.output).resolve() if args.output else context_pack_root(root) / f"{author}-{style}-{today()}.context.md"
        if not confirm_if_missing(args, out.parent, "write a private context pack"):
            return 1
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(output, encoding="utf-8")
        print(f"Wrote: {out}")
    return 0


def cmd_add_feedback(args: argparse.Namespace) -> int:
    root = library_root(args)
    author = ensure_id(args.author, "author")
    style = ensure_id(args.style, "style")
    if not confirm_if_missing(args, root, "append private author feedback"):
        return 1
    active = style_path(root, author, style)
    if not active.exists():
        raise SystemExit(f"Missing active style: {active}")
    feedback = Path(args.feedback_file).read_text(encoding="utf-8") if args.feedback_file else args.feedback
    if not feedback or not feedback.strip():
        raise SystemExit("Feedback text is required.")
    block = f"""- {today()} feedback
  - Source: {args.source}
  - Feedback: {feedback.strip()}
  - Rule to apply next time:
  - Confidence: low
"""
    append_to_section(active, "Calibration Log", block)
    print(f"Added feedback to: {active}")
    return 0


def calibration_feedback_items(style_file: Path) -> List[str]:
    _, body = parse_frontmatter(style_file)
    section = body_section(body, "Calibration Log")
    items: List[str] = []
    for raw in section.splitlines():
        line = raw.strip()
        if line.startswith("- Feedback:"):
            items.append(line.split(":", 1)[1].strip())
        elif line.startswith("- Rule to apply next time:"):
            value = line.split(":", 1)[1].strip()
            if value:
                items.append(value)
    return unique(item for item in items if item)


def rule_status_lines(style_file: Path) -> List[str]:
    _, body = parse_frontmatter(style_file)
    return [line.strip() for line in body_section(body, "Rule Status").splitlines() if line.strip().startswith("-")]


def cmd_distill_feedback(args: argparse.Namespace) -> int:
    root = library_root(args)
    author = ensure_id(args.author, "author")
    style = ensure_id(args.style, "style")
    active = style_path(root, author, style)
    if not active.exists():
        raise SystemExit(f"Missing active style: {active}")
    existing = "\n".join(rule_status_lines(active))
    candidates = [item for item in calibration_feedback_items(active) if item not in existing]
    if not candidates:
        print("No new feedback candidates found.")
        return 0
    block = ""
    for item in candidates[: args.limit]:
        block += f"- Candidate: {today()} | {item}\n"
    append_to_section(active, "Rule Status", block)
    print(f"Distilled {min(len(candidates), args.limit)} candidate rule(s) into: {active}")
    print("No adopted rules were changed.")
    return 0


def cmd_learn_feedback(args: argparse.Namespace) -> int:
    feedback_args = argparse.Namespace(
        library_root=args.library_root,
        yes=args.yes,
        author=args.author,
        style=args.style,
        feedback=args.feedback,
        feedback_file=args.feedback_file,
        source=args.source,
    )
    result = cmd_add_feedback(feedback_args)
    if result:
        return result
    distill_args = argparse.Namespace(
        library_root=args.library_root,
        yes=args.yes,
        author=args.author,
        style=args.style,
        limit=args.limit,
    )
    result = cmd_distill_feedback(distill_args)
    if result:
        return result
    print("Feedback was stored only as candidate evidence; no permanent rule was promoted.")
    return 0


def find_rule_in_v4(root: Path, author: str, style: str, rule_id: str) -> Tuple[Path | None, Dict[str, Any] | None]:
    for path in all_rule_files(root, author, style):
        for rule in read_rules_jsonl(path):
            if rule["rule_id"] == rule_id:
                return path, rule
    return None, None


def update_v4_rule_lifecycle(root: Path, author: str, style: str, rule_id: str, lifecycle: str, reason: str = "") -> Path | None:
    path, found = find_rule_in_v4(root, author, style, rule_id)
    if not path or not found:
        return None
    rules = read_rules_jsonl(path)
    for rule in rules:
        if rule["rule_id"] == rule_id:
            rule["lifecycle"] = lifecycle
            if lifecycle == "已退休":
                rule["retirement_reason"] = reason
            rule["updated_at"] = today()
    write_rules_jsonl(path, rules)
    return path


def cmd_promote_rule(args: argparse.Namespace) -> int:
    root = library_root(args)
    author = ensure_id(args.author, "author")
    style = ensure_id(args.style, "style")
    active = style_path(root, author, style)
    if not active.exists():
        raise SystemExit(f"Missing active style: {active}")
    if not args.rule_id and not args.rule:
        raise SystemExit("promote-rule requires --rule-id (preferred) or legacy --rule")
    rule_id = args.rule_id.strip() if args.rule_id else ""
    if rule_id:
        path = update_v4_rule_lifecycle(root, author, style, rule_id, "已采纳")
        if path:
            print(f"Promoted V4 rule {rule_id}: {path}")
            return 0
        raise SystemExit(f"Unknown V4 rule_id: {rule_id}")
    rule = args.rule.strip()
    for path in all_rule_files(root, author, style):
        for candidate in read_rules_jsonl(path):
            if rule in {candidate.get("source_text"), candidate.get("operational_rule")}:
                update_v4_rule_lifecycle(root, author, style, candidate["rule_id"], "已采纳")
                print(f"Promoted V4 rule {candidate['rule_id']}: {path}")
                print("Migration notice: text matching is kept for compatibility; use --rule-id next time.")
                return 0
    block = f"- Adopted: {today()} | {rule}\n"
    append_to_section(active, "Rule Status", block)
    print(f"Promoted rule for active style only: {active}")
    print("Migration notice: legacy text mode remains for V3 profiles; use --rule-id after migrate-rules.")
    return 0


def cmd_retire_rule(args: argparse.Namespace) -> int:
    root = library_root(args)
    author = ensure_id(args.author, "author")
    style = ensure_id(args.style, "style")
    active = style_path(root, author, style)
    if not active.exists():
        raise SystemExit(f"Missing active style: {active}")
    if not args.rule_id and not args.rule:
        raise SystemExit("retire-rule requires --rule-id (preferred) or legacy --rule")
    rule_id = args.rule_id.strip() if args.rule_id else ""
    if rule_id:
        path = update_v4_rule_lifecycle(root, author, style, rule_id, "已退休", args.reason or "")
        if path:
            print(f"Retired V4 rule {rule_id} without deleting history: {path}")
            return 0
        raise SystemExit(f"Unknown V4 rule_id: {rule_id}")
    rule = args.rule.strip()
    for path in all_rule_files(root, author, style):
        for candidate in read_rules_jsonl(path):
            if rule in {candidate.get("source_text"), candidate.get("operational_rule")}:
                update_v4_rule_lifecycle(root, author, style, candidate["rule_id"], "已退休", args.reason or "")
                print(f"Retired V4 rule {candidate['rule_id']} without deleting history: {path}")
                print("Migration notice: text matching is kept for compatibility; use --rule-id next time.")
                return 0
    reason = f" | reason: {args.reason.strip()}" if args.reason else ""
    block = f"- Retired: {today()} | {rule}{reason}\n"
    append_to_section(active, "Rule Status", block)
    append_to_section(active, "Retired Rules", block)
    print(f"Retired rule without deleting history: {active}")
    print("Migration notice: legacy text mode remains for V3 profiles; use --rule-id after migrate-rules.")
    return 0


def cmd_profile_diff(args: argparse.Namespace) -> int:
    root = library_root(args)
    author = ensure_id(args.author, "author")
    style = ensure_id(args.style, "style")
    active = style_path(root, author, style)
    if not active.exists():
        raise SystemExit(f"Missing active style: {active}")
    lines = rule_status_lines(active)
    print(f"# Profile Rule Diff\n\nAuthor: {author}\nStyle: {style}\n")
    for label in ["Candidate", "Adopted", "Conflict", "Retired"]:
        print(f"## {label}")
        matches = [line for line in lines if line.lower().startswith(f"- {label.lower()}:")]
        if matches:
            for line in matches:
                print(line)
        else:
            print("- None")
        print()
    v4_rules = []
    for path in all_rule_files(root, author, style):
        v4_rules.extend(read_rules_jsonl(path))
    if v4_rules:
        print("## V4 rule records")
        for lifecycle in sorted(RULE_LIFECYCLES):
            matches = [rule for rule in v4_rules if rule.get("lifecycle") == lifecycle]
            print(f"### {lifecycle}")
            for rule in matches:
                print(f"- {rule['rule_id']} | {rule['operational_rule']}")
            if not matches:
                print("- None")
            print()
    return 0


def cmd_reader_sim_template(args: argparse.Namespace) -> int:
    root = library_root(args)
    author = ensure_id(args.author, "author") if args.author else "<author>"
    task_id = ensure_id(args.task_id, "task-id") if args.task_id else "<task-id>"
    text = reader_sim_template(author, task_id, args.style or "")
    if args.author and args.task_id and args.write:
        base = task_dir(root, author, task_id)
        if not confirm_if_missing(args, base, "write a private reader simulation template"):
            return 1
        base.mkdir(parents=True, exist_ok=True)
        path = base / "reader-sim.md"
        path.write_text(text, encoding="utf-8")
        print(f"Wrote reader simulation template: {path}")
    else:
        print(text)
    return 0


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff-]+", "-", value.strip()).strip("-").lower()
    return slug[:60] or "research-note"


def cmd_add_research_note(args: argparse.Namespace) -> int:
    root = library_root(args)
    author = ensure_id(args.author, "author")
    style = ensure_id(args.style, "style")
    if not confirm_if_missing(args, root, "record a private influence research note"):
        return 1
    base = author_dir(root, author)
    active = style_path(root, author, style)
    if not active.exists():
        raise SystemExit(f"Missing active style: {active}")
    summary = Path(args.summary_file).read_text(encoding="utf-8") if args.summary_file else args.summary
    if not summary or not summary.strip():
        raise SystemExit("Research summary is required.")
    research_dir = base / "research"
    research_dir.mkdir(parents=True, exist_ok=True)
    note_path = research_dir / f"{today()}-{style}-{slugify(args.title)}.md"
    note = f"""# Research Note: {args.title}

Author: {author}
Active style: {style}
Source title: {args.title}
URL: {args.url or ''}
Publication date: {args.publication_date or ''}
Recorded at: {today()}

## High-Level Craft Summary

{summary.strip()}

## Boundaries

- Store craft patterns only.
- Do not copy full article text or distinctive phrases.
- Do not move this note into the author index unless explicitly marked author-wide.
"""
    note_path.write_text(note, encoding="utf-8")
    if not args.no_style_note:
        block = f"""- {today()} influence note
  - Source: {args.title}
  - URL: {args.url or ''}
  - Publication date: {args.publication_date or ''}
  - High-level craft patterns: {summary.strip()}
  - What not to borrow: distinctive phrases, signature metaphors, or full article structure
"""
        append_to_section(active, "Influence Notes", block)
    print(f"Wrote research note: {note_path}")
    if not args.no_style_note:
        print(f"Updated active style: {active}")
    return 0


def files_to_audit(root: Path) -> List[Path]:
    candidates: List[Path] = []
    base = root.parent
    scan_roots = [
        root,
        context_pack_root(root),
        task_root(root),
        base / "profiles.example",
        base / "personal-writing-voice" / "examples",
    ]
    for scan_root in scan_roots:
        if not scan_root.exists():
            continue
        if scan_root.is_file():
            candidates.append(scan_root)
            continue
        for path in scan_root.rglob("*"):
            if path.is_file() and path.suffix.lower() in {".md", ".txt", ".context"}:
                candidates.append(path)
    return candidates


def gitignore_candidates(start: Path) -> List[Path]:
    candidates = []
    for candidate in [start / ".gitignore", start.parent / ".gitignore"]:
        if candidate not in candidates:
            candidates.append(candidate)
    return candidates


def gitignore_missing_rules(start: Path) -> List[str]:
    texts = []
    for candidate in gitignore_candidates(start):
        if candidate.exists():
            texts.append(candidate.read_text(encoding="utf-8", errors="ignore"))
    combined = "\n".join(texts)
    return [rule for rule in REQUIRED_GITIGNORE_RULES if rule not in combined]


def collect_privacy_findings(root: Path, max_sample_chars: int) -> List[str]:
    findings: List[str] = []
    missing_rules = gitignore_missing_rules(root.parent)
    if missing_rules:
        findings.append("Missing .gitignore rules: " + ", ".join(missing_rules))
    for path in files_to_audit(root):
        text = path.read_text(encoding="utf-8", errors="ignore")
        for label, pattern in PRIVACY_PATTERNS.items():
            if pattern.search(text):
                findings.append(f"{path}: {label}")
        if (
            "samples" in path.parts
            or "examples" in path.parts
            or "profiles.example" in path.parts
        ) and len(text) > max_sample_chars:
            findings.append(f"{path}: long sample/example text ({len(text)} chars)")
        if len(text) > max_sample_chars * 2 and ("research" in path.parts or "influence" in path.name):
            findings.append(f"{path}: long research or influence note ({len(text)} chars)")
        if "tasks" in path.parts and len(text) > max_sample_chars * 2:
            findings.append(f"{path}: long private task material ({len(text)} chars)")
        long_quote = re.search(r"(?ms)(?:^>.*\n){8,}", text)
        if long_quote:
            findings.append(f"{path}: possible long external quote block")
    return findings


def find_git_root(start: Path) -> Path | None:
    result = subprocess.run(
        ["git", "-C", str(start), "rev-parse", "--show-toplevel"],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if result.returncode != 0:
        return None
    return Path(result.stdout.strip()).resolve()


def git_files(git_root: Path) -> List[str]:
    files = set()
    for command in [
        ["git", "-C", str(git_root), "ls-files"],
        ["git", "-C", str(git_root), "diff", "--cached", "--name-only"],
    ]:
        result = subprocess.run(command, check=False, capture_output=True, text=True, encoding="utf-8")
        if result.returncode == 0:
            files.update(line.strip() for line in result.stdout.splitlines() if line.strip())
    return sorted(files)


def is_forbidden_public_path(path: Path) -> bool:
    parts = set(path.parts)
    if parts & FORBIDDEN_GIT_PATHS:
        return True
    return path.name.endswith(".context.md")


def collect_git_findings(project_root: Path) -> List[str]:
    findings: List[str] = []
    git_root = find_git_root(project_root)
    if not git_root:
        return findings
    for rel_text in git_files(git_root):
        absolute = (git_root / rel_text).resolve()
        try:
            rel_to_project = absolute.relative_to(project_root)
        except ValueError:
            continue
        if is_forbidden_public_path(rel_to_project):
            findings.append(f"{rel_to_project}: forbidden private path is tracked or staged by Git")
    return findings


def cmd_audit_privacy(args: argparse.Namespace) -> int:
    root = library_root(args)
    findings = collect_privacy_findings(root, args.max_sample_chars)
    if findings:
        print("Privacy audit found risks:")
        for finding in findings:
            print(f"- {finding}")
        return 1
    print("Privacy audit passed.")
    return 0


def should_exclude_public(path: Path) -> bool:
    if any(part in PUBLIC_EXCLUDE_NAMES for part in path.parts):
        return True
    if path.suffix in PUBLIC_EXCLUDE_SUFFIXES:
        return True
    return False


def public_ignore(directory: str, names: Sequence[str]) -> set[str]:
    ignored = set()
    base = Path(directory)
    for name in names:
        path = base / name
        if should_exclude_public(path):
            ignored.add(name)
    return ignored


def copy_public_item(source: Path, target: Path) -> None:
    if should_exclude_public(source):
        return
    if source.is_dir():
        shutil.copytree(source, target, ignore=public_ignore)
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)


def cmd_export_public(args: argparse.Namespace) -> int:
    source_root = PROJECT_ROOT.resolve()
    output = Path(args.output).resolve()
    if output == source_root:
        print(f"Refusing export target that would overwrite source or private data: {output}")
        print("Use a dedicated output such as dist/public-release.")
        return 1
    protected_targets = [(source_root / item).resolve() for item in PUBLIC_EXPORT_ITEMS]
    protected_targets.extend((source_root / name).resolve() for name in FORBIDDEN_GIT_PATHS)
    for protected in protected_targets:
        if output == protected or protected in output.parents:
            print(f"Refusing export target that would overwrite source or private data: {output}")
            print("Use a dedicated output such as dist/public-release.")
            return 1
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)
    for item in PUBLIC_EXPORT_ITEMS:
        source = source_root / item
        if source.exists():
            copy_public_item(source, output / item)
    print(f"Public export written: {output}")
    print("You can upload this exported directory. Do not upload the original working directory.")
    return 0


def cmd_release_check(args: argparse.Namespace) -> int:
    root = library_root(args)
    findings = collect_privacy_findings(root, args.max_sample_chars)
    findings.extend(collect_git_findings(PROJECT_ROOT.resolve()))
    if findings:
        print("Release check failed:")
        for finding in findings:
            print(f"- {finding}")
        print("Fix the listed files or export with: export-public --output dist/public-release")
        return 1
    print("Release check passed.")
    print("Recommended publish flow: export-public --output dist/public-release, then upload only that directory.")
    return 0


AUTHOR_V3_SECTIONS = {
    "Writing Philosophy": "\n- Long-term writing principles:\n- What the author refuses to fake:\n- What makes an article worth writing:\n",
    "Durable Boundaries": "\n- Private life boundaries:\n- Fact and verification boundaries:\n- Expression boundaries:\n- Public release boundaries:\n",
    "Reader Relationships": "\n- Familiar readers:\n- First-time readers:\n- Opposing or skeptical readers:\n- Readers who should not be over-served:\n",
}

STYLE_V3_SECTIONS = {
    "Generative Moves": "\n- Opening moves:\n- Judgment moves:\n- Turn moves:\n- Closing moves:\n- Moves to avoid:\n",
    "Current Risks": "\n- Where this style most easily becomes fake:\n- Fake specificity risks:\n- Fake emotion risks:\n- Fake conclusion risks:\n- Over-polish risks:\n",
    "Controlled Blends": "\n- Allowed auxiliary styles:\n- What auxiliary styles may contribute:\n- What the primary style must always control:\n- Forbidden blends:\n",
    "Rule Status": "\n- Candidate:\n- Adopted:\n- Conflict:\n- Retired:\n",
    "Retired Rules": "\n- Retired:\n",
}


def ensure_markdown_sections(text: str, sections: Dict[str, str]) -> Tuple[str, int]:
    added = 0
    updated = text.rstrip()
    for heading, body in sections.items():
        if not re.search(rf"(?m)^## {re.escape(heading)}\s*$", updated):
            updated += f"\n\n## {heading}\n{body.rstrip()}"
            added += 1
    return updated + "\n", added


def migrate_profile_file(path: Path, sections: Dict[str, str]) -> bool:
    fields, _ = parse_frontmatter(path)
    text = path.read_text(encoding="utf-8")
    changed = False
    if fields.get("schema_version") != SCHEMA_VERSION:
        text = replace_frontmatter_field(text, "schema_version", SCHEMA_VERSION)
        changed = True
    text = replace_frontmatter_field(text, "updated_at", today())
    migrated, added = ensure_markdown_sections(text, sections)
    changed = changed or added > 0 or migrated != text
    if changed:
        path.write_text(migrated, encoding="utf-8")
    return changed


def cmd_migrate_profile(args: argparse.Namespace) -> int:
    root = library_root(args)
    author = ensure_id(args.author, "author")
    base = author_dir(root, author)
    if not base.exists():
        raise SystemExit(f"Missing author library: {base}")
    changed: List[Path] = []
    index = base / "index.md"
    if index.exists() and migrate_profile_file(index, AUTHOR_V3_SECTIONS):
        changed.append(index)
    for style_file in sorted((base / "styles").glob("*.md")):
        if migrate_profile_file(style_file, STYLE_V3_SECTIONS):
            changed.append(style_file)
    if changed:
        print("Migrated profiles:")
        for path in changed:
            print(f"- {path}")
    else:
        print("No profile migration needed.")
    return 0


def validate_profile_file(path: Path, expected: Dict[str, str], required: Sequence[str]) -> Tuple[List[str], List[str]]:
    fields, body = parse_frontmatter(path)
    errors = []
    warnings = []
    if not fields:
        errors.append(f"{path}: missing frontmatter")
        return errors, warnings
    for key in required:
        if not fields.get(key):
            errors.append(f"{path}: missing frontmatter field '{key}'")
    for key, value in expected.items():
        if fields.get(key) != value:
            errors.append(f"{path}: expected {key}: {value}, found {fields.get(key, '<missing>')}")
    schema = fields.get("schema_version")
    if schema not in SUPPORTED_SCHEMA_VERSIONS:
        errors.append(f"{path}: unsupported schema_version: {schema or '<missing>'}")
    elif schema != SCHEMA_VERSION:
        warnings.append(f"{path}: schema_version {schema} is readable but can be migrated to {SCHEMA_VERSION}")
    if expected.get("type") == "author_index":
        risky = ["Sentence rhythm:", "Preferred openings:", "Preferred endings:", "Style Identity"]
        for marker in risky:
            if marker in body:
                errors.append(f"{path}: possible style-specific rule in author index: {marker}")
    if expected.get("type") == "style_profile" and "Author-Wide Constants" in body:
        errors.append(f"{path}: possible author-wide section inside style profile")
    return errors, warnings


def cmd_validate_library(args: argparse.Namespace) -> int:
    root = library_root(args)
    if not root.exists():
        print(f"No library root found: {root}")
        return 0 if args.allow_missing else 1
    errors: List[str] = []
    warnings: List[str] = []
    required_author = ["schema_version", "type", "author_id", "language", "state", "created_at", "updated_at"]
    required_style = required_author + ["style_id"]
    seen_styles = set()
    for author_path in sorted(p for p in root.iterdir() if p.is_dir()):
        author = author_path.name
        index = author_path / "index.md"
        if not index.exists():
            errors.append(f"{author_path}: missing index.md")
        else:
            file_errors, file_warnings = validate_profile_file(index, {"type": "author_index", "author_id": author}, required_author)
            errors.extend(file_errors)
            warnings.extend(file_warnings)
            declared = set(declared_styles(index))
            actual = set(actual_styles(root, author))
            if declared != actual:
                errors.append(
                    f"{index}: Existing style profiles mismatch; declared={sorted(declared)}, actual={sorted(actual)}"
                )
        styles_dir = author_path / "styles"
        if not styles_dir.exists():
            errors.append(f"{author_path}: missing styles/")
            continue
        for style_file in sorted(styles_dir.glob("*.md")):
            fields, _ = parse_frontmatter(style_file)
            style_id = fields.get("style_id", style_file.stem)
            key = (author, style_id)
            if key in seen_styles:
                errors.append(f"{style_file}: duplicate style_id for author: {style_id}")
            seen_styles.add(key)
            file_errors, file_warnings = validate_profile_file(
                style_file,
                {"type": "style_profile", "author_id": author, "style_id": style_file.stem},
                required_style,
            )
            errors.extend(file_errors)
            warnings.extend(file_warnings)
        rule_directory = author_path / "rules"
        if rule_directory.exists():
            for rule_file in sorted(rule_directory.glob("*.jsonl")):
                try:
                    rules = read_rules_jsonl(rule_file)
                except SystemExit as exc:
                    errors.append(str(exc))
                    continue
                for rule in rules:
                    errors.extend(validate_source_anchors(rule, rule_file.parent))
    if warnings:
        print("Validation warnings:")
        for warning in warnings:
            print(f"- {warning}")
    if errors:
        print("Validation failed:")
        for error in errors:
            print(f"- {error}")
        return 1
    print(f"Validation passed: {root}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Personal Writing Voice profile CLI")
    parser.add_argument(
        "--library-root",
        help=f"Profile library root (default: {DEFAULT_LIBRARY_ROOT}; env: PWV_LIBRARY_ROOT)",
    )
    parser.add_argument("--yes", action="store_true", help="Approve first private write without prompting")
    sub = parser.add_subparsers(dest="command", required=True)

    init = sub.add_parser("init-author", help="Create a private author library")
    init.add_argument("--author", required=True)
    init.add_argument("--language", default="zh")
    init.add_argument("--force", action="store_true")
    init.set_defaults(func=cmd_init_author)

    new_style = sub.add_parser("new-style", help="Create a style profile")
    new_style.add_argument("--author", required=True)
    new_style.add_argument("--style", required=True)
    new_style.add_argument("--purpose", default="Distinct writing style.")
    new_style.add_argument("--language")
    new_style.add_argument("--force", action="store_true")
    new_style.set_defaults(func=cmd_new_style)

    list_styles = sub.add_parser("list-styles", help="List an author's styles")
    list_styles.add_argument("--author", required=True)
    list_styles.set_defaults(func=cmd_list_styles)

    intake = sub.add_parser("intake", help="Print a low-burden intake form")
    intake.add_argument("--author", required=True)
    intake.add_argument("--style")
    intake.set_defaults(func=cmd_intake)

    prepare_task = sub.add_parser(
        "prepare-task",
        help="Create a V5 task, material ledger, and fast/standard/publish workflow",
    )
    prepare_task.add_argument("--author", required=True)
    prepare_task.add_argument("--style", required=True)
    prepare_task.add_argument("--task-id", required=True)
    prepare_task.add_argument("--mode", default="standard")
    prepare_task.add_argument("--title")
    prepare_task.add_argument("--reader")
    prepare_task.add_argument("--core-judgment")
    prepare_task.add_argument("--force", action="store_true")
    prepare_task.set_defaults(func=cmd_prepare_task)

    research = sub.add_parser("research-plan", help="Print a V5 Chinese influence research template")
    research.add_argument("--author", required=True)
    research.add_argument("--style", required=True)
    research.add_argument("--topic", required=True)
    research.add_argument("--mode", choices=sorted(task_workflow.MODES), default="publish")
    research.set_defaults(func=cmd_research_plan)

    task_influence = sub.add_parser(
        "add-task-influence",
        help="Record a screened schema V2 influence source for one writing task",
    )
    task_influence.add_argument("--author", required=True)
    task_influence.add_argument("--style", required=True)
    task_influence.add_argument("--task-id", required=True)
    task_influence.add_argument("--title", required=True)
    task_influence.add_argument("--url", required=True)
    task_influence.add_argument("--publication-date", required=True)
    task_influence.add_argument("--author-or-publication", required=True)
    task_influence.add_argument("--topic-fit", required=True)
    task_influence.add_argument("--craft-patterns", required=True)
    task_influence.add_argument("--do-not-borrow", required=True)
    task_influence.add_argument("--application-plan", required=True)
    task_influence.add_argument("--source-role", choices=sorted(influence_v2.SOURCE_ROLES), default="structure")
    task_influence.add_argument(
        "--language-status",
        choices=sorted(influence_v2.LANGUAGE_STATUSES),
        default="unknown",
    )
    task_influence.add_argument(
        "--publication-type",
        choices=sorted(influence_v2.PUBLICATION_TYPES),
        default="media",
    )
    task_influence.add_argument(
        "--originality-status",
        choices=sorted(influence_v2.ORIGINALITY_STATUSES),
        default="unknown",
    )
    task_influence.add_argument("--genre-fit", choices=sorted(influence_v2.FIT_LEVELS), default="medium")
    task_influence.add_argument("--reader-fit", choices=sorted(influence_v2.FIT_LEVELS), default="medium")
    task_influence.add_argument("--quality-signal", action="append", default=[])
    task_influence.add_argument("--risk-flag", action="append", default=[])
    task_influence.add_argument(
        "--style-compatibility",
        choices=["compatible", "needs_adjustment", "conflict"],
        default="compatible",
    )
    task_influence.add_argument("--features-file", help="JSON object/list containing four-layer V2 features")
    task_influence.add_argument(
        "--feature-layer",
        choices=influence_v2.FEATURE_LAYERS,
        default="reasoning",
    )
    task_influence.add_argument("--feature-description")
    task_influence.add_argument("--evidence-quote")
    task_influence.add_argument("--evidence-locator")
    task_influence.add_argument("--feature-suitability")
    task_influence.add_argument("--feature-position")
    task_influence.add_argument(
        "--feature-intensity",
        choices=sorted(influence_v2.INTENSITIES),
        default="low",
    )
    task_influence.add_argument(
        "--feature-confidence",
        choices=sorted(influence_v2.CONFIDENCE_LEVELS),
        default="medium",
    )
    task_influence.add_argument("--feature-risk", action="append", default=[])
    task_influence.add_argument("--transferable", action="store_true")
    task_influence.add_argument(
        "--selected",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Select or retain as an unselected candidate",
    )
    task_influence.add_argument(
        "--selection-status",
        choices=sorted(influence_v2.SELECTION_STATUSES),
        help="Explicit candidate/selected/rejected state; overrides --selected",
    )
    task_influence.add_argument(
        "--require-pre2017",
        action="store_true",
        help="Reject this individual source when it is newer than 2016-12-31",
    )
    task_influence.set_defaults(func=cmd_add_task_influence)

    migrate_influence = sub.add_parser(
        "migrate-influence",
        help="Losslessly migrate task influence JSONL from schema V1 to V2",
    )
    migrate_influence.add_argument("--author", required=True)
    migrate_influence.add_argument("--task-id")
    migrate_mode = migrate_influence.add_mutually_exclusive_group(required=True)
    migrate_mode.add_argument("--dry-run", action="store_true")
    migrate_mode.add_argument("--write", action="store_true")
    migrate_influence.set_defaults(func=cmd_migrate_influence)

    draft_preflight = sub.add_parser(
        "draft-preflight",
        help="Block drafting until the selected V5 mode's material and influence gates pass",
    )
    draft_preflight.add_argument("--author", required=True)
    draft_preflight.add_argument("--style", required=True)
    draft_preflight.add_argument("--task-id", required=True)
    draft_preflight.set_defaults(func=cmd_draft_preflight)

    draft_brief = sub.add_parser("draft-brief", help="Create a private task brief and material ledger")
    draft_brief.add_argument("--author", required=True)
    draft_brief.add_argument("--task-id", required=True)
    draft_brief.add_argument("--style", default="default")
    draft_brief.add_argument("--title")
    draft_brief.add_argument("--reader")
    draft_brief.add_argument("--core-judgment")
    draft_brief.add_argument("--force", action="store_true")
    draft_brief.set_defaults(func=cmd_draft_brief)

    add_material = sub.add_parser("add-material", help="Add one item to a private task material ledger")
    add_material.add_argument("--author", required=True)
    add_material.add_argument("--task-id", required=True)
    add_material.add_argument("--kind", required=True, choices=sorted(MATERIAL_HEADINGS))
    add_material.add_argument("--text", required=True)
    add_material.add_argument("--source")
    add_material.set_defaults(func=cmd_add_material)

    check_materials = sub.add_parser("check-materials", help="Check draft material against a task ledger")
    check_materials.add_argument("--author", required=True)
    check_materials.add_argument("--task-id", required=True)
    check_materials.add_argument("--draft", required=True)
    check_materials.set_defaults(func=cmd_check_materials)

    check_draft = sub.add_parser(
        "check-draft",
        help="Run V5 material, influence, preflight, transfer, and imitation-risk checks",
    )
    check_draft.add_argument("--author", required=True)
    check_draft.add_argument("--style", required=True)
    check_draft.add_argument("--task-id", required=True)
    check_draft.add_argument("--draft", required=True)
    check_draft.add_argument("--write", action="store_true")
    check_draft.set_defaults(func=cmd_check_draft)

    evaluate = sub.add_parser("evaluate-draft", help="Evaluate draft mechanical, editorial, or full risk")
    evaluate.add_argument("--author")
    evaluate.add_argument("--style")
    evaluate.add_argument("--draft", required=True)
    evaluate.add_argument("--mode", choices=["mechanical", "editorial", "full"], default="mechanical")
    evaluate.set_defaults(func=cmd_evaluate_draft)

    pack = sub.add_parser("pack-context", help="Pack author index, active style, and task")
    pack.add_argument("--author", required=True)
    pack.add_argument("--style", required=True)
    pack.add_argument("--task")
    pack.add_argument("--task-text", default="")
    pack.add_argument("--research")
    pack.add_argument("--task-id")
    pack.add_argument("--include-brief", action="store_true")
    pack.add_argument("--include-materials", action="store_true")
    pack.add_argument("--output")
    pack.add_argument("--stdout", action="store_true", help="Print the context pack instead of writing context-packs/")
    pack.set_defaults(func=cmd_pack_context)

    feedback = sub.add_parser("add-feedback", help="Append user feedback to the active style Calibration Log")
    feedback.add_argument("--author", required=True)
    feedback.add_argument("--style", required=True)
    feedback.add_argument("--feedback")
    feedback.add_argument("--feedback-file")
    feedback.add_argument("--source", default="user feedback")
    feedback.set_defaults(func=cmd_add_feedback)

    distill = sub.add_parser("distill-feedback", help="Distill Calibration Log feedback into candidate rules")
    distill.add_argument("--author", required=True)
    distill.add_argument("--style", required=True)
    distill.add_argument("--limit", type=int, default=8)
    distill.set_defaults(func=cmd_distill_feedback)

    learn = sub.add_parser(
        "learn-feedback",
        help="Store feedback and distill candidate rules without permanent promotion",
    )
    learn.add_argument("--author", required=True)
    learn.add_argument("--style", required=True)
    learn.add_argument("--feedback")
    learn.add_argument("--feedback-file")
    learn.add_argument("--source", default="user feedback")
    learn.add_argument("--limit", type=int, default=8)
    learn.set_defaults(func=cmd_learn_feedback)

    promote = sub.add_parser("promote-rule", help="Promote one rule into the active style's adopted rules")
    promote.add_argument("--author", required=True)
    promote.add_argument("--style", required=True)
    promote.add_argument("--rule-id")
    promote.add_argument("--rule")
    promote.set_defaults(func=cmd_promote_rule)

    retire = sub.add_parser("retire-rule", help="Move a rule into retired rules without deleting history")
    retire.add_argument("--author", required=True)
    retire.add_argument("--style", required=True)
    retire.add_argument("--rule-id")
    retire.add_argument("--rule")
    retire.add_argument("--reason")
    retire.set_defaults(func=cmd_retire_rule)

    migrate_rules = sub.add_parser("migrate-rules", help="Migrate V3 profile memory into V4 JSONL rules")
    migrate_rules.add_argument("--author", required=True)
    migrate_mode = migrate_rules.add_mutually_exclusive_group()
    migrate_mode.add_argument("--dry-run", action="store_true", help="Preview migration without writing")
    migrate_mode.add_argument("--write", action="store_true", help="Write V4 rules")
    migrate_rules.set_defaults(func=cmd_migrate_rules)

    rule_import = sub.add_parser("rule-import", help="Import and validate semantically extracted V4 rules")
    rule_import.add_argument("--author", required=True)
    rule_import.add_argument("--input")
    rule_import.add_argument("--rules-file")
    rule_import.add_argument("--style")
    rule_import.add_argument("--task-id")
    rule_import.set_defaults(func=cmd_rule_import)

    prepare = sub.add_parser("prepare-gate", help="Compile the complete V4 memory gate for a draft")
    prepare.add_argument("--author", required=True)
    prepare.add_argument("--style", required=True)
    prepare.add_argument("--task-id", required=True)
    prepare.add_argument("--draft", required=True)
    prepare.add_argument("--override-rule", action="append", default=[], help="Soft-rule exception: rule_id=reason")
    prepare.add_argument("--anchor", help="Immutable A0 source")
    prepare.add_argument("--source", help="Accepted Cn source")
    prepare.add_argument("--revision-mode", choices=sorted(revision_guard.MODES))
    prepare.add_argument("--findings", help="Authorized finding ledger JSON")
    prepare.add_argument("--accept-change", action="append", default=[], help="Accepted soft-risk exception: rule_id=reason")
    prepare.set_defaults(func=cmd_prepare_gate)

    verify = sub.add_parser("verify-gate", help="Verify rule coverage, evidence, hard boundaries, and draft hash")
    verify.add_argument("--author", required=True)
    verify.add_argument("--style", required=True)
    verify.add_argument("--task-id", required=True)
    verify.add_argument("--draft", required=True)
    verify.add_argument("--gate")
    verify.set_defaults(func=cmd_verify_gate)

    compare_revision = sub.add_parser("compare-revision", help="Block unbound, unauthorized, structural, or over-budget revisions")
    compare_revision.add_argument("--anchor", required=True)
    compare_revision.add_argument("--source", required=True)
    compare_revision.add_argument("--candidate", required=True)
    compare_revision.add_argument("--mode", required=True, choices=sorted(revision_guard.MODES))
    compare_revision.add_argument("--findings", required=True)
    compare_revision.add_argument("--json", action="store_true")
    compare_revision.set_defaults(func=cmd_compare_revision)

    audit_rules = sub.add_parser("audit-rules", help="Audit active rule load before an explicit compaction plan")
    audit_rules.add_argument("--author", required=True)
    audit_rules.add_argument("--style", required=True)
    audit_rules.add_argument("--json", action="store_true")
    audit_rules.set_defaults(func=cmd_audit_rules)

    compact_rules = sub.add_parser("compact-rules", help="Retire only explicitly planned soft rules; preserve all records")
    compact_rules.add_argument("--author", required=True)
    compact_rules.add_argument("--style", required=True)
    compact_rules.add_argument("--plan", required=True)
    compact_mode = compact_rules.add_mutually_exclusive_group(required=True)
    compact_mode.add_argument("--dry-run", action="store_true")
    compact_mode.add_argument("--write", action="store_true")
    compact_rules.set_defaults(func=cmd_compact_rules)

    gate_report = sub.add_parser("gate-report", help="Print a concise or complete memory gate report")
    gate_report.add_argument("--author", required=True)
    gate_report.add_argument("--style", required=True)
    gate_report.add_argument("--task-id", required=True)
    gate_report.add_argument("--gate")
    report_mode = gate_report.add_mutually_exclusive_group()
    report_mode.add_argument("--summary", action="store_true", help="Print the delivery summary (default)")
    report_mode.add_argument("--full", action="store_true", help="Print every rule and evidence record")
    gate_report.set_defaults(func=cmd_gate_report)

    profile_diff = sub.add_parser("profile-diff", help="Show candidate, adopted, conflict, and retired rules")
    profile_diff.add_argument("--author", required=True)
    profile_diff.add_argument("--style", required=True)
    profile_diff.set_defaults(func=cmd_profile_diff)

    reader_sim = sub.add_parser("reader-sim-template", help="Generate the three-reader simulation template")
    reader_sim.add_argument("--author")
    reader_sim.add_argument("--task-id")
    reader_sim.add_argument("--style")
    reader_sim.add_argument("--write", action="store_true")
    reader_sim.set_defaults(func=cmd_reader_sim_template)

    research_note = sub.add_parser("add-research-note", help="Record an external style summary and link it to the active style")
    research_note.add_argument("--author", required=True)
    research_note.add_argument("--style", required=True)
    research_note.add_argument("--title", required=True)
    research_note.add_argument("--url")
    research_note.add_argument("--publication-date")
    research_note.add_argument("--summary")
    research_note.add_argument("--summary-file")
    research_note.add_argument("--no-style-note", action="store_true")
    research_note.set_defaults(func=cmd_add_research_note)

    audit = sub.add_parser("audit-privacy", help="Scan profiles, examples, and context packs for privacy risks")
    audit.add_argument("--max-sample-chars", type=int, default=2000)
    audit.set_defaults(func=cmd_audit_privacy)

    export = sub.add_parser("export-public", help="Create a public-safe export directory")
    export.add_argument("--output", required=True)
    export.set_defaults(func=cmd_export_public)

    release = sub.add_parser("release-check", help="Run privacy, ignore-rule, and Git release checks")
    release.add_argument("--max-sample-chars", type=int, default=2000)
    release.set_defaults(func=cmd_release_check)

    validate = sub.add_parser("validate-library", help="Validate profile frontmatter and separation")
    validate.add_argument("--allow-missing", action="store_true", help="Return success when the library root is absent")
    validate.set_defaults(func=cmd_validate_library)

    migrate = sub.add_parser("migrate-profile", help="Fill v2 profile files with v3 sections without deleting content")
    migrate.add_argument("--author", required=True)
    migrate.set_defaults(func=cmd_migrate_profile)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
