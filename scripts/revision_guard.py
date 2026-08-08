#!/usr/bin/env python3
"""Deterministic guard for bounded, traceable prose revisions.

This module deliberately judges revision safety, not Chinese prose quality.  It
therefore never proposes a replacement: every changed hunk must be justified by
an already-recorded finding.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
from pathlib import Path
from typing import Any, Iterable

MODES = {"copyedit", "line-edit", "de-ai", "rewrite", "draft", "evaluation"}
BUDGETS = {"copyedit": (5.0, 10.0), "line-edit": (15.0, 25.0), "de-ai": (15.0, 25.0)}
FINDING_CLASSES = {"A", "B", "C", "D"}
PUNCT_OR_SPACE = re.compile(r"[\s\u3000，。！？；：、,.!?;:'\"“”‘’（）()【】《》—…-]")
SENSITIVE = {
    "number": re.compile(r"\d+(?:\.\d+)?%?|[零一二三四五六七八九十百千万亿两]+(?:年|月|日|个|次|元|%|％)?"),
    "negation": re.compile(r"不|没|未|无|非|否"),
    "modality": re.compile(r"可能|也许|或许|一定|必须|应当|应该|能够|不能"),
    "degree": re.compile(r"很|非常|极其|完全|几乎|稍微|显著|最"),
    "causality": re.compile(r"因为|所以|因此|导致|造成|由于|从而|于是"),
    "quotation": re.compile(r"[“”‘’\"']"),
}


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def substantive(text: str) -> str:
    return PUNCT_OR_SPACE.sub("", text)


def paragraphs(text: str) -> list[str]:
    return [p for p in re.split(r"\n\s*\n", text.strip()) if p]


def change_rate(source: str, candidate: str, *, substantial: bool = False) -> float:
    old = substantive(source) if substantial else source
    new = substantive(candidate) if substantial else candidate
    denominator = max(len(old), 1)
    matcher = difflib.SequenceMatcher(a=old, b=new, autojunk=False)
    changed = sum(max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in matcher.get_opcodes() if tag != "equal")
    return round(changed * 100 / denominator, 3)


def changed_hunks(source: str, candidate: str) -> list[dict[str, Any]]:
    matcher = difflib.SequenceMatcher(a=source, b=candidate, autojunk=False)
    output = []
    for index, (tag, i1, i2, j1, j2) in enumerate(matcher.get_opcodes(), 1):
        if tag == "equal":
            continue
        before, after = source[i1:i2], candidate[j1:j2]
        flags = [name for name, pattern in SENSITIVE.items() if pattern.search(before) or pattern.search(after)]
        output.append({
            "hunk_id": f"h{index}", "operation": tag, "source_start": i1,
            "source_quote": before, "candidate_quote": after,
            "sensitive_changes": flags, "finding_ids": [], "authorized": False,
        })
    return output


def load_findings(path: str | Path | None) -> list[dict[str, Any]]:
    if not path:
        return []
    raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    findings = raw.get("findings", []) if isinstance(raw, dict) else raw
    if not isinstance(findings, list):
        raise ValueError("findings JSON must be a list or an object with a findings list")
    errors = []
    for item in findings:
        if not isinstance(item, dict):
            errors.append("finding must be an object")
            continue
        required = ("finding_id", "class", "source_quote", "occurrence", "reason", "evidence", "replacement", "authorization")
        missing = [key for key in required if key not in item]
        if missing:
            errors.append(f"{item.get('finding_id', '<unknown>')}: missing {', '.join(missing)}")
        elif item["class"] not in FINDING_CLASSES:
            errors.append(f"{item['finding_id']}: class must be A/B/C/D")
    if errors:
        raise ValueError("invalid findings: " + "; ".join(errors))
    return findings


def is_authorized(finding: dict[str, Any]) -> bool:
    value = finding.get("authorization")
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"auto", "authorized", "approved", "允许", "已授权", "true", "yes"}


def bind_hunks(hunks: list[dict[str, Any]], findings: Iterable[dict[str, Any]]) -> None:
    for hunk in hunks:
        old, new = hunk["source_quote"], hunk["candidate_quote"]
        for finding in findings:
            quoted = str(finding.get("source_quote", ""))
            replacement = str(finding.get("replacement", ""))
            source_matches = bool(quoted and (quoted in old or old in quoted)) or (not old and replacement == new)
            replacement_matches = replacement == new or (bool(new) and new in replacement)
            if source_matches and replacement_matches:
                hunk["finding_ids"].append(str(finding["finding_id"]))
                hunk["authorized"] = hunk["authorized"] or is_authorized(finding)


def paragraph_changes(source: str, candidate: str) -> dict[str, list[str]]:
    old, new = paragraphs(source), paragraphs(candidate)
    matcher = difflib.SequenceMatcher(a=old, b=new, autojunk=False)
    deleted, inserted = [], []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "delete":
            deleted.extend(old[i1:i2])
        if tag == "insert":
            inserted.extend(new[j1:j2])
    moved = sorted(set(deleted) & set(inserted))
    return {"deleted": deleted, "inserted": inserted, "moved": moved}


def compare(anchor: str, source: str, candidate: str, mode: str, findings: list[dict[str, Any]]) -> dict[str, Any]:
    if mode not in MODES:
        raise ValueError(f"unsupported mode: {mode}")
    hunks = changed_hunks(source, candidate)
    bind_hunks(hunks, findings)
    structural = paragraph_changes(source, candidate)
    reasons: list[str] = []
    verdict = "pass"
    unbound = [h["hunk_id"] for h in hunks if not h["finding_ids"]]
    unauthorized = [h["hunk_id"] for h in hunks if not h["authorized"]]
    if unbound:
        reasons.append("unbound changes: " + ", ".join(unbound))
    if unauthorized:
        reasons.append("unauthorized changes: " + ", ".join(unauthorized))
    if unbound or unauthorized:
        verdict = "block"
    raw_rate, substantive_rate = change_rate(source, candidate), change_rate(source, candidate, substantial=True)
    if mode in BUDGETS:
        warning, blocking = BUDGETS[mode]
        if substantive_rate > blocking:
            verdict = "block"
            reasons.append(f"substantive change rate {substantive_rate}% exceeds {blocking}% {mode} limit")
        elif substantive_rate > warning and verdict == "pass":
            verdict = "review"
            reasons.append(f"substantive change rate {substantive_rate}% exceeds {warning}% warning threshold")
    if mode == "copyedit" and any(structural.values()):
        verdict = "block"
        reasons.append("copyedit may not add, delete, replace, or move paragraphs")
    if mode in {"line-edit", "de-ai"} and any(structural.values()) and verdict == "pass":
        verdict = "review"
        reasons.append("paragraph structure changed; author confirmation required")
    if mode in {"copyedit", "line-edit", "de-ai"} and not hunks:
        reasons.append("no changes; stop after this regression check")
    return {
        "anchor_sha256": sha256_text(anchor), "source_sha256": sha256_text(source),
        "candidate_sha256": sha256_text(candidate), "mode": mode,
        "raw_change_rate": raw_rate, "substantive_change_rate": substantive_rate,
        "anchor_drift_rate": change_rate(anchor, candidate, substantial=True),
        "paragraph_changes": structural, "hunks": hunks,
        "unbound_changes": unbound, "unauthorized_changes": unauthorized,
        "verdict": verdict, "reasons": reasons,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare a proposed revision against an immutable anchor.")
    parser.add_argument("--anchor", required=True)
    parser.add_argument("--source", required=True)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--mode", required=True, choices=sorted(MODES))
    parser.add_argument("--findings", required=True)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = compare(
            Path(args.anchor).read_text(encoding="utf-8"), Path(args.source).read_text(encoding="utf-8"),
            Path(args.candidate).read_text(encoding="utf-8"), args.mode, load_findings(args.findings),
        )
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"revision guard failed: {exc}")
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else f"{report['verdict']}: {'; '.join(report['reasons']) or 'within revision guard'}")
    return 0 if report["verdict"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
