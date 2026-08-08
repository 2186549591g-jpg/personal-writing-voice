"""Deterministic post-draft influence and imitation-risk helpers."""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Sequence

from .influence import to_v2_record, transferable_features


def compact_text(value: str) -> str:
    return re.sub(r"\s+", "", value)


def uncommon_fragments(value: str, minimum: int = 6, maximum: int = 14) -> Iterable[str]:
    text = compact_text(value)
    if len(text) < minimum:
        return []
    size = min(maximum, max(minimum, len(text)))
    return {text[index : index + size] for index in range(0, max(1, len(text) - size + 1))}


def imitation_risks(draft: str, records: Sequence[Dict[str, Any]]) -> List[str]:
    compact_draft = compact_text(draft)
    risks: List[str] = []
    for raw in records:
        record = to_v2_record(raw)
        if not record.get("selected"):
            continue
        for layer, feature in transferable_features(record):
            quote = str(feature.get("evidence", {}).get("quote", "")).strip()
            for fragment in uncommon_fragments(quote):
                if fragment and fragment in compact_draft:
                    risks.append(
                        f"possible close wording from {record.get('title', record['source_id'])} "
                        f"({layer}/{feature['feature_id']}): {fragment}"
                    )
                    break
        for forbidden in record.get("do_not_borrow", []):
            text = compact_text(str(forbidden))
            if len(text) >= 6 and text in compact_draft:
                risks.append(
                    f"do-not-borrow expression appears from {record.get('title', record['source_id'])}: {forbidden}"
                )
    return list(dict.fromkeys(risks))
