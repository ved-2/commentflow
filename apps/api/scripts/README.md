# CommentFlow dataset audit pipeline

These scripts audit the multilingual YouTube comment intent dataset and prepare
a reproducible sample for human label review. They never modify, correct, or
delete the original CSV.

## Expected dataset format

Required columns:

```text
comment_id,comment_text,intent,language
```

Supported intents are `question`, `resource_request`, `appreciation`,
`feedback`, `spam`, and `other`. Supported languages are `English`, `Hindi`,
and `Hinglish`.

Optional provenance columns are `source_type`, `label_source`,
`verification_status`, and `video_id`. Missing optional columns are reported;
their values are never inferred from comment text.

## Run the audit

From the repository root in Windows PowerShell:

```powershell
cd apps/api
& .venv\Scripts\python.exe scripts\audit_dataset.py --input app\ml\datasets\youtube_comments_500_dataset.csv --output-dir dataset_audit
```

The audit creates:

- `audit_report.json`: validation, distributions, provenance, and duplicate statistics.
- `flagged_rows.csv`: row-level validation issues.
- `duplicate_ids.csv`: every row in a repeated comment-ID group.
- `duplicate_texts.csv`: exact and normalized duplicate text groups.
- `conflicting_duplicates.csv`: normalized duplicate text with different intent labels.

Rows are preserved in every report. No duplicate is automatically removed.

## Prepare human label review

The review sampler uses a fixed seed and selects up to 20 comments per intent.
Within each intent it cycles through available languages as evenly as the
available records allow, then shuffles the final sample deterministically.

```powershell
& .venv\Scripts\python.exe scripts\prepare_label_review.py --input app\ml\datasets\youtube_comments_500_dataset.csv --output dataset_audit\human_label_review.csv --seed 20261227 --per-intent 20
```

The output preserves the original fields and adds empty columns:
`human_intent`, `is_ambiguous`, `reviewer_notes`, and `review_status`.
Review the file manually and do not overwrite the source dataset.

## Why provenance matters

Real and synthetic comments must remain separate because synthetic examples can
have different language patterns and label distributions from real audience
comments. A final evaluation benchmark should use real, human-verified comments
so that performance reflects actual production behavior rather than agreement
with Gemini-generated labels.
