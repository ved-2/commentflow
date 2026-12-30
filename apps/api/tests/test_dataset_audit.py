import csv
import json
from pathlib import Path

from scripts.audit_dataset import audit_dataset, normalize_text
from scripts.prepare_label_review import prepare_label_review


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def test_audit_valid_records_and_unicode(tmp_path):
    source = tmp_path / "comments.csv"
    write_csv(
        source,
        ["comment_id", "comment_text", "intent", "language"],
        [
            {"comment_id": "1", "comment_text": "नमस्ते भाई", "intent": "appreciation", "language": "Hindi"},
            {"comment_id": "2", "comment_text": "bahut useful hai", "intent": "feedback", "language": "Hinglish"},
        ],
    )

    report = audit_dataset(source, tmp_path / "audit")

    assert report["total_comments"] == 2
    assert report["validation"]["flagged_row_count"] == 0
    assert report["statistics"]["language_distribution"]["Hindi"]["count"] == 1
    assert (tmp_path / "audit" / "audit_report.json").exists()
    assert normalize_text("नमस्ते भाई") == "नमस्ते भाई"


def test_audit_flags_missing_empty_invalid_and_unexpected_values(tmp_path):
    source = tmp_path / "comments.csv"
    write_csv(
        source,
        ["comment_id", "comment_text", "intent", "language"],
        [
            {"comment_id": "", "comment_text": " ", "intent": "bad", "language": "French"},
            {"comment_id": "2", "comment_text": "", "intent": "question", "language": ""},
        ],
    )

    report = audit_dataset(source, tmp_path / "audit")
    flags = report["validation"]["flag_counts"]

    assert flags["empty_comment_id"] == 1
    assert flags["whitespace_only_comment"] == 1
    assert flags["empty_comment_text"] == 1
    assert flags["invalid_intent"] == 1
    assert flags["unexpected_language"] == 1
    assert flags["missing_language"] == 1


def test_audit_detects_duplicate_ids_normalized_text_and_conflicts(tmp_path):
    source = tmp_path / "comments.csv"
    write_csv(
        source,
        ["comment_id", "comment_text", "intent", "language"],
        [
            {"comment_id": "same", "comment_text": "Great  video", "intent": "feedback", "language": "English"},
            {"comment_id": "same", "comment_text": " great video ", "intent": "appreciation", "language": "English"},
        ],
    )

    report = audit_dataset(source, tmp_path / "audit")
    duplicates = report["duplicates"]

    assert duplicates["duplicate_id_groups"] == 1
    assert duplicates["duplicate_id_rows"] == 2
    assert duplicates["exact_duplicate_groups"] == 0
    assert duplicates["normalized_duplicate_groups"] == 1
    assert duplicates["conflicting_duplicate_groups"] == 1
    assert normalize_text("  Great\tVideo ") == "great video"


def test_missing_optional_provenance_is_reported_as_unknown(tmp_path):
    source = tmp_path / "comments.csv"
    write_csv(
        source,
        ["comment_id", "comment_text", "intent", "language"],
        [{"comment_id": "1", "comment_text": "hello", "intent": "other", "language": "English"}],
    )

    report = audit_dataset(source, tmp_path / "audit")

    assert report["columns"]["optional_missing"] == [
        "label_source",
        "source_type",
        "verification_status",
        "video_id",
    ]
    assert report["provenance"]["unknown_source_count"] == 1


def test_review_sampling_is_reproducible_and_adds_empty_review_fields(tmp_path):
    source = tmp_path / "comments.csv"
    rows = [
        {
            "comment_id": f"{intent}-{language}-{index}",
            "comment_text": f"{intent} {language} {index}",
            "intent": intent,
            "language": language,
        }
        for intent in ("question", "feedback")
        for language in ("English", "Hindi", "Hinglish")
        for index in range(4)
    ]
    fields = ["comment_id", "comment_text", "intent", "language"]
    write_csv(source, fields, rows)
    first = tmp_path / "first.csv"
    second = tmp_path / "second.csv"

    selected_first = prepare_label_review(source, first, seed=7, per_intent=5)
    selected_second = prepare_label_review(source, second, seed=7, per_intent=5)

    assert selected_first == selected_second
    assert first.read_bytes() == second.read_bytes()
    output = list(csv.DictReader(first.open(encoding="utf-8", newline="")))
    assert len(output) == 10
    assert all(row["human_intent"] == "" for row in output)
    assert all(row["review_status"] == "" for row in output)
