"""Audit the CommentFlow multilingual intent dataset without modifying it."""

from __future__ import annotations

import argparse
import csv
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Iterable

VALID_INTENTS = (
    "question",
    "resource_request",
    "appreciation",
    "feedback",
    "spam",
    "other",
)
VALID_LANGUAGES = ("English", "Hindi", "Hinglish")
VALID_SOURCE_TYPES = ("real", "synthetic", "unknown")
VALID_LABEL_SOURCES = ("gemini", "human", "unknown")
VALID_VERIFICATION_STATUSES = ("pending", "verified", "disputed", "unknown")

REQUIRED_COLUMNS = ("comment_id", "comment_text", "intent", "language")
OPTIONAL_COLUMNS = (
    "source_type",
    "label_source",
    "verification_status",
    "video_id",
)
FLAG_FIELDS = ("row_number", "comment_id", "issue", "details")
GROUP_FIELDS = (
    "duplicate_group",
    "row_number",
    "comment_id",
    "intent",
    "language",
    "comment_text",
)


def normalize_text(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value or "")
    normalized = normalized.casefold()
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized.strip()


def _percentage(count: int, total: int) -> float:
    return round((count / total) * 100, 2) if total else 0.0


def _distribution(
    counts: Counter[str],
    labels: Iterable[str],
    total: int,
) -> dict[str, dict[str, float | int]]:
    return {
        label: {
            "count": counts.get(label, 0),
            "percentage": _percentage(counts.get(label, 0), total),
        }
        for label in labels
    }


def _write_csv(path: Path, rows: list[dict[str, object]], fieldnames: list[str]):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames,
            extrasaction="ignore",
        )
        writer.writeheader()
        writer.writerows(rows)


def _read_rows(input_path: Path) -> tuple[list[str], list[dict[str, str]]]:
    try:
        file = input_path.open("r", encoding="utf-8-sig", newline="")
    except OSError as exc:
        raise ValueError(f"Could not open input CSV '{input_path}': {exc}") from exc

    try:
        with file:
            reader = csv.DictReader(file)
            fieldnames = reader.fieldnames or []
            missing = sorted(set(REQUIRED_COLUMNS) - set(fieldnames))
            if missing:
                raise ValueError(
                    "Missing required columns: " + ", ".join(missing)
                )

            rows = []
            try:
                for row in reader:
                    rows.append({key: value or "" for key, value in row.items()})
            except csv.Error as exc:
                raise ValueError(f"Malformed CSV input: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise ValueError(
            f"Input CSV '{input_path}' is not valid UTF-8: {exc}"
        ) from exc

    return fieldnames, rows


def audit_dataset(input_path: Path, output_dir: Path) -> dict[str, object]:
    columns, rows = _read_rows(input_path)
    output_dir.mkdir(parents=True, exist_ok=True)

    flagged_rows: list[dict[str, object]] = []
    id_groups: defaultdict[str, list[dict[str, object]]] = defaultdict(list)
    exact_groups: defaultdict[str, list[dict[str, object]]] = defaultdict(list)
    normalized_groups: defaultdict[str, list[dict[str, object]]] = defaultdict(list)
    intent_counts: Counter[str] = Counter()
    language_counts: Counter[str] = Counter()
    intent_language_counts: Counter[tuple[str, str]] = Counter()
    source_counts: Counter[str] = Counter()
    label_source_counts: Counter[str] = Counter()
    verification_counts: Counter[str] = Counter()

    for row_number, row in enumerate(rows, start=2):
        comment_id = row.get("comment_id", "").strip()
        comment_text = row.get("comment_text", "")
        intent = row.get("intent", "").strip()
        language = row.get("language", "").strip()
        normalized = normalize_text(comment_text)
        source_type = row.get("source_type", "").strip().lower() or "unknown"
        label_source = row.get("label_source", "").strip().lower() or "unknown"
        verification = (
            row.get("verification_status", "").strip().lower() or "unknown"
        )

        base = {
            "row_number": row_number,
            "comment_id": comment_id,
            "intent": intent,
            "language": language,
            "comment_text": comment_text,
        }
        if comment_id:
            id_groups[comment_id].append(base)
        if comment_text:
            exact_groups[comment_text].append(base)
        if normalized:
            normalized_groups[normalized].append(base)

        if not comment_id:
            flagged_rows.append({**base, "issue": "empty_comment_id", "details": ""})
        if not comment_text:
            flagged_rows.append({**base, "issue": "empty_comment_text", "details": ""})
        elif not normalized:
            flagged_rows.append({
                **base,
                "issue": "whitespace_only_comment",
                "details": "",
            })
        if intent not in VALID_INTENTS:
            flagged_rows.append({
                **base,
                "issue": "invalid_intent",
                "details": intent,
            })
        if not language:
            flagged_rows.append({**base, "issue": "missing_language", "details": ""})
        elif language not in VALID_LANGUAGES:
            flagged_rows.append({
                **base,
                "issue": "unexpected_language",
                "details": language,
            })
        if source_type not in VALID_SOURCE_TYPES:
            flagged_rows.append({
                **base,
                "issue": "invalid_source_type",
                "details": source_type,
            })
        if label_source not in VALID_LABEL_SOURCES:
            flagged_rows.append({
                **base,
                "issue": "invalid_label_source",
                "details": label_source,
            })
        if verification not in VALID_VERIFICATION_STATUSES:
            flagged_rows.append({
                **base,
                "issue": "invalid_verification_status",
                "details": verification,
            })

        intent_key = intent or "missing"
        language_key = language or "missing"
        intent_counts[intent_key] += 1
        language_counts[language_key] += 1
        intent_language_counts[(intent_key, language_key)] += 1
        source_counts[source_type] += 1
        label_source_counts[label_source] += 1
        verification_counts[verification] += 1

    duplicate_id_rows = [
        {**item, "duplicate_group": comment_id, "count": len(group)}
        for comment_id, group in id_groups.items()
        if len(group) > 1
        for item in group
    ]
    exact_duplicate_rows = [
        {**item, "duplicate_group": str(group[0]["comment_text"])}
        for group in exact_groups.values()
        if len(group) > 1
        for item in group
    ]
    normalized_duplicate_rows = [
        {**item, "duplicate_group": normalized}
        for normalized, group in normalized_groups.items()
        if len(group) > 1
        for item in group
    ]
    conflicting_duplicate_rows = [
        {**entry, "duplicate_group": normalized}
        for normalized, group in normalized_groups.items()
        if len(group) > 1
        and len({str(item["intent"]) for item in group}) > 1
        for entry in group
    ]

    total = len(rows)
    intent_distribution = _distribution(
        intent_counts, (*VALID_INTENTS, "missing"), total
    )
    language_distribution = _distribution(
        language_counts, (*VALID_LANGUAGES, "missing"), total
    )
    intent_language_distribution = {
        intent: _distribution(
            Counter({
                language: intent_language_counts.get((intent, language), 0)
                for language in (*VALID_LANGUAGES, "missing")
            }),
            (*VALID_LANGUAGES, "missing"),
            intent_counts.get(intent, 0),
        )
        for intent in (*VALID_INTENTS, "missing")
    }

    report = {
        "input_file": str(input_path.resolve()),
        "total_comments": total,
        "columns": {
            "present": columns,
            "required": list(REQUIRED_COLUMNS),
            "missing_required": sorted(set(REQUIRED_COLUMNS) - set(columns)),
            "optional_present": sorted(set(columns) & set(OPTIONAL_COLUMNS)),
            "optional_missing": sorted(set(OPTIONAL_COLUMNS) - set(columns)),
        },
        "validation": {
            "flagged_row_count": len(flagged_rows),
            "flag_counts": dict(Counter(
                str(row["issue"]) for row in flagged_rows
            )),
            "valid_intents": list(VALID_INTENTS),
            "valid_languages": list(VALID_LANGUAGES),
        },
        "statistics": {
            "intent_distribution": intent_distribution,
            "language_distribution": language_distribution,
            "intent_by_language": intent_language_distribution,
        },
        "provenance": {
            "source_type_distribution": dict(source_counts),
            "label_source_distribution": dict(label_source_counts),
            "verification_status_distribution": dict(verification_counts),
            "unknown_source_count": source_counts.get("unknown", 0),
        },
        "duplicates": {
            "duplicate_id_groups": sum(
                1 for group in id_groups.values() if len(group) > 1
            ),
            "duplicate_id_rows": len(duplicate_id_rows),
            "exact_duplicate_groups": sum(
                1 for group in exact_groups.values() if len(group) > 1
            ),
            "exact_duplicate_rows": len(exact_duplicate_rows),
            "normalized_duplicate_groups": sum(
                1 for group in normalized_groups.values() if len(group) > 1
            ),
            "normalized_duplicate_rows": len(normalized_duplicate_rows),
            "conflicting_duplicate_groups": sum(
                1
                for group in normalized_groups.values()
                if len(group) > 1
                and len({str(item["intent"]) for item in group}) > 1
            ),
            "conflicting_duplicate_rows": len(conflicting_duplicate_rows),
        },
    }

    (output_dir / "audit_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    _write_csv(output_dir / "flagged_rows.csv", flagged_rows, list(FLAG_FIELDS))
    _write_csv(
        output_dir / "duplicate_ids.csv",
        duplicate_id_rows,
        [*GROUP_FIELDS, "count"],
    )
    _write_csv(
        output_dir / "duplicate_texts.csv",
        [
            {**row, "duplicate_kind": "exact"}
            for row in exact_duplicate_rows
        ] + [
            {**row, "duplicate_kind": "normalized"}
            for row in normalized_duplicate_rows
        ],
        ["duplicate_kind", *GROUP_FIELDS],
    )
    _write_csv(
        output_dir / "conflicting_duplicates.csv",
        conflicting_duplicate_rows,
        list(GROUP_FIELDS),
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Audit CommentFlow intent classification dataset"
    )
    parser.add_argument("--input", required=True, help="Input CSV path")
    parser.add_argument(
        "--output-dir",
        default="dataset_audit",
        help="Directory for audit reports",
    )
    args = parser.parse_args()
    try:
        report = audit_dataset(Path(args.input), Path(args.output_dir))
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print(f"\nAudit files saved to: {Path(args.output_dir).resolve()}")


if __name__ == "__main__":
    main()
