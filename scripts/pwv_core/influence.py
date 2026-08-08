"""Influence schema V2, migration, and deterministic validation."""

from __future__ import annotations

import copy
import datetime as dt
import hashlib
import json
import re
from typing import Any, Dict, Iterable, List, Sequence, Tuple


INFLUENCE_SCHEMA_VERSION = 2
PRE2017_CUTOFF = dt.date(2016, 12, 31)
SOURCE_ROLES = {"language", "thinking", "structure", "counterexample", "fact"}
LANGUAGE_STATUSES = {"zh_original", "zh_translation", "unknown"}
PUBLICATION_TYPES = {"essay", "column", "commentary", "speech", "blog", "academic", "media"}
ORIGINALITY_STATUSES = {"original", "repost", "aggregation", "unknown"}
FIT_LEVELS = {"high", "medium", "low"}
SELECTION_STATUSES = {"candidate", "selected", "rejected"}
FEATURE_LAYERS = ("lexical", "sentence", "reasoning", "rhythm")
INTENSITIES = {"low", "medium", "high"}
CONFIDENCE_LEVELS = {"low", "medium", "high"}
POST_STATUSES = {
    "planned",
    "naturally_applied",
    "over_applied",
    "not_applied",
    "no_longer_applicable",
    "voice_conflict",
}
HARD_RISK_FLAGS = {
    "suspected_seo",
    "suspected_ai",
    "content_farm",
    "scraped",
    "plagiarism",
    "repost_without_origin",
}


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def unique_strings(values: Iterable[Any]) -> List[str]:
    output: List[str] = []
    seen: set[str] = set()
    for value in values:
        item = str(value).strip()
        if item and item.lower() not in seen:
            seen.add(item.lower())
            output.append(item)
    return output


def string_list(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return unique_strings(value)
    if isinstance(value, str):
        return unique_strings(re.split(r"[,，、;；]\s*", value))
    return unique_strings([value])


def source_id_for(record: Dict[str, Any]) -> str:
    identity = "|".join(
        str(record.get(field, "")).strip()
        for field in ("title", "url", "publication_date", "author_or_publication")
    )
    return "src-" + hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16]


def feature_id_for(source_id: str, layer: str, description: str) -> str:
    identity = f"{source_id}|{layer}|{description.strip()}"
    return "feat-" + hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16]


def empty_features() -> Dict[str, List[Dict[str, Any]]]:
    return {layer: [] for layer in FEATURE_LAYERS}


def migrate_v1_record(record: Dict[str, Any]) -> Dict[str, Any]:
    """Return a lossless V2 copy of a V1 influence record."""
    if record.get("schema_version") == INFLUENCE_SCHEMA_VERSION:
        return normalize_v2_record(record)
    legacy = copy.deepcopy(record)
    source_id = source_id_for(record)
    craft = str(record.get("craft_patterns", "")).strip()
    application = str(record.get("application_plan", "")).strip()
    legacy_feature: Dict[str, Any] | None = None
    if craft:
        legacy_feature = {
            "feature_id": feature_id_for(source_id, "reasoning", craft),
            "description": craft,
            "evidence": {"quote": "", "locator": "legacy v1 summary; original evidence not recorded"},
            "suitability": application or "Legacy task-specific application plan.",
            "transfer_position": application or "unspecified",
            "intensity": "low",
            "confidence": "low",
            "risks": ["Legacy record lacks locatable original-text evidence."],
            "transferable": False,
            "post_status": "planned",
        }
    features = empty_features()
    if legacy_feature:
        features["reasoning"].append(legacy_feature)
    migrated = copy.deepcopy(record)
    migrated.update(
        {
            "schema_version": INFLUENCE_SCHEMA_VERSION,
            "migrated_from_schema_version": record.get("schema_version", 1),
            "source_id": source_id,
            "source_role": record.get("source_role", "structure"),
            "language_status": record.get("language_status", "unknown"),
            "publication_type": record.get("publication_type", "media"),
            "originality_status": record.get("originality_status", "unknown"),
            "genre_fit": normalize_fit(record.get("genre_fit", record.get("topic_fit", "medium"))),
            "reader_fit": normalize_fit(record.get("reader_fit", "medium")),
            "topic_fit": normalize_fit(record.get("topic_fit", "medium")),
            "quality_signals": string_list(record.get("quality_signals")),
            "risk_flags": string_list(record.get("risk_flags")),
            "features": features,
            "do_not_borrow": string_list(record.get("do_not_borrow")),
            "style_compatibility": record.get("style_compatibility", "needs_adjustment"),
            "legacy_v1": legacy,
        }
    )
    return normalize_v2_record(migrated)


def normalize_fit(value: Any) -> str:
    text = str(value or "").strip().lower()
    if text in FIT_LEVELS:
        return text
    if any(term in text for term in ("高", "同题", "接近", "strong")):
        return "high"
    if any(term in text for term in ("低", "弱", "不匹配", "low")):
        return "low"
    return "medium"


def normalize_feature(source_id: str, layer: str, feature: Any) -> Dict[str, Any]:
    if not isinstance(feature, dict):
        feature = {"description": str(feature)}
    item = copy.deepcopy(feature)
    description = str(item.get("description", "")).strip()
    evidence = item.get("evidence")
    if not isinstance(evidence, dict):
        evidence = {"quote": str(evidence or "").strip(), "locator": ""}
    item.update(
        {
            "feature_id": str(item.get("feature_id") or feature_id_for(source_id, layer, description)),
            "description": description,
            "evidence": {
                "quote": str(evidence.get("quote", "")).strip(),
                "locator": str(evidence.get("locator", "")).strip(),
            },
            "suitability": str(item.get("suitability", "")).strip(),
            "transfer_position": str(item.get("transfer_position", "")).strip(),
            "intensity": str(item.get("intensity", "low")).strip().lower(),
            "confidence": str(item.get("confidence", "medium")).strip().lower(),
            "risks": string_list(item.get("risks")),
            "transferable": bool(item.get("transferable", True)),
            "post_status": str(item.get("post_status", "planned")).strip().lower(),
        }
    )
    return item


def normalize_v2_record(record: Dict[str, Any]) -> Dict[str, Any]:
    item = copy.deepcopy(record)
    item["schema_version"] = INFLUENCE_SCHEMA_VERSION
    item["source_id"] = str(item.get("source_id") or source_id_for(item))
    item["source_role"] = str(item.get("source_role", "structure")).strip().lower()
    item["language_status"] = str(item.get("language_status", "unknown")).strip().lower()
    item["publication_type"] = str(item.get("publication_type", "media")).strip().lower()
    item["originality_status"] = str(item.get("originality_status", "unknown")).strip().lower()
    item["genre_fit"] = normalize_fit(item.get("genre_fit"))
    item["reader_fit"] = normalize_fit(item.get("reader_fit"))
    item["topic_fit"] = normalize_fit(item.get("topic_fit"))
    item["quality_signals"] = string_list(item.get("quality_signals"))
    item["risk_flags"] = string_list(item.get("risk_flags"))
    selection_status = str(item.get("selection_status", "")).strip().lower()
    if selection_status not in SELECTION_STATUSES:
        selection_status = "selected" if bool(item.get("selected", False)) else "candidate"
    item["selection_status"] = selection_status
    item["selected"] = selection_status == "selected"
    item["do_not_borrow"] = string_list(item.get("do_not_borrow"))
    item["style_compatibility"] = str(item.get("style_compatibility", "compatible")).strip().lower()
    raw_features = item.get("features") if isinstance(item.get("features"), dict) else {}
    item["features"] = {
        layer: [
            normalize_feature(item["source_id"], layer, feature)
            for feature in raw_features.get(layer, [])
        ]
        for layer in FEATURE_LAYERS
    }
    return item


def to_v2_record(record: Dict[str, Any]) -> Dict[str, Any]:
    if record.get("schema_version") == INFLUENCE_SCHEMA_VERSION:
        return normalize_v2_record(record)
    return migrate_v1_record(record)


def all_features(record: Dict[str, Any]) -> List[Tuple[str, Dict[str, Any]]]:
    output: List[Tuple[str, Dict[str, Any]]] = []
    for layer in FEATURE_LAYERS:
        for feature in record.get("features", {}).get(layer, []):
            output.append((layer, feature))
    return output


def transferable_features(record: Dict[str, Any]) -> List[Tuple[str, Dict[str, Any]]]:
    return [(layer, feature) for layer, feature in all_features(record) if feature.get("transferable") is True]


def validate_feature(record: Dict[str, Any], layer: str, feature: Dict[str, Any], label: str) -> List[str]:
    errors: List[str] = []
    for field in ("feature_id", "description", "suitability", "transfer_position"):
        if not str(feature.get(field, "")).strip():
            errors.append(f"{label} {layer} feature missing {field}")
    evidence = feature.get("evidence", {})
    if feature.get("transferable") is True:
        if not str(evidence.get("quote", "")).strip() or not str(evidence.get("locator", "")).strip():
            errors.append(f"{label} {layer} transferable feature lacks short evidence and locator")
        if not feature.get("risks"):
            errors.append(f"{label} {layer} transferable feature has no imitation risk")
    if feature.get("intensity") not in INTENSITIES:
        errors.append(f"{label} {layer} feature has invalid intensity: {feature.get('intensity')}")
    if feature.get("confidence") not in CONFIDENCE_LEVELS:
        errors.append(f"{label} {layer} feature has invalid confidence: {feature.get('confidence')}")
    if feature.get("post_status") not in POST_STATUSES:
        errors.append(f"{label} {layer} feature has invalid post_status: {feature.get('post_status')}")
    if layer in {"lexical", "sentence"} and feature.get("transferable") is True:
        if record.get("language_status") != "zh_original":
            errors.append(f"{label} cannot transfer Chinese {layer} features from non-original Chinese")
        if record.get("originality_status") != "original":
            errors.append(f"{label} cannot transfer Chinese {layer} features without original-source status")
    return errors


def validate_record(record: Dict[str, Any], index: int = 0, active_style: str | None = None) -> Tuple[List[str], List[str]]:
    item = to_v2_record(record)
    label = f"influence record {index}" if index else "influence record"
    errors: List[str] = []
    warnings: List[str] = []
    required = ("title", "url", "publication_date", "author_or_publication")
    for field in required:
        if not str(item.get(field, "")).strip():
            errors.append(f"{label} missing {field}")
    if item.get("source_role") not in SOURCE_ROLES:
        errors.append(f"{label} invalid source_role: {item.get('source_role')}")
    if item.get("language_status") not in LANGUAGE_STATUSES:
        errors.append(f"{label} invalid language_status: {item.get('language_status')}")
    if item.get("publication_type") not in PUBLICATION_TYPES:
        errors.append(f"{label} invalid publication_type: {item.get('publication_type')}")
    if item.get("originality_status") not in ORIGINALITY_STATUSES:
        errors.append(f"{label} invalid originality_status: {item.get('originality_status')}")
    for field in ("genre_fit", "reader_fit", "topic_fit"):
        if item.get(field) not in FIT_LEVELS:
            errors.append(f"{label} invalid {field}: {item.get(field)}")
    if item.get("selection_status") not in SELECTION_STATUSES:
        errors.append(f"{label} invalid selection_status: {item.get('selection_status')}")
    try:
        dt.date.fromisoformat(str(item.get("publication_date", "")))
    except ValueError:
        errors.append(f"{label} invalid publication_date: {item.get('publication_date')}")
    if not re.match(r"^https?://", str(item.get("url", "")), flags=re.IGNORECASE):
        errors.append(f"{label} URL must start with http:// or https://")
    if active_style and item.get("style_id") and item.get("style_id") != active_style:
        errors.append(f"{label} belongs to style {item.get('style_id')}, not active style {active_style}")
    hard_risks = HARD_RISK_FLAGS.intersection(item.get("risk_flags", []))
    if item.get("selected") and hard_risks:
        errors.append(f"{label} selected despite hard risk flags: {', '.join(sorted(hard_risks))}")
    if item.get("selected") and item.get("source_role") == "language":
        if item.get("language_status") != "zh_original":
            errors.append(f"{label} language source must be zh_original")
        if item.get("originality_status") != "original":
            errors.append(f"{label} language source must trace to an original publication")
    if item.get("selected") and not item.get("do_not_borrow"):
        errors.append(f"{label} do_not_borrow cannot be empty")
    if item.get("selected") and item.get("style_compatibility") == "conflict":
        errors.append(f"{label} conflicts with the active author style")
    if item.get("originality_status") == "repost" and "original_source_verified" not in item.get("quality_signals", []):
        warnings.append(f"{label} repost has no verified original-source signal")
    for layer, feature in all_features(item):
        errors.extend(validate_feature(item, layer, feature, label))
    return errors, warnings


def validate_task_records(
    records: Sequence[Dict[str, Any]],
    mode: str,
    active_style: str,
) -> Tuple[List[str], List[str], List[Dict[str, Any]]]:
    normalized = [to_v2_record(record) for record in records]
    errors: List[str] = []
    warnings: List[str] = []
    for index, record in enumerate(normalized, 1):
        record_errors, record_warnings = validate_record(record, index, active_style)
        errors.extend(record_errors)
        warnings.extend(record_warnings)
    selected = [record for record in normalized if record.get("selected") is True]
    if mode == "fast":
        return errors, warnings, selected
    minimum, maximum = (1, 2) if mode == "standard" else (3, 5)
    if len(selected) < minimum:
        errors.append(f"{mode} mode requires at least {minimum} selected influence source(s)")
    if len(selected) > maximum:
        errors.append(f"{mode} mode allows at most {maximum} selected influence source(s)")
    if mode == "publish":
        older_zh = []
        for record in selected:
            try:
                published = dt.date.fromisoformat(str(record.get("publication_date", "")))
            except ValueError:
                continue
            if record.get("language_status") == "zh_original" and published <= PRE2017_CUTOFF:
                older_zh.append(record)
        if not older_zh:
            errors.append("publish mode requires at least one zh_original source published on or before 2016-12-31")
    transfer = [
        (record, layer, feature)
        for record in selected
        for layer, feature in transferable_features(record)
    ]
    feature_min, feature_max = (3, 4) if mode == "standard" else (3, 6)
    if len(transfer) < feature_min:
        errors.append(f"{mode} mode requires at least {feature_min} evidence-backed transferable features")
    if len(transfer) > feature_max:
        errors.append(f"{mode} mode allows at most {feature_max} transferable features")
    high_sources = {
        record["source_id"]
        for record, _layer, feature in transfer
        if feature.get("intensity") == "high"
    }
    if len(high_sources) > 1:
        errors.append("multiple sources cannot control the task at high intensity")
    return errors, warnings, selected


def influence_snapshot(records: Sequence[Dict[str, Any]]) -> str:
    normalized = [to_v2_record(record) for record in records]
    return hashlib.sha256(canonical_json(normalized).encode("utf-8")).hexdigest()


def transfer_plan(records: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    plan: List[Dict[str, Any]] = []
    for record in records:
        item = to_v2_record(record)
        if not item.get("selected"):
            continue
        for layer, feature in transferable_features(item):
            plan.append(
                {
                    "feature_id": feature["feature_id"],
                    "feature": feature["description"],
                    "layer": layer,
                    "source_id": item["source_id"],
                    "source_title": item.get("title", ""),
                    "use_position": feature["transfer_position"],
                    "intensity": feature["intensity"],
                    "confidence": feature["confidence"],
                    "author_material": feature.get("author_material", ""),
                    "risk": feature["risks"],
                    "post_status": feature["post_status"],
                }
            )
    return plan
