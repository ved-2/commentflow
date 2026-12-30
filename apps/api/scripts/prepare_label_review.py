"""Prepare a reproducible, balanced sample for human label review."""

from __future__ import annotations

import argparse
import csv
import random
from collections import defaultdict
from pathlib import Path

try:
    from .audit_dataset import REQUIRED_COLUMNS, _read_rows
except ImportError:  # Running this file directly from the scripts directory.
    from audit_dataset import REQUIRED_COLUMNS, _read_rows

REVIEW_COLUMNS = (
    "human_intent",
    "is_ambiguous",
    "reviewer_notes",
    "review_status",
)


def prepare_label_review(
    input_path: Path,
    output_path: Path,
    *,
    seed: int = 20261227,
    per_intent: int = 20,
) -> list[dict[str, str]]:
    columns, rows = _read_rows(input_path)
    missing = sorted(set(REQUIRED_COLUMNS) - set(columns))
    if missing:
        raise ValueError("Missing required columns: " + ", ".join(missing))
    if per_intent < 1:
        raise ValueError("per_intent must be at least 1")

    rng = random.Random(seed)
    by_intent: defaultdict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        by_intent[row.get("intent", "").strip()].append(row)

    selected: list[dict[str, str]] = []
    for intent in sorted(by_intent):
        candidates = list(by_intent[intent])
        rng.shuffle(candidates)
        target = min(per_intent, len(candidates))
        by_language: defaultdict[str, list[dict[str, str]]] = defaultdict(list)
        for row in candidates:
            by_language[row.get("language", "").strip()].append(row)

        language_queues = {
            language: list(language_rows)
            for language, language_rows in sorted(by_language.items())
        }
        chosen: list[dict[str, str]] = []
        while len(chosen) < target:
            progressed = False
            for language in sorted(language_queues):
                if language_queues[language] and len(chosen) < target:
                    chosen.append(language_queues[language].pop())
                    progressed = True
            if not progressed:
                break
        selected.extend(chosen)

    rng.shuffle(selected)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_fields = list(columns) + list(REVIEW_COLUMNS)
    with output_path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=output_fields)
        writer.writeheader()
        for row in selected:
            writer.writerow({
                **row,
                "human_intent": "",
                "is_ambiguous": "",
                "reviewer_notes": "",
                "review_status": "",
            })
    return selected


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Prepare a balanced human label review sample"
    )
    parser.add_argument("--input", required=True, help="Original dataset CSV")
    parser.add_argument(
        "--output",
        default="dataset_audit/human_label_review.csv",
        help="Review CSV output path",
    )
    parser.add_argument("--seed", type=int, default=20261227)
    parser.add_argument("--per-intent", type=int, default=20)
    args = parser.parse_args()
    try:
        selected = prepare_label_review(
            Path(args.input),
            Path(args.output),
            seed=args.seed,
            per_intent=args.per_intent,
        )
    except ValueError as exc:
        parser.error(str(exc))
    print(f"Selected {len(selected)} comments.")
    print(f"Review file saved to: {Path(args.output).resolve()}")


if __name__ == "__main__":
    main()
